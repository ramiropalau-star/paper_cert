# Design

## Context

Motivation is in proposal.md. Current state that shapes the approach:

- `deploy.sh` `regen_paperless_token` POSTs to `http://localhost:9090/api/token/` (deploy.sh:53-57), but `compose.yaml:72-77` keeps the Paperless `9090` mapping commented out. A fresh `.env` therefore dies at deploy.sh:183, and the 401 recovery loop (deploy.sh:308-313) swallows the failure. The generated `.env` still points `PAPERLESS_URL` / `APP_PAPERLESS_UI_URL` at `http://$HOST:9090` (deploy.sh:129-130).
- Only `app` is built (deploy.sh:170-171). `watcher` declares its own `build:` block (compose.yaml:171-175), so Compose tags a separate image that is never rebuilt; `ocr` is never rebuilt either. `up -d` runs without `--build`. The live containers still carry the `documents/views.py` monolith, 28 services instead of 38, and pending migrations. `docs/operations.md` "Updates" (:133+) has no build step.
- The live watcher logs `FileNotFoundError/PermissionError ... /data/inbox/processed` every 10 s: that is the *old* code, which moved files into `processed/`. Current `documents/services/inbox.py` treats the inbox as read-only, so the immediate error disappears once the image is rebuilt. The structural problems remain: `./inbox` is created by `mkdir -p` as the host user (uid 1000, 0755) while the container runs as uid 10001, and the watcher healthcheck (compose.yaml:204) only checks `/proc/1/cmdline`, so a watcher whose every scan raises is "healthy". `watch_inbox` catches every exception and loops forever.
- `scan_inbox_once` writes `attempts = record.attempts + 1` even when the signature changed (inbox.py:166, 188), so a replaced file inherits the old file's exhausted budget.
- Ollama: deploy pulls hardcoded `qwen2.5:7b-instruct` (deploy.sh:203-204) while the GPU check reads `APP_OLLAMA_MODEL` (deploy.sh:208). The live host is WSL with ~7 GB RAM and no GPU; `ollama` has an 8 G limit; 5/7 documents hit "Ollama request timed out" at 180 s × 3 attempts.
- Timeout budgets are inconsistent: OCR 660 s × 3 attempts = 1980 s vs the n8n "Acquire text" node at 700 s (3 tries) and gunicorn `--timeout 720`; Ollama 180 s × 3 = 540 s (plus optional fallback model) vs the n8n extract node at 600 s (2 tries). When n8n times out it retries while the first request is still occupying a worker.
- `docker/app.Dockerfile` runs gunicorn with 3 sync workers. `/internal/documents/<id>/text/` and `/extract/` (documents/views/internal.py:20-57) run OCR/LLM synchronously, so two or three concurrent documents occupy every worker and the UI stops responding.
- n8n workflows are imported only when the instance has zero workflows (deploy.sh:252-260); `processing.json` and `report.json` have no `id`, so a forced re-import duplicates them.
- The final verification only curls `/healthz` and its failure does not fail the script (deploy.sh:299); the health-wait loops (195-199, 279-283) fall through silently. The `platform-operations` spec already requires `/readyz`.
- Backup: `pg_dumpall` into `db.sql.gz`; `.env` is not captured (scripts/backup.sh:36). The documented restore (operations.md:112-131) runs `down` without removing `postgres-data`, then pipes the dump (no `--clean`) into `psql` without `ON_ERROR_STOP`, which yields a mixed old/new database. No restore has been verified.
- `set_env` uses `sed "s|^$1=.*|$1=$2|"`, which breaks on values containing `|`, `&` or `\`. Existing `.env` files never receive new keys (the live one lacks `N8N_BIND_ADDR`, `N8N_PROTOCOL`, `APP_REQUEST_MAX_BYTES`).
- No `.github/` directory exists although `code-health` requires CI; `pytest.ini` excludes `ocr-service`, whose Dockerfile already has a `test` stage.

## Goals / Non-Goals

**Goals:**
- `deploy.sh` is safe to re-run on any existing install and its exit code is the truth about the stack.
- Health signals reflect whether each service is doing its job, not merely whether its process exists.
- A backup taken today can be restored on a clean host, and that claim is exercised by a drill.

**Non-Goals:**
- Security hardening (n8n env exposure, internal token, XFF, DB user split, admin privilege) — owned by `harden-platform-security`.
- Replacing n8n orchestration with a job queue (Celery/RQ). The `pipeline` service isolation is enough for the current volume.
- Choosing a different default extraction model; the November 2026 evaluation in operations.md stands.
- Kubernetes, multi-host, or off-host backup shipping.

## Decisions

### D1: Paperless token fetched inside the Paperless container

`regen_paperless_token` runs `docker compose exec -T paperless python3 -` with a short script that reads `PAPERLESS_ADMIN_USER` / `PAPERLESS_ADMIN_PASSWORD` from the container environment (already injected via `env_file`), POSTs JSON to `http://127.0.0.1:8000/api/token/` with `urllib`, and prints the token. The password never appears on a command line and needs no shell quoting. The token is written to `.env` via the literal writer (D10). Failure in either the first-deploy or the 401 path calls `die` with the HTTP status.

