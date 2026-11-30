"""Service-to-service internal pipeline endpoints."""

import json
import logging

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from core.internal import internal_token_required
from documents.models import Document
from documents.services.classification import classify_certificate
from documents.services.extraction import extract_certificate
from documents.services.state import (
    StateTransitionError,
    claim_stage,
    release_stage,
)
from documents.services.text import acquire_text

logger = logging.getLogger("documents.views")


def _stage_in_progress(document: Document) -> JsonResponse:
    return JsonResponse(
        {
            "document_id": document.pk,
            "state": document.processing_state,
            "skipped": True,
            "reason": "in_progress",
        }
    )


class _RefusedResult:
    """Minimal result stand-in for a transition refusal."""

    def __init__(self, document: Document) -> None:
        self.document = document
        self.skipped = False
        self.refused = True
        self.error = ""
        self.review_reasons = tuple(document.review_reasons or ())
        self.text_method = document.text_method
        self.page_count = document.page_count
        self.certificate = None
        self.is_language_certificate = None
        self.multiple_certificates_suspected = False


@csrf_exempt
@require_POST
@internal_token_required
def internal_acquire_text(request, pk: int):
    document = get_object_or_404(Document, pk=pk)
    if not claim_stage(document):
        return _stage_in_progress(document)
    try:
        result = acquire_text(document)
    except StateTransitionError:
        document.refresh_from_db(fields=["processing_state"])
        result = _RefusedResult(document)
    finally:
        release_stage(document)
    payload = {
        "document_id": document.pk,
        "state": document.processing_state,
        "text_method": result.text_method,
        "page_count": result.page_count,
        "review_reasons": list(result.review_reasons),
        "error": result.error,
        "skipped": result.skipped,
        "refused": result.refused,
    }
    if result.refused:
        return JsonResponse(payload, status=409)
    return JsonResponse(payload)


@csrf_exempt
@require_POST
@internal_token_required
def internal_extract(request, pk: int):
    document = get_object_or_404(Document, pk=pk)
    if not claim_stage(document):
        return _stage_in_progress(document)
    try:
        result = extract_certificate(document)
    except StateTransitionError:
        document.refresh_from_db(fields=["processing_state"])
        result = _RefusedResult(document)
    finally:
        release_stage(document)
    payload = {
        "document_id": document.pk,
        "state": document.processing_state,
        "skipped": result.skipped,
        "refused": result.refused,
        "error": result.error,
        "is_language_certificate": getattr(result, "is_language_certificate", None),
        "multiple_certificates_suspected": getattr(
            result, "multiple_certificates_suspected", False
        ),
        "review_reasons": list(result.review_reasons),
    }
    if result.refused:
        return JsonResponse(payload, status=409)
    return JsonResponse(payload)


@csrf_exempt
@require_POST
@internal_token_required
def internal_classify(request, pk: int):
    document = get_object_or_404(Document, pk=pk)
    if not claim_stage(document):
        return _stage_in_progress(document)
    try:
        result = classify_certificate(document)
    except StateTransitionError:
        document.refresh_from_db(fields=["processing_state"])
        result = _RefusedResult(document)
    finally:
        release_stage(document)
    payload = {
        "document_id": document.pk,
        "state": document.processing_state,
        "skipped": result.skipped,
        "refused": result.refused,
        "error": result.error,
        "review_reasons": list(result.review_reasons),
    }
    cert = getattr(result, "certificate", None)
    if cert is not None:
        payload["certificate_id"] = cert.pk
        payload["cefr_level"] = cert.cefr_level
        payload["cefr_source"] = cert.cefr_source
        payload["entity_id"] = cert.entity_id
        payload["language_id"] = cert.language_id
        payload["exam_id"] = cert.exam_id
    if result.refused:
        return JsonResponse(payload, status=409)
    return JsonResponse(payload)


def _paperless_document_id(payload) -> str:
    """Extract the Paperless document id from a webhook payload."""
    if not isinstance(payload, dict):
        return ""
    document = payload.get("document")
    if isinstance(document, dict) and document.get("id") is not None:
        return str(document["id"])
    for key in ("document_id", "id"):
        value = payload.get(key)
        if value is not None:
            return str(value)
    return ""


@csrf_exempt
@require_POST
@internal_token_required
def internal_paperless_webhook(request):
    """Receive Paperless-ngx ``document added`` webhooks and ingest the file."""
    from documents.services.paperless_ingest import ingest_paperless_document

    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"error": "invalid JSON"}, status=400)

    document_id = _paperless_document_id(payload) or request.GET.get("document_id", "")
    if not document_id:
        return JsonResponse({"error": "missing document id"}, status=400)

    result = ingest_paperless_document(document_id)
    if result.error:
        return JsonResponse(
            {"document_id": document_id, "error": result.error},
            status=502 if result.error_code == "paperless_error" else 422,
        )
    return JsonResponse(
        {
            "document_id": document_id,
            "app_document_id": result.document.pk if result.document else None,
            "duplicate": result.duplicate,
        }
    )
