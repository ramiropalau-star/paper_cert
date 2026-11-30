# Tasks

## 0. Immediate mitigation (operator, before code lands)

- [ ] 0.1 On the live host, recreate n8n from the current compose (`docker compose up -d --no-deps n8n`) and confirm with `docker port $(docker compose ps -q n8n)` that 5678 is bound to `127.0.0.1` only.
- [ ] 0.2 Claim the n8n owner over an SSH tunnel with a strong password stored in `.env` as `N8N_OWNER_EMAIL`/`N8N_OWNER_PASSWORD`; verify with `docker compose exec db psql -U "$DB_USER" -d n8n -c "select email, password is not null from \"user\" where role = 'global:owner'"` that the owner row has an email and a password.

## 1. Forwarded headers and network ACL (D6)

- [ ] 1.1 Add `ForwardedHeadersMiddleware` to `core/middleware.py` (first in `MIDDLEWARE`) that strips `X-Forwarded-For/Proto/Host` and `Forwarded` from untrusted peers and sets `request.client_ip`; verify with a test that a direct client sending `X-Forwarded-Proto: https` gets `request.is_secure() is False`, and a trusted peer gets `True`.
- [ ] 1.2 Replace the left-most `X-Forwarded-For` parsing with the right-to-left walk that skips trusted proxies; make `AllowedNetworksMiddleware` use `request.client_ip`; verify with new tests in `tests/test_network_acl.py`: client-prepended allowed IP behind an appending trusted proxy → 403, chained trusted proxies skipped, unparsable selected entry → 403, existing tests still pass.
- [ ] 1.3 Document in `docs/security.md` and `docs/configuration.md` that a host reverse proxy reaching the published port appears as the Docker bridge gateway and must be listed in `APP_TRUSTED_PROXIES`; verify `tests/test_ops.py::test_env_example_covers_every_settings_variable` still passes.

## 2. Service-token startup guard (D5)

- [ ] 2.1 Add `_service_token_problem()` and `validate_startup_security()` to `core/startup.py` covering `DJANGO_SECRET_KEY`, `APP_INTERNAL_API_TOKEN`, `APP_N8N_WEBHOOK_TOKEN`; call it from `config/wsgi.py` and `config/asgi.py`; verify with `tests/test_startup.py` cases for empty, `change-me-*`, short, strong, and `DEBUG=true` values, asserting the error names the variable and omits the value.
- [ ] 2.2 Register system checks `core.E002`/`core.E003` for the two tokens; verify with tests that `manage.py check` reports them with `DEBUG=false` and is clean with strong tokens.
- [ ] 2.3 Update the token rows in `docs/configuration.md` and the production checklist in `docs/security.md` to state the minimum length and fail-fast behavior.

## 3. Internal listener for `/internal/*` (D4)

- [ ] 3.1 Add `APP_INTERNAL_PORT` to `config/settings.py` (default empty) and `.env.example`; add `InternalListenerMiddleware` that reads the local port from `request.META["gunicorn.socket"]`; verify with tests in `tests/test_internal_api.py` using a fake socket: `/internal/healthz` on port 8000 → 404 even with a valid token, on 8001 → 200, `/documents/` on 8001 → 404, `/healthz` on 8001 → 200, missing socket with the setting enabled → 404 for `/internal/*`, setting empty → current behavior.
- [ ] 3.2 Add the second gunicorn bind (`--bind 0.0.0.0:8001`) in `docker/app.Dockerfile` and `APP_INTERNAL_PORT: "8001"` to the `app` service in `compose.yaml` without publishing 8001; verify with a `tests/test_ops.py` check that 8001 never appears in any `ports:` mapping and that the Dockerfile binds both ports.
- [ ] 3.3 Change the default `APP_PAPERLESS_WEBHOOK_TARGET` to `http://app:8001/internal/paperless/webhook/` and make `provision_paperless_webhook` update an existing workflow whose target differs; verify with a command test that an existing workflow pointing to port 8000 is patched and a matching one is left untouched.
- [ ] 3.4 Update `docs/operations.md`, `docs/n8n.md`, and `scripts/smoke.sh`/`scripts/health.sh` so internal calls use `docker compose exec app ... http://127.0.0.1:8001/internal/...` instead of the published port; verify by running `bash -n` on the scripts and grepping docs for `localhost:8080/internal`.

## 4. n8n credentials, minimal environment, and workflow migration (D2)

