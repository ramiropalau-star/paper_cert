"""Direct re-extraction: reset the document, extract, classify.

Shared by the reviewer "Re-extraer" action and ``reclassify_certificates
--reextract`` so both follow the same state transitions and audit event.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.db import transaction

from documents.models import Certificate, Document, ReviewEvent
from documents.services.classification import classify_certificate
from documents.services.extraction import extract_certificate
from documents.services.state import (
    StateTransitionError,
    transition_certificate,
    transition_document,
)

logger = logging.getLogger(__name__)


@dataclass
class ReextractOutcome:
    ok: bool
    error: str = ""
    document: Document | None = None
    extract_result: object | None = None


def reextract_document(document: Document, actor) -> ReextractOutcome:
    """Reset ``document`` to ``stored``, re-run extraction + classification.

    Records a ``reextract`` ReviewEvent, preserves ``manual_fields`` inside
    the extraction/classification services, and never creates duplicate rows.
    """
    certificate = getattr(document, "certificate", None)
    before_state = document.processing_state
    try:
        with transaction.atomic():
            transition_document(
                document,
                Document.ProcessingState.STORED,
                fields={"error_reason": ""},
                reprocess=True,
            )
            if certificate is not None:
                transition_certificate(
                    certificate, Certificate.ReviewStatus.PENDING, reprocess=True
                )
                ReviewEvent.objects.create(
                    certificate=certificate,
                    event_type=ReviewEvent.EventType.REEXTRACT,
                    actor=actor,
                    before={"processing_state": before_state},
                    after={"processing_state": Document.ProcessingState.STORED},
                )
    except StateTransitionError:
        return ReextractOutcome(
            ok=False, error="No se permite re-extraer un documento en este estado."
        )

    transition_document(document, Document.ProcessingState.TEXT_READY)
    result = extract_certificate(document)
    document.refresh_from_db()
    if document.processing_state == Document.ProcessingState.EXTRACTED:
        classify_certificate(document)
        document.refresh_from_db()
    return ReextractOutcome(
        ok=not result.error,
        error=result.error,
        document=document,
        extract_result=result,
    )
