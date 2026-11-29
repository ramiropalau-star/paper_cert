"""Purge synthetic smoke test fixtures from documents and certificates."""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from catalog.models import FormatProfile
from documents.models import Document
from documents.services.format_profile import rebuild_profile

SMOKE_FILENAMES = ("text-certificate.pdf", "scanned-certificate.pdf", "certificate.png")
SMOKE_STUDENT_NAMES = ("Ada Lovelace", "Grace Hopper", "Alan Turing")
SMOKE_CERT_CODES = ("CERT-2024-001",)


def get_smoke_documents():
    """Return queryset matching synthetic smoke fixtures."""
    return Document.objects.filter(
        Q(original_filename__in=SMOKE_FILENAMES)
        | Q(certificate__student_name__in=SMOKE_STUDENT_NAMES)
        | Q(certificate__certificate_code__in=SMOKE_CERT_CODES)
    ).distinct()


class Command(BaseCommand):
    help = (
        "Purge synthetic smoke test documents/certificates and optionally rebuild format profiles."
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

        if count == 0:
            self.stdout.write(self.style.SUCCESS("No synthetic smoke fixtures found."))
            return

        affected_entity_ids = set()
        for doc in qs:
            cert = getattr(doc, "certificate", None)
            if cert and cert.entity_id:
                affected_entity_ids.add(cert.entity_id)
            info = f"Document #{doc.pk} ('{doc.original_filename}')"
            if cert:
                info += f" cert #{cert.pk} (student='{cert.student_name}', code='{cert.certificate_code}')"
            self.stdout.write(f"  - {info}")

        if dry_run:
            self.stdout.write(
                self.style.WARNING(f"[DRY-RUN] Found {count} synthetic document(s). None deleted.")
            )
            return

        with transaction.atomic():
            qs.delete()

        self.stdout.write(self.style.SUCCESS(f"Successfully purged {count} synthetic document(s)."))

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