- [ ] 4.1 Rewrite `n8n/workflows/processing.json` and `report.json`: Webhook nodes use `headerAuth` with credential id `paper-cert-webhook-token`; remove the `Token válido` IF and `Respond unauthorized` nodes; HTTP Request nodes use `httpHeaderAuth` credential `paper-cert-internal-token` and literal `http://app:8001/internal/...` URLs; verify with an extended `tests/test_ops.py::test_n8n_workflows_are_valid_json_with_stages` that no node parameter contains `$env` and every HTTP/Webhook node references the expected credential id.
- [ ] 4.2 Add `scripts/n8n_credentials.sh` that builds a temporary credentials JSON from `.env`, imports it with `n8n import:credentials`, and removes the file from host and container via `trap`; verify with a `tests/test_ops.py` test that runs the JSON-building function against a sample `.env` and asserts both credential ids/headers, and that the script never passes token values as command arguments (`grep` the script for `echo`/argv use).
- [ ] 4.3 Replace `env_file: .env` on `n8n` in `compose.yaml` with the explicit environment from D2 (including `N8N_BLOCK_ENV_ACCESS_IN_NODE: "true"`, `N8N_DIAGNOSTICS_ENABLED: "false"`, `N8N_PUBLIC_API_DISABLED: "true"`, `NODES_EXCLUDE`), dropping `APP_INTERNAL_API_TOKEN`, `APP_N8N_WEBHOOK_TOKEN`, and `APP_INTERNAL_URL`; verify with a `tests/test_ops.py` test that parses compose and asserts n8n has no `env_file`, has the block flag, and no `DJANGO_*`/`DB_PASSWORD` keys.
- [ ] 4.4 Hook `scripts/n8n_credentials.sh` into `deploy.sh` before workflow import and re-import workflows when their content hash differs from the last imported hash (stored under `.deploy/`); verify on a staging stack that a rotated `APP_N8N_WEBHOOK_TOKEN` rejects the old token and accepts the new one (coordinate the `deploy.sh` edit with `harden-deployment-operations`).
- [ ] 4.5 Update `docs/n8n.md` (credentials instead of `$env`, disabled nodes, upgrade checklist) and verify the documented import commands match the script.

## 5. n8n owner claim (D1)

- [ ] 5.1 Add `scripts/n8n_owner_setup.sh`: generate `N8N_OWNER_EMAIL`/`N8N_OWNER_PASSWORD` into `.env` if missing (≥ 24 chars, uppercase + digit guaranteed, mode `600`), pass the payload to `docker compose exec -T n8n node -e` via stdin, claim when `showSetupOnFirstLoad` is true, otherwise verify login and exit non-zero with the recovery hint on failure; verify with a `tests/test_ops.py` test for the password-generation function (length, character classes) and `bash -n`.
- [ ] 5.2 Call the script from `deploy.sh` after n8n is healthy and add the owner email (not password) to the final summary; verify on a fresh staging stack that `GET /rest/settings` reports `showSetupOnFirstLoad: false` after deploy and that a rerun is a no-op.
- [ ] 5.3 Verify the foreign-owner path on staging: claim the owner manually with other credentials, rerun the script, and confirm it exits non-zero with the documented message; document the recovery (`n8n user-management:reset`, rerun) in `docs/security.md`.

## 6. Paperless minimal environment (D2)

- [ ] 6.1 Replace `env_file: .env` on `paperless` with the explicit keys plus `PAPERLESS_CSRF_TRUSTED_ORIGINS` and an optional `paperless.env` (`required: false`); add `paperless.env` to `.gitignore`; verify with a `tests/test_ops.py` compose assertion that Paperless has no `.env` env_file and no `DJANGO_*`/`APP_*`/`N8N_*` keys.
- [ ] 6.2 Add a `deploy.sh` warning when `.env` contains `PAPERLESS_*` keys not passed to Paperless, pointing to `paperless.env`; verify with a test sourcing the function against a sample `.env`; document `paperless.env` and the Compose ≥ 2.24 requirement in `docs/operations.md`.

## 7. Per-service database roles (D3)

