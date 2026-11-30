"""Single state-transition policy for documents and certificates.

All pipeline stages, review actions, and recovery go through these helpers so
an illegal move is refused before anything is persisted. Transitions that leave
the recoverable processing states reset the recovery bookkeeping.

Every transition validates against the persisted row under a
``select_for_update`` lock. Lock order is always document → certificate; never
hold a certificate lock while acquiring a document lock. The helpers open an
atomic block when the caller has not already done so.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from documents.models import Certificate, Document


class StateTransitionError(Exception):
    """Raised when a requested state change is not allowed."""


S = Document.ProcessingState

DOCUMENT_TRANSITIONS: dict[str, set[str]] = {
    S.RECEIVED: {S.STORED, S.ERROR},
    S.STORED: {S.TEXT_READY, S.PENDING_REVIEW, S.ERROR},
    S.TEXT_READY: {S.EXTRACTED, S.PENDING_REVIEW, S.ERROR},
    S.EXTRACTED: {S.PENDING_REVIEW, S.ERROR},
    S.PENDING_REVIEW: {S.APPROVED, S.REJECTED},
    S.APPROVED: {S.REJECTED},
    S.REJECTED: set(),
    S.ERROR: set(),
}

RECOVERABLE_STATES = {S.STORED, S.TEXT_READY, S.EXTRACTED}

REPROCESSABLE_DOCUMENT_STATES = {
    S.PENDING_REVIEW,
    S.APPROVED,
    S.REJECTED,
    S.ERROR,
}

R = Certificate.ReviewStatus

CERTIFICATE_TRANSITIONS: dict[str, set[str]] = {
    R.PENDING: {R.VALIDATED, R.APPROVED, R.REJECTED},
    R.VALIDATED: {R.APPROVED, R.REJECTED},
    R.APPROVED: {R.REJECTED},
    R.REJECTED: set(),
}


def document_transition_allowed(current: str, target: str) -> bool:
    if current == target:
        return True
    return target in DOCUMENT_TRANSITIONS.get(current, set())


def certificate_transition_allowed(current: str, target: str) -> bool:
    if current == target:
        return True
    return target in CERTIFICATE_TRANSITIONS.get(current, set())


def lock_document(pk) -> Document:
    """Fetch a document row under a row lock (call inside a transaction)."""
    return Document.objects.select_for_update().get(pk=pk)


def lock_certificate(pk) -> Certificate:
    """Fetch a certificate row under a row lock (call inside a transaction)."""
    return Certificate.objects.select_for_update().get(pk=pk)


def _in_atomic_block() -> bool:
    return connection.in_atomic_block


def _copy_state(source, target, fields: list[str]) -> None:
    """Copy persisted column values from the locked row onto the caller's instance."""
    for name in fields:
        setattr(target, name, getattr(source, name))


def transition_document(
    document: Document,
    new_state: str,
    *,
    fields: dict[str, Any] | None = None,
    reprocess: bool = False,
) -> Document:
    """Move ``document`` to ``new_state`` after validating the transition.

    ``fields`` carries extra column values to persist in the same save
    (``error_reason``, ``review_reasons``, ``text_method``, ...). Leaving a
    recoverable state resets ``recovery_attempts``. ``reprocess=True`` allows
    the reprocess-only move back to ``stored``.

    The transition is validated against the locked database row, so a stale
    in-memory instance cannot drive an illegal move. The new state and extra
    fields are copied back onto ``document`` before returning.
    """
    if _in_atomic_block():
        return _transition_document_locked(document, new_state, fields=fields, reprocess=reprocess)
    with transaction.atomic():
        return _transition_document_locked(document, new_state, fields=fields, reprocess=reprocess)


def _transition_document_locked(
    document: Document,
    new_state: str,
    *,
    fields: dict[str, Any] | None,
    reprocess: bool,
) -> Document:
    locked = lock_document(document.pk)
    current = locked.processing_state
    allowed = document_transition_allowed(current, new_state)
    if not allowed and reprocess and new_state == S.STORED:
        allowed = current in REPROCESSABLE_DOCUMENT_STATES or current == S.STORED
    if not allowed:
        raise StateTransitionError(f"Illegal document transition: {current} -> {new_state}")

    extra = dict(fields or {})
    for name, value in extra.items():
        setattr(locked, name, value)
    locked.processing_state = new_state

    update_fields = ["processing_state", "updated_at", *extra.keys()]
    if current != new_state and (
        new_state == S.PENDING_REVIEW or (new_state == S.ERROR and hasattr(locked, "certificate"))
    ):
        locked.processed_at = timezone.now()
        if "processed_at" not in update_fields:
            update_fields.append("processed_at")
    if current in RECOVERABLE_STATES and new_state not in RECOVERABLE_STATES:
        locked.recovery_attempts = 0
        if "recovery_attempts" not in update_fields:
            update_fields.append("recovery_attempts")
    locked.save(update_fields=update_fields)

    _copy_state(locked, document, ["processing_state", *extra.keys()])
    if "processed_at" in update_fields:
        document.processed_at = locked.processed_at
    if "recovery_attempts" in update_fields:
        document.recovery_attempts = locked.recovery_attempts
    return document


def transition_certificate(
    certificate: Certificate,
    new_status: str,
    *,
    reprocess: bool = False,
) -> Certificate:
    """Move ``certificate`` to ``new_status`` after validating the transition.

    ``reprocess=True`` permits the reset to ``pending`` from any status,
    including terminal ``rejected``. Validated against the locked database row.
    """
    if _in_atomic_block():
        return _transition_certificate_locked(certificate, new_status, reprocess=reprocess)
    with transaction.atomic():
        return _transition_certificate_locked(certificate, new_status, reprocess=reprocess)


def _transition_certificate_locked(
    certificate: Certificate,
    new_status: str,
    *,
    reprocess: bool,
) -> Certificate:
    locked = lock_certificate(certificate.pk)
    current = locked.review_status
    allowed = certificate_transition_allowed(current, new_status)
    if not allowed and reprocess and new_status == R.PENDING:
        allowed = True
    if not allowed:
        raise StateTransitionError(f"Illegal certificate transition: {current} -> {new_status}")
    locked.review_status = new_status
    locked.save(update_fields=["review_status", "updated_at"])
    certificate.review_status = locked.review_status
    certificate.updated_at = locked.updated_at
    return certificate


def claim_stage(document: Document) -> bool:
    """Claim the document for one pipeline stage execution.

    Returns ``False`` while another execution holds an unexpired
    ``stage_lease_until``; otherwise stamps ``stage_started_at`` and a fresh
    lease of ``pipeline_stage_lease_seconds`` (default 900).
    """
    now = timezone.now()
    lease_seconds = float(settings.APP.get("pipeline_stage_lease_seconds") or 900)
    with transaction.atomic():
        locked = Document.objects.select_for_update().get(pk=document.pk)
        if locked.stage_lease_until is not None and locked.stage_lease_until > now:
            return False
        locked.stage_started_at = now
        locked.stage_lease_until = now + timedelta(seconds=lease_seconds)
        locked.save(
            update_fields=["stage_started_at", "stage_lease_until", "updated_at"]
        )
    document.stage_started_at = locked.stage_started_at
    document.stage_lease_until = locked.stage_lease_until
    return True


def release_stage(document: Document) -> None:
    """Clear the stage lease after the claimed execution finishes."""
    with transaction.atomic():
        Document.objects.filter(pk=document.pk).update(stage_lease_until=None)
    document.stage_lease_until = None
