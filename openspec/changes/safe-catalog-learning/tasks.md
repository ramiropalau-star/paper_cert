# Tasks

## 1. Approval-only learning

- [ ] 1.1 Remove the `_run_learning` call from `validate_certificate` (`documents/services/review.py`); keep it in `approve_certificate`. Replace `test_validate_runs_learning` in `documents/tests/test_learning.py` with `test_validate_does_not_learn` (no alias/exam/equivalence/CEFR candidate/profile created) and add `test_validated_then_approved_learns`.
- [ ] 1.2 Set `LEARNED_REVIEW_STATUSES = (APPROVED,)` in `documents/services/format_profile.py` and filter `learn_from_history` to `APPROVED` only (update module docstring/help). Verify with a test that a validated certificate's lines never become anchors and that `learn_from_history` skips validated certificates.

## 2. Independent learning steps

- [ ] 2.1 Add `APP["learning_raise_errors"]` to `config/settings.py` (default `False`) and set it `True` in `config/settings_test.py`. Verify `pytest documents/tests/test_learning.py -q` still passes.
- [ ] 2.2 In `learn_from_certificate`, run each step through a helper that wraps it in its own `transaction.atomic()` savepoint, logs with `logger.exception` and appends `{"step", "error"}` to `outcome["errors"]` (re-raising when `learning_raise_errors`). Verify with a test (setting overridden to `False`) that monkeypatches `_learn_exam` to raise and asserts the alias step still created its alias and the outcome names `exam`.
- [ ] 2.3 Make `_run_learning` record a format-profile failure as a step error while keeping the catalog outcome; update `test_learning_failure_does_not_block_approval` to assert the catalog outcome survives a profile failure.
- [ ] 2.4 Extend `catalog_learning_display` (`documents/review_display.py`) and the detail template to render `errors`, `exams_linked`, `retractions` and the conflict kinds `exam_inactive` and `equivalence`, tolerating old outcomes. Verify with view tests in `documents/tests/test_learning.py` for a step-error outcome and a legacy outcome without the new keys.

## 3. Learning provenance

- [ ] 3.1 Add `documents.LearningRecord` (certificate, actor, kind, target_model, target_pk, role created/corroborated, created_at, retracted_at, retraction_note; unique on certificate+target_model+target_pk) with its migration. Verify `python manage.py makemigrations --check` is clean and a model test creates/queries a record.
- [ ] 3.2 Record `created` provenance in alias, exam, equivalence and CEFR candidate steps, and `corroborated` when the target already exists with another certificate's non-retracted record. Verify tests: first approval writes `created`, a second certificate teaching the same alias writes `corroborated`, re-approving the same certificate writes nothing new.
- [ ] 3.3 Make `learn_from_history` write provenance on real runs and none on `--dry-run`. Verify by extending `test_learn_from_history_command_is_idempotent` and `test_learn_from_history_dry_run_writes_nothing`.

## 4. Exam learning links and handles clashes

- [ ] 4.1 Rewrite `_learn_exam` to look up same-name exams (case-insensitive, active and inactive) under the entity: link an active match, report `exam_inactive` conflict for an inactive one, otherwise create in a savepoint with an `IntegrityError` re-fetch fallback; assign and save `certificate.exam` and report `exams_linked`. Verify tests: created exam is linked; active same-name exam is reused without creating one; inactive same-name exam stays inactive, is not linked, conflict reported, alias step still runs.
- [ ] 4.2 Verify with a test that an approval creating an exam for a certificate with a manual equivalence also learns the equivalence for that new exam in the same approval.

## 5. Conflict-safe equivalence learning

