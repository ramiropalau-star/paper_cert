"""Recompute derived certificate values whenever an input changes.

Every path that mutates a certificate input — manual edits, catalog
resolution, re-extraction, catalog edits, and the operator command — routes
through :func:`recompute_derived` so stored CEFR level, equivalence, typed
dates, format score, review reasons, duplicate flag, and veracity always
match the current inputs. Fields frozen in ``manual_fields`` keep their
values; rejected certificates are never recomputed, and approved ones only
when the caller explicitly opts in.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from django.conf import settings
from django.db import transaction

from documents.models import Certificate, Document, ReviewEvent
from documents.services.state import lock_certificate, lock_document

logger = logging.getLogger(__name__)

# Review-reason codes classification owns; recompute refreshes exactly these
# plus the duplicate flag's ``possible_duplicate``.
RECOMPUTE_REASON_CODES = {
    "missing_essential_fields",
    "unknown_language",
    "unknown_entity",
    "ambiguous_date",
    "unclear_date",
    "low_confidence",
    "multiple_certificates",
    "non_certificate",
    "equivalence_not_found",
    "format_mismatch",
    "entity_mismatch",
    "exam_mismatch",
    "possible_duplicate",
    "cefr_discrepancy",
    "ambiguous_score",
    "stale_extraction",
}

# Certificate fields whose change makes the extraction stale.
STALE_EXTRACTION = "stale_extraction"

# Causes that may clear the stale-extraction marker once a fresh pipeline
# output exists.
STALE_CLEARING_CAUSES = {
    "extraction",
    "manual_edit",
    "catalog_resolution",
    "reprocess",
    "reject",
    "recovery",
    "reclassification",
}

# Fields compared for the before/after snapshot in recompute events.
SNAPSHOT_FIELDS = (
    "language_id",
    "entity_id",
    "exam_id",
    "cefr_level",
    "cefr_source",
    "equivalence",
    "issue_date",
    "exam_date",
    "result_date",
    "detected_date",
    "format_score",
    "format_cohort",
    "confidence",
    "duplicate_of_id",
    "veracity_score",
    "review_reasons",
)


@dataclass
class ChangedDecision:
    ok: bool
    before: dict[str, Any] = field(default_factory=dict)
    after: dict[str, Any] = field(default_factory=dict)
    version: str = ""
    error: str = ""
    changes: dict[str, Any] = field(default_factory=dict)
    event: ReviewEvent | None = None


def _snapshot(certificate: Certificate) -> dict[str, Any]:
    data = {}
    for name in SNAPSHOT_FIELDS:
        value = getattr(certificate, name)
        if name == "duplicate_of_id":
            value = certificate.duplicate_of_id
        data[name] = value.isoformat() if hasattr(value, "isoformat") else value
    return data


def _changed(before: dict, after: dict) -> dict:
    return {key: {"before": before.get(key), "after": after.get(key)}
            for key in after if before.get(key) != after.get(key)}


def _refuse(message: str, before: dict) -> ChangedDecision:
    return ChangedDecision(ok=False, error=message, before=before)


def _recompute_values(certificate: Certificate, document: Document) -> list[str]:
    """Run the classification-owned value computation in place.

    Returns the fresh review reasons (before merging). Mirrors the middle of
    ``classify_certificate`` without touching document state, labels, or the
    consistency re-run.
    """
    from documents.services.classification import (
        _catalog_literal_trusted,
        aggregate_reasons,
        apply_cefr,
        apply_dates,
        apply_equivalence,
        resolve_entity,
        resolve_exam,
        resolve_language,
    )
    from documents.services.consistency import record_consistency
    from documents.services.format_profile import score_document_format
    from documents.services.veracity import maybe_compute_veracity

    manual = set(certificate.manual_fields or [])

    if "language" not in manual:
        certificate.language = (
            resolve_language(certificate.language_literal)
            if _catalog_literal_trusted(certificate, "language_literal")
            else None
        )
    if "entity" not in manual:
        certificate.entity = (
            resolve_entity(certificate.entity_literal)
            if _catalog_literal_trusted(certificate, "entity_literal")
            else None
        )
    if "exam" not in manual:
        from documents.services.classification import resolve_exam_from_level

        if not _catalog_literal_trusted(certificate, "exam_literal"):
            resolved_exam = None
        else:
            level_exam = (
                resolve_exam_from_level(
                    certificate.level_literal, certificate.entity, certificate.language
                )
                if _catalog_literal_trusted(certificate, "level_literal")
                else None
            )
            resolved_exam = level_exam or resolve_exam(
                certificate.exam_literal, certificate.entity, certificate.language
            )
        if (
            resolved_exam is None
            and certificate.exam_id
            and _catalog_literal_trusted(certificate, "exam_literal")
        ):
            # The stored exam may have been deactivated since classification;
            # keep the FK while the literal still names it.
            from catalog.normalization import normalize_catalog_text

            stored_exam = certificate.exam
            if stored_exam is not None and normalize_catalog_text(
                stored_exam.name
            ) == normalize_catalog_text(certificate.exam_literal):
                resolved_exam = stored_exam
        certificate.exam = resolved_exam
    if "cefr_level" not in manual:
        apply_cefr(certificate)
    if "equivalence" not in manual:
        apply_equivalence(certificate)

    # Approved/rejected documents keep derived values except issue_date:
    # freeze the non-issue date fields before re-deriving dates.
    frozen_dates = {}
    if document.processing_state in (
        Document.ProcessingState.APPROVED.value,
        Document.ProcessingState.REJECTED.value,
    ):
        for name in ("exam_date", "result_date", "detected_date"):
            if name not in manual:
                frozen_dates[name] = getattr(certificate, name)

    date_reasons = apply_dates(certificate)
    for name, value in frozen_dates.items():
        setattr(certificate, name, value)

    format_score, cohort = score_document_format(certificate)
    certificate.format_score = format_score
    certificate.format_cohort = cohort or ""
    from documents.services.classification import _blend_format_confidence

    _blend_format_confidence(certificate, format_score)

    reasons = aggregate_reasons(certificate) + date_reasons
    check = record_consistency(certificate)
    if check["entity_mismatch"] or check["exam_mismatch"]:
        reasons.append("entity_mismatch")

    from documents.services.duplicates import find_duplicate_certificate

    duplicate = find_duplicate_certificate(certificate)
    certificate.duplicate_of = duplicate
    if duplicate is not None:
        reasons.append("possible_duplicate")

    maybe_compute_veracity(certificate)
    return reasons


def _persist(certificate: Certificate, document: Document, reasons: list[str]) -> None:
    from documents.services.classification import CLASSIFICATION_REASON_CODES
    from documents.services.review_reasons import merge_review_reasons

    certificate.review_reasons = merge_review_reasons(
        certificate.review_reasons, reasons, CLASSIFICATION_REASON_CODES | {"exam_mismatch", "ambiguous_score"}
    )
    certificate.save()
    document.review_reasons = merge_review_reasons(
        document.review_reasons, certificate.review_reasons, CLASSIFICATION_REASON_CODES
    )
    document.save(update_fields=["review_reasons", "updated_at"])


def recompute_derived(
    certificate: Certificate,
    *,
    cause: str,
    actor=None,
    before: dict | None = None,
    expected_before: dict | None = None,
    record_event: bool = True,
    include_approved: bool = False,
) -> ChangedDecision:
    """Recompute derived values for ``certificate`` and record the change.

    ``cause`` names the triggering path (``manual_edit``,
    ``catalog_resolution``, ``catalog_edit``, ``extraction``, ``reprocess``,
    ``reject``, ``recovery``, ``reclassification``, ``command``). When
    ``expected_before`` is given it must equal the freshly snapshotted
    values or the recompute is refused (optimistic-concurrency token).
    ``record_event=False`` suppresses the ``recompute`` ReviewEvent (used by
    extraction, which records its own event).
    """
    with transaction.atomic():
        document = lock_document(certificate.document_id)
        locked = lock_certificate(certificate.pk)
        certificate.__dict__.update(locked.__dict__)

        current_before = _snapshot(locked)
        if expected_before is not None and expected_before != current_before:
            return _refuse(
                "Certificate changed while recomputing; reload and retry.",
                current_before,
            )

        if locked.review_status == Certificate.ReviewStatus.REJECTED:
            return _refuse(
                "Certificate is already rejected; a reprocess is required "
                "before further review.",
                current_before,
            )

        doc_state = document.processing_state
        stale_flagged = STALE_EXTRACTION in (locked.review_reasons or []) or STALE_EXTRACTION in (
            document.review_reasons or []
        )
        finalized = locked.review_status == Certificate.ReviewStatus.APPROVED
        if finalized and not include_approved:
            return _refuse(
                "Approved certificates are not recomputed automatically; "
                "pass include_approved to opt in.",
                current_before,
            )
        allowed_states = {
            Document.ProcessingState.PENDING_REVIEW.value,
            Document.ProcessingState.APPROVED.value,
            Document.ProcessingState.REJECTED.value,
        }
        if (
            doc_state not in allowed_states
            and not stale_flagged
            and cause != "extraction"
        ):
            return _refuse(
                f"Derived recompute requires a reviewable document, got {doc_state}.",
                current_before,
            )

        reasons = _recompute_values(locked, document)

        # Clear the stale-extraction marker when the stored provenance is a
        # fresh pipeline output and the document finished processing.
        if cause in STALE_CLEARING_CAUSES and stale_flagged:
            provenance = (locked.pre_detection or {}).get("extraction") or {}
            approved_version = float(settings.APP.get("approved_pipeline_version", 0))
            if (
                document.processed_at is not None
                and float(provenance.get("pipeline_version") or 0) >= approved_version
            ):
                for store in (locked, document):
                    merged = [
                        r for r in (store.review_reasons or []) if r != STALE_EXTRACTION
                    ]
                    if merged != (store.review_reasons or []):
                        store.review_reasons = merged
                        store.save(update_fields=["review_reasons", "updated_at"])

        _persist(locked, document, reasons)

        # Refresh duplicate flags on the neighborhood (original + pointers)
        # so edits/rejections clear stale flags on both sides.
        try:
            from documents.services.duplicates import recompute_duplicate_flags

            recompute_duplicate_flags(locked)
        except Exception as exc:  # noqa: BLE001 - flag refresh never blocks recompute
            logger.info(
                "duplicate_flag_refresh_failed",
                extra={"certificate_id": locked.pk, "error": str(exc)[:200]},
            )

        after = _snapshot(locked)
        changes = _changed(current_before, after)
        event = None
        if record_event and changes:
            event = ReviewEvent.objects.create(
                certificate=locked,
                event_type=ReviewEvent.EventType.RECOMPUTE,
                actor=actor,
                reason=cause,
                before={"derived": current_before, "explicit": before or {}},
                after={"derived": after, "changes": changes},
            )
        certificate.__dict__.update(locked.__dict__)

    # Learning runs after commit and only for human-triggered recomputes on
    # approved/validated certificates.
    if (
        record_event
        and actor is not None
        and locked.review_status
        in (Certificate.ReviewStatus.APPROVED, Certificate.ReviewStatus.VALIDATED)
    ):
        try:
            from documents.services.learning import learn_from_certificate

            learn_from_certificate(locked, actor)
        except Exception as exc:  # noqa: BLE001 - learning must never break review
            logger.info(
                "recompute_learning_failed",
                extra={"certificate_id": locked.pk, "error": str(exc)[:200]},
            )

    return ChangedDecision(
        ok=True,
        before=current_before,
        after=after,
        version=current_before.get("updated_at", ""),
        changes=changes,
        event=event,
    )


def _recompute_scope(queryset, *, cause: str, actor=None) -> dict[str, int]:
    """Recompute derived values for every non-finalized certificate in scope.

    Returns ``{"updated", "unchanged", "finalized_drift"}`` where
    ``finalized_drift`` counts approved certificates skipped by the run.
    """
    counts = {"updated": 0, "unchanged": 0, "finalized_drift": 0}
    counts["finalized_drift"] = queryset.filter(
        review_status=Certificate.ReviewStatus.APPROVED
    ).count()
    for certificate in (
        queryset.exclude(
            review_status__in=(
                Certificate.ReviewStatus.APPROVED,
                Certificate.ReviewStatus.REJECTED,
            )
        )
        .select_related("document")
        .iterator()
    ):
        decision = recompute_derived(certificate, cause=cause, actor=actor)
        if not decision.ok:
            continue
        counts["updated" if decision.changes else "unchanged"] += 1
    return counts


def recompute_for_exam(exam_id: int, *, cause: str, actor=None) -> dict[str, int]:
    """Recompute every non-finalized certificate linked to ``exam_id``."""
    return _recompute_scope(
        Certificate.objects.filter(exam_id=exam_id), cause=cause, actor=actor
    )


def recompute_for_entity(entity_id: int, *, cause: str, actor=None) -> dict[str, int]:
    """Recompute every non-finalized certificate linked to ``entity_id``."""
    return _recompute_scope(
        Certificate.objects.filter(entity_id=entity_id), cause=cause, actor=actor
    )
