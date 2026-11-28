# Proposal

## Why

Recent changes introduced two critical operational and security regressions:

1. **Broken CI & Quality Gates**: The test suite fails in `tests/test_ops.py` (`test_env_example_covers_every_settings_variable`) because five newly added environment variables (`APP_ALLOWED_NETWORKS`, `APP_INBOX_EXCLUDE_NAMES`, `APP_INBOX_EXTRA_DIRS`, `APP_INBOX_MAX_ATTEMPTS`, `APP_INBOX_RECURSIVE`) are missing from `.env.example`. Furthermore, `ruff check .` fails with 4 errors in `documents/services/verifiers.py` due to unsorted imports and unused variables.
2. **Network ACL Spoofing Vulnerability**: `AllowedNetworksMiddleware` in `core/middleware.py` uses `_client_ip()` which reads `HTTP_X_FORWARDED_FOR` directly without validating whether `REMOTE_ADDR` belongs to a trusted proxy. Any client can send `X-Forwarded-For: <allowed-ip>` and bypass network access controls. In addition, IPv4-mapped IPv6 addresses (e.g., `::ffff:192.168.1.1`) cause `TypeError` on IPv4 networks, resulting in unexpected blocks for legitimate dual-stack clients.

## What Changes

- Update `.env.example` to document all five new settings variables with comments and sensible defaults, restoring full test suite pass rate.
- Fix all four linter errors in `documents/services/verifiers.py` (organize imports, eliminate unused `evidence_data` variables, and rename unused loop variable `locator` to `_locator`).
- Harden `AllowedNetworksMiddleware`:
  - Introduce trusted proxy validation before accepting `X-Forwarded-For`. If `REMOTE_ADDR` is not a trusted proxy, use `REMOTE_ADDR` directly.
  - Support IPv4-mapped IPv6 address unwrapping via `client.ipv4_mapped` so dual-stack traffic matches IPv4 CIDR rules.
- Add test coverage in `tests/test_network_acl.py` verifying that forged `X-Forwarded-For` headers from untrusted clients are rejected and IPv4-mapped IPv6 addresses are properly handled.

## Capabilities

### Modified Capabilities

- `code-health`: Restores 100% clean test suite and zero linter warnings.
- `platform-security`: Hardens network perimeter against client IP spoofing and handles dual-stack addresses.
