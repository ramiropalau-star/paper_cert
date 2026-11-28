# Proposal

## Why

Commit `01d0a9d` introduced a file-size guard test that mutates `settings.APP["upload_max_bytes"]` in place. pytest-django's `settings` fixture only restores `setattr` changes, so the mutation leaks into every test that runs afterward in the same process. Result: 21 tests across `test_intake.py`, `test_paperless_ingest.py`, `test_sync.py`, and `test_validation.py` fail with `file_too_large` on every full-suite run. A red baseline hides real regressions.

## What Changes

- Fix `test_scan_inbox_rejects_oversized_file_without_reading_bytes` so its `upload_max_bytes` override is restored after the test (via `monkeypatch.setitem` or an equivalent mechanism).
- Add a shared test helper/fixture for overriding nested `settings.APP` values safely, and migrate existing in-place `settings.APP[...] = ...` mutations in tests to it.
- Add a lint/CI check that rejects direct in-place mutation of `settings.APP` (and similar nested settings dicts) inside test files.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `code-health`: add a requirement that tests must not leak settings mutations across tests — overrides of nested settings structures must use a restoring mechanism.

## Impact

- `documents/tests/test_inbox.py` — fix the leaking override.
- `documents/tests/`, `tests/` — migrate any other in-place `settings.APP` mutations to the helper.
- `conftest.py` or test utilities — new fixture/helper.
- CI / lint config — new check for in-place settings mutation in tests.
- No production code changes; no API or dependency changes.
