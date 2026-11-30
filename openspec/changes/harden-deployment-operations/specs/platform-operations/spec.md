## ADDED Requirements

### Requirement: Deployment fails closed on unverified services

The deployment script SHALL exit with a non-zero status and name the failing component whenever any service is not running and healthy within its wait window, `/readyz` does not return HTTP 200, an orchestration webhook is not registered, the document-store webhook cannot be provisioned, or a requested smoke test fails. It SHALL print its success summary only after every check passes.

#### Scenario: Unhealthy service fails the deploy
- **WHEN** any service is unhealthy, restarting, or still starting when its wait window expires
- **THEN** the script exits with a non-zero status
- **AND** it prints the name and last health output of each failing service
- **AND** it does not print the success summary

#### Scenario: Readiness failure fails the deploy
- **WHEN** `/readyz` does not return HTTP 200 within the verification window
- **THEN** the script exits with a non-zero status

#### Scenario: Missing workflow webhook fails the deploy
- **WHEN** an orchestration webhook endpoint answers HTTP 404 after workflows were imported and activated
- **THEN** the script exits with a non-zero status identifying the webhook

#### Scenario: Requested smoke test failure fails the deploy
- **WHEN** the operator invokes `deploy.sh` with `RUN_SMOKE=1` and the smoke test fails
- **THEN** the script exits with a non-zero status

### Requirement: Deployment obtains the document-store token in-network

The deployment script SHALL obtain the document-store API token through the internal Docker network, without requiring any administrative port to be published on the host, and SHALL fail with an explicit error when the token cannot be obtained.

#### Scenario: Fresh deploy with default exposure
- **WHEN** `deploy.sh` runs on a fresh checkout with the default Compose configuration, where the document-store UI port is not published
- **THEN** a valid API token is obtained and written to `.env`
- **AND** the application authenticates against the document store with it

#### Scenario: Stale token is regenerated or the deploy fails
- **WHEN** the stored token is rejected with HTTP 401 during deploy
- **THEN** the script obtains a new token in-network and restarts the services that use it
- **AND** if a new token cannot be obtained the script exits with a non-zero status instead of continuing

#### Scenario: Browser-facing link is not a dead address
- **WHEN** `.env` is generated and no browser-facing document-store URL is provided
- **THEN** the browser-facing document-store link is left empty so the UI hides it

### Requirement: Deployment runs the checked-out code

Every deploy SHALL rebuild every locally built image, recreate the containers whose image changed, apply pending database migrations, and verify that each application container reports the code revision of the checkout. Services built from the same Dockerfile SHALL share one image.

#### Scenario: Redeploy after a code change
- **WHEN** the operator pulls new code and runs `deploy.sh` on an existing install
- **THEN** the application, inbox watcher, pipeline worker, and OCR containers run images built from the new code
- **AND** no migration is left pending

#### Scenario: Revision mismatch fails the deploy
- **WHEN** any application container reports a code revision different from the checkout, or migrations remain pending after deploy
- **THEN** the script exits with a non-zero status naming the stale service

#### Scenario: Update procedure includes the build
- **WHEN** an operator reads the documented update procedure
- **THEN** it rebuilds images and applies migrations, or delegates to `deploy.sh`, before declaring the update complete

### Requirement: Environment file is upgraded without losing values

The deployment script SHALL write `.env` values literally regardless of special characters, and on an existing `.env` SHALL append every key present in `.env.example` but missing from `.env`, generating random values for secret keys, without modifying any existing key.

#### Scenario: Missing keys are added on upgrade
- **WHEN** an existing `.env` lacks keys introduced in `.env.example`
- **THEN** after deploy those keys are present with their example values or generated secrets
- **AND** every key that already existed keeps its previous value

#### Scenario: Special characters survive writing
- **WHEN** a value containing `|`, `&`, `/` or `\` is written to `.env`
- **THEN** the stored value is byte-for-byte identical to the input

### Requirement: Documented deployment options match the script

The operations documentation SHALL describe every deploy option with the name and default the script actually uses.

#### Scenario: Admin password default documented truthfully
- **WHEN** an operator reads the deploy options table
- **THEN** it states that the admin password is randomly generated when not provided
- **AND** the smoke-test option is documented as opt-in `RUN_SMOKE=1`

### Requirement: Orchestration workflows are imported idempotently

The deployment SHALL import the repository's orchestration workflow definitions on every run, updating existing workflows in place, and SHALL NOT create duplicate workflows, including on instances that already hold copies imported without stable identifiers.

#### Scenario: Re-running deploy does not duplicate workflows
- **WHEN** `deploy.sh` runs twice in a row
- **THEN** the orchestration instance holds exactly one workflow per repository definition
- **AND** each holds the latest definition from the repository

#### Scenario: Legacy copy is adopted
- **WHEN** the instance holds a workflow with the same name as a repository definition but a different identifier
- **THEN** that workflow is updated in place with the repository definition
- **AND** no additional workflow is created

#### Scenario: Ambiguous duplicates are reported
- **WHEN** more than one existing workflow shares a repository definition's name
- **THEN** the deploy warns and lists their identifiers for manual cleanup

### Requirement: Configured extraction model is provisioned and health-checked

The deployment SHALL pull the extraction model named by the configured model setting, and the model-serving service healthcheck SHALL report unhealthy while that model is not available. The web interface SHALL remain reachable while the model is missing.

#### Scenario: Custom model is pulled
- **WHEN** `.env` sets a non-default extraction model and the operator runs `deploy.sh`
- **THEN** that model is pulled and verified, not a hardcoded default

#### Scenario: Missing model is visible
- **WHEN** the configured model is not present in the model-serving service
- **THEN** that service reports unhealthy in the operator health view
- **AND** the web application is still reachable

### Requirement: Deployment adapts model timing to CPU-only hosts

When no GPU is used, the deployment SHALL apply a CPU timing profile for model requests (per-attempt timeout and retries) that fits within the orchestration timeout, unless the operator set those values explicitly, and SHALL warn when available engine memory is below the configured model's requirement.

#### Scenario: CPU profile applied
- **WHEN** `deploy.sh` runs without GPU and `.env` holds default model timing values
- **THEN** the CPU timing profile is written to `.env` and logged

#### Scenario: Operator override kept
- **WHEN** the operator has set non-default model timing values
- **THEN** the deploy leaves them unchanged

#### Scenario: Low memory warning
- **WHEN** the container engine's memory is below the configured model's requirement plus the rest of the stack
- **THEN** the deploy prints a warning with both figures and the documented alternatives

### Requirement: Pipeline timeout budgets are consistent

For each orchestrated pipeline stage, the worst-case in-application time (per-attempt timeout × attempts, including fallbacks) SHALL be lower than the orchestration request timeout for that stage, which SHALL be lower than the serving worker timeout.

#### Scenario: Default configuration respects the budget
- **WHEN** the default settings, workflow definitions, and service commands are evaluated
- **THEN** every stage satisfies the budget ordering

#### Scenario: Operator configuration violates the budget
- **WHEN** `.env` values make a stage's in-application budget exceed its orchestration timeout
- **THEN** the deploy prints a warning naming the stage and the values involved

### Requirement: Long-running pipeline work does not starve interactive users

Orchestrated pipeline calls that run OCR or model inference SHALL be served by a worker pool separate from the one serving interactive web requests.

#### Scenario: UI responsive during batch intake
- **WHEN** the maximum number of concurrent pipeline requests are running OCR or extraction
- **THEN** interactive pages such as login, review list, and `/readyz` still respond within normal latency
