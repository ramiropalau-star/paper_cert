# code-health Specification Delta

## Requirements

### Requirement: Continuous integration enforces quality gates

The repository SHALL document all settings environment variables in `.env.example` and pass `ruff check` with zero warnings.

#### Scenario: All settings are documented in .env.example
- **WHEN** `test_env_example_covers_every_settings_variable` executes
- **THEN** every setting referenced in `config/settings.py` is present in `.env.example`
- **AND** the test passes without assertions errors

#### Scenario: Codebase passes linter clean
- **WHEN** `ruff check .` runs
- **THEN** it completes with zero errors and zero warnings
