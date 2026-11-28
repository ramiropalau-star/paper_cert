# Tasks

## 1. Fix the settings leak

- [x] 1.1 Replace the in-place `settings.APP["upload_max_bytes"] = 100` override in `documents/tests/test_inbox.py` (`test_scan_inbox_rejects_oversized_file_without_reading_bytes`) with `monkeypatch.setitem(settings.APP, "upload_max_bytes", 100)`; verify `pytest documents/tests/test_inbox.py` passes.
- [x] 1.2 Audit all test files for other in-place mutations of nested settings structures (`settings.APP[...] =`, `settings.APP.update(`, same pattern on other dict settings); verify each is converted to a restoring mechanism or listed as intentionally safe.

## 2. Shared override helper

- [x] 2.1 Add an `app_settings` fixture (or equivalent minimal helper) in the root `conftest.py` wrapping `monkeypatch.setitem` for `settings.APP`; verify it restores values by writing a test that asserts the original value after teardown.
- [x] 2.2 Migrate the remaining in-place `settings.APP` mutations found in 1.2 to the helper; verify no direct `settings.APP[...] =` assignments remain in test files.

## 3. Regression check

- [x] 3.1 Add a repo-hygiene meta-test (alongside `tests/test_settings.py` conventions) that scans test files for direct in-place mutation of nested settings dicts and fails with file/line diagnostics; verify it fails when a violation is introduced and passes on the clean tree.
- [x] 3.2 Run the full suite `pytest -q` and `ruff check` / `ruff format --check`; verify zero failures and zero lint violations.
