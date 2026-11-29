# Design: Prevent Smoke Test Contamination and Sanitize Learned Profiles

## Context

See `proposal.md` for background and motivation. Currently, `deploy.sh` invokes `scripts/smoke.sh` after compose startup unless `SKIP_SMOKE=1`. When executed, `smoke.sh` uploads fixtures and runs a bulk approval query: `Document.objects.filter(processing_state="pending_review")`. This invokes `approve_certificate()` which immediately calls `_run_learning()` -> `learn_format_profile()` and `learn_from_certificate()`.

## Goals / Non-Goals

**Goals:**
- Make `deploy.sh` safe, fast, and idempotent: check service readiness (`/readyz`) and liveness (`/healthz`) without writing or approving mock data.
- Limit `scripts/smoke.sh` approval strictly to the document IDs it created in that run.
- Add an explicit `skip_learning` parameter to `approve_certificate(cert, actor=None, *, skip_learning=False)` so automated tests or smoke scripts never corrupt catalog knowledge.
- Implement cleanup in `smoke.sh` to remove its smoke documents, generated report jobs, and artifacts upon completion.
- Provide a management command `python manage.py purge_smoke_fixtures` that purges synthetic smoke documents and triggers `rebuild_format_profiles` for affected entities.

**Non-Goals:**
- Eliminating smoke testing entirely: `smoke.sh` remains available as an opt-in standalone verification tool or via `RUN_SMOKE=1 ./deploy.sh`.
- Altering the core anchor scoring algorithm in `format_profile.py`.

## Decisions

### 1. `deploy.sh`: Opt-in smoke test (`RUN_SMOKE=1`) instead of opt-out (`SKIP_SMOKE=1`)
- **Decision**: Invert the default in `deploy.sh`. Production deployments should only wait for `/readyz` (which verifies Postgres connection) and verify running containers. Smoke tests require `RUN_SMOKE=1`.
- **Rationale**: Production deploys should never risk data pollution or delay startup by running AI extraction models on test files.

### 2. `approve_certificate`: Add `skip_learning: bool = False`
- **Decision**: Allow callers to specify `skip_learning=True` in `approve_certificate()`. When `True`, `_run_learning()` is skipped.
- **Rationale**: Simple, zero-cost, backward-compatible, and avoids leaking mock anchors or aliases.

### 3. Track uploaded document IDs in `smoke.sh`
- **Decision**: Instead of querying all `pending_review` documents, `smoke.sh` captures the document IDs created during upload (via the response or distinct tracking query) and approves ONLY those specific IDs using `skip_learning=True`.
- **Rationale**: Prevents accidental approval of real user certificates that might be in `pending_review` during an administrator's smoke run.

### 4. Self-cleaning `smoke.sh`
- **Decision**: Add a cleanup trap / step at the end of `smoke.sh` that deletes the smoke `Document` instances (and corresponding Paperless documents if applicable) and the generated `ReportJob`.
- **Rationale**: Leaves the database in a clean state after smoke testing.

### 5. `purge_smoke_fixtures` Management Command
- **Decision**: Implement `python manage.py purge_smoke_fixtures [--dry-run] [--rebuild-profiles]` in `documents/management/commands/purge_smoke_fixtures.py`.
  - Searches for documents matching known smoke fixture markers: `certificate_code="CERT-2024-001"`, `student_name="Ada Lovelace"`, or uploaded filename in `("text-certificate.pdf", "scanned-certificate.pdf", "certificate.png")`.
  - Deletes matching certificates and documents.
  - When `--rebuild-profiles` is supplied, recalculates `FormatProfile` for affected entities (e.g., Cambridge English) using only remaining valid approved certificates.
- **Rationale**: Restores integrity to existing environments already contaminated by prior deploy smoke runs.

## Risks / Trade-offs

- **[Risk]** Existing production databases already have corrupted format profiles.
  → **Mitigation**: The `purge_smoke_fixtures --rebuild-profiles` command gives operators an immediate, safe remediation path.
- **[Risk]** Operators expect smoke tests on deployment.
  → **Mitigation**: Operators can still run `./scripts/smoke.sh` manually or set `RUN_SMOKE=1 ./deploy.sh`.
