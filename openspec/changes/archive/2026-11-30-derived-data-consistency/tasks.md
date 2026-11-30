# Tasks

## 1. Schema and test infrastructure

- [x] 1.1 Add `ReviewEvent.EventType.RECOMPUTE = "recompute", "Recálculo"`, `Certificate.identity_code_key`/`identity_name_key` (indexed `CharField`, default `""`), and `Document.enqueued_at`/`stage_started_at`/`stage_lease_until` (nullable) in one schema migration; verify `python manage.py makemigrations --check` reports no pending changes and `pytest documents/tests/test_models.py` passes.
- [x] 1.2 Add a data migration that backfills the identity keys with `duplicates._compact()` of `certificate_code`/`student_name`; keep the backfill as a module-level function and verify a unit test calling it with the live app registry fills both keys for an existing certificate.
- [x] 1.3 Register a `postgres` pytest marker in `pytest.ini` and make `config/settings_test.py` use Postgres when `TEST_DATABASE_URL` is set; add an autouse skip for `postgres`-marked tests when `connection.vendor != "postgresql"`; verify `pytest -m postgres` skips cleanly on SQLite and that `pytest documents/tests/test_state.py` is unaffected.

## 2. Row-locked state transitions (design D4)

- [x] 2.1 Add `lock_document(pk)`/`lock_certificate(pk)` to `documents/services/state.py`, and make `transition_document`/`transition_certificate` open or join an atomic block, lock the row, validate against the locked row's state, save it, and copy state and fields back to the caller's instance; verify new tests in `documents/tests/test_state.py` assert `Document.objects.select_for_update().query.select_for_update is True` on the helper's queryset and that a transition from a stale in-memory instance is validated against the database value.
- [x] 2.2 Make `approve_certificate`, `reject_certificate`, and `validate_certificate` (`documents/services/review.py`) lock document then certificate up front and compute `before` and `missing_required_fields` from the locked rows; verify a SQLite test that rejects through one instance and then approves through a stale second instance gets `ok=False`, leaves both rows `rejected`, and creates only the REJECT event.
- [x] 2.3 Make `_run_learning` re-read the certificate and skip unless it is `approved`/`validated`; verify a test that rejects between approval commit and learning (patch `learn_from_certificate` to assert not called) passes.
- [x] 2.4 Add `documents/tests/test_locking_postgres.py` (`@pytest.mark.postgres`, `TransactionTestCase`) running approve and reject concurrently in two threads with a `threading.Barrier`, asserting a single consistent final state pair and an event history consistent with it; verify it passes with `TEST_DATABASE_URL` pointing at the compose Postgres and skips otherwise.
- [x] 2.5 Retire `classified`: data migration mapping `processing_state="classified"` to `pending_review`, then remove the choice and its uses in `text.py`, `extraction.py`, `classification.py`, `documents/filters.py`, `documents/views/browse.py`; verify `grep -rn CLASSIFIED --include=*.py documents` only finds migrations and that `pytest documents/tests/test_review_ui.py` passes with a `?state=classified` request returning 200.
- [x] 2.6 Document the locking order and finalized-certificate policy in `docs/review.md` and the retired `classified` state in `docs/data-model.md` (approval/rejection section); verify the doc names the document→certificate lock order and the refusal messages.

## 3. Derived-value recompute service (design D1, D2)

- [x] 3.1 Create `documents/services/derived.py` with `DERIVED_FIELDS`, `RecomputeResult`, and `recompute_derived(certificate, *, cause, actor=None, include_approved=False, record_event=True)`, moving FK resolution, CEFR, equivalence, dates, format score/blend, consistency record, reason aggregation, identity keys, and duplicate lookup out of `classify_certificate`; verify `documents/tests/test_derived.py` covers: score change updates CEFR and equivalence; frozen `equivalence` is kept; `manual_fields` and literals are never written; the processing state is unchanged.
- [x] 3.2 Implement the finalized policy (`approved` skipped unless `include_approved`, `rejected` always skipped, with `skipped` set) and the `RECOMPUTE` event containing only changed derived fields with `reason=cause`; verify tests for each status row of the D2 table and for "no event when nothing changed".
- [x] 3.3 Save with `update_fields` limited to derived columns and merge classification-owned reasons into both certificate and document; verify a test that changes `student_name` on a second instance between load and recompute keeps that change.
- [x] 3.4 Add `ambiguous_score` and `stale_extraction` to `CLASSIFICATION_REASON_CODES` and to the review-reason label/explanation map used by the review screen; verify `pytest documents/tests/test_review_display.py` shows the human labels.
- [x] 3.5 Document the recompute service, its causes, and the finalized policy in `docs/classification.md` (new "Valores derivados" section) with a pointer from `docs/review.md`; verify the section lists every cause value used in code.

## 4. Classification ordering and consistency rerun (design D5)

