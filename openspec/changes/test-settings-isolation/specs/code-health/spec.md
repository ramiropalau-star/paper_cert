# Spec Delta

## ADDED Requirements

### Requirement: Tests must not leak settings mutations

Tests SHALL NOT mutate nested settings structures (such as the `APP` dict) in place without restoration. Any override of a nested settings value SHALL use a mechanism that restores the original value when the test ends, so later tests in the same process observe unmodified settings.

#### Scenario: Overriding a nested settings value is restored

- **WHEN** a test overrides a value inside a nested settings structure such as `settings.APP`
- **THEN** the override is applied through a restoring mechanism (e.g., `monkeypatch.setitem` or equivalent)
- **AND** subsequent tests observe the original value

#### Scenario: Full suite runs green after an override test

- **WHEN** a test that overrides `upload_max_bytes` or another `APP` setting runs before unrelated intake, sync, or validation tests
- **THEN** those tests still pass with default settings

### Requirement: Direct in-place settings mutation in tests is rejected

The repository SHALL enforce, via lint or CI check, that test files do not assign directly into nested settings structures (e.g., `settings.APP["key"] = value`), directing authors to the restoring mechanism instead.

#### Scenario: Lint flags in-place settings mutation

- **WHEN** a test file contains a direct item assignment into a nested settings dict
- **THEN** the quality gate fails with a diagnostic pointing at the mutation
