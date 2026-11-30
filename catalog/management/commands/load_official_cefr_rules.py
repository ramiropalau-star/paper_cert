"""Management command to load official score-to-CEFR conversion rules."""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from catalog.cefr_rules import OFFICIAL_CEFR_RULES
from catalog.models import CefrConversionRule, Exam


class Command(BaseCommand):
    help = "Load official score-to-CEFR conversion rules from issuer documentation."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what rules would be created/updated without committing.",
        )
        parser.add_argument(
            "--reclassify",
            action="store_true",
            help="Re-evaluate CEFR levels for existing certificates using the loaded rules.",
        )
        parser.add_argument(
            "--include-approved",
            action="store_true",
            help="With --reclassify, also recompute approved certificates (audited).",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        reclassify = options["reclassify"]
        include_approved = options["include_approved"]

        created_count = 0
        updated_count = 0
        skipped_count = 0

        with transaction.atomic():
            for entity_name, exam_name, score_min, score_max, cefr_level, reference in OFFICIAL_CEFR_RULES:
                exam = Exam.objects.filter(entity__name=entity_name, name=exam_name).first()
                if exam is None:
                    self.stdout.write(
                        self.style.WARNING(f"Exam not found in catalog: {entity_name} - {exam_name}")
                    )
                    skipped_count += 1
                    continue

                if dry_run:
                    self.stdout.write(
                        f"[DRY-RUN] {entity_name} | {exam_name} | {score_min}..{score_max} -> {cefr_level}"
                    )
                    created_count += 1
                    continue

                rule, created = CefrConversionRule.objects.update_or_create(
                    exam=exam,
                    score_min=score_min,
                    score_max=score_max,
                    cefr_level=cefr_level,
                    defaults={
                        "reference": reference,
                        "approved_by": "Official Issuer Documentation",
                        "approved_at": timezone.now(),
                        "is_active": True,
                    },
                )
                if created:
                    created_count += 1
                else:
                    updated_count += 1

            if dry_run:
                transaction.set_rollback(True)
                self.stdout.write(
                    self.style.SUCCESS(
                        f"Dry run completed: {created_count} rules would be loaded, {skipped_count} skipped."
                    )
                )
                return

        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully loaded CEFR rules: {created_count} created, {updated_count} updated, {skipped_count} skipped."
            )
        )

        if reclassify:
            from documents.models import Certificate
            from documents.services.derived import recompute_derived

            updated_certs = 0
            for cert in Certificate.objects.select_related("exam", "document").exclude(
                cefr_source=Certificate.CefrSource.MANUAL
            ):
                old_cefr = cert.cefr_level
                outcome = recompute_derived(
                    cert,
                    cause="catalog:official_cefr_rules",
                    include_approved=include_approved,
                )
                if not outcome.ok:
                    continue
                cert.refresh_from_db()
                if cert.cefr_level != old_cefr:
                    updated_certs += 1
                    self.stdout.write(
                        f"Updated Cert #{cert.pk} ({cert.student_name}): {old_cefr or '—'} -> {cert.cefr_level} ({cert.cefr_source})"
                    )

            self.stdout.write(
                self.style.SUCCESS(f"Reclassified {updated_certs} certificates with official rules.")
            )
