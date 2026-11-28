"""Convocatoria lifecycle: named intake periods.

A convocatoria is open while ``closed_at`` is NULL. Creating a new one
can close previously open convocatorias atomically, or leave them open
for concurrent periods.
"""

from __future__ import annotations

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from documents.models import Convocatoria, Document


def current_convocatoria() -> Convocatoria | None:
    """The open convocatoria receiving new uploads, if any."""
    return Convocatoria.objects.filter(closed_at__isnull=True).order_by("-created_at").first()


def create_convocatoria(
    name: str, *, user=None, close_previous: bool = True
) -> Convocatoria:
    """Create a convocatoria, optionally closing currently open ones.

    Must run inside a transaction when called alongside other writes;
    here the close+insert is atomic on its own.
    """
    name = (name or "").strip()
    if not name:
        raise ValueError("Convocatoria name is required")
    with transaction.atomic():
        if close_previous:
            Convocatoria.objects.filter(closed_at__isnull=True).update(
                closed_at=timezone.now()
            )
        return Convocatoria.objects.create(name=name, created_by=user)


def close_convocatoria(convocatoria_id: int) -> Convocatoria:
    """Explicitly close an open convocatoria."""
    convocatoria = get_object_or_404(Convocatoria, pk=convocatoria_id)
    if convocatoria.closed_at is None:
        convocatoria.closed_at = timezone.now()
        convocatoria.save(update_fields=["closed_at"])
    return convocatoria


def reopen_convocatoria(convocatoria_id: int) -> Convocatoria:
    """Reopen a previously closed convocatoria."""
    convocatoria = get_object_or_404(Convocatoria, pk=convocatoria_id)
    if convocatoria.closed_at is not None:
        convocatoria.closed_at = None
        convocatoria.save(update_fields=["closed_at"])
    return convocatoria


def reassign_document_convocatoria(
    document: Document, convocatoria_id: int | None
) -> Document:
    """Reassign the document to the specified convocatoria, or None."""
    if convocatoria_id:
        convocatoria = get_object_or_404(Convocatoria, pk=convocatoria_id)
        document.convocatoria = convocatoria
    else:
        document.convocatoria = None
    document.save(update_fields=["convocatoria", "updated_at"])
    return document


def assign_convocatoria(document: Document) -> Document:
    """Attach the document to the open convocatoria, if any."""
    convocatoria = current_convocatoria()
    if convocatoria is not None and document.convocatoria_id != convocatoria.pk:
        document.convocatoria = convocatoria
        document.save(update_fields=["convocatoria", "updated_at"])
    return document
