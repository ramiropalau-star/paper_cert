from django.core.management.base import BaseCommand

from documents.services.inbox import retry_failed_inbox_ingests


class Command(BaseCommand):
    help = "Reset attempt counts on failed inbox ingests so the watcher re-scans them."

    def add_arguments(self, parser):
        parser.add_argument(
            "--path",
            type=str,
            default=None,
            help="Specific inbox file path to reset.",
        )

    def handle(self, *args, **options):
        path = options.get("path")
        count = retry_failed_inbox_ingests(path=path)
        if count == 0:
            self.stdout.write(self.style.WARNING("No matching failed inbox ingest records found."))
        else:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Reset attempt count for {count} failed inbox ingest record(s)."
                )
            )
