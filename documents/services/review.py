"""Review workflow: edit, approve, reject, and reprocess certificates."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Any

from django.db import transaction

from documents.models import Certificate, Document, ReviewEvent
from documents.services.format_profile import learn_format_profile
from documents.services.labels import (
    remove_manual_review_label,
    sync_classification_tags,
)
from documents.services.learning import learn_from_certificate
from documents.services.n8n import notify_processing
from documents.services.paperless import DocumentStore
from documents.services.state import (
    StateTransitionError,
    lock_certificate,
    lock_document,
    transition_certificate,
    transition_document,
)

logger = logging.getLogger(__name__)

EDITABLE_FIELDS = (
    "student_name",
    "language_literal",
    "entity_literal",
    "issuing_body_literal",
    "test_center_literal",
    "exam_literal",
    "level_literal",
    "score_literal",
    "certificate_code",
    "cefr_level",
    "equivalence",
    "issue_date",
    "exam_date",
    "result_date",
    "detected_date",
    "language_id",
    "entity_id",
    "exam_id",
)

FOREIGN_KEY_FIELDS = {"language_id": "language", "entity_id": "entity", "exam_id": "exam"}

REQUIRED_FOR_APPROVAL = (
    ("student_name", "nombre del alumno"),
    ("language_id", "idioma"),
    ("entity_id", "entidad certificadora"),
    ("level_or_score", "nivel o puntuación"),
)


@dataclass(frozen=True)
class ReviewOutcome:
    ok: bool
    error: str = ""
    missing: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


def _serialize(value: Any) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "pk"):
        return f"{value._meta.label}:{value.pk}"
    return value


def _apply_edit(certificate: Certificate, cleaned: dict[str, Any]) -> dict[str, Any]:
    """Apply validated values, returning {field: {"before":…, "after":…}}."""
    changes: dict[str, Any] = {}
    for field, new_value in cleaned.items():
        if field not in EDITABLE_FIELDS:
            continue
        attribute = FOREIGN_KEY_FIELDS.get(field, field)
        old_value = getattr(certificate, attribute)
        old_serialized = _serialize(old_value)
        new_serialized = _serialize(new_value)
        if old_serialized == new_serialized:
            continue
        setattr(certificate, attribute, new_value)
        changes[field] = {"before": old_serialized, "after": new_serialized}
    if "cefr_level" in changes:
        certificate.cefr_source = Certificate.CefrSource.MANUAL
    return changes


def apply_manual_edit(
    certificate: Certificate,
    cleaned: dict[str, Any],
    actor,
    *,
    version: str | None = None,
) -> ReviewOutcome:
    """Validate and persist manual edits with an audit event.

    Approved and rejected certificates are finalized and refuse edits (a
    reprocess is required). ``version`` is the optimistic-concurrency token
    rendered with the form (the certificate's ``updated_at`` ISO timestamp);
    a mismatch means the page is stale and the edit is refused.
    """
    recomputed: dict[str, Any] = {}
    notes: tuple[str, ...] = ()
    with transaction.atomic():
        # Lock order: document → certificate.
        document = lock_document(certificate.document_id)
        locked = lock_certificate(certificate.pk)
        if locked.review_status in (
            Certificate.ReviewStatus.APPROVED,
            Certificate.ReviewStatus.REJECTED,
        ):
            return ReviewOutcome(
                ok=False,
                error=(
                    "Certificate is already "
                    f"{locked.review_status}; a reprocess is required "
                    "before further review."
                ),
            )
        if version is not None and version != locked.updated_at.isoformat():
            return ReviewOutcome(
                ok=False,
                error="El certificado cambió mientras lo editabas; recargá la página.",
            )
        changes = _apply_edit(locked, cleaned)
        if not changes:
            return ReviewOutcome(ok=True)
        manual = set(locked.manual_fields or [])
        manual.update(FOREIGN_KEY_FIELDS.get(field, field) for field in changes)
        locked.manual_fields = sorted(manual)
        unverified = [
            field for field in (locked.unverified_fields or []) if field not in changes
        ]
        locked.unverified_fields = unverified
        changed_attributes = {
            FOREIGN_KEY_FIELDS.get(field, field) for field in changes
        }
        if "cefr_level" in changes:
            changed_attributes.add("cefr_source")
        update_fields = sorted(changed_attributes) + [
            "manual_fields",
            "unverified_fields",
            "updated_at",
        ]
        locked.save(update_fields=update_fields)

        # Derived values follow the edited inputs in the same transaction.
        from documents.services.derived import recompute_derived

        outcome = recompute_derived(
            locked, cause="manual_edit", actor=actor, record_event=False
        )
        if outcome.ok:
            recomputed = outcome.changes

        ReviewEvent.objects.create(
            certificate=locked,
            event_type=ReviewEvent.EventType.EDIT,
            actor=actor,
            before={field: changes[field]["before"] for field in changes},
            after={
                **{field: changes[field]["after"] for field in changes},
                "recomputed": recomputed,
            },
        )
        certificate.__dict__.update(locked.__dict__)
        certificate.document = document
    sync_classification_tags(certificate.document)
    try:
        from documents.services.field_aliases import propose_correction_aliases

        new_values = {field: cleaned.get(field) for field in changes if field in cleaned}
        notes = tuple(propose_correction_aliases(certificate, new_values, actor))
    except Exception as exc:  # noqa: BLE001 - proposals never block edits
        logger.info(
            "alias_proposal_failed",
            extra={"outcome": "skipped", "error": str(exc)[:200]},
        )
    return ReviewOutcome(ok=True, notes=notes)


RELEASABLE_FIELDS = {FOREIGN_KEY_FIELDS.get(field, field) for field in EDITABLE_FIELDS}

FIELD_LABELS = {
    "student_name": "Alumno",
    "language_literal": "Idioma (texto)",
    "language": "Idioma (catálogo)",
    "entity_literal": "Entidad (texto)",
    "entity": "Entidad (catálogo)",
    "issuing_body_literal": "Organismo emisor",
    "test_center_literal": "Centro de examen",
    "exam_literal": "Examen (texto)",
    "exam": "Examen (catálogo)",
    "level_literal": "Nivel literal",
    "score_literal": "Puntuación",
    "certificate_code": "Código",
    "cefr_level": "Nivel MCER",
    "equivalence": "Equivalencia UV L2",
    "issue_date": "Fecha de expedición",
    "exam_date": "Fecha de examen",
    "result_date": "Fecha de resultado",
    "detected_date": "Fecha detectada",
}


def release_manual_field(certificate: Certificate, actor, field: str) -> ReviewOutcome:
    """Unfreeze a manually edited field so reprocessing can overwrite it."""
    if field not in RELEASABLE_FIELDS:
        return ReviewOutcome(ok=False, error="Campo no liberable.")
    manual = list(certificate.manual_fields or [])
    if field not in manual:
        return ReviewOutcome(ok=True)
    manual.remove(field)
    with transaction.atomic():
        certificate.manual_fields = manual
        certificate.save(update_fields=["manual_fields", "updated_at"])
        ReviewEvent.objects.create(
            certificate=certificate,
            event_type=ReviewEvent.EventType.EDIT,
            actor=actor,
            reason="Liberación de campo protegido",
            before={"manual_fields": manual + [field]},
            after={"manual_fields": manual},
        )
    return ReviewOutcome(ok=True)


def missing_required_fields(certificate: Certificate) -> list[str]:
    missing: list[str] = []
    checks = {
        "student_name": bool(certificate.student_name.strip()),
        "language_id": certificate.language_id is not None,
        "entity_id": certificate.entity_id is not None,
        "level_or_score": bool(
            certificate.level_literal.strip() or certificate.score_literal.strip()
        ),
    }
    for field, _label in REQUIRED_FOR_APPROVAL:
        if not checks[field]:
            missing.append(field)
    return missing


def _run_learning(
    certificate: Certificate, actor, event: ReviewEvent | None = None
) -> dict[str, Any]:
    """Run catalog + format learning after approval, never blocking it.

    Re-reads the persisted status first: if the certificate was rejected (or
    otherwise moved) between the decision commit and this post-commit step,
    learning must not run for it.
    """
    try:
        certificate.refresh_from_db()
    except Certificate.DoesNotExist:
        return {"error": "certificate no longer exists"}
    if certificate.review_status not in (
        Certificate.ReviewStatus.APPROVED,
        Certificate.ReviewStatus.VALIDATED,
    ):
        return {"skipped": "certificate no longer approved/validated"}
    try:
        outcome = learn_from_certificate(certificate, actor)
        learn_format_profile(certificate)
        outcome["format_profile_updated"] = True
    except Exception:
        logger.exception("Catalog learning failed for certificate %s", certificate.pk)
        outcome = {"error": "learning failed; see server logs"}
    if event is not None:
        after = dict(event.after or {})
        after["learning"] = outcome
        event.after = after
        event.save(update_fields=["after"])
    return outcome


def approve_certificate(
    certificate: Certificate,
    actor,
    *,
    store: DocumentStore | None = None,
    skip_learning: bool = False,
) -> ReviewOutcome:
    try:
        with transaction.atomic():
            # Lock order: document → certificate.
            document = lock_document(certificate.document_id)
            locked = lock_certificate(certificate.pk)
            missing = missing_required_fields(locked)
            if missing:
                labels = [
                    label for field, label in REQUIRED_FOR_APPROVAL if field in missing
                ]
                return ReviewOutcome(
                    ok=False,
                    error="Faltan campos obligatorios: " + ", ".join(labels),
                    missing=tuple(missing),
                )
            before = {
                "review_status": locked.review_status,
                "processing_state": document.processing_state,
            }
            transition_certificate(locked, Certificate.ReviewStatus.APPROVED)
            transition_document(document, Document.ProcessingState.APPROVED)
            event = ReviewEvent.objects.create(
                certificate=locked,
                event_type=ReviewEvent.EventType.APPROVE,
                actor=actor,
                before=before,
                after={
                    "review_status": Certificate.ReviewStatus.APPROVED,
                    "processing_state": Document.ProcessingState.APPROVED,
                },
            )
            certificate.review_status = locked.review_status
            certificate.updated_at = locked.updated_at
            certificate.document = document
    except StateTransitionError:
        return ReviewOutcome(ok=False, error="No se permite aprobar un certificado en este estado.")
    remove_manual_review_label(document, store=store)
    if not skip_learning:
        _run_learning(certificate, actor, event=event)
    return ReviewOutcome(ok=True)


def validate_certificate(certificate: Certificate, actor) -> ReviewOutcome:
    """Mark a manually reviewed certificate as validated.

    Validation records that a human checked the extracted values; the
    document remains in ``pending_review`` until it is approved for reports.
    """
    try:
        with transaction.atomic():
            locked = lock_certificate(certificate.pk)
            if locked.review_status == Certificate.ReviewStatus.VALIDATED:
                return ReviewOutcome(ok=True)
            before = {"review_status": locked.review_status}
            transition_certificate(locked, Certificate.ReviewStatus.VALIDATED)
            if locked.unverified_fields:
                locked.unverified_fields = []
                locked.save(update_fields=["unverified_fields", "updated_at"])
            event = ReviewEvent.objects.create(
                certificate=locked,
                event_type=ReviewEvent.EventType.VALIDATE,
                actor=actor,
                before=before,
                after={"review_status": Certificate.ReviewStatus.VALIDATED},
            )
            certificate.review_status = locked.review_status
            certificate.updated_at = locked.updated_at
            certificate.unverified_fields = locked.unverified_fields
    except StateTransitionError:
        return ReviewOutcome(ok=False, error="No se permite validar un certificado en este estado.")
    _run_learning(certificate, actor, event=event)
    return ReviewOutcome(ok=True)


def reject_certificate(
    certificate: Certificate,
    actor,
    reason: str,
) -> ReviewOutcome:
    reason = (reason or "").strip()
    if not reason:
        return ReviewOutcome(ok=False, error="El motivo de rechazo es obligatorio.")
    try:
        with transaction.atomic():
            # Lock order: document → certificate.
            document = lock_document(certificate.document_id)
            locked = lock_certificate(certificate.pk)
            before = {
                "review_status": locked.review_status,
                "processing_state": document.processing_state,
            }
            transition_certificate(locked, Certificate.ReviewStatus.REJECTED)
            transition_document(document, Document.ProcessingState.REJECTED)
            # A rejected certificate no longer participates in duplicate
            # matching; drop its stale flag and reason up front.
            for store in (locked, document):
                reasons = [
                    r for r in (store.review_reasons or []) if r != "possible_duplicate"
                ]
                if reasons != (store.review_reasons or []):
                    store.review_reasons = reasons
                    store.save(update_fields=["review_reasons", "updated_at"])
            locked.duplicate_of = None
            locked.save(update_fields=["duplicate_of", "updated_at"])
            ReviewEvent.objects.create(
                certificate=locked,
                event_type=ReviewEvent.EventType.REJECT,
                actor=actor,
                reason=reason,
                before=before,
                after={
                    "review_status": Certificate.ReviewStatus.REJECTED,
                    "processing_state": Document.ProcessingState.REJECTED,
                },
            )
            certificate.review_status = locked.review_status
            certificate.updated_at = locked.updated_at
            certificate.document = document
    except StateTransitionError:
        return ReviewOutcome(
            ok=False, error="No se permite rechazar un certificado en este estado."
        )
    try:
        from documents.services.duplicates import recompute_duplicate_flags

        recompute_duplicate_flags(certificate)
    except Exception as exc:  # noqa: BLE001 - flag refresh never blocks rejection
        logger.info(
            "duplicate_flag_refresh_failed",
            extra={"outcome": "skipped", "error": str(exc)[:200]},
        )
    return ReviewOutcome(ok=True)


def reprocess_document(
    document: Document, actor, *, store: DocumentStore | None = None
) -> ReviewOutcome:
    """Reset the document for a new pipeline run, preserving history."""
    certificate = getattr(document, "certificate", None)
    try:
        with transaction.atomic():
            before = {
                "processing_state": document.processing_state,
                "review_status": (certificate.review_status if certificate is not None else ""),
            }
            transition_document(
                document,
                Document.ProcessingState.STORED,
                fields={"error_reason": "", "recovery_attempts": 0},
                reprocess=True,
            )
            if certificate is not None:
                transition_certificate(
                    certificate, Certificate.ReviewStatus.PENDING, reprocess=True
                )
                ReviewEvent.objects.create(
                    certificate=certificate,
                    event_type=ReviewEvent.EventType.REPROCESS,
                    actor=actor,
                    before=before,
                    after={
                        "processing_state": Document.ProcessingState.STORED,
                        "review_status": Certificate.ReviewStatus.PENDING,
                    },
                )
    except StateTransitionError:
        return ReviewOutcome(
            ok=False, error="No se permite reprocesar un documento en este estado."
        )
    notify_processing(document)
    return ReviewOutcome(ok=True)
