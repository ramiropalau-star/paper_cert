# Proposal

## Why

The live deployment shows the operational layer is not trustworthy: a fresh `deploy.sh` cannot obtain a Paperless token (it calls a port that is no longer published), redeploys keep running stale images (the running stack still has the pre-refactor code and ~11 pending migrations), the inbox watcher has failed every scan for hours while reporting healthy, 5 of 7 documents are in `error` from CPU-bound Ollama timeouts, and the script prints "Deploy completo" regardless. Backups cannot be restored cleanly and lose `N8N_ENCRYPTION_KEY`. Every new feature lands on this foundation, so it has to be fixed before more functionality ships.

## What Changes

- `deploy.sh` obtains the Paperless API token from inside the Docker network instead of `localhost:9090`, and both the first-deploy and stale-token (401) paths fail loudly when it cannot.
- Every deploy rebuilds all locally built images (app, watcher, ocr), recreates containers whose image changed, applies migrations, and verifies the running code revision matches the checkout.
- The deploy fails (non-zero exit, list of offending services) when any service is not healthy, `/readyz` is not 200, a workflow webhook is missing, or the Paperless webhook cannot be provisioned; health-wait loops no longer time out silently.
- The inbox watcher verifies its inbox roots are readable at startup, writes a heartbeat after each successful scan, and its container healthcheck fails when the heartbeat is stale or scans keep failing. Deploy ensures the bind-mounted inbox is readable by the container user.
- Inbox attempt counting restarts when a file's content signature changes, so a replaced file gets its full retry budget.
- Ollama: the model pulled and health-checked is `APP_OLLAMA_MODEL` (not a hardcoded tag); its healthcheck fails while the configured model is missing; deploy applies a CPU timing profile when no GPU is used and warns when host memory is below the model's requirement; the Ollama memory limit is configurable.
- Request-timeout budgets across the pipeline (Ollama/OCR per-attempt timeouts × attempts, n8n node timeouts, gunicorn worker timeout) are made consistent and checked by a test.
- Long-running pipeline endpoints called by n8n run in a dedicated `pipeline` service with its own worker pool, so batch intake cannot starve the interactive UI.
- An operator command retries documents in `error` caused by transient failures (timeouts, unreachable services), bounded and dry-run by default.
- n8n workflows carry stable ids and are imported idempotently on every deploy: updated in place, never duplicated, including on instances that already hold id-less copies.
- Backups capture per-database dumps plus global roles and the `.env` file; a `scripts/restore.sh` restores into fresh database storage with stop-on-error semantics; a restore drill verifies a backup end to end. **BREAKING** for tooling that consumed `db.sql.gz` directly (legacy sets remain restorable).
- `.env` handling: values are written literally (no `sed` delimiter breakage); on upgrade, keys present in `.env.example` but missing from `.env` are appended (secrets generated); no existing value is overwritten.
- Documentation drift fixed (`DEPLOY_ADMIN_PASSWORD` default, `RUN_SMOKE` vs `SKIP_SMOKE`, update procedure with build step, restore procedure).
- A GitHub Actions CI workflow runs ruff, pytest (SQLite), the OCR service test stage in Docker, shellcheck on shell scripts, and `docker compose config` validation.

## Capabilities

### New Capabilities

### Modified Capabilities

- `platform-operations`: deploy obtains the Paperless token in-network, rebuilds all images and verifies code revision, fails on unhealthy services/readiness; idempotent n8n workflow import; Ollama model/sizing/health; consistent timeout budget; pipeline work isolated from UI workers; `.env` upgrade and literal writes; documentation of update/restore.
- `backup-recovery`: backup set includes per-database dumps, roles, and the environment file; restore is scripted, stops on the first error, and is verified by a repeatable drill.
- `document-ingestion`: watcher health reflects real scan success; inbox readability verified; attempt budget resets when a file changes.
- `pipeline-reliability`: bulk, bounded retry of documents that failed for transient reasons.
- `code-health`: CI workflow exists in the repository and additionally covers the OCR service tests, shell scripts, and Compose configuration.

## Impact

- `deploy.sh`, `compose.yaml`, `compose.gpu.yaml`, `docker/app.Dockerfile`, `.env.example`
- `scripts/backup.sh`, new `scripts/restore.sh`, new `scripts/restore_drill.sh`, `scripts/health.sh`
- `documents/services/inbox.py`, `documents/management/commands/watch_inbox.py`, new retry command under `documents/management/commands/`
- `n8n/workflows/processing.json`, `n8n/workflows/report.json` (stable ids, `APP_INTERNAL_URL` target)
- `docs/operations.md`
- New `.github/workflows/ci.yml`; `tests/test_ops.py` and new ops/script tests
- Live stack: first deploy after this change rebuilds images and applies pending migrations; operators must take a backup first.
- Coordination: `harden-platform-security` may split database users; the roles dump and restore script must cover whatever roles exist. Internal-token and n8n env-exposure changes belong to that change.