Alternatives: `drf_create_token` management command (depends on Paperless internals and bypasses the password check that proves `.env` matches Paperless); `docker compose run --no-deps app` (slower, needs app image first); re-publishing port 9090 (contradicts the exposure requirement).

`PAPERLESS_URL` and `PAPERLESS_CSRF_TRUSTED_ORIGINS` are generated as `http://localhost:9090` (the documented SSH-tunnel / loopback publish address) and `APP_PAPERLESS_UI_URL` is left empty unless `DEPLOY_PAPERLESS_UI_URL` is provided, so the UI never renders a dead link.

### D2: One shared app image, full rebuild, revision check

`app` and `watcher` (and the new `pipeline` service, D6) share `image: paperless-certs-app:local` with a single `build:` on `app`; `watcher`/`pipeline` reference only the image. Deploy runs `docker compose build --pull=false` (all buildable services, so `ocr` too) with `--build-arg APP_CODE_REVISION=$(git rev-parse --short HEAD)` (falls back to `unknown` outside git); the Dockerfile bakes it into `ENV APP_CODE_REVISION`. After `up -d`, deploy runs `manage.py migrate` in the bootstrap step, then `manage.py migrate --check` and compares `APP_CODE_REVISION` reported by each of `app`, `watcher`, `pipeline` (`exec ... printenv`) with the checkout; mismatch or pending migrations → `die`. `up -d` recreates containers automatically when their image ID changed, so no `--force-recreate` is needed.

Alternative: `up -d --build` only — builds but cannot prove which code runs; the revision check is what would have caught the live drift.

### D3: Deploy fails closed

A `wait_healthy <timeout> [services...]` helper polls `docker compose ps --format json` until every listed service is `running` and `healthy`; on timeout it prints the offending services with their last health log line and `die`s. It replaces the three silent loops. Final verification: `/readyz` on `APP_PORT` must return 200 (retry window), both n8n webhooks must answer non-404, and Paperless webhook provisioning must succeed within its retry budget — each otherwise `die`s. The banner prints only after all checks pass. `RUN_SMOKE=1` failures also exit non-zero.

### D4: Watcher heartbeat and startup check

- At startup `watch_inbox` checks each configured root: exists, is a directory, and is listable/readable (`os.access(R_OK|X_OK)` plus an `iterdir()` probe). Missing extra roots keep today's warning; an unreadable primary root logs an actionable error (path, uid, mode) and exits non-zero so the container restart loop and healthcheck show it.
- After each scan that completes without raising, the loop atomically writes a heartbeat file (`$APP_CACHE_DIR/watcher-heartbeat.json`: timestamp, consecutive failures 0). On a raising scan it increments a consecutive-failure counter and writes it to the same file without updating `last_success`.
- New `manage.py watcher_health` exits 0 only if `last_success` is younger than `max(3 × poll interval, 60 s)`; the compose healthcheck calls it. A watcher failing every scan becomes `unhealthy` within ~1 minute.
- After `APP_INBOX_MAX_CONSECUTIVE_FAILURES` (default 30) consecutive failed scans the process exits non-zero (fail fast; `restart: unless-stopped` retries with backoff and the failure is visible in `docker compose ps`).
- Deploy creates `./inbox` and makes it group/other readable and traversable (`chmod a+rX`), and warns if `stat` shows it is not readable by uid 10001. No write permission is needed because intake is read-only; staging lives under `APP_MEDIA_ROOT`.

Alternative: entrypoint `chown` as root — would require dropping `USER 10001` and changes host-file ownership; rejected.

### D5: Ollama model, sizing and health

