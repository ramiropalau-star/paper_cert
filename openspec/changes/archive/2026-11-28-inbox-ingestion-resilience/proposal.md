# Proposal

## Why

The inbox intake mechanism (`documents/services/inbox.py`) processes files dropped into watched folders, tracking status via `InboxIngest`. Currently, it has two operational vulnerabilities and recovery gaps:

1. **Deadlock on exhausted attempts**: When a file fails processing `inbox_max_attempts` times (e.g., transient network partition or OCR service restart), it stays permanently marked `Status.FAILED` with `attempts >= max_attempts`. The watcher ignores it forever unless someone manually edits the file timestamp (`touch`) on the filesystem. There is no administrative mechanism (Django Admin action or CLI command) to reset attempts or retry failed files.
2. **Unbounded file reading & OOM risk**: The intake loop invokes `path.read_bytes()` unconditionally on any candidate file before validation. If a user or external script drops an oversized file (e.g. multi-hundred megabyte uncompressed scan or video), Python reads the entire payload into memory, risking container Out-Of-Memory termination.
3. **Missing directory visibility**: If `inbox_extra_dirs` contains paths that do not exist or are not mounted into the Docker container, operators receive only generic warning logs without actionable diagnostic guidance.

## What Changes

- Add a service function `retry_failed_inbox_ingests(path=None)` in `documents/services/inbox.py` that resets `attempts = 0` on `InboxIngest` records so the watcher re-evaluates them on the next cycle.
- Add an administrative action `retry_selected_ingests` to `InboxIngestAdmin` in `documents/admin.py` allowing reviewers/admins to retry failed inbox records directly from the Django admin UI.
- Add a management command `python manage.py retry_inbox [--path <path>] [--all]` to allow operators to trigger retries via CLI or automation.
- Protect memory in `scan_inbox_once()`: check file size against `settings.APP.get("request_max_bytes")` before calling `read_bytes()`, recording an immediate `oversized_file` failure if exceeded.
- Add comprehensive test coverage in `documents/tests/test_inbox.py` and `documents/tests/test_admin.py`.

## Capabilities

### Modified Capabilities

- `document-ingestion`: Extends inbox intake with retry management, administrative recovery actions, and file size memory protection.
