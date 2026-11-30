"""Row-locking behavior that only Postgres can exercise.

``select_for_update`` is a no-op on SQLite, so the concurrent approve/reject
race is verified here against a real Postgres (``TEST_DATABASE_URL``). The
module is skipped entirely on other vendors via the ``postgres`` marker.
"""

import threading
from datetime import date

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command

from catalog.models import Entity, Language
from documents.models import Certificate, Document, ReviewEvent
from documents.services.review import approve_certificate, reject_certificate

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.postgres]


@pytest.fixture
def race_setup(db):
    call_command("seed_catalog", verbosity=0)
    user = User.objects.create_user("race-reviewer")
    document = Document.objects.create(
        fingerprint="e" * 64,
        original_filename="race.pdf",
        content_type="application/pdf",
        size_bytes=10,
        processing_state=Document.ProcessingState.PENDING_REVIEW,
    )
    certificate = Certificate.objects.create(
        document=document,
        student_name="Race Tester",
        language_literal="English",
        entity_literal="Cambridge English",
        level_literal="B2",
        issue_date=date(2024, 5, 12),
        language=Language.objects.get(code="eng"),
        entity=Entity.objects.get(name="Cambridge English"),
        review_status=Certificate.ReviewStatus.PENDING,
    )
    return user, document, certificate


def test_concurrent_approve_and_reject_produce_one_consistent_outcome(race_setup):
    user, document, certificate = race_setup
    barrier = threading.Barrier(2)
    outcomes = {}

    def approve():
        barrier.wait(timeout=10)
        cert = Certificate.objects.get(pk=certificate.pk)
        outcomes["approve"] = approve_certificate(cert, user, skip_learning=True)

    def reject():
        barrier.wait(timeout=10)
        cert = Certificate.objects.get(pk=certificate.pk)
        outcomes["reject"] = reject_certificate(cert, user, "Race rejection")

    threads = [threading.Thread(target=approve), threading.Thread(target=reject)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    certificate.refresh_from_db()
    document.refresh_from_db()

    # Reject is legal from both pending and approved, so it always lands;
    # approve only wins when it commits first. Either order must leave the
    # certificate and document in the same consistent terminal state.
    assert len(outcomes) == 2
    assert outcomes["reject"].ok
    assert certificate.review_status == Certificate.ReviewStatus.REJECTED
    assert document.processing_state == Document.ProcessingState.REJECTED

    # Event history matches the transitions that actually committed: the
    # reject event always exists, the approve event exists iff approve won.
    decision_events = certificate.events.filter(
        event_type__in=[
            ReviewEvent.EventType.APPROVE,
            ReviewEvent.EventType.REJECT,
        ]
    )
    assert decision_events.filter(
        event_type=ReviewEvent.EventType.REJECT
    ).count() == 1
    approve_events = decision_events.filter(
        event_type=ReviewEvent.EventType.APPROVE
    ).count()
    assert approve_events == (1 if outcomes["approve"].ok else 0)
    assert decision_events.count() == sum(
        1 for outcome in outcomes.values() if outcome.ok
    )
