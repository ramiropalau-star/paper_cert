# Design: Convocatorias Lifecycle Flexibility

## Architecture & Technical Details

### 1. Service Functions in `documents/services/convocatorias.py`

- `create_convocatoria(name: str, *, user=None, close_previous: bool = True) -> Convocatoria`:
  When `close_previous=True`, performs atomic update setting `closed_at=now` on open convocatorias. When `False`, creates without closing others.
- `close_convocatoria(convocatoria_id: int) -> Convocatoria`:
  Retrieves convocatoria and updates `closed_at = timezone.now()`.
- `reopen_convocatoria(convocatoria_id: int) -> Convocatoria`:
  Retrieves convocatoria and updates `closed_at = None`.
- `reassign_document_convocatoria(document: Document, convocatoria_id: int | None) -> Document`:
  Updates `document.convocatoria_id = convocatoria_id` and saves with `update_fields=["convocatoria", "updated_at"]`.

### 2. View & UI Enhancements

- In `documents/views/catalog_admin.py` in `convocatoria_list`:
  Handle `action == "close"`: calls `close_convocatoria(request.POST.get("convocatoria_id"))`.
  Handle `action == "reopen"`: calls `reopen_convocatoria(request.POST.get("convocatoria_id"))`.
  Handle `action == "create"`: checks `bool(request.POST.get("close_previous", True))`.
- In `documents/templates/documents/convocatorias.html`:
  Render action buttons: "Cerrar" for open convocatorias, "Reabrir" for closed convocatorias.
  Add a checkbox `<input type="checkbox" name="close_previous" checked>` with label "Cerrar la anterior automáticamente".
- In `documents/views/review.py`:
  Add `reassign_convocatoria(request, pk: int)` view with `@require_POST`, `@role_required(ROLE_REVIEWER)`.
- In `documents/urls.py`:
  Register `path("<int:pk>/convocatoria/", review.reassign_convocatoria, name="reassign_convocatoria")`.
- In `documents/templates/documents/detail.html`:
  Include convocatoria selector inside document details.