- [x] 4.1 Refactor `classify_certificate` to: state checks → consistency evaluation → optional `rerun_with_resolved_profile` (only when `allow_rerun=True`) → `refresh_from_db` → `recompute_derived(cause="classification", record_event=False)` → `transition_document(PENDING_REVIEW)` → labels; verify `pytest documents/tests/test_classification.py documents/tests/test_consistency.py` passes unchanged.
- [x] 4.2 Add a test in `documents/tests/test_consistency.py` where the fake LLM rerun returns a different score and dates, asserting the `pending_review` certificate's CEFR, equivalence, dates, and reasons match the rerun values and `field_confidence["_extraction_confidence"]` equals the rerun's raw confidence (blend applied once).
- [x] 4.3 Rewrite `documents/services/reclassification.py::reclassify_document` to call `recompute_derived(cause="reclassification")` plus label sync without touching `processing_state` or calling the LLM; verify `pytest documents/tests/test_catalog_resolution.py` passes and a new test asserts no `ExtractionRun` with `fallback_used="issuer_consistency"` is created and the state stays `pending_review` throughout (capture `post_save` signals for `Document`).

## 5. Manual edit (design D3)

- [x] 5.1 Add a hidden `version` field (certificate `updated_at.isoformat()`) to the edit form in `documents/templates/documents/detail.html` and `_edit_initial`, and pass it to `apply_manual_edit`; verify a view test that posts a stale version gets the reload error and no `ReviewEvent`.
- [x] 5.2 Rework `apply_manual_edit` to lock rows, refuse `approved`/`rejected` with the reprocess message, save only changed columns plus `manual_fields`/`unverified_fields`, call `recompute_derived(cause="edit", record_event=False)`, and write one EDIT event with `after["recomputed"]`; verify tests in `documents/tests/test_review.py`: score edit recomputes equivalence and CEFR; edit on approved and on rejected is refused; history entry includes recomputed values.
- [x] 5.3 Widen `CertificateEditForm` language/entity/exam querysets to include the certificate's current (possibly inactive) entry; verify a test that deactivates the certificate's exam, posts an unrelated edit, and asserts `exam_id` is unchanged and `exam` is not in `manual_fields`.
- [x] 5.4 Update the "Manual editing" section of `docs/review.md` (status guard, reload on conflict, automatic recompute); verify the doc matches the error messages in code.

## 6. Duplicates (design D9)

- [x] 6.1 Rewrite `find_duplicate_certificate` to query by `entity_id` + `identity_code_key` (or `identity_name_key` + corroboration) with `order_by("pk")`; verify `pytest documents/tests/test_duplicates.py` passes and a new test with `django_assert_max_num_queries` shows a bounded number of queries independent of the entity's certificate count.
- [x] 6.2 Add `recompute_duplicate_flags(certificate)` that refreshes the `possible_duplicate` reason on the referenced original while it is pending/validated and re-evaluates all certificates whose `duplicate_of` is this certificate; call it after edits and after `reject_certificate` commits; verify tests: both sides flagged while pending; rejecting the original clears the pointer and reason; editing the code to a non-matching value clears both.
- [x] 6.3 Show "posibles duplicados de este certificado" (reverse relation) on the review detail; verify a `test_review_ui.py` assertion on the rendered link.

## 7. Re-extraction paths (design D4, D6)

- [x] 7.1 Extract `documents/services/reextraction.py::reextract_document(document, actor)` from `review_reextract` (reprocess transition, REEXTRACT event, `stored → text_ready`, extract, classify, diff) and make the view call it; verify existing re-extract view tests pass.
- [x] 7.2 Make `reclassify_certificates --reextract` call `reextract_document` instead of writing `TEXT_READY`; verify a command test asserts a REEXTRACT event exists and no direct `processing_state` write occurs (`grep -n "processing_state =" documents/` shows none outside `state.py` and migrations).
- [x] 7.3 In `extract_certificate`, run `recompute_derived(cause="extraction", record_event=False)` before the non-certificate `PENDING_REVIEW` transition; verify a test that re-extracts a previously classified certificate as non-certificate and asserts exam, CEFR, equivalence, dates, and `duplicate_of` reflect the new payload.
- [x] 7.4 On `missing_text`, `input_too_large`, and `invalid_extraction` for a document with an existing certificate, merge `stale_extraction` into certificate and document reasons; verify tests for each code, plus a test that a later successful extract and classify removes the reason.

## 8. Text acquisition and recovery (design D7)

