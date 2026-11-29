# Proposal: Prevent Smoke Test Contamination and Sanitize Learned Profiles

## Why

During deployments, `deploy.sh` automatically executes `scripts/smoke.sh`, which uploads synthetic fixtures ("Ada Lovelace", "Cambridge English", "B2 First") to the live database and indiscriminately approves all pending documents via `approve_certificate()`.

This creates critical production risks:
1. **Model / Format profile contamination**: Approved test fixtures trigger `learn_format_profile()` and `learn_from_certificate()`, corrupting legitimate issuer format profiles (e.g. Cambridge English) with primitive text-line anchors.
2. **Accidental auto-approval of real user documents**: `smoke.sh` runs `Document.objects.filter(processing_state="pending_review")` and approves everything, potentially approving real pending user uploads without review.
3. **Database pollution**: Test documents permanently pollute production listings, search, and reports.

## What Changes

- **Modify `deploy.sh`**: Disable end-to-end smoke testing by default during deployment. Post-deploy checks should only verify service readiness (`/readyz`) and health (`/healthz`). Running the end-to-end smoke test requires an explicit flag (`RUN_SMOKE=1`), defaulting to disabled.
- **Isolate `scripts/smoke.sh`**:
  - Filter approval strictly by the specific fixture document IDs uploaded by the smoke run, never approving existing user documents in `pending_review`.
  - Add an automated cleanup phase in `smoke.sh` that purges the uploaded smoke documents and their Paperless files upon test completion.
  - Disable learning during smoke test approvals or use a dedicated test entity (`Smoke Test Mock Entity`) so genuine catalog entities and format profiles are never mutated.
- **Provide a sanitation command (`manage.py purge_smoke_fixtures`)**:
  - Delete existing synthetic smoke documents ("Ada Lovelace", code "CERT-2024-001", etc.) and their associated review events.
  - Recalculate/reset affected `FormatProfile` records for entities polluted by synthetic smoke anchors.

## Capabilities

### Modified Capabilities
- `platform-operations`: Deployments must verify stack readiness without injecting or approving synthetic business data by default. Smoke tests must run safely without approving user documents or leaving uncleaned data.
- `certificate-format-profiles`: Format profiles must not learn from synthetic test fixtures or unverified test runs.

## Impact

- `deploy.sh`: Fast, clean deploys without unintended side effects or minutes spent waiting on Ollama smoke tests.
- `scripts/smoke.sh`: Scoped strictly to its own uploaded documents with automatic cleanup and learning bypass.
- `documents/management/commands/purge_smoke_fixtures.py`: New management command to clean up past contamination.
- `documents/services/review.py` / `documents/services/format_profile.py`: Guard rails to prevent test documents from updating production profiles.
