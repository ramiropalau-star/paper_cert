# Design: Harden Platform Security

## Context

See proposal.md for motivation. Relevant current state at HEAD:

- `compose.yaml` gives `paperless`, `app`, `watcher`, and `n8n` an `env_file: .env`, so every secret in `.env` (Django secret key, `DB_PASSWORD`, `DJANGO_SUPERUSER_PASSWORD`, Paperless admin password, n8n encryption key) is in every container's environment. n8n has `N8N_BLOCK_ENV_ACCESS_IN_NODE` unset, so `$env.X` exposes all of it to any workflow author.
- The two n8n workflows read `$env.APP_INTERNAL_API_TOKEN`, `$env.APP_N8N_WEBHOOK_TOKEN`, and `$env.APP_INTERNAL_URL`. Incoming webhook authentication is an `IF` node comparing the header with `$env.APP_N8N_WEBHOOK_TOKEN`.
- `deploy.sh` imports and activates workflows through the n8n CLI but never creates the owner account. The live container was created from an older compose file that published `0.0.0.0:5678`, and its `global:owner` row has no email or password.
- PostgreSQL runs with `POSTGRES_USER=${DB_USER:-paperless}` as bootstrap superuser. The app, Paperless (`PAPERLESS_DBUSER: paperless`, hardcoded), and n8n (`DB_POSTGRESDB_USER: paperless`, hardcoded) all connect as that superuser. `docker/initdb/01-databases.sql` only creates the `paperless` and `n8n` databases. `scripts/backup.sh` runs `pg_dumpall -U $DB_USER`.
- gunicorn binds one listener, `0.0.0.0:8000`, published as `${APP_BIND_ADDR:-0.0.0.0}:${APP_PORT:-8080}`. `/internal/*` (n8n stages, report runs, Paperless webhook) is exempt from `AllowedNetworksMiddleware` and protected only by `X-Internal-Token` (constant-time compare, empty token denies). `core/startup.py` validates only `DJANGO_SECRET_KEY`.
- `core/middleware.py::_client_ip` already ignores `X-Forwarded-For` from untrusted peers (`APP_TRUSTED_PROXIES`, default loopback), but from a trusted proxy it returns the **left-most** entry, which a client controls when the proxy appends. `SECURE_PROXY_SSL_HEADER` is set unconditionally and `SecurityMiddleware` reads `X-Forwarded-Proto` from any peer.
- `accounts/views.py::user_edit` lets any user with the `admin` group edit any account, including superusers.
- `reports/services.py::_row_values` returns raw strings that `sheet.append` turns into formulas when they start with `=`.
- `ocr-service/app.py`: `await file.read()` buffers the whole upload before the size check; `process_image` decodes every frame before comparing with the page limit; `render_pdf_page` always renders at `scale=2.0`; the client-supplied `page_limit` form field can exceed the server default; Pillow's default `MAX_IMAGE_PIXELS` (~89 MP, error only at 2x) applies.
- `catalog/views.py::catalog_resolve` passes `request.GET/POST["document"]` straight to `get_object_or_404(pk=...)`; a non-numeric value raises `ValueError` (HTTP 500).

## Goals / Non-Goals

**Goals:**
- Close the n8n owner takeover on existing deployments, not only on fresh installs.
- Each service sees only the secrets it needs; a compromised Paperless or n8n cannot read or alter the application database.
- `/internal/*` is unreachable from outside the Docker network even if the token leaks.
- Every fix ships with an automated test or, for deployment scripts, a scripted check.

**Non-Goals:**
- Reducing the `app`/`watcher` environment: they keep `env_file: .env` (they need most `APP_*` settings and already hold the Paperless token); their DB credentials are overridden with the app role.
- Changing which ports are published by default or rewriting overlapping spec wording (`reconcile-specs`).
- `deploy.sh` restructuring, backup/restore, inbox, or Ollama handling (`harden-deployment-operations`). This change adds only narrowly scoped hook calls to `deploy.sh`.
- Verifier SSRF/credential handling (`source-verification-must-match`).
- TLS termination; the existing HTTPS guidance is unchanged.

## Decisions

### D1. n8n owner is claimed by a dedicated script through the owner-setup endpoint

