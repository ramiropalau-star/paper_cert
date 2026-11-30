# Tasks

## 1. Environment file handling

- [ ] 1.1 Replace `set_env` in `deploy.sh` with a `python3`-backed `env_set KEY` that reads the value from stdin and rewrites or appends the line literally (D10). Verify with a test in `tests/test_ops.py` that sources the extracted helper and round-trips values containing `|`, `&`, `/`, `\` and `=`.
- [ ] 1.2 Add `env_merge_missing` that appends keys present in `.env.example` but absent from `.env` (generated values for `*_SECRET_KEY`, `*_PASSWORD`, `*_TOKEN`, `N8N_ENCRYPTION_KEY`), never touching existing keys, and call it on every deploy. Verify with a test: an `.env` missing `N8N_BIND_ADDR`, `N8N_PROTOCOL`, `APP_REQUEST_MAX_BYTES` gains them and pre-existing values are byte-identical.
- [ ] 1.3 Generate `PAPERLESS_URL` / `PAPERLESS_CSRF_TRUSTED_ORIGINS` as `http://localhost:9090` and leave `APP_PAPERLESS_UI_URL` empty unless `DEPLOY_PAPERLESS_UI_URL` is set (D1). Verify by grepping the generated `.env` in a helper test.

## 2. Paperless token in-network

- [ ] 2.1 Rewrite `regen_paperless_token` to run `docker compose exec -T paperless python3 -` posting to `http://127.0.0.1:8000/api/token/` with credentials from the container environment, writing the token via `env_set` (D1). Verify with a test that the function body no longer references `localhost:9090` and passes no password on the command line.
- [ ] 2.2 Make both the first-deploy and the 401 recovery path `die` with the HTTP status when token generation fails. Verify manually: with a wrong `PAPERLESS_ADMIN_PASSWORD`, `./deploy.sh` exits non-zero with the token error.

## 3. Build and code revision

- [ ] 3.1 In `compose.yaml`, give `app` `image: paperless-certs-app:local` plus `build:`, and make `watcher` reference only that image; add build arg/`ENV APP_CODE_REVISION` to `docker/app.Dockerfile` (D2). Verify with a `tests/test_ops.py` assertion that only one service builds `docker/app.Dockerfile` and all app-image services share the image name.
- [ ] 3.2 Replace `docker compose build app` with `docker compose build` passing `APP_CODE_REVISION=$(git rev-parse --short HEAD || echo unknown)`. Verify with `docker compose build --dry-run` (or `config`) listing `app` and `ocr`.
- [ ] 3.3 After full `up -d`, run `manage.py migrate --check` and compare `APP_CODE_REVISION` in `app`, `watcher`, `pipeline` with the checkout; `die` on mismatch. Verify on the live host: deploy upgrades the stack, and `docker compose exec app ls documents/views/` shows the package layout.
- [ ] 3.4 Rewrite the "Updates" section of `docs/operations.md` to `git pull && ./deploy.sh` with the manual equivalent including `docker compose build` and migrations, and a "take a backup first" step. Verify the documented commands run as written.

## 4. Deploy fails closed

- [ ] 4.1 Add `wait_healthy <timeout> [services...]` using `docker compose ps --format json`, printing failing services with their last health log, and use it for the Paperless wait, full-stack wait, and n8n wait (D3). Verify with a test that stubs `docker` with a fake script returning an unhealthy service and asserts non-zero exit and the service name in stderr.
- [ ] 4.2 Final verification: `/readyz` must return 200 within a retry window, webhook 404 and failed Paperless webhook provisioning `die`; `RUN_SMOKE=1` failure exits non-zero; banner printed last. Verify with a test asserting `deploy.sh` checks `/readyz` and that no `|| warn` follows the smoke call.
- [ ] 4.3 Fix the deploy options table in `docs/operations.md` (random `DEPLOY_ADMIN_PASSWORD`, `RUN_SMOKE=1` opt-in, `DEPLOY_PAPERLESS_UI_URL`, `OLLAMA_MEM_LIMIT`). Verify with a test that every `${VAR:-` deploy option in the `deploy.sh` header appears in the docs table and `SKIP_SMOKE` does not.

