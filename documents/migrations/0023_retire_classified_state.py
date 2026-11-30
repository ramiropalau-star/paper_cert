# Retire the unused ``classified`` processing state.

from django.db import migrations, models


def map_classified_to_pending_review(apps, schema_editor):
    Document = apps.get_model("documents", "Document")
    Document.objects.filter(processing_state="classified").update(
        processing_state="pending_review"
    )


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0022_backfill_certificate_identity_keys"),
    ]

    operations = [
        migrations.RunPython(map_classified_to_pending_review, noop),
        migrations.AlterField(
            model_name="document",
            name="processing_state",
            field=models.CharField(
                choices=[
                    ("received", "Recibido"),
                    ("stored", "Almacenado"),
                    ("text_ready", "Texto listo"),
                    ("extracted", "Extraído"),
                    ("pending_review", "Pendiente de revisión"),
                    ("approved", "Aprobado"),
                    ("rejected", "Rechazado"),
                    ("error", "Error"),
                ],
                db_index=True,
                default="received",
                max_length=20,
            ),
        ),
    ]
