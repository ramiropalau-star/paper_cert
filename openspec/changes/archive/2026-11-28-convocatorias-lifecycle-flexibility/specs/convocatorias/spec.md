# convocatorias Specification Delta

## Requirements

### Requirement: Convocatoria lifecycle

The system SHALL allow explicitly closing an open convocatoria without creating a new one, reopening a closed convocatoria, and optionally creating concurrent convocatorias.

#### Scenario: Explicit closure of open convocatoria
- **WHEN** an authorized user triggers the close action on an open convocatoria
- **THEN** its `closed_at` timestamp is set to the current time
- **AND** it is marked closed

#### Scenario: Reopening a closed convocatoria
- **WHEN** an authorized user triggers the reopen action on a closed convocatoria
- **THEN** its `closed_at` timestamp is set to NULL
- **AND** it is marked open

#### Scenario: Creating a concurrent convocatoria
- **WHEN** a user creates a new convocatoria with `close_previous=False`
- **THEN** the existing open convocatoria remains open
- **AND** both convocatorias are simultaneously active

### Requirement: Document convocatoria reassignment

Reviewers SHALL be able to reassign an ingested document to any existing convocatoria or remove its assignment.

#### Scenario: Reassign document to different convocatoria
- **WHEN** a reviewer updates a document's convocatoria assignment
- **THEN** the document records the newly selected convocatoria
