# Tasks

## 1. Core Service Extensions

- [x] 1.1 Add pre-read file size check against `request_max_bytes` in `scan_inbox_once()` in `documents/services/inbox.py`.
- [x] 1.2 Implement `retry_failed_inbox_ingests(path=None)` in `documents/services/inbox.py`.
- [x] 1.3 Add tests in `documents/tests/test_inbox.py` verifying oversized rejection without memory buffer and retry reset functionality.

## 2. Admin UI & CLI Management

- [x] 2.1 Add `retry_selected` action in `InboxIngestAdmin` in `documents/admin.py`.
- [x] 2.2 Create `documents/management/commands/retry_inbox.py` management command.
- [x] 2.3 Add test coverage for admin action and management command.
- [x] 2.4 Verify all tests pass and `ruff check .` is clean.
