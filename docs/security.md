# Authentication, roles, and internal API security

## Session authentication

The web application uses Django session authentication. Login is available at
`/accounts/login/` and logout is a POST to `/accounts/logout/`. All application
pages require an authenticated session; anonymous requests are redirected to
the login page with a `next` parameter.

Role groups are created idempotently:

```bash
.venv/bin/python manage.py seed_roles
```

## Deployment credentials

`deploy.sh` generates random values for every secret on first deploy,
including the Django/Paperless admin password (override with
`DEPLOY_ADMIN_PASSWORD` only when you must). The password is written to
`.env` and never printed. `manage.py bootstrap` validates the superuser
password against Django's password validators and aborts on weak values;
`BOOTSTRAP_ALLOW_WEAK_PASSWORD=1` bypasses this for local tests only.

## Network access control

`allowed_networks` (env `APP_ALLOWED_NETWORKS`, or the runtime setting in
`/admin-panel/configuracion/`) restricts the web application to a set of
IP ranges — e.g. the office LAN or specific department subnets. Entries
are CIDRs (`10.20.0.0/16`) or plain IPs, comma-separated. Empty (the
default) allows every client.

- Enforced by `AllowedNetworksMiddleware` before session/auth, returning
  `403` for non-matching clients. The client IP comes from
  `X-Forwarded-For` (first hop) only when the request arrives from a
  trusted proxy (configured via `APP_TRUSTED_PROXIES`, default
  `127.0.0.1,::1`), otherwise `REMOTE_ADDR` is enforced directly to prevent
  header spoofing. IPv4-mapped IPv6 addresses are unmapped automatically.
- `/internal/*`, `/healthz` and `/readyz` are always exempt: they are
  token/signature-guarded and called container-to-container (n8n,
  Paperless, the watcher), so restricting browser ranges never breaks
  the pipeline.
- The setting is validated on save (invalid CIDRs are rejected) and
  editable at runtime by admins. **Lockout caution**: if you restrict
  ranges while browsing from outside them you will lock yourself out —
  recover by clearing the override:
  `docker compose exec app python manage.py shell -c "from core.settings_admin import reset_override; reset_override('allowed_networks')"`.

## Roles

Roles are Django groups. The hierarchy is cumulative:

| Role | Capabilities |
| --- | --- |
| `viewer` | View documents and certificate data; generate and download reports. |
| `reviewer` | Everything a viewer can do, plus edit, approve, reject, and reprocess records. |
| `admin` | Everything a reviewer can do, plus user management, program settings, verifier `auth` blocks, catalog editing, and deletion. |

Superusers bypass group checks. An authenticated user with no role can sign in
but receives HTTP 403 on application pages. Permission helpers live in
`core/permissions.py`; views use `role_required(...)` or the corresponding
`can_*` helper. The admin site is restricted to superusers or members of the
`admin` group. The full access matrix and admin workflows are in
[administration.md](administration.md).

## Internal service API

Pipeline endpoints live under `/internal/` and are called by n8n. They are
CSRF-exempt because they do not use session cookies, and they require a shared
service token in the `X-Internal-Token` header.

- The configured token is `APP_INTERNAL_API_TOKEN`.
- Comparison uses `hmac.compare_digest` (constant time).
- An empty configured token denies every request, including requests with an
  empty header.
- Missing or wrong tokens return `401 {"error": "unauthorized"}`.
- Each request is logged to the `core.internal` logger with method, path,
  optional `X-Request-ID`, and `accepted`/`denied` outcome. Tokens are never
  logged.

Example:

```bash
curl -H "X-Internal-Token: $APP_INTERNAL_API_TOKEN" \
  http://app:8000/internal/healthz
```

Do not expose `/internal/` outside the internal Docker network.

## CSRF and cookies

- `CsrfViewMiddleware` protects all session-authenticated POST requests.
- Session cookies are `HttpOnly` and `SameSite=Lax`.
- CSRF cookies are `SameSite=Lax`.
- `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` follow `APP_SCHEME`:
  enabled when `APP_SCHEME=https`, disabled for `http`. Explicit
  `DJANGO_SECURE_COOKIES` overrides the scheme default.
- `SECURE_SSL_REDIRECT` defaults to the `APP_SCHEME` value (override with
  `DJANGO_SECURE_SSL_REDIRECT`), and HSTS
  (`SECURE_HSTS_SECONDS=31536000` plus include-subdomains) is enabled
  automatically when `APP_SCHEME=https`.
- `SECURE_CONTENT_TYPE_NOSNIFF`, `SECURE_REFERRER_POLICY`, and
  `X_FRAME_OPTIONS=DENY` are configured in `config/settings.py`.

## Upload and request limits

- `APP_REQUEST_MAX_BYTES` (default 100 MiB) bounds the whole request body;
  `core.middleware.RequestSizeLimitMiddleware` enforces it from the request
  `Content-Length`, returning HTTP 413 before the view runs.
- `APP_UPLOAD_MAX_BYTES` (default 25 MiB) is the per-file cap enforced by
  intake validation (`validate_upload`), so a multi-file request is accepted
  when each file is under the per-file cap and the combined body is under the
  total cap.
- `DATA_UPLOAD_MAX_MEMORY_SIZE` is 2 MiB as a secondary guard for non-file form
  data.
- File type, magic bytes, page counts, and PDF parseability are validated in the
  intake pipeline (see `docs/intake.md`).

## Manual-review label

Unrecognized documents are tagged in Paperless-ngx with
`APP_PAPERLESS_OTHER_TAG` (default `Otros`). The label is applied to
non-certificate documents, unresolved language or entity records, and
processing failures; approval clears it. Tag failures are logged without
blocking the review queue.

## Test coverage

`tests/test_auth.py`, `tests/test_security.py`, and
`tests/test_internal_api.py` cover login/logout redirects, the role matrix,
admin access restrictions, CSRF rejection, secure cookie flags, oversized
requests, and internal token acceptance/denial.

## Source verification and verifier configuration

Automated source checks are allowlisted by hostname: only hosts matching an
active `VerifierConfig` (or the built-in UV/GVA registry entries kept as a
fallback) are ever fetched. Unknown domains are never requested, which
bounds SSRF exposure to issuer-configured hosts. Requests use a fixed
User-Agent, `follow_redirects=True`, a configurable per-config timeout
(clamped to 1–120 s in the admin view), and a 512 KB response cap.

`VerifierConfig` rows (host, URL template with `{code}`/`{document_id}`/
`{url}` placeholders, success criteria, optional source-document parser and
field patterns) are editable data, not code. `host` must be a valid domain,
`url_template` must be an http(s) URL, `code_pattern` must compile as a
regex, and JSON fields must be objects — invalid values are rejected by
`full_clean()` in the reviewer-facing admin (`/verifier-configs/`,
reviewer+ only; viewers get HTTP 403). Successful verification marks the
certificate `verified_at_source`; a verifier-returned source document is
compared field-by-field and material mismatches add the `source_mismatch`
review reason — comparison never approves or verifies by itself.

Credential-bearing `VerifierConfig` rows store only env-var *names* in
their `auth` block (`username_env`/`password_env` for Basic,
`key_env`/`header`/`prefix` for API keys); secret values are read from
the process environment at request time and never persisted or logged.
Missing credentials short-circuit to `auth_not_configured` without
sending the request. A verifier may instead declare the issuer does not
share verification data via `outcome_map` → `not_shared`, recorded as
the `source_not_shared` review reason rather than a failure.
