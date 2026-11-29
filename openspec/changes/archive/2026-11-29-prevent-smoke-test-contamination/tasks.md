# Tasks

## 1. Learning Protection and Approval Flag

- [x] 1.1 Add `skip_learning: bool = False` keyword argument to `approve_certificate()` in `documents/services/review.py` and verify `_run_learning` is not called when `skip_learning=True`.
- [x] 1.2 Add unit tests in `documents/tests/test_review.py` verifying that approving with `skip_learning=True` successfully approves the document while leaving format profiles and catalog aliases unchanged.

## 2. Deployment Script Safety

- [x] 2.1 Modify `deploy.sh` so that `scripts/smoke.sh` only runs when explicitly requested via `RUN_SMOKE=1` (replacing the previous `SKIP_SMOKE=1` opt-out), and verify script syntax with `bash -n deploy.sh`.
- [x] 2.2 Update operational documentation in `docs/operations.md` to document that standard deployments do not run synthetic smoke tests and clarify how to execute them when desired.

## 3. Smoke Test Isolation and Cleanup

- [x] 3.1 Refactor `scripts/smoke.sh` to track the exact document IDs created during upload and approve only those specific IDs using `approve_certificate(cert, actor=None, skip_learning=True)`.
- [x] 3.2 Add a cleanup step at the end of `scripts/smoke.sh` to delete the uploaded smoke documents, their storage files, and the generated smoke report job.

## 4. Sanitation Management Command

- [x] 4.1 Implement `purge_smoke_fixtures` management command in `documents/management/commands/purge_smoke_fixtures.py` supporting `--dry-run` and `--rebuild-profiles` to identify and remove synthetic fixture documents and recalculate affected `FormatProfile` records.
- [x] 4.2 Add unit tests in `documents/tests/test_purge_smoke_fixtures.py` verifying detection and removal of synthetic test certificates and rebuilding of affected format profiles.
- [x] 4.3 Execute the full test suite with `pytest` and linter with `ruff check .` to verify zero regressions across the codebase.
