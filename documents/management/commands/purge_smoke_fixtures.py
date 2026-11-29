"""Purge synthetic smoke test fixtures from documents, certificates, and Paperless-ngx."""

from __future__ import annotations

import logging
import re

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from catalog.models import FormatProfile
from documents.models import Document
from documents.services.format_profile import rebuild_profile
from documents.services.paperless import PaperlessError, build_document_store

logger = logging.getLogger(__name__)

EXACT_FIXTURE_NAMES = (
    "text-certificate.pdf",
    "scanned-certificate.pdf",
    "multipage-certificate.pdf",
    "incomplete-certificate.pdf",
    "ambiguous-date.pdf",
    "unknown-entity.pdf",
    "non-certificate.pdf",
    "certificate.jpg",
    "certificate.png",
    "certificate.pdf",
    "certificate.tiff",
    "certificate.heic",
    "certificate_01.pdf",
    "certificate_02.pdf",
    "certificate-1.pdf",
)
SMOKE_STUDENT_NAMES = ("Ada Lovelace", "Grace Hopper", "Alan Turing")
SMOKE_CERT_CODES = ("CERT-2024-001", "CERT-2024001", "CERT 2024001")


def is_smoke_filename(filename: str | None) -> bool:
    """Return True if filename matches synthetic smoke fixture conventions."""
    if not filename:
        return False
    lower = filename.lower().strip()
    if "smoke" in lower:
        return True
    clean = re.sub(r"^\d{4}[-_]\d{2}[-_]\d{2}[\s_-]+", "", lower)
    return clean in EXACT_FIXTURE_NAMES


def get_smoke_documents():
    """Return queryset matching synthetic smoke fixtures in Django."""
    query = (
        Q(certificate__student_name__in=SMOKE_STUDENT_NAMES)
        | Q(certificate__certificate_code__in=SMOKE_CERT_CODES)
        | Q(original_filename__icontains="smoke")
    )
    for name in EXACT_FIXTURE_NAMES:
        query |= (
            Q(original_filename__iexact=name)
            | Q(original_filename__iendswith=f" {name}")
            | Q(original_filename__iendswith=f"_{name}")
        )
    return Document.objects.filter(query).distinct()


class Command(BaseCommand):
    help = (
        "Purge synthetic smoke test documents/certificates (from Django and Paperless) "
        "and optionally rebuild format profiles."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show documents that would be deleted without deleting them.",
        )
        parser.add_argument(
            "--rebuild-profiles",
            action="store_true",
            help="Rebuild format profiles for affected entities after purging.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        rebuild = options["rebuild_profiles"]

        qs = get_smoke_documents().select_related("certificate", "certificate__entity")
        count = qs.count()

        # Connect to Paperless store to also purge from Paperless-ngx
        store = None
        paperless_smoke_ids = set()
        try:
            store = build_document_store()
            p_docs = store.list_documents()
            for pdoc in p_docs:
                p_id = str(pdoc["id"])
                p_name = pdoc.get("original_file_name") or pdoc.get("title") or ""
                if is_smoke_filename(p_name):
                    paperless_smoke_ids.add((p_id, p_name))
        except Exception as exc:
            logger.debug("Paperless store not reachable during purge: %s", exc)

        if count == 0 and not paperless_smoke_ids:
            self.stdout.write(self.style.SUCCESS("No synthetic smoke fixtures found."))
            return

        affected_entity_ids = set()
        django_paperless_ids = set()
        for doc in qs:
            cert = getattr(doc, "certificate", None)
            if cert and cert.entity_id:
                affected_entity_ids.add(cert.entity_id)
            if doc.paperless_document_id:
                django_paperless_ids.add(doc.paperless_document_id)
            info = f"Document #{doc.pk} ('{doc.original_filename}')"
            if cert:
                info += f" cert #{cert.pk} (student='{cert.student_name}', code='{cert.certificate_code}')"
            self.stdout.write(f"  - [Django] {info}")

        for p_id, p_name in sorted(paperless_smoke_ids):
            self.stdout.write(f"  - [Paperless-ngx] Doc #{p_id} ('{p_name}')")

        if dry_run:
            self.stdout.write(
                self.style.WARNING(
                    f"[DRY-RUN] Found {count} synthetic document(s) (and {len(paperless_smoke_ids)} in Paperless-ngx). None deleted."
                )
            )
            return

        # 1. Purge from Paperless-ngx so watcher doesn't re-ingest
        all_paperless_to_delete = django_paperless_ids.union(
            {pid for pid, _ in paperless_smoke_ids}
        )
        if store and all_paperless_to_delete:
            self.stdout.write(
                f"Purging {len(all_paperless_to_delete)} document(s) from Paperless-ngx..."
            )
            for pid in all_paperless_to_delete:
                try:
                    store.delete_document(pid)
                    self.stdout.write(f"  - Deleted Paperless document #{pid}")
                except PaperlessError as exc:
                    self.stdout.write(
                        self.style.WARNING(f"  - Failed deleting #{pid} from Paperless: {exc}")
                    )

        # 2. Purge from Django
        with transaction.atomic():
            qs.delete()

        self.stdout.write(
            self.style.SUCCESS(f"Successfully purged {count} synthetic document(s) from Django.")
        )

        # 3. Rebuild profiles if requested
        if rebuild and affected_entity_ids:
            self.stdout.write("Rebuilding format profiles for affected entities...")
            profiles = FormatProfile.objects.filter(
                entity_id__in=affected_entity_ids, is_active=True
            )
            for profile in profiles:
                result = rebuild_profile(profile)
                if result is None:
                    profile.is_active = False
                    profile.save(update_fields=["is_active", "updated_at"])
                    self.stdout.write(
                        self.style.WARNING(f"Deactivated {profile} (no approved samples remaining)")
                    )
                else:
                    self.stdout.write(
                        f"Rebuilt {result} -> v{result.version} (samples={result.sample_count})"
                    )
