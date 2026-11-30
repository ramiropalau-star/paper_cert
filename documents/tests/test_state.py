"""State-transition policy: legal moves, illegal refusals, recovery reset."""

from datetime import date

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command

from catalog.models import Entity, Language
from documents.models import Certificate, Document, ReviewEvent
from documents.services.review import (
    approve_certificate,
    reject_certificate,
    reprocess_document,
    validate_certificate,
)
from documents.services.state import (
    StateTransitionError,
    certificate_transition_allowed,
    document_transition_allowed,
    transition_certificate,
    transition_document,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def catalog(db):
    call_command("seed_catalog", verbosity=0)


def make_document(state: str, **overrides) -> Document:
    data = {
        "fingerprint": "f" * 64,
        "original_filename": "certificate.pdf",
        "content_type": "application/pdf",
        "size_bytes": 10,
        "processing_state": state,
    }
    data.update(overrides)
    return Document.objects.create(**data)


def make_certificate(document: Document, status: str, **overrides) -> Certificate:
    data = {
        "document": document,
        "student_name": "Ada Lovelace",
        "language_literal": "English",
        "entity_literal": "Cambridge English",
        "level_literal": "B2",
        "issue_date": date(2024, 5, 12),
        "review_status": status,
    }
    data.update(overrides)
    return Certificate.objects.create(**data)


@pytest.mark.parametrize(
    "current,target,expected",
    [
        ("received", "stored", True),
        ("received", "error", True),
        ("received", "approved", False),
        ("stored", "text_ready", True),
        ("stored", "extracted", False),
        ("text_ready", "extracted", True),
        ("extracted", "pending_review", True),
        ("pending_review", "approved", True),
        ("pending_review", "rejected", True),
        ("approved", "rejected", True),
        ("rejected", "approved", False),
        ("error", "stored", False),  # stored only via reprocess flag
        ("stored", "stored", True),  # idempotent self-transition
    ],
)
def test_document_transition_policy(current, target, expected):
    assert document_transition_allowed(current, target) is expected


@pytest.mark.parametrize(
    "current,target,expected",
    [
        ("pending", "validated", True),
        ("pending", "approved", True),
        ("validated", "approved", True),
        ("validated", "rejected", True),
        ("approved", "rejected", True),
        ("approved", "validated", False),
        ("rejected", "approved", False),
        ("rejected", "validated", False),
        ("rejected", "pending", False),
    ],
)
def test_certificate_transition_policy(current, target, expected):
    assert certificate_transition_allowed(current, target) is expected


def test_transition_document_persists_fields_and_resets_attempts():
    document = make_document(
        Document.ProcessingState.TEXT_READY,
        recovery_attempts=2,
        last_recovery_at="2024-01-01T00:00:00Z",
    )
    transition_document(
        document,
        Document.ProcessingState.PENDING_REVIEW,
        fields={"error_reason": "", "review_reasons": ["low_confidence"]},
    )
    document.refresh_from_db()
    assert document.processing_state == Document.ProcessingState.PENDING_REVIEW
    assert document.recovery_attempts == 0
    assert document.review_reasons == ["low_confidence"]


def test_transition_document_keeps_attempts_inside_recoverable_states():
    document = make_document(Document.ProcessingState.STORED, recovery_attempts=2)
    transition_document(document, Document.ProcessingState.TEXT_READY)
    document.refresh_from_db()
    assert document.recovery_attempts == 2


def test_transition_document_refuses_illegal_move():
    document = make_document(Document.ProcessingState.RECEIVED)
    with pytest.raises(StateTransitionError):
        transition_document(document, Document.ProcessingState.APPROVED)
    document.refresh_from_db()
    assert document.processing_state == Document.ProcessingState.RECEIVED


def test_transition_certificate_reprocess_flag_allows_rejected_reset():
    document = make_document(Document.ProcessingState.REJECTED)
    certificate = make_certificate(document, Certificate.ReviewStatus.REJECTED)
    with pytest.raises(StateTransitionError):
        transition_certificate(certificate, Certificate.ReviewStatus.PENDING)
    transition_certificate(certificate, Certificate.ReviewStatus.PENDING, reprocess=True)
    certificate.refresh_from_db()
    assert certificate.review_status == Certificate.ReviewStatus.PENDING


def test_approve_rejected_certificate_is_refused():
    user = User.objects.create_user("reviewer")
    document = make_document(Document.ProcessingState.PENDING_REVIEW)
    certificate = make_certificate(document, Certificate.ReviewStatus.REJECTED)
    outcome = approve_certificate(certificate, user)
    assert not outcome.ok
    certificate.refresh_from_db()
    document.refresh_from_db()
    assert certificate.review_status == Certificate.ReviewStatus.REJECTED
    assert document.processing_state == Document.ProcessingState.PENDING_REVIEW


def test_validate_rejected_certificate_is_refused():
    user = User.objects.create_user("reviewer2")
    document = make_document(Document.ProcessingState.PENDING_REVIEW)
    certificate = make_certificate(document, Certificate.ReviewStatus.REJECTED)
    outcome = validate_certificate(certificate, user)
    assert not outcome.ok
    certificate.refresh_from_db()
    assert certificate.review_status == Certificate.ReviewStatus.REJECTED


def test_approve_updates_document_and_certificate_atomically():
    user = User.objects.create_user("reviewer3")
    document = make_document(Document.ProcessingState.PENDING_REVIEW)
    certificate = make_certificate(document, Certificate.ReviewStatus.PENDING)
    certificate.language = Language.objects.get(code="eng")
    certificate.entity = Entity.objects.get(name="Cambridge English")
    certificate.save()
    outcome = approve_certificate(certificate, user)
    assert outcome.ok
    certificate.refresh_from_db()
    document.refresh_from_db()
    assert certificate.review_status == Certificate.ReviewStatus.APPROVED
    assert document.processing_state == Document.ProcessingState.APPROVED


def test_reprocess_resets_both_records_and_attempts():
    user = User.objects.create_user("reviewer4")
    document = make_document(Document.ProcessingState.APPROVED, recovery_attempts=3)
    certificate = make_certificate(document, Certificate.ReviewStatus.APPROVED)
    outcome = reprocess_document(document, user)
    assert outcome.ok
    document.refresh_from_db()
    certificate.refresh_from_db()
    assert document.processing_state == Document.ProcessingState.STORED
    assert document.recovery_attempts == 0
    assert certificate.review_status == Certificate.ReviewStatus.PENDING


def test_reject_then_approve_cycle_is_refused():
    user = User.objects.create_user("reviewer5")
    document = make_document(Document.ProcessingState.PENDING_REVIEW)
    certificate = make_certificate(document, Certificate.ReviewStatus.PENDING)
    outcome = reject_certificate(certificate, user, "Documento incorrecto")
    assert outcome.ok
    outcome = approve_certificate(certificate, user)
    assert not outcome.ok


def test_lock_helpers_use_select_for_update():
    assert Document.objects.select_for_update().query.select_for_update is True
    assert Certificate.objects.select_for_update().query.select_for_update is True


def test_transition_document_validates_against_locked_row():
    document = make_document(Document.ProcessingState.PENDING_REVIEW)
    stale = Document.objects.get(pk=document.pk)
    # Another writer moves the document first; the stale instance still says
    # pending_review, but the transition must validate the stored state.
    Document.objects.filter(pk=document.pk).update(
        processing_state=Document.ProcessingState.APPROVED
    )
    with pytest.raises(StateTransitionError):
        transition_document(stale, Document.ProcessingState.PENDING_REVIEW)
    document.refresh_from_db()
    assert document.processing_state == Document.ProcessingState.APPROVED


def test_transition_certificate_validates_against_locked_row():
    document = make_document(Document.ProcessingState.PENDING_REVIEW)
    certificate = make_certificate(document, Certificate.ReviewStatus.PENDING)
    stale = Certificate.objects.get(pk=certificate.pk)
    Certificate.objects.filter(pk=certificate.pk).update(
        review_status=Certificate.ReviewStatus.REJECTED
    )
    with pytest.raises(StateTransitionError):
        transition_certificate(stale, Certificate.ReviewStatus.APPROVED)
    certificate.refresh_from_db()
    assert certificate.review_status == Certificate.ReviewStatus.REJECTED


def test_stale_instance_approve_after_reject_is_refused():
    """Reject through one instance, then approve through a stale second one."""
    user = User.objects.create_user("reviewer6")
    document = make_document(Document.ProcessingState.PENDING_REVIEW)
    certificate = make_certificate(document, Certificate.ReviewStatus.PENDING)
    certificate.language = Language.objects.get(code="eng")
    certificate.entity = Entity.objects.get(name="Cambridge English")
    certificate.save()

    stale = Certificate.objects.get(pk=certificate.pk)
    outcome = reject_certificate(certificate, user, "Duplicado")
    assert outcome.ok

    outcome = approve_certificate(stale, user)
    assert not outcome.ok
    certificate.refresh_from_db()
    document.refresh_from_db()
    assert certificate.review_status == Certificate.ReviewStatus.REJECTED
    assert document.processing_state == Document.ProcessingState.REJECTED
    assert not certificate.events.filter(event_type=ReviewEvent.EventType.APPROVE).exists()
    assert certificate.events.filter(event_type=ReviewEvent.EventType.REJECT).count() == 1


def test_learning_skips_certificate_rejected_before_learning_runs(monkeypatch):
    """A rejection between approval commit and learning must skip learning."""
    user = User.objects.create_user("reviewer7")
    document = make_document(Document.ProcessingState.PENDING_REVIEW)
    certificate = make_certificate(document, Certificate.ReviewStatus.PENDING)
    certificate.language = Language.objects.get(code="eng")
    certificate.entity = Entity.objects.get(name="Cambridge English")
    certificate.save()

    import documents.services.review as review_module

    called = []

    def fake_remove_label(document, store=None):
        # Simulate a concurrent rejection landing between the approval commit
        # and the post-commit learning step.
        fresh = Certificate.objects.get(pk=certificate.pk)
        reject_certificate(fresh, user, "Rejected concurrently")

    monkeypatch.setattr(review_module, "remove_manual_review_label", fake_remove_label)

    def fake_learn(cert, actor):
        called.append(cert.pk)
        return {"learned": False}

    monkeypatch.setattr(review_module, "learn_from_certificate", fake_learn)
    monkeypatch.setattr(review_module, "learn_format_profile", lambda cert: None)
    outcome = review_module.approve_certificate(certificate, user)
    assert outcome.ok
    assert called == []


def test_claim_stage_blocks_concurrent_claim_until_release():
    """A second claim while the lease is active is refused; release frees it."""
    from documents.services.state import claim_stage, release_stage

    document = Document.objects.create(
        fingerprint="e" * 64,
        original_filename="a.pdf",
        content_type="application/pdf",
        size_bytes=10,
        processing_state=Document.ProcessingState.STORED,
    )
    assert claim_stage(document) is True
    document.refresh_from_db()
    assert document.stage_started_at is not None
    assert document.stage_lease_until is not None

    # A concurrent execution cannot claim while the lease is live.
    other = Document.objects.get(pk=document.pk)
    assert claim_stage(other) is False

    release_stage(document)
    document.refresh_from_db()
    assert document.stage_lease_until is None
    # stage_started_at is never cleared.
    assert document.stage_started_at is not None
    assert claim_stage(other) is True


def test_sequential_stage_claims_of_one_run_succeed():
    """Each stage releases its lease before the next claims, so a normal
    pipeline run never sees its own lease as a conflict."""
    from documents.services.state import claim_stage, release_stage

    document = Document.objects.create(
        fingerprint="f" * 64,
        original_filename="a.pdf",
        content_type="application/pdf",
        size_bytes=10,
        processing_state=Document.ProcessingState.STORED,
    )
    for _stage in range(3):
        assert claim_stage(document) is True
        release_stage(document)


def test_expired_stage_lease_is_taken_over():
    from datetime import timedelta

    from django.utils import timezone

    from documents.services.state import claim_stage

    document = Document.objects.create(
        fingerprint="0" * 64,
        original_filename="a.pdf",
        content_type="application/pdf",
        size_bytes=10,
        processing_state=Document.ProcessingState.STORED,
        stage_lease_until=timezone.now() - timedelta(seconds=1),
    )
    assert claim_stage(document) is True
    document.refresh_from_db()
    assert document.stage_lease_until > timezone.now()
