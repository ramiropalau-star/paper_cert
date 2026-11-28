# Tasks

## 1. Service Layer Implementation

- [x] 1.1 Extend `create_convocatoria` with `close_previous: bool = True` in `documents/services/convocatorias.py`.
- [x] 1.2 Implement `close_convocatoria` and `reopen_convocatoria` in `documents/services/convocatorias.py`.
- [x] 1.3 Implement `reassign_document_convocatoria` in `documents/services/convocatorias.py`.
- [x] 1.4 Add unit tests for service extensions in `documents/tests/test_convocatorias.py`.

## 2. Views & Templates Integration

- [x] 2.1 Update `convocatoria_list` in `documents/views/catalog_admin.py` to handle `close`, `reopen`, and `close_previous`.
- [x] 2.2 Update `documents/templates/documents/convocatorias.html` with close/reopen action forms and creation toggle.
- [x] 2.3 Implement `reassign_convocatoria` view in `documents/views/review.py` and register URL in `documents/urls.py`.
- [x] 2.4 Verify all tests pass and `ruff check .` is clean.
