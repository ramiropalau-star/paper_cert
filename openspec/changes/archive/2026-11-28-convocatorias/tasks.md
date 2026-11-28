# Tasks

## 1. Data model

- [x] 1.1 Add `Convocatoria` model (name, created_at, closed_at) + `Document.convocatoria` FK (null, db_index) in `documents/models.py`; generate migrations. Verify `manage.py makemigrations` + `migrate` clean and `manage.py check` passes.
- [x] 1.2 Add `current_convocatoria()` helper (open row with max created_at, else None) + `create_convocatoria(name)` that closes the open one and inserts the new one in a transaction. Verify with unit tests: first create, second create closes first, concurrent-safe single-open invariant.

## 2. Intake assignment

- [x] 2.1 Wire convocatoria assignment into every document-creation path (`process_upload`, inbox watcher, Paperless ingest) via `current_convocatoria()`. Verify: upload with open convocatoria → `document.convocatoria` set; without → NULL; reprocess keeps assignment (test per path or shared helper test).

## 3. Management surface

- [x] 3.1 Add convocatoria create/list UI (reviewer+ role): form with name, list showing open/closed with document counts. Verify view test: reviewer can create, viewer cannot; creating second closes first in DB.

## 4. Document list integration

- [x] 4.1 Extend `filter_documents` with `convocatoria` param (`current`/`none`/`<pk>`/empty→default current-if-open) and add `npa__icontains` to the `q` search. Verify filter unit tests for each value + NPA match.
- [x] 4.2 Update `browse.py::document_list` to pass convocatoria choices + current selection; add "Convocatoria" column and selector to `list.html` (including "Sin convocatoria"). Verify view test renders badges and filter persists in GET params.

## 5. Student history

- [x] 5.1 Verify NPA/name search surfaces all convocatorias in the list (column shows each); if grouping is needed add a lightweight history section. Verify with a fixture: same student in two convocatorias appears with both rows and statuses.

## 6. Integration

- [x] 6.1 Full `pytest` run, `manage.py check`, and rebuild app+watcher images; live smoke: create convocatoria, upload test doc, confirm assignment and list default filter.