## 5. Inbox watcher health and attempts

- [ ] 5.1 In `scan_inbox_once`, set `attempts` to 1 when the stored size or mtime differs from the current signature (both the oversized and normal paths). Verify with a unit test: exhausted record, file replaced, processed once → `attempts == 1`.
- [ ] 5.2 Add a startup check of the primary inbox root (exists, `R_OK|X_OK`, `iterdir()` probe) that logs path, uid, owner and mode and exits non-zero on failure (D4). Verify with a unit test using a `chmod 000` temp dir (skipped when running as root).
- [ ] 5.3 Write an atomic heartbeat file (`last_success`, `consecutive_failures`) under `APP_CACHE_DIR` after each scan; exit non-zero after `APP_INBOX_MAX_CONSECUTIVE_FAILURES` (default 30, added to settings and `.env.example`). Verify with unit tests of the loop body extracted from `watch_inbox` (success updates `last_success`; failures increment and trigger exit at the limit).
- [ ] 5.4 Add `manage.py watcher_health` (exit 0 iff `last_success` younger than `max(3 × poll, 60 s)`) and use it as the `watcher` healthcheck in `compose.yaml`. Verify with command tests for fresh, stale, and missing heartbeat, and a `test_ops.py` assertion that the healthcheck no longer reads `/proc/1/cmdline`.
- [ ] 5.5 In `deploy.sh`, `mkdir -p inbox && chmod a+rX inbox` and warn when uid 10001 cannot read it. Verify on the live host that the watcher becomes healthy after redeploy and its logs show no scan errors for 2 minutes.

## 6. Ollama model, sizing and timeout budget

- [ ] 6.1 Use `APP_OLLAMA_MODEL` for pull, GPU check, and banner; move the model pull before `app` starts; pass `APP_OLLAMA_MODEL` to `ollama` and change its healthcheck to require the model; make `app` depend on `ollama: service_started` (D5). Verify with `test_ops.py` assertions (no hardcoded model tag in `deploy.sh` pull, healthcheck references the variable) and manually with `SKIP_MODEL=1` (app reachable, ollama unhealthy).
- [ ] 6.2 Add CPU profile (`APP_OLLAMA_TIMEOUT_SECONDS=280`, `APP_OLLAMA_RETRIES=1` when absent or default) and the engine-memory preflight warning; make the Ollama memory limit `${OLLAMA_MEM_LIMIT:-8G}`. Verify with helper tests for profile application/override retention and the RAM comparison function.
- [ ] 6.3 Lower OCR defaults to `APP_OCR_TIMEOUT_SECONDS=300`, `APP_OCR_RETRIES=1` in settings and `.env.example`, and add `tests/test_timeout_budget.py` asserting the D7 invariant from settings defaults, `processing.json` node timeouts, and the `pipeline` gunicorn timeout, including the fallback-model attempt. Verify the test fails if a node timeout is lowered below its stage budget.
- [ ] 6.4 Add a deploy-time budget check against actual `.env` values that warns per violating stage. Verify with a helper test feeding a violating `.env`.
- [ ] 6.5 Document CPU profile, memory guidance, and the budget coupling in `docs/operations.md` next to "Extraction model selection". Verify the documented variable names exist in `.env.example`.

## 7. Pipeline service isolation

- [ ] 7.1 Add the `pipeline` service in `compose.yaml` (shared image, internal network only, gunicorn with `APP_PIPELINE_WORKERS`/`APP_PIPELINE_WORKER_TIMEOUT`, 1.5 G limit, `/readyz` healthcheck), move the `app` gunicorn command into compose as gthread with `APP_WEB_WORKERS`/`APP_WEB_THREADS`/120 s timeout, and add the variables to `.env.example` (D6). Verify with `test_ops.py` (pipeline has no `ports`, expected services updated) and `docker compose config -q`.
- [ ] 7.2 Point n8n `APP_INTERNAL_URL` at `http://pipeline:8000` and add `pipeline` to `DJANGO_ALLOWED_HOSTS` generation and merge. Verify with a test asserting the n8n environment value.
- [ ] 7.3 Verify on the live host: with two documents in OCR/extraction concurrently, `curl -w '%{time_total}' /readyz` and the review list stay under 1 s.

