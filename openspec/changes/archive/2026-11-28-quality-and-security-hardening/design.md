# Design: Quality & Security Hardening

## Overview

This change addresses foundational CI breakage, linter cleanup, and network ACL security hardening:

1. Restore operational compliance between `config/settings.py` and `.env.example`.
2. Fix 4 ruff linter errors in `documents/services/verifiers.py`.
3. Harden `AllowedNetworksMiddleware` in `core/middleware.py` against IP spoofing and handle dual-stack IPv4-mapped IPv6 addresses.

## Architecture & Technical Details

### 1. Settings Synchronization in `.env.example`

The following variables will be added to `.env.example` in their respective functional blocks:
- `APP_ALLOWED_NETWORKS`: Comma-separated list of IPv4/IPv6 CIDRs or single IPs allowed to access the web UI (empty = allow all).
- `APP_INBOX_EXTRA_DIRS`: Comma-separated list of additional directories for inbox scanning.
- `APP_INBOX_EXCLUDE_NAMES`: Comma-separated list of folder/file names to skip during recursive scan (default `processed,failed`).
- `APP_INBOX_RECURSIVE`: Boolean flag (`true`/`false`) whether inbox scanning is recursive.
- `APP_INBOX_MAX_ATTEMPTS`: Integer maximum processing attempts before an inbox item is marked failed.

### 2. Code Quality & Linter Fixes

In `documents/services/verifiers.py`:
- Reorder imports: move standard library `os` into the standard library group before third-party imports.
- In `_celu_verify`: remove unused local variable `evidence_data`.
- In `_cils_verify`: remove unused local variable `evidence_data`.
- In `_compare_fields_against_patterns`: rename loop variable `locator` to `_locator`.

### 3. Network ACL Middleware Security

In `core/middleware.py`:
- Add `trusted_proxies` resolution:
  - Configure `APP_TRUSTED_PROXIES` (default includes loopback IPs `127.0.0.1`, `::1`, and common docker default gateway/bridge CIDRs if configured).
  - In `_client_ip(request)`:
    Check `remote_addr = request.META.get("REMOTE_ADDR", "")`.
    Only if `remote_addr` is in `trusted_proxies`, parse `HTTP_X_FORWARDED_FOR` (taking the client IP). If `remote_addr` is not trusted or if `HTTP_X_FORWARDED_FOR` is absent, strictly return `remote_addr`.
- In `_ip_allowed(client_ip, entries)`:
  - If `client = ipaddress.ip_address(client_ip)` has `client.ipv4_mapped`, unwrap it via `client = client.ipv4_mapped`.
  - Perform CIDR membership testing against allowed network entries.