- [ ] 7.1 Add `APP_DB_USER/PASSWORD`, `PAPERLESS_DB_USER/PASSWORD`, `N8N_DB_USER/PASSWORD` to `.env.example` and make `deploy.sh` generate missing passwords; verify `test_env_example_covers_every_settings_variable` and a test of the generation function.
- [ ] 7.2 Add `docker/initdb/02-roles.sh` (create non-superuser roles, transfer database ownership, revoke `CONNECT` from `PUBLIC`) and pass the role variables to the `db` service; verify on a fresh volume that `\du` shows the roles without `Superuser`/`Create DB`/`Create role` and that `psql -U paperless_ngx -d paperless_certs` is refused.
- [ ] 7.3 Point `app`/`watcher` (`DB_USER`/`DB_PASSWORD` overrides), Paperless (`PAPERLESS_DBUSER/DBPASS`), and n8n (`DB_POSTGRESDB_USER/PASSWORD`) at their roles in `compose.yaml`; verify with a `tests/test_ops.py` assertion that no service except `db` references `${DB_PASSWORD}` and none hardcodes the `paperless` DB user.
- [ ] 7.4 Add idempotent `scripts/migrate_db_roles.sh` (role create/password reset, `ALTER DATABASE OWNER`, per-object `ALTER ... OWNER` `DO` block, leftover-object report with non-zero exit) and hook it into `deploy.sh` after `db` is healthy; verify by restoring a production backup into a throwaway stack, running the script twice (second run is a no-op), and running `scripts/smoke.sh` successfully.
- [ ] 7.5 Document the roles, the superuser's remaining purpose (init, migration, `scripts/backup.sh`), and the rollback in `docs/operations.md` and `docs/security.md`.

## 8. Superuser protection (D7)

- [ ] 8.1 In `accounts/views.py::user_edit`, deny GET and POST with 403 when the target is superuser or staff and the actor is not a superuser, logging `user_edit_denied`; verify with new tests in `accounts/tests/test_users.py`: group admin cannot reset a superuser password, deactivate a superuser, change a superuser's email, or open a staff user's edit page; superuser can edit another superuser; group admin can still edit a reviewer.
- [ ] 8.2 Hide the edit action for superuser/staff rows in `accounts/templates/accounts/user_list.html` for non-superusers; verify with a test asserting the edit URL for a superuser is absent from the rendered list for a group admin and present for a superuser; note the rule in `docs/administration.md`.

## 9. Excel formula neutralization (D8)

- [ ] 9.1 Add `_safe_cell()` to `reports/services.py` and apply it to every value in `_row_values`; verify with tests in `reports/tests/test_reports.py` that load the workbook with openpyxl and assert values starting with `=`, `+`, `-`, `@`, `\t`, `\r` in student name, original filename, certificate code, and reject reason are stored with a leading `'` and `data_type == "s"` across approved, pending, and rejected sheets, while ordinary strings and dates are unchanged.
- [ ] 9.2 Note the escaping behavior in `docs/reporting.md`.

## 10. OCR memory bounds (D9)

- [ ] 10.1 Read uploads in chunks with an early `Content-Length` check and the existing `file_too_large` error; verify with an `ocr-service/tests/test_contract.py` test that an oversized upload returns 413 and the reader never holds more than limit + one chunk (monkeypatched small limit).
- [ ] 10.2 Set `Image.MAX_IMAGE_PIXELS` from `OCR_MAX_IMAGE_PIXELS`, turn `DecompressionBombWarning` into `image_too_large`, check `n_frames` before decoding, and process frames one at a time; verify with tests for a large-dimension PNG (rejected without decoding) and a TIFF with more frames than the limit (rejected, frame conversion not called).
- [ ] 10.3 Compute the PDF render scale from the pixel limit and clamp the client `page_limit` to the server default; verify with tests that a large-format PDF page renders within the limit and returns text, and that `page_limit` above the default is clamped.
- [ ] 10.4 Document `OCR_MAX_IMAGE_PIXELS` and the clamping in `docs/ocr.md`.

## 11. Malformed identifiers (D10)

- [ ] 11.1 Add `core/http.py::pk_or_404()` and use it in `catalog/views.py` (`catalog_resolve`, `_catalog_resolve_post`) and `documents/views/catalog_admin.py` (`profile_id`, `alias_id`, `config_id`); verify with tests that `document=abc`, a missing `document`, and a missing/non-numeric form id return 404 instead of 500.

## 12. Integration checks

- [ ] 12.1 Run `ruff check .`, `pytest`, and the OCR service tests; verify all pass.
- [ ] 12.2 On a staging stack deployed with `deploy.sh`: `scripts/smoke.sh` passes end to end; `curl -H "X-Internal-Token: $APP_INTERNAL_API_TOKEN" http://<host>:${APP_PORT}/internal/healthz` returns 404; `docker compose exec n8n env` and `docker compose exec paperless env` show no `DJANGO_*` or `DB_PASSWORD`; an n8n expression `{{ $env.HOME }}` fails; each service role is refused on the other databases.
- [ ] 12.3 Run `openspec validate harden-platform-security --strict` and verify it passes.

## Workflow follow-up

- Archive the change after review and after the live host has been migrated (tasks 0 and 7.4 on production).
- Coordinate the `deploy.sh` hooks (tasks 4.4, 5.2, 6.2, 7.1, 7.4) with the `harden-deployment-operations` change to avoid conflicting edits.