- [x] 8.1 Change `acquire_text` to return `refused=True` (with current state) for any state other than `stored`/`text_ready`, keeping the existing skip for `pending_review` with certificate, and make `internal_acquire_text` return 409 for refused; verify tests in `documents/tests/test_text_acquisition.py` for `received`, `error`, and certificate-less `pending_review` that assert no exception, no state change, and the 409 response.
- [x] 8.2 Catch `StateTransitionError` in the three internal stage views and return 409 with the current state; verify `pytest tests/test_internal_api.py` covers an illegal-transition stage call.
- [x] 8.3 Set `enqueued_at` in `notify_processing` when the trigger is delivered; verify a `documents/tests/test_n8n.py` test for delivered vs. failed triggers.
- [x] 8.4 Add `claim_stage`/`release_stage` (locked, `pipeline_stage_lease_seconds` setting, default 900) used by the three internal stage views, returning `{"skipped": true, "reason": "in_progress"}` while a lease is active; verify tests: concurrent claim is skipped; sequential stages of one run succeed; an expired lease is taken over.
- [x] 8.5 Teach `_recover_document` the "still queued" rule with `recovery_max_queue_wait_seconds` (default 21600), add `queued_documents` to `RecoveryReport` and to the recovery status command output; verify `documents/tests/test_recovery.py` tests: delivered-but-unstarted document is neither requeued nor charged; after the max wait it is requeued and charged; undelivered documents keep the existing behavior.
- [x] 8.6 Document the new settings and queue-aware recovery in `docs/operations.md`, `docs/n8n.md`, and `docs/configuration.md`; verify the settings appear in `config/settings.py` and `tests/test_settings.py` covers their defaults.

## 9. Parsing fixes (design D8)

- [x] 9.1 Replace `SCORE_NUMBER`/`parse_score` with the boundary-aware tokenizer, thousands handling, and total-label preference, and add `score_ambiguous()`; verify parametrized tests in `documents/tests/test_classification.py`: `"B2 185"→185`, `"1,234"→1234`, `"7,5"→7.5`, `"Overall 7.5"→7.5`, `"Reading 25 Listening 28 Total 105"→105`, `"Reading 25 Listening 28"→None`, `"-5"→5`.
- [x] 9.2 Emit `ambiguous_score` from `aggregate_reasons` when the score literal is non-empty and ambiguous; verify a classification test asserts the reason and that no banded equivalence or rule CEFR is applied.
- [x] 9.3 Restrict numeric-date years to 2 or 4 digits in `NUMERIC_DATE`, `EMBEDDED_DATE_TOKEN`, and `_looks_like_date`, and reject years outside `[1950, today.year + 1]` in `_numeric_date`; verify tests: `"12/05/202"` and `"12/05/1890"` produce `unclear_date` and no stored date; `"25/05/2023"` stores 2023-05-25; existing `test_classification.py` date tests still pass.

## 10. Catalog propagation (design D10)

- [x] 10.1 Make `_parse_decimal` in `catalog/views.py` return `(value, error)` with the `^\d{1,4}(?:[.,]\d{1,2})?$` rule and refuse the save on error in `equivalence_update`, `equivalence_add`, and `entity_create`; verify `catalog/tests/test_views.py` cases for `16O`, `1e7`, `-5`, and `NaN` assert an error message, an unchanged row, and no 500.
- [x] 10.2 Add `recompute_for_exam(exam_id, *, cause, actor)` and `recompute_for_entity(entity_id, *, cause, actor)` to `documents/services/derived.py` returning `{updated, unchanged, finalized_drift}`; verify unit tests with pending, approved, and rejected certificates.
- [x] 10.3 Call them from `equivalence_update`/`equivalence_add` and from `entity_update` when `date_order` changes, including counts in the success message; verify view tests assert the pending certificate's stored equivalence changes, the approved one does not, and the message shows both counts.
- [x] 10.4 Rewrite `load_official_cefr_rules --reclassify` to use `recompute_derived(cause="catalog:official_cefr_rules")` and add `--include-approved`; verify `catalog/tests/test_cefr_rules.py` tests: `cefr_discrepancy` and equivalence are recomputed, RECOMPUTE events exist, and approved/rejected rows are untouched without the flag.
- [x] 10.5 Add the `recompute_derived` management command (`--exam`, `--entity`, `--include-approved`, `--dry-run`); verify command tests that `--dry-run` prints changes and leaves the database unchanged and that the real run writes RECOMPUTE events.
- [x] 10.6 Document catalog propagation, drift counts, and the commands in `docs/administration.md` and `docs/classification.md`; verify the documented command lines run in a test or `--help` output matches.

## 11. List and report agreement (design D11)

- [x] 11.1 Change `_attach_equivalence_info` in `documents/views/browse.py` to display the stored `certificate.equivalence` and set `equivalence_drift`/a tooltip line when `matching_equivalence` differs; verify a list-view test with an approved certificate whose rule changed shows the stored level plus the drift hint, and a report test (`reports/`) shows the same stored level.

## 12. Integration checks

- [x] 12.1 Run the full suite `pytest` on SQLite and `TEST_DATABASE_URL=… pytest -m postgres` against the compose Postgres; verify both pass.
- [x] 12.2 Run `ruff check .` and `python manage.py makemigrations --check`; verify both are clean.
- [x] 12.3 On a copy of production data, run `python manage.py recompute_derived --dry-run` and confirm the reported drift is plausible (non-finalized changes and approved-drift counts) before running it for real; record the counts in the deployment notes.

## Workflow follow-up

- Archive the change after review and deployment, then run `openspec validate --strict` on the merged specs.
