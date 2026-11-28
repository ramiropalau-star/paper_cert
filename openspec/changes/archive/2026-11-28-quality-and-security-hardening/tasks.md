# Tasks

## 1. Documentation & CI Fixes

- [x] 1.1 Add `APP_ALLOWED_NETWORKS`, `APP_INBOX_EXCLUDE_NAMES`, `APP_INBOX_EXTRA_DIRS`, `APP_INBOX_MAX_ATTEMPTS`, and `APP_INBOX_RECURSIVE` to `.env.example`.
- [x] 1.2 Verify `tests/test_ops.py::test_env_example_covers_every_settings_variable` passes.

## 2. Code Quality & Linter

- [x] 2.1 Fix imports sorting in `documents/services/verifiers.py`.
- [x] 2.2 Remove unused `evidence_data` variables in `_celu_verify` and `_cils_verify`.
- [x] 2.3 Rename unused loop variable `locator` to `_locator` in `_compare_fields_against_patterns`.
- [x] 2.4 Verify `ruff check .` completes with 0 errors.

## 3. Network ACL Middleware Hardening

- [x] 3.1 Implement trusted proxy validation in `_client_ip()` in `core/middleware.py`.
- [x] 3.2 Add IPv4-mapped IPv6 normalization (`client.ipv4_mapped`) in `_ip_allowed()`.
- [x] 3.3 Add unit tests in `tests/test_network_acl.py` verifying spoof rejection when `REMOTE_ADDR` is untrusted, and proper handling of mapped IPv6 addresses.
- [x] 3.4 Verify full pytest suite runs green.
