# Spec Delta: platform-operations

## ADDED Requirements

### Requirement: Deployment verifies health without injecting synthetic data
The deployment script SHALL verify service liveness and readiness using lightweight HTTP health checks (`/healthz` and `/readyz`) and SHALL NOT upload synthetic documents or approve certificates in production by default.

#### Scenario: Default deploy verifies readiness cleanly
- **WHEN** the operator runs `deploy.sh` without flags
- **THEN** the script verifies that all containers are running and that `/readyz` returns HTTP 200
- **AND** no synthetic test documents are uploaded to Paperless or the database
- **AND** no pending review items are approved

#### Scenario: Operator explicitly requests end-to-end smoke test
- **WHEN** the operator invokes `deploy.sh` with `RUN_SMOKE=1`
- **THEN** the end-to-end smoke script is executed
- **AND** the script warns the operator that synthetic test documents will be processed

### Requirement: Smoke test isolates approvals and purges test artifacts
When executed, the smoke test script SHALL only approve the specific document IDs uploaded during that test run, and SHALL clean up all created documents and reports upon completion.

#### Scenario: Existing pending documents are not approved by smoke test
- **WHEN** real documents are waiting in `pending_review` when `smoke.sh` runs
- **THEN** `smoke.sh` only identifies and approves the documents uploaded by its own session
- **AND** existing user documents remain untouched in `pending_review`

#### Scenario: Smoke test cleans up after successful run
- **WHEN** `smoke.sh` finishes generating and verifying the smoke report
- **THEN** the uploaded smoke documents and their generated reports are deleted from the database and storage