- [ ] 5.1 Add the partial unique constraint `unique_active_unbanded_equivalence` on `Equivalence(exam)` where active and unbanded, with a migration that deactivates learned (`source="review"`) duplicates keeping the oldest and aborts with the offending exams when human-created duplicates collide. Verify with migration-level tests (or a test of the cleanup function) for both cases and a model test that a second active unbanded rule raises `IntegrityError`.
- [ ] 5.2 Rewrite `_learn_equivalence` per design D3: require `"equivalence" in manual_fields`; no-op when active rules already produce the value; active unbanded rule only when the exam has no equivalence rows; otherwise inactive candidate (deduplicated) plus an `equivalence` conflict; `IntegrityError` on the active create falls back to a candidate. Replace `test_learn_equivalence_creates_review_rule` / `test_learn_equivalence_skips_existing_level` with tests for: derived value does not teach, first rule active, differing unbanded rule gives inactive candidate + conflict, banded-only exam with out-of-band score gives inactive candidate, matching value adds nothing, and `matching_equivalence` result for other certificates is unchanged.
- [ ] 5.3 Validate the one-active-unbanded rule in `catalog/views.py` (`equivalence_add`, `equivalence_update`, the equivalence rows of `entity_create`) with a user-facing form error, and show review-derived inactive candidates with their source certificate in the exam's equivalence list. Verify with tests in `catalog/tests/test_views.py` for the refused add/activate and the candidate display.

## 6. Retraction on withdrawn approval

- [ ] 6.1 Implement `retract_learning(certificate, actor)` in `documents/services/learning.py` per design D6 (keep when corroborated, human-modified/activated, or still referenced; otherwise delete and mark retracted; unlink the certificate's learned exam before deleting it). Verify unit tests for each keep/delete branch.
- [ ] 6.2 Call it from `reject_certificate` and `reprocess_document` when the prior status was `APPROVED`, under a never-block guard, storing the outcome in the event's `after["learning_retraction"]`, then rebuild the certificate's format cohorts. Verify tests: rejecting an approved certificate removes its sole alias and its anchors from the cohort profile; rejecting a validated certificate retracts nothing; a retraction failure still completes the rejection.

## 7. Format profile integrity and bulk cost

- [ ] 7.1 Replace `unique_format_profile_cohort` with the coalesced expression constraint (design D7) and a migration that first merges duplicate cohort rows (highest version kept, deactivation preserved). Verify with a test that creating two `(entity, exam=None, year=None)` profiles raises `IntegrityError` on SQLite, and a test of the merge function.
- [ ] 7.2 Make `_refresh_profile` lock the existing row (`select_for_update`) and create missing profiles in a savepoint with an `IntegrityError` re-read fallback. Verify with a test that pre-creates the cohort row between lookup and create (monkeypatch) and asserts a single profile with the rebuilt anchors.
- [ ] 7.3 Add `cohorts_for(certificate)` and `refresh_cohorts(keys)` (each key rebuilt once, entity certificates loaded once per call); reimplement `learn_format_profile` on top of them. Verify existing `test_format_profile_*` tests pass unchanged.
- [ ] 7.4 Add `defer_format_learning` to `approve_certificate` and make `bulk_review` collect cohort keys from successful approvals and call `refresh_cohorts` once after the loop. Verify with a test that bulk-approving three certificates of one cohort calls the cohort rebuild once (counter/monkeypatch) and yields the same anchors and sample count as sequential approval; a failed approval contributes no cohort.
- [ ] 7.5 Make `rescore_entity_year` re-blend confidence and, for pending/validated certificates only, add or clear `format_mismatch` (lazy import of classification helpers). Verify tests: crossing the threshold toggles the reason and confidence for a pending certificate; an approved certificate keeps its reasons.

## 8. Integration checks

- [ ] 8.1 Run `pytest -q` and `ruff check .`; all green with `learning_raise_errors=True`.
- [ ] 8.2 Against a local PostgreSQL (`docker compose up db`), run `python manage.py migrate` on a copy of current data and `python manage.py rebuild_format_profiles`; confirm no duplicate cohort profiles and no exam with more than one active unbanded equivalence (SQL count queries).

## Workflow follow-up

- Archive the change after review; confirm the archived `catalog-learning`, `certificate-format-profiles`, `catalog-management` and `review-workflow` specs read coherently with the parallel `reconcile-specs` and `derived-data-consistency` changes.
