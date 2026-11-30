# Backfill the indexed identity keys used by duplicate detection.

from django.db import migrations


def backfill_identity_keys(apps, schema_editor):
    """Fill ``identity_code_key``/``identity_name_key`` from the literals.

    Kept as a module-level function so tests can call it with the live app
    registry.
    """
    from documents.services.duplicates import _compact as compact

    Certificate = apps.get_model("documents", "Certificate")
    for certificate in Certificate.objects.all().iterator():
        code_key = compact(certificate.certificate_code)
        name_key = compact(certificate.student_name)
        if code_key == certificate.identity_code_key and name_key == certificate.identity_name_key:
            continue
        certificate.identity_code_key = code_key
        certificate.identity_name_key = name_key
        certificate.save(
            update_fields=["identity_code_key", "identity_name_key", "updated_at"]
        )


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0021_certificate_identity_code_key_and_more"),
    ]

    operations = [
        migrations.RunPython(backfill_identity_keys, noop),
    ]
