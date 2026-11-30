"""Re-run catalog classification without re-extracting or calling the LLM."""

from documents.models import Document
from documents.services.derived import recompute_derived


def reclassify_document(document: Document, *, actor=None):
    """Recompute derived values in place; the document never leaves review.

    Manual field freezes (``manual_fields``) are respected inside
    ``recompute_derived``. Returns a ``ChangedDecision``.
    """
    certificate = getattr(document, "certificate", None)
    if certificate is None:
        from documents.services.derived import ChangedDecision

        return ChangedDecision(ok=False, error="Document has no certificate")
    return recompute_derived(
        certificate, cause="reclassification", actor=actor, record_event=False
    )