- Deploy reads `APP_OLLAMA_MODEL` once and uses it for pull, GPU check and the banner.
- Startup order: `ollama` starts with `db/redis/paperless`; deploy pulls the model before starting `app`. `ollama` gets `APP_OLLAMA_MODEL` in its environment and its healthcheck becomes `ollama list | grep -q "^${APP_OLLAMA_MODEL}"` (prefix match on the NAME column). `app` and `pipeline` depend on `ollama: service_started` (not healthy) so the UI comes up even with `SKIP_MODEL=1`, while `health.sh` and deploy surface the missing model.
- CPU profile: when `USE_GPU=0`, deploy appends `APP_OLLAMA_TIMEOUT_SECONDS=280` and `APP_OLLAMA_RETRIES=1` only when those keys are absent from `.env` or still hold the `.env.example` defaults, logging the change. With 2 attempts that is 560 s, inside the 600 s extract node timeout (D7). Operator overrides are kept.
- RAM preflight: read `docker info --format '{{.MemTotal}}'` (the engine's VM memory on WSL/Docker Desktop). Compare with a small model table in deploy (`7b` → 6 GiB, `3b` → 3 GiB, unknown → 6 GiB) plus 4 GiB for the rest of the stack; below that, warn with the numbers and suggest more memory or `APP_OLLAMA_MODEL=qwen2.5:3b-instruct` with its known accuracy cost. Warning, not failure: the stack still works, slowly.
- `OLLAMA_MEM_LIMIT` (default `8G`) interpolated into the `ollama` memory limit; deploy warns when it exceeds engine memory.

Alternative: auto-switch to the 3B model on CPU — rejected; the documented evaluation shows 10/13 rejected extractions, i.e. silently worse output.

### D6: Dedicated `pipeline` service for internal endpoints

Add a `pipeline` service (same image, `command: gunicorn ... --workers ${APP_PIPELINE_WORKERS:-2} --timeout ${APP_PIPELINE_WORKER_TIMEOUT:-1500}`), on the internal network only, memory limit 1.5 G. n8n's `APP_INTERNAL_URL` becomes `http://pipeline:8000`. The `app` service keeps serving UI and also still routes `/internal/*` (for tests and backward compatibility) but switches to `--worker-class gthread --workers 2 --threads 4 --timeout 120`, so slow uploads do not block other users. The gunicorn command moves into `compose.yaml` so worker sizing is configurable via `.env` (`APP_WEB_WORKERS`, `APP_WEB_THREADS`).

Alternatives: one gunicorn with more sync workers (memory cost per worker, still shared pool); async task queue (new infra, out of scope). Isolating by service is the smallest change that guarantees interactive capacity.

### D7: Timeout budget invariant

Define per stage: `stage_budget = per_attempt_timeout × (retries + 1) + backoff`. Invariant: `stage_budget < n8n node timeout < pipeline gunicorn timeout`. New defaults: OCR `APP_OCR_TIMEOUT_SECONDS=300`, `APP_OCR_RETRIES=1` (≤ 600 s) under the 700 s "Acquire text" node; Ollama GPU defaults unchanged (540 s) under the 600 s extract node; the extract budget includes the fallback model attempt when `APP_EXTRACTION_FALLBACK_MODEL` is set, so its timeout is checked too. n8n node `maxTries` stays but the inner budget prevents overlapping duplicate work. A test parses `config/settings.py` defaults, `n8n/workflows/processing.json`, and the `pipeline` command in `compose.yaml`, and asserts the invariant; deploy re-checks it against the actual `.env` values and warns on violation.

### D8: Bulk retry of transient errors

`manage.py retry_transient_errors [--apply] [--older-than MIN] [--limit N] [--document ID ...]` selects `Document`s in `error` whose `error_reason` starts with one of the transient messages emitted by the service clients (Ollama/OCR/Paperless timeout and connection-error texts, exported as a constant tuple next to those exceptions). Dry run lists them; `--apply` calls the existing `reprocess_document` service (which moves the document back to `stored` and re-triggers n8n), at most `--limit` (default 10) per run to avoid recreating the overload. Not automatic: on CPU hosts automatic retry would loop on the same timeout.

Alternative: add an `error_code` column — cleaner but a migration touching `Document`, which `derived-data-consistency` is also editing; a prefix match on a central constant is sufficient and testable.

### D9: Idempotent n8n workflow import

Each workflow JSON gets a fixed `id` (`certProcessingPipeline01`, `certReportGeneration01`). Deploy always imports, never skipping on "instance has workflows". Before importing each file it lists `id|name` from `n8n list:workflow`; if a workflow with the same `name` exists, the file is rewritten (to a temp copy) with that existing id, so `import:workflow` overwrites it in place — this adopts legacy id-less imports without duplicating. Otherwise the fixed id is used. Afterwards only those ids are activated, then n8n is restarted (existing logic). If more than one workflow shares the name, deploy warns and lists the ids for manual cleanup rather than guessing.

### D10: Literal `.env` writer and upgrade merge

Replace `set_env` with a small `python3` helper (python3 is already required by deploy) invoked as `env_set KEY` with the value on stdin, which rewrites the matching line or appends it, preserving all other lines and permissions. `env_merge_missing` appends every key in `.env.example` that is missing from `.env`: secret keys (`*_SECRET_KEY`, `*_PASSWORD`, `*_TOKEN`, `N8N_ENCRYPTION_KEY`) get generated values; others get the example value. It never modifies an existing key and logs each added key. Runs on every deploy after the `.env` creation branch.

### D11: Backup format and scripted restore

- Backup: `pg_dumpall --globals-only` → `globals.sql.gz`; for each database in the cluster (excluding templates and `postgres`) `pg_dump -Fc` → `db-<name>.dump`; volumes as today; `.env` copied as `env.backup` with mode 600; `manifest.json` with timestamp, code revision, database list, volume list, per-table row counts of the application database (exact `count(*)` per table), Paperless document count, n8n workflow count, and SHA-256 per file. Backup dir created with mode 700.
- `scripts/restore.sh <backup-dir> --yes`: verifies the manifest and checksums; stops the stack (`docker compose down`, no `-v`); removes and recreates `postgres-data` and the archived volumes; starts `db` only (initdb creates empty databases); applies globals with `psql -v ON_ERROR_STOP=1` (ignoring only "role already exists" for the bootstrap superuser by pre-filtering that one statement); runs `pg_restore --clean --if-exists --exit-on-error --single-transaction -d <db>` per dump; restores volumes; restores `.env` only when absent or `--restore-env` is given (otherwise diffs and warns on `N8N_ENCRYPTION_KEY`/`DJANGO_SECRET_KEY` mismatch); then runs `./deploy.sh`-equivalent health verification (`wait_healthy`, `/readyz`). Any failure exits non-zero.
- Legacy sets (`db.sql.gz`) are accepted: restored into the fresh volume after dropping the initdb-created databases, with `ON_ERROR_STOP=1` and the bootstrap-role filter.
- `scripts/restore_drill.sh <backup-dir>` restores into an isolated Compose project (`COMPOSE_PROJECT_NAME=paperless-certs-drill`, no published ports) and checks: `migrate --check`, per-table row counts in the app DB vs values recorded in the manifest, Paperless document count via in-network API, n8n workflow count, and that a sample stored original's checksum matches. Exits non-zero on mismatch; cleans the drill project with `down -v`.

Alternative: keep `pg_dumpall` with `--clean` — emits `DROP ROLE` for the connected superuser and drops databases mid-stream; per-database custom dumps give transactional, stop-on-error restores.

### D12: CI

`.github/workflows/ci.yml` with jobs: `lint` (`ruff check`, `ruff format --check`), `test` (`DB_ENGINE=sqlite pytest -n auto`), `ocr-service` (`docker build --target test ocr-service` then run it), `shell` (`shellcheck deploy.sh scripts/*.sh`), `compose` (`cp .env.example .env && docker compose config -q` for base and GPU overlay). Restore drill is not in CI (needs real images and data) but its pure-shell helpers get `bats`-free pytest tests in `tests/test_ops.py`, matching the existing pattern of sourcing extracted functions.

## Risks / Trade-offs

- [First deploy after this change rebuilds images and applies ~11 migrations on live data] → docs require `scripts/backup.sh` before upgrading; deploy runs `migrate` before starting `app`, and `migrate --check` gates success.
- [Watcher fail-fast restarts could hide in a restart loop] → `docker compose ps` shows `restarting`/`unhealthy`, and deploy's `wait_healthy` fails; heartbeat carries the failure count for diagnosis.
- [Ollama healthcheck now unhealthy without the model] → `app` no longer depends on Ollama health, so UI stays reachable; this is the intended visibility.
- [Lower OCR timeout (300 s × 2) may fail very long scans that previously succeeded after 11 min] → per-page OCR is far below this in measurements; operators can raise both the timeout and the n8n node timeout together, and the budget test documents the coupling.
- [Name-based workflow adoption could overwrite an operator's hand-edited workflow of the same name] → that is the intended "repository is source of truth"; deploy logs the overwritten id, and backups include n8n data.
- [`pg_restore --single-transaction` on large Paperless DBs uses one long transaction] → acceptable at current scale (single host, thousands of documents).
- [Parallel change `harden-platform-security` may split DB users] → globals dump captures all roles; restore filters only the bootstrap superuser statement.

## Migration Plan

1. Operator runs `scripts/backup.sh` (old format) before pulling the change.
2. `git pull && ./deploy.sh`: merges missing `.env` keys, rebuilds all images, migrates, adopts existing n8n workflows by name, applies CPU profile if applicable, and fails loudly on any unhealthy service.
3. Run `scripts/backup.sh` (new format) and `scripts/restore_drill.sh` on the new backup; record the result in operations docs' checklist.
4. Run `manage.py retry_transient_errors` (dry run, then `--apply`) to requeue the documents currently in `error` from Ollama timeouts.
5. Rollback: `git checkout <previous>` and `./deploy.sh`; database migrations are forward-only, so rollback of schema uses `scripts/restore.sh` on the step-1 backup (legacy format supported).
