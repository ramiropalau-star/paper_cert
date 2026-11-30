## MODIFIED Requirements

### Requirement: Continuous integration enforces quality gates

The repository SHALL define a CI workflow that runs the linter, the formatter check, and the test suite on every push and pull request, and SHALL fail when any of them fails. The workflow definition SHALL be committed in the repository. It SHALL also run the OCR service's own test suite, a static check of every shell script used for deployment and operations, and a validation of the Compose configuration including the GPU overlay.

#### Scenario: CI runs on push and pull request
- **WHEN** a commit is pushed or a pull request is opened
- **THEN** the CI workflow runs `ruff check`, `ruff format --check`, and `pytest`
- **AND** the check fails if any step fails

#### Scenario: All settings are documented in .env.example
- **WHEN** `test_env_example_covers_every_settings_variable` executes
- **THEN** every setting referenced in `config/settings.py` is present in `.env.example`
- **AND** the test passes without assertion errors

#### Scenario: OCR service tests run in CI
- **WHEN** the CI workflow runs
- **THEN** the OCR service test suite runs in its own build environment
- **AND** a failing OCR test fails the workflow

#### Scenario: Shell scripts are statically checked
- **WHEN** the CI workflow runs
- **THEN** `deploy.sh` and every script under `scripts/` pass a shell static analyzer
- **AND** a new finding fails the workflow

#### Scenario: Compose configuration is validated
- **WHEN** the CI workflow runs with the example environment file
- **THEN** the base Compose file and the GPU overlay both validate without errors