`scripts/n8n_owner_setup.sh` (called by `deploy.sh` after n8n is healthy):
1. Ensures `N8N_OWNER_EMAIL` (default `owner@n8n.invalid`, overridable) and `N8N_OWNER_PASSWORD` exist in `.env`; the password is generated (32 alphanumeric chars, forced to contain an uppercase letter and a digit to satisfy n8n's policy) and never echoed.
2. Runs a small Node snippet inside the container (`docker compose exec -T n8n node -e ...`) with the JSON payload on **stdin** (no secrets in argv or logs). It reads `GET /rest/settings` and, if `userManagement.showSetupOnFirstLoad` is true, calls `POST /rest/owner/setup` with email, password, and fixed first/last name.
3. If the owner is already set up, it verifies the stored credentials with `POST /rest/login`. On failure it exits non-zero with a loud warning that the owner was claimed outside the deployment, plus the recovery command (`n8n user-management:reset`, then rerun).

Alternatives: documenting a manual claim (the current gap — operators forget, and the window is open while the UI is published); `n8n user-management:reset` (resets to unclaimed, the opposite of what we need); n8n public API (requires an API key, which requires an owner).

### D2. n8n and Paperless get explicit environments; workflow secrets move to n8n credentials

- `n8n` loses `env_file`. Its `environment` lists only: `DB_TYPE`, `DB_POSTGRESDB_*` (using the n8n role, D3), `N8N_ENCRYPTION_KEY`, `N8N_SECURE_COOKIE`, `N8N_PROTOCOL`, `GENERIC_TIMEZONE`, `N8N_RUNNERS_ENABLED`, `N8N_BLOCK_ENV_ACCESS_IN_NODE=true`, `N8N_DIAGNOSTICS_ENABLED=false`, `N8N_PUBLIC_API_DISABLED=true`, and `NODES_EXCLUDE=["n8n-nodes-base.executeCommand"]` (shell access would otherwise read `/proc/self/environ` and bypass the env block).
- Workflows stop using `$env`:
  - Incoming: the `Webhook` nodes use `authentication: headerAuth` with credential id `paper-cert-webhook-token` (header `X-Webhook-Token`). The `Token válido` IF node and its `Respond unauthorized` branch are removed. n8n answers a missing or wrong header with 401/403 before the workflow runs; the spec is updated to accept either code.
  - Outgoing: `HTTP Request` nodes use `genericCredentialType` / `httpHeaderAuth` with credential id `paper-cert-internal-token` (header `X-Internal-Token`). URLs are literal `http://app:8001/internal/...` (D4).
- `scripts/n8n_credentials.sh` writes a temporary credentials JSON with plain `data` objects (n8n's `import:credentials` encrypts object data with `N8N_ENCRYPTION_KEY`), copies it into the container, imports it, and deletes it from host and container in a `trap`. It runs on every deploy so token rotation is a re-run. Workflows are re-imported when their content hash changes (fixed workflow ids make import an upsert).
- `paperless` loses `env_file`. Its `environment` keeps the current explicit keys plus `PAPERLESS_CSRF_TRUSTED_ORIGINS`, and adds `env_file: [{path: paperless.env, required: false}]` for operator extras (requires Compose ≥ 2.24; `deploy.sh` already requires the compose plugin, the doc states the minimum).

Alternative: keep `$env` with a minimal environment and leave env access enabled. Rejected: the n8n encryption key and DB password would still be readable from any expression, and the spec would depend on a non-default n8n setting staying off.

### D3. Per-service PostgreSQL roles; `DB_USER` stays the bootstrap superuser

- New `.env` variables: `APP_DB_USER` (default `certs_app`), `APP_DB_PASSWORD`, `PAPERLESS_DB_USER` (default `paperless_ngx`), `PAPERLESS_DB_PASSWORD`, `N8N_DB_USER` (default `n8n_app`), `N8N_DB_PASSWORD`. `deploy.sh` generates missing passwords (`openssl rand -hex 32`).
- `DB_USER`/`DB_PASSWORD` keep their meaning for the `db` service and `scripts/backup.sh`, so backups and existing `.env` files keep working. Compose overrides the app/watcher `DB_USER`/`DB_PASSWORD` with the app role, and the hardcoded `PAPERLESS_DBUSER: paperless` / `DB_POSTGRESDB_USER: paperless` become `${PAPERLESS_DB_USER:-paperless_ngx}` / `${N8N_DB_USER:-n8n_app}` — which also fixes "changing `DB_USER` breaks Paperless/n8n".
- Fresh installs: `docker/initdb/02-roles.sh` (runs after `01-databases.sql`, receives the role variables via the `db` service environment) creates each role `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE`, makes it owner of its database (PostgreSQL 17's `public` schema is owned by `pg_database_owner`, so ownership is enough), and runs `REVOKE CONNECT ... FROM PUBLIC` plus `GRANT CONNECT` to the owner on each of the three databases.
- Existing deployments: `scripts/migrate_db_roles.sh` (idempotent, run by `deploy.sh` before services start and runnable by hand) connects as `DB_USER` and, per database: creates the role if missing / resets its password, `ALTER DATABASE ... OWNER TO`, then a `DO` block that runs `ALTER TABLE|SEQUENCE|VIEW|MATERIALIZED VIEW|FUNCTION|TYPE ... OWNER TO <role>` for every object in schema `public` owned by the bootstrap superuser. `REASSIGN OWNED BY` is not used because PostgreSQL refuses it for the bootstrap superuser (it owns system objects).

Alternative: rename the superuser away from `paperless`. Rejected: PostgreSQL cannot rename the bootstrap superuser of an existing cluster from inside a session, and it would break every existing `.env`.

### D4. `/internal/*` is served only on an unpublished second listener

- gunicorn binds `0.0.0.0:8000` (public, published) and `0.0.0.0:8001` (internal, never published). Compose sets `APP_INTERNAL_PORT=8001` for `app`.
- New `InternalListenerMiddleware` (early in `MIDDLEWARE`): it reads the local port of the accepted connection from `request.META["gunicorn.socket"].getsockname()[1]` (gunicorn puts the client socket in the WSGI environ). When `APP_INTERNAL_PORT` is set: `/internal/*` on any other port → 404; anything except `/internal/*`, `/healthz`, `/readyz` on the internal port → 404; unknown port (socket missing) → treated as public (fail closed for `/internal/*`). When `APP_INTERNAL_PORT` is empty (runserver, tests, dev), routing is unchanged.
- `APP_PAPERLESS_WEBHOOK_TARGET` default becomes `http://app:8001/internal/paperless/webhook/`, and `provision_paperless_webhook` updates an existing Paperless workflow whose target URL differs (today it only creates when missing), so existing deployments migrate on the next deploy.
- The `/internal/` ACL exemption stays: the internal port is reachable only from the Docker network.

Alternatives: `Host` header check (client-controlled); `REMOTE_ADDR` in the Docker subnet (published-port traffic can arrive from the bridge gateway via `docker-proxy`, indistinguishable from container traffic); a separate `app-internal` container (another 1 GB worker set for a handful of calls).

### D5. Service-token startup guard mirrors the secret-key guard

`core/startup.py` gains `_service_token_problem(value)` (empty, starts with `change-me`, or shorter than 32 characters) applied to `APP_INTERNAL_API_TOKEN` and `APP_N8N_WEBHOOK_TOKEN`. `validate_startup_security()` (replacing the `validate_secret_key()` call in `config/wsgi.py` and `config/asgi.py`) raises `ImproperlyConfigured` naming the variable without its value when `DEBUG` is false. System checks `core.E002`/`core.E003` report the same through `manage.py check` and stop `watch_inbox` (which runs system checks). `deploy.sh` already generates 64-hex tokens, so new deploys pass; an existing `.env` with a placeholder fails fast with a clear message.

### D6. Forwarded headers: strip from untrusted peers, take the right-most untrusted hop

New `ForwardedHeadersMiddleware`, placed first in `MIDDLEWARE` (before `SecurityMiddleware`):
- If `REMOTE_ADDR` is not in `APP_TRUSTED_PROXIES`, it deletes `HTTP_X_FORWARDED_FOR`, `HTTP_X_FORWARDED_PROTO`, `HTTP_X_FORWARDED_HOST`, and `HTTP_FORWARDED` from `request.META`, so `SECURE_PROXY_SSL_HEADER` and any later code can never see client-forged values.
- If it is trusted, the client IP is computed by walking `X-Forwarded-For` right-to-left and returning the first entry that is not itself a trusted proxy (or the left-most if all are trusted); an unparsable entry stops the walk and is returned as-is, so it fails the ACL. The result is stored as `request.client_ip`; `AllowedNetworksMiddleware` uses it.
- `SECURE_PROXY_SSL_HEADER` stays configured; it is safe because the header only survives from trusted peers. The docs explain that a host reverse proxy reaching the published port appears as the Docker bridge gateway and must be listed in `APP_TRUSTED_PROXIES`.

Alternative: a "number of proxies" setting. Rejected: CIDR-based trust is already the configured model and degrades safely when the hop count changes.

### D7. Non-superusers cannot touch privileged accounts

`user_edit` returns 403 (GET and POST) when `target.is_superuser or target.is_staff` and `not request.user.is_superuser`, logging `user_edit_denied actor=… target=…`. The user list hides the edit link for such rows for non-superusers. Superusers keep full control; the last-admin guard is unchanged.

### D8. Excel cells are neutralized at a single choke point

`reports/services.py` gets `_safe_cell(value)`: a `str` starting with `=`, `+`, `-`, `@`, `\t`, or `\r` is returned prefixed with `'` (OWASP CSV/formula-injection guidance); other values pass through unchanged. `_row_values` maps every value through it, so all three sheets are covered. Dates and numbers are untouched.

Alternative: forcing `data_type = "s"` on openpyxl cells. Rejected: the value would still re-trigger when copied into another sheet or exported to CSV, and it depends on openpyxl internals in write-only mode.

### D9. OCR memory bounds

- Upload: read the `UploadFile` in 1 MiB chunks and stop with the existing `file_too_large` error (413) as soon as `max_upload_bytes` is exceeded; reject early when `Content-Length` already exceeds it.
- Images: set `Image.MAX_IMAGE_PIXELS` from `OCR_MAX_IMAGE_PIXELS` (default 60,000,000 — an A4 page at 600 dpi is ~35 MP) and turn `DecompressionBombWarning` into an error mapped to a new `image_too_large` error (413). Compare `getattr(image, "n_frames", 1)` with the page limit before decoding, then convert and save one frame at a time instead of materializing a list.
- PDF: compute the render scale per page as `min(2.0, sqrt(OCR_MAX_IMAGE_PIXELS / (width_pt * height_pt)))`.
- `page_limit` from the client is clamped to `min(requested, settings.page_limit)`.

### D10. Malformed identifiers return 404

A small helper `core.http.pk_or_404(raw)` parses an identifier with `int()` and raises `Http404` on `ValueError`/`TypeError` (including `None`). It is applied wherever a primary key comes straight from the query string or form body: `catalog/views.py` (`catalog_resolve`, `_catalog_resolve_post`, `document`) and `documents/views/catalog_admin.py` (`profile_id`, `alias_id`, `config_id`). URL-routed `<int:pk>` parameters are already safe.

## Risks / Trade-offs

- [n8n internal REST endpoints (`/rest/owner/setup`, `/rest/login`) are not a public API and may change on upgrade] → n8n is pinned (`1.85.4`); the script fails loudly rather than silently, and the upgrade checklist in `docs/n8n.md` names the script to re-test.
- [Webhook header-auth rejects with 403 instead of the spec's 401] → spec updated to "401 or 403"; the app treats any non-2xx as a failed dispatch already.
- [Ownership migration misses objects outside schema `public` or of an unhandled kind] → the script ends by listing any object in the three databases still owned by the bootstrap superuser and exits non-zero if any remain; tested against a restored backup before running on production.
- [Removing `env_file` from Paperless drops operator-set `PAPERLESS_*` variables] → `deploy.sh` hook warns when `.env` contains `PAPERLESS_*` keys not in the explicit list and points to `paperless.env`.
- [Reverse-proxy operators lose forwarded client IPs until they add the bridge gateway to `APP_TRUSTED_PROXIES`] → documented; ACL fails closed (403) rather than open.
- [Escaped cells show a visible leading `'` for legitimate values such as a score `-`] → accepted; data integrity beats cosmetics, and the original value is still in the app.
- [Placeholder tokens in an existing `.env` stop the app after upgrade] → intended; the error names the variable and `deploy.sh` regenerates placeholders.

## Migration Plan

1. **Immediate mitigation on the live host (before code lands)**: recreate n8n from the current compose so it binds loopback (`docker compose up -d --no-deps n8n`), then claim the owner in the UI over an SSH tunnel. This is an operator action documented in `docs/security.md`; it needs no code.
2. Ship code + compose + scripts. On the next `deploy.sh` run, in order: generate missing role passwords and owner credentials in `.env`; start `db`; `scripts/migrate_db_roles.sh`; start remaining services (app now listens on 8000 and 8001); `provision_paperless_webhook` retargets Paperless to port 8001; `scripts/n8n_credentials.sh`; re-import changed workflows and activate; `scripts/n8n_owner_setup.sh`.
3. Verify: `scripts/smoke.sh` passes; `curl http://<host>:8080/internal/healthz` returns 404; `docker compose exec n8n env` shows no `DJANGO_*`; `psql` as each role cannot connect to the other databases.
4. **Rollback**: revert the compose/code. Superuser credentials in `DB_USER`/`DB_PASSWORD` still work for every database because a superuser bypasses ownership, so no database rollback is needed. Re-import the previous workflow JSON (still reads `$env`) only if n8n's env is restored as well.