## 8. Bulk retry of transient errors

- [ ] 8.1 Export a `TRANSIENT_ERROR_PREFIXES` tuple next to the Ollama/OCR/Paperless client errors covering their timeout and connection-error messages. Verify with a unit test that each client's timeout error message matches a prefix.
- [ ] 8.2 Add `manage.py retry_transient_errors` (dry run default; `--apply`, `--limit` default 10, `--older-than`, `--document`) calling `reprocess_document` (D8). Verify with command tests: dry run changes nothing, apply respects the limit, non-transient errors excluded, no duplicate certificate.
- [ ] 8.3 Document the command in `docs/operations.md` "Routine checks" with the CPU-host caveat. Verify the documented invocation runs.

## 9. Idempotent n8n import

- [ ] 9.1 Add stable `id` fields to `n8n/workflows/processing.json` and `report.json`. Verify with a `test_ops.py` assertion that both have distinct non-empty ids.
- [ ] 9.2 Replace the zero-workflows guard with always-import: resolve an existing id by name (adopt it in a temp copy), warn on multiple matches, import, and activate only those ids (D9). Verify by running `./deploy.sh` twice on the live host and checking `n8n list:workflow` shows exactly two workflows.

## 10. Backup, restore and drill

- [ ] 10.1 Change `scripts/backup.sh` to write `globals.sql.gz`, one `pg_dump -Fc` per database, `env.backup` (mode 600), and `manifest.json` (revision, databases, volumes, app row counts, Paperless document count, n8n workflow count, SHA-256 per file); create the backup dir with mode 700 (D11). Verify by running it on the live host and checking the manifest checksums with `sha256sum -c`-equivalent.
- [ ] 10.2 Add `scripts/restore.sh <dir> --yes [--restore-env]`: checksum verification before any change, `down`, recreate `postgres-data` and archived volumes, globals with `ON_ERROR_STOP=1` and bootstrap-role filter, `pg_restore --clean --if-exists --exit-on-error --single-transaction` per DB, volume restore, `.env` handling, `wait_healthy` and `/readyz`; legacy `db.sql.gz` supported. Verify with pytest tests for argument parsing, refusal without `--yes`, and checksum-mismatch refusal (docker stubbed).
- [ ] 10.3 Add `scripts/restore_drill.sh <dir>` restoring into `COMPOSE_PROJECT_NAME=paperless-certs-drill` without published ports, comparing against the manifest, and tearing down with `down -v`. Verify by running it against the 10.1 backup on the live host while production stays up (production `docker compose ps` unchanged).
- [ ] 10.4 Replace the "Restore" section of `docs/operations.md` with the scripts, the legacy path, `.env`/encryption-key guidance, and a quarterly drill schedule. Verify the documented commands match the scripts' usage output.

## 11. CI

- [ ] 11.1 Add `.github/workflows/ci.yml` with jobs `lint` (ruff check/format), `test` (`DB_ENGINE=sqlite pytest -n auto`), `ocr-service` (`docker build --target test ocr-service` and run), `shell` (`shellcheck deploy.sh scripts/*.sh`), `compose` (`docker compose config -q` for base and GPU overlay with `.env.example`) (D12). Verify locally with `actionlint` if available and by running each job command.
- [ ] 11.2 Fix existing shellcheck findings in `deploy.sh` and `scripts/*.sh`. Verify `shellcheck deploy.sh scripts/*.sh` exits 0.

## 12. Integration verification

- [ ] 12.1 On a clean clone with no `.env` (or a disposable VM), run `./deploy.sh`; verify exit 0, all services healthy, `/readyz` 200, two n8n workflows, and the watcher heartbeat fresh.
- [ ] 12.2 On the live host, take a backup, run `./deploy.sh`, then `manage.py retry_transient_errors --apply`; verify the previously timed-out documents leave `error` or fail again with a visible reason, and run `pytest -q` and `ruff check .` green.
