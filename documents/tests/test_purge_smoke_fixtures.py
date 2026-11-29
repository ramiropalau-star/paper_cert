"""Tests for purge_smoke_fixtures management command."""

from io import StringIO

import pytest
from django.core.management import call_command

from catalog.models import Entity, FormatProfile
from documents.models import Certificate, Document
from documents.tests.factories import make_certificate, make_document


@pytest.mark.django_db
def test_purge_smoke_fixtures_dry_run():
    smoke_doc = make_document(original_filename="text-certificate.pdf")
    make_certificate(
        document=smoke_doc, student_name="Ada Lovelace", certificate_code="CERT-2024-001"
    )

    real_doc = make_document(original_filename="real-certificate.pdf")
    make_certificate(document=real_doc, student_name="Juan Perez", certificate_code="REAL-999")

    out = StringIO()
    call_command("purge_smoke_fixtures", "--dry-run", stdout=out)

    output = out.getvalue()
    assert "[DRY-RUN]" in output
    assert "Found 1 synthetic document(s)" in output

    assert Document.objects.filter(pk=smoke_doc.pk).exists()
    assert Document.objects.filter(pk=real_doc.pk).exists()


@pytest.mark.django_db
def test_purge_smoke_fixtures_deletes_only_synthetic_matches():
    doc1 = make_document(original_filename="scanned-certificate.pdf")
    make_certificate(document=doc1, student_name="Ada Lovelace")

    doc2 = make_document(original_filename="custom.pdf")
    make_certificate(document=doc2, student_name="Alan Turing", certificate_code="CERT-2024-001")

    real_doc = make_document(original_filename="genuine-study.pdf")
    make_certificate(document=real_doc, student_name="Maria Rodriguez", certificate_code="UV-12345")

    out = StringIO()
    call_command("purge_smoke_fixtures", stdout=out)

    output = out.getvalue()
    assert "Successfully purged 2 synthetic document(s)" in output

    assert not Document.objects.filter(pk=doc1.pk).exists()
    assert not Document.objects.filter(pk=doc2.pk).exists()
    assert Document.objects.filter(pk=real_doc.pk).exists()


@pytest.mark.django_db
def test_purge_smoke_fixtures_rebuild_profiles():
    entity = Entity.objects.create(name="Cambridge English Mock")
    profile = FormatProfile.objects.create(
        entity=entity,
        year=2024,
        is_active=True,
        anchors=["student name: ada lovelace", "date of issue: 12 may 2024"],
        sample_count=1,
    )

    smoke_doc = make_document(
        original_filename="text-certificate.pdf",
        processing_state=Document.ProcessingState.APPROVED,
    )
    make_certificate(
        document=smoke_doc,
        entity=entity,
        student_name="Ada Lovelace",
        certificate_code="CERT-2024-001",
        review_status=Certificate.ReviewStatus.APPROVED,
    )

    out = StringIO()
    call_command("purge_smoke_fixtures", "--rebuild-profiles", stdout=out)

    output = out.getvalue()
    assert "Rebuilding format profiles" in output

    profile.refresh_from_db()
    # With no approved samples remaining, profile is deactivated
    assert profile.is_active is False
    assert not Document.objects.filter(pk=smoke_doc.pk).exists()


@pytest.mark.django_db
def test_purge_smoke_fixtures_calls_paperless_delete(monkeypatch):
    mock_store = pytest.importorskip("unittest.mock").MagicMock()
    mock_store.list_documents.return_value = [
        {
            "id": "73",
            "title": "scanned-certificate",
            "original_file_name": "scanned-certificate.pdf",
        },
        {"id": "99", "title": "real", "original_file_name": "real-doc.pdf"},
    ]
    monkeypatch.setattr(
        "documents.management.commands.purge_smoke_fixtures.build_document_store",
        lambda: mock_store,
    )

    doc = make_document(original_filename="scanned-certificate.pdf", paperless_document_id="73")
    out = StringIO()
    call_command("purge_smoke_fixtures", stdout=out)

    output = out.getvalue()
    assert "Purging 1 document(s) from Paperless-ngx" in output
    mock_store.delete_document.assert_called_once_with("73")
    assert not Document.objects.filter(pk=doc.pk).exists()
