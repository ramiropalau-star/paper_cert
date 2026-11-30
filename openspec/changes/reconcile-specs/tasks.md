# Tasks

## 1. Search ignores the default convocatoria

- [ ] 1.1 In `document_list` (`documents/views/browse.py`), apply the default `convocatoria=current` only when the `convocatoria` param is absent and `q` is empty; keep explicit `convocatoria` values (including empty = all) authoritative. Verify by reading the diff: no other filter behavior changes.
- [ ] 1.2 Add view tests in `documents/tests/test_convocatorias.py`: with an open convocatoria, `?q=<npa>` lists matching documents from a closed convocatoria and unassigned ones; `?q=<name>` likewise; `?q=<npa>&convocatoria=<id>` narrows to that convocatoria; no `q` still defaults to current. Verify `pytest documents/tests/test_convocatorias.py -q` passes.

## 2. Convocatoria reassignment audit

- [ ] 2.1 Add `ReviewEvent.EventType.CONVOCATORIA = "convocatoria"` ("Cambio de convocatoria") in `documents/models.py` and generate the choices-only migration. Verify `python manage.py makemigrations --check --dry-run` reports no pending changes afterwards.
- [ ] 2.2 Extend `reassign_document_convocatoria` (`documents/services/convocatorias.py`) with an `actor` argument: no save and no record when the assignment is unchanged; otherwise save and, in one transaction, create a `ReviewEvent` with before/after convocatoria id and name when the document has a certificate, else log `convocatoria_reassigned` with document id, actor id, before, after. Pass `request.user` from `review_reassign_convocatoria` (`documents/views/review.py`). Verify the existing `test_reassign_document_convocatoria` still passes.
- [ ] 2.3 Add tests: reassignment creates one event with actor and before/after; removal records an empty `after`; same-value submit creates no event; document without certificate logs `convocatoria_reassigned` (caplog) and creates no event; the event shows in `documents:history`. Verify `pytest documents/tests/test_convocatorias.py -q` passes.

## 3. Re-extract server-side confirmation

- [ ] 3.1 Add `documents/templates/documents/_reextract_form.html` with a required `confirm_reextract` checkbox (same pattern as `_reprocess_form.html`), use it in both re-extract forms of `documents/templates/documents/detail.html`, and remove the `onsubmit="return confirm(...)"` handlers. Verify the rendered detail page contains the checkbox and no `confirm(` for re-extract.
- [ ] 3.2 In `review_reextract` (`documents/views/review.py`), return early with an error message and redirect when `confirm_reextract != "on"`, before any state transition or extraction call. Verify by reading the diff that the check precedes `transition_document`.
- [ ] 3.3 Update existing re-extract tests (`documents/tests/test_review.py`, `test_extraction.py`, `test_verification.py`, `test_classification.py`) to post `confirm_reextract=on`, and add a test that a POST without it leaves document state, certificate fields, and events unchanged and shows the message. Verify `pytest documents/tests -q -k "reextract or re_extract"` passes.

## 4. View module size limit

- [ ] 4.1 Add `tests/test_code_health.py` that scans `*/views.py` and `*/views/*.py` in the project apps (excluding virtualenvs and migrations) and fails naming any file above 800 lines. Verify `pytest tests/test_code_health.py -q` passes at HEAD (largest module is 594 lines) and fails when the limit is temporarily lowered below 594.

## 5. Spec consistency review

- [ ] 5.1 Confirm `compose.yaml` still binds n8n to `${N8N_BIND_ADDR:-127.0.0.1}:5678` and publishes only the app on a non-loopback default, matching the platform-operations and platform-security deltas. Verify with `docker compose config | grep -A2 ports` (no containers started).
- [ ] 5.2 Confirm `_validate_evidence` in `documents/services/extraction.py` keeps unverifiable values flagged and never triggers the repair path, matching pipeline-reliability "Invalid model output is repaired with feedback". Verify an existing test covers it (`pytest documents/tests/test_extraction.py -q -k unverified`) or add one.
- [ ] 5.3 Confirm `entity_alias_add` (`catalog/views.py`) refuses an alias owned by another entity with a message naming it, matching catalog-management. Verify an existing test covers it or add one under `catalog/tests`.
- [ ] 5.4 Confirm the gallery bulk action and `validate_certificate` match review-workflow "Bulk validate or approve from the gallery" and "Manual validation is a distinct review status" (partial failure reporting, viewer refusal, idempotent validate). Verify with `pytest documents/tests/test_gallery.py documents/tests/test_review.py -q`, adding tests for any uncovered scenario.
- [ ] 5.5 Confirm the Paperless webhook (`internal_paperless_webhook`) and inbox scan behave as the document-ingestion ADDED requirements state (401 without token, duplicate by id/fingerprint, 4xx/502 on bad input, inbox read-only, attempt limit). Verify with `pytest documents/tests/test_paperless_ingest.py documents/tests/test_inbox.py tests/test_internal_api.py -q`, adding tests for any uncovered scenario.

## 6. Integration checks

- [ ] 6.1 Run `ruff check .`, `ruff format --check .`, and `pytest -q`; all green.
- [ ] 6.2 Run `openspec validate reconcile-specs --strict`; it passes.

## Workflow follow-up

- Archive this change before (or rebase onto) parallel changes that touch platform-operations, platform-security, review-experience, or document-ingestion.
- After archive, verify `openspec validate --specs --strict` passes for all main specs.
