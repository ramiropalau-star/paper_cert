"""Derived-value recomputation: scores, frozen fields, events, refusals."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command

from catalog.models import CefrConversionRule, Entity, Equivalence, Exam, Language
from documents.models import Certificate, Document, ReviewEvent
from documents.services.derived import recompute_derived

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def catalog(db):
    call_command("seed_catalog", verbosity=0)


def make_document(state: str = "pending_review", **overrides) -> Document:
    data = {
        "fingerprint": "f" * 64,
        "original_filename": "certificate.pdf",
        "content_type": "application/pdf",
        "size_bytes": 10,
        "processing_state": state,
        "processed_at": datetime(2024, 1, 1, tzinfo=UTC),
    }
    data.update(overrides)
    return Document.objects.create(**data)


def make_certificate(document: Document, **overrides) -> Certificate:
    data = {
        "document": document,
        "student_name": "Ada Lovelace",
        "language_literal": "English",
        "entity_literal": "Cambridge English",
        "level_literal": "B2",
        "issue_date": date(2024, 5, 12),
        "language": Language.objects.get(code="eng"),
        "entity": Entity.objects.get(name="Cambridge English"),
        "review_status": Certificate.ReviewStatus.PENDING,
    }
    data.update(overrides)
    return Certificate.objects.create(**data)


def test_score_edit_recomputes_cefr_and_equivalence():
    document = make_document()
    exam = Exam.objects.create(
        entity=Entity.objects.get(name="Cambridge English"),
        name="ZZ Recompute Exam",
    )
    CefrConversionRule.objects.create(
        exam=exam,
        score_min=Decimal("0"),
        score_max=Decimal("100"),
        cefr_level="B1",
        is_active=True,
        approved_by="tester",
        reference="test",
    )
    Equivalence.objects.create(
        exam=exam, accredited_level="B1", score_min=Decimal("0"), score_max=Decimal("100")
    )
    certificate = make_certificate(
        document, exam=exam, exam_literal="ZZ Recompute Exam", score_literal="42", level_literal=""
    )
    certificate.score_literal = "77"
    certificate.save(update_fields=["score_literal"])

    outcome = recompute_derived(certificate, cause="manual_edit")

    assert outcome.ok
    certificate.refresh_from_db()
    assert certificate.cefr_level == "B1"
    assert certificate.cefr_source == Certificate.CefrSource.APPROVED_RULE
    assert certificate.equivalence == "B1"


def test_exam_literal_edit_reresolves_exam():
    document = make_document()
    old_exam = Exam.objects.create(name="Old Exam")
    new_exam = Exam.objects.create(name="New Exam")
    certificate = make_certificate(
        document, exam=old_exam, exam_literal="New Exam"
    )

    outcome = recompute_derived(certificate, cause="manual_edit")

    assert outcome.ok
    certificate.refresh_from_db()
    assert certificate.exam_id == new_exam.pk


def test_manual_fields_are_frozen():
    document = make_document()
    exam = Exam.objects.create(name="Frozen Exam")
    Equivalence.objects.create(exam=exam, accredited_level="C1")
    certificate = make_certificate(
        document,
        exam=exam,
        exam_literal="Frozen Exam",
        score_literal="10",
        equivalence="A1",
        manual_fields=["equivalence"],
    )

    outcome = recompute_derived(certificate, cause="manual_edit")

    assert outcome.ok
    certificate.refresh_from_db()
    assert certificate.equivalence == "A1"


def test_recompute_event_records_cause_and_changes():
    user = User.objects.create_user("editor")
    document = make_document()
    exam = Exam.objects.create(name="Evt Exam")
    Equivalence.objects.create(exam=exam, accredited_level="B2")
    certificate = make_certificate(
        document, exam=exam, exam_literal="Evt Exam", equivalence=""
    )

    outcome = recompute_derived(certificate, cause="catalog_edit", actor=user)

    assert outcome.ok and outcome.changes
    event = ReviewEvent.objects.get(
        certificate=certificate, event_type=ReviewEvent.EventType.RECOMPUTE
    )
    assert event.actor == user
    assert event.reason == "catalog_edit"
    assert "equivalence" in event.after["changes"]


def test_no_event_when_record_event_false():
    document = make_document()
    certificate = make_certificate(document)
    outcome = recompute_derived(certificate, cause="extraction", record_event=False)
    assert outcome.ok
    assert not ReviewEvent.objects.filter(
        certificate=certificate, event_type=ReviewEvent.EventType.RECOMPUTE
    ).exists()


def test_rejected_certificate_is_never_recomputed():
    document = make_document(state="rejected")
    certificate = make_certificate(
        document, review_status=Certificate.ReviewStatus.REJECTED, cefr_level="C2"
    )
    before = certificate.cefr_level

    outcome = recompute_derived(certificate, cause="catalog_edit", include_approved=True)

    assert not outcome.ok
    certificate.refresh_from_db()
    assert certificate.cefr_level == before
    assert not ReviewEvent.objects.filter(
        certificate=certificate, event_type=ReviewEvent.EventType.RECOMPUTE
    ).exists()


def test_approved_certificate_skipped_without_opt_in():
    document = make_document(state="approved")
    certificate = make_certificate(
        document, review_status=Certificate.ReviewStatus.APPROVED
    )

    outcome = recompute_derived(certificate, cause="catalog_edit")

    assert not outcome.ok
    assert "include_approved" in outcome.error


def test_approved_certificate_recomputed_with_opt_in():
    document = make_document(state="approved")
    exam = Exam.objects.create(name="Appr Exam")
    Equivalence.objects.create(exam=exam, accredited_level="B2")
    certificate = make_certificate(
        document,
        review_status=Certificate.ReviewStatus.APPROVED,
        exam=exam,
        exam_literal="Appr Exam",
        equivalence="",
    )

    outcome = recompute_derived(
        certificate, cause="command", include_approved=True, record_event=False
    )

    assert outcome.ok
    certificate.refresh_from_db()
    assert certificate.equivalence == "B2"


def test_version_mismatch_refuses():
    document = make_document()
    certificate = make_certificate(document)

    outcome = recompute_derived(
        certificate, cause="manual_edit", expected_before={"bogus": "snapshot"}
    )

    assert not outcome.ok
    assert "changed" in outcome.error


def test_stale_extraction_cleared_by_fresh_pipeline_output():
    document = make_document(processed_at=None)
    document.review_reasons = ["stale_extraction"]
    document.save(update_fields=["review_reasons"])
    certificate = make_certificate(
        document, review_reasons=["stale_extraction"]
    )
    certificate.pre_detection = {"extraction": {"pipeline_version": 2.0}}
    certificate.save(update_fields=["pre_detection"])
    document.processed_at = datetime(2024, 6, 1, tzinfo=UTC)
    document.save(update_fields=["processed_at"])

    outcome = recompute_derived(certificate, cause="reprocess")

    assert outcome.ok
    certificate.refresh_from_db()
    document.refresh_from_db()
    assert "stale_extraction" not in (certificate.review_reasons or [])
    assert "stale_extraction" not in (document.review_reasons or [])


def test_state_is_not_changed_by_recompute():
    document = make_document(state="pending_review")
    certificate = make_certificate(document)
    recompute_derived(certificate, cause="manual_edit")
    document.refresh_from_db()
    assert document.processing_state == "pending_review"


def test_recompute_derived_command_dry_run_leaves_db_unchanged():
    from io import StringIO

    document = make_document()
    certificate = make_certificate(document, equivalence="WRONG", cefr_level="A1")
    before_events = ReviewEvent.objects.count()

    out = StringIO()
    call_command("recompute_derived", "--dry-run", stdout=out)

    certificate.refresh_from_db()
    assert certificate.equivalence == "WRONG"
    assert certificate.cefr_level == "A1"
    assert ReviewEvent.objects.count() == before_events
    assert "dry-run" in out.getvalue()


def test_recompute_derived_command_writes_recompute_events():
    from io import StringIO

    document = make_document()
    certificate = make_certificate(document, equivalence="WRONG")

    out = StringIO()
    call_command("recompute_derived", stdout=out)

    certificate.refresh_from_db()
    assert certificate.equivalence != "WRONG"
    assert ReviewEvent.objects.filter(
        certificate=certificate, event_type=ReviewEvent.EventType.RECOMPUTE
    ).exists()


def test_recompute_derived_command_scopes_by_exam():
    from io import StringIO

    exam = Exam.objects.get(name="B2 First")
    other_exam = Exam.objects.exclude(pk=exam.pk).first()
    document = make_document()
    in_scope = make_certificate(document, exam=exam, equivalence="WRONG")
    document2 = make_document(fingerprint="a" * 64)
    out_of_scope = make_certificate(document2, exam=other_exam, equivalence="WRONG")

    call_command("recompute_derived", "--exam", str(exam.pk), stdout=StringIO())

    in_scope.refresh_from_db()
    out_of_scope.refresh_from_db()
    assert in_scope.equivalence != "WRONG"
    assert out_of_scope.equivalence == "WRONG"
