"""Recompute derived certificate values after catalog changes.

Walks pending-review certificates (and optionally approved ones) and runs
``recompute_derived`` so CEFR levels, equivalences, dates, review reasons,
duplicate flags, and veracity match the current catalog. ``--dry-run``
rolls everything back and prints the would-be changes.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from documents.models import Certificate
from documents.services.derived import recompute_derived


class Command(BaseCommand):
    help = "Recompute derived certificate values (CEFR, equivalence, reasons, ...)."

    def add_arguments(self, parser):
        parser.add_argument("--exam", type=int, help="Limit to certificates of this exam.")
        parser.add_argument(
            "--entity", type=int, help="Limit to certificates of this entity."
        )
        parser.add_argument(
            "--include-approved",
            action="store_true",
            help="Also recompute approved certificates (each change is audited).",
        )
        parser.add_argument(
            "--dry-run", action="store_true", help="Report changes without saving."
        )

    def handle(self, *args, **options):
        statuses = [Certificate.ReviewStatus.PENDING, Certificate.ReviewStatus.VALIDATED]
        queryset = Certificate.objects.select_related("document").filter(
            review_status__in=statuses
        )
        if options["exam"]:
            queryset = queryset.filter(exam_id=options["exam"])
        if options["entity"]:
            queryset = queryset.filter(entity_id=options["entity"])
        queryset = queryset.order_by("pk")

        approved_drift = Certificate.objects.filter(
            review_status=Certificate.ReviewStatus.APPROVED
        ).count()
        if options["include_approved"]:
            queryset = queryset | Certificate.objects.filter(
                review_status=Certificate.ReviewStatus.APPROVED
            )
            if options["exam"]:
                queryset = queryset.filter(exam_id=options["exam"])
            if options["entity"]:
                queryset = queryset.filter(entity_id=options["entity"])
            approved_drift = 0

        if options["dry_run"]:
            with transaction.atomic():
                updated, skipped = self._run(queryset, options, dry=True)
                transaction.set_rollback(True)
        else:
            updated, skipped = self._run(queryset, options, dry=False)

        suffix = " (dry-run)" if options["dry_run"] else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"Recomputed derived values{suffix}: {updated} updated, "
                f"{skipped} skipped."
            )
        )
        if approved_drift:
            self.stdout.write(
                f"{approved_drift} approved certificate(s) may differ from the "
                "current catalog; rerun with --include-approved to update them."
            )

    def _run(self, queryset, options, *, dry: bool) -> tuple[int, int]:
        updated = skipped = 0
        for certificate in queryset.iterator():
            outcome = recompute_derived(
                certificate,
                cause="command",
                include_approved=options["include_approved"],
                record_event=not dry,
            )
            if not outcome.ok:
                skipped += 1
                continue
            if outcome.changes:
                updated += 1
                self.stdout.write(
                    f"cert {certificate.pk} doc {certificate.document_id}: "
                    f"{', '.join(outcome.changes)}"
                )
        return updated, skipped
