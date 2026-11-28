"""Convocatoria lifecycle: named intake periods.

A convocatoria is open while ``closed_at`` is NULL. Creating a new one
closes the previously open convocatoria atomically, so uploads always
land in exactly one period.
"""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from documents.models import Convocatoria, Document


def current_convocatoria() -> Convocatoria | None:
    """The open convocatoria receiving new uploads, if any."""
    return Convocatoria.objects.filter(closed_at__isnull=True).order_by("-created_at").first()


def create_convocatoria(name: str, *, user=None) -> Convocatoria:
    """Create a convocatoria, closing the currently open one.

    Must run inside a transaction when called alongside other writes;
    here the close+insert is atomic on its own.
    """
    name = (name or "").strip()
    if not name:
        raise ValueError("Convocatoria name is required")
    with transaction.atomic():
        Convocatoria.objects.filter(closed_at__isnull=True).update(closed_at=timezone.now())
        return Convocatoria.objects.create(name=name, created_by=user)


def assign_convocatoria(document: Document) -> Document:
    """Attach the document to the open convocatoria, if any."""
    convocatoria = current_convocatoria()
    if convocatoria is not None and document.convocatoria_id != convocatoria.pk:
        document.convocatoria = convocatoria
        document.save(update_fields=["convocatoria", "updated_at"])
    return document
