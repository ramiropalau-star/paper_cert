## ADDED Requirements

### Requirement: Evaluation history is auditable from the command line

The system SHALL retain evaluation runs and their results with timestamp, configuration versions, code revision, golden-set version, and the actor when one is identified. Listing, inspecting, and comparing runs SHALL be available through the operator command line (`evaluate_extraction list`, `show`, `compare`); no web view is required. Starting or deleting runs SHALL require operator access to the application environment and SHALL NOT be reachable from the web interface.

#### Scenario: Operator compares two runs

- **WHEN** an operator runs the compare command with two run identifiers
- **THEN** the output shows their metrics side by side and the configuration differences

#### Scenario: Operator lists runs

- **WHEN** an operator runs the list command
- **THEN** the output lists golden-set versions and retained runs with status, timestamps, and configuration versions

#### Scenario: Web users cannot start a run

- **WHEN** any web user, including a viewer, tries to start or delete an evaluation run through the web interface
- **THEN** no endpoint accepts the request and no run is created or deleted

## REMOVED Requirements

### Requirement: Evaluation history is auditable
**Reason**: Required reviewers to list and compare runs and a viewer role check, but evaluation is an operator CLI activity with no web surface.
**Migration**: Replaced by "Evaluation history is auditable from the command line"; use `manage.py evaluate_extraction list|show|compare`.
