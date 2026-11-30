## MODIFIED Requirements

### Requirement: Document convocatoria reassignment

Reviewers SHALL be able to reassign an ingested document to any existing convocatoria or remove its assignment. Every reassignment that changes the assignment SHALL be recorded with the actor, timestamp, and previous and new convocatoria: as a review-history event when the document has a certificate, otherwise as a structured application log entry.

#### Scenario: Reassign document to different convocatoria

- **WHEN** a reviewer updates a document's convocatoria assignment
- **THEN** the document records the newly selected convocatoria

#### Scenario: Reassignment is audited

- **WHEN** a reviewer moves a document that has a certificate from "Convocatoria 2026-1" to "Convocatoria 2026-2"
- **THEN** an audit event records the reviewer, the time, the previous convocatoria, and the new one
- **AND** the event appears in the document's review history

#### Scenario: Removing the assignment is audited

- **WHEN** a reviewer removes a document's convocatoria assignment
- **THEN** the audit record stores the previous convocatoria and an empty new value

#### Scenario: Unchanged assignment records nothing

- **WHEN** a reviewer submits the convocatoria the document already has
- **THEN** no audit record is created

#### Scenario: Document without a certificate is still audited

- **WHEN** a reviewer reassigns a document that has no certificate yet
- **THEN** a structured application log entry records the actor, the document identifier, and the previous and new convocatoria

### Requirement: Automatic document assignment

Every newly ingested document SHALL be assigned to the currently open convocatoria at intake time. Documents ingested while no convocatoria is open SHALL remain unassigned (NULL).

#### Scenario: Upload during an open convocatoria

- **WHEN** a document is uploaded while "Convocatoria 2026-1" is open
- **THEN** the document's convocatoria is "Convocatoria 2026-1"

#### Scenario: Upload before any convocatoria exists

- **WHEN** a document is uploaded and no convocatoria has ever been created
- **THEN** the document has no convocatoria assignment

#### Scenario: Upload after all convocatorias closed

- **WHEN** a document is uploaded after every convocatoria has been closed (for example through the explicit close action)
- **THEN** the document has no convocatoria assignment

### Requirement: Current convocatoria resolution

The system SHALL define the "current" convocatoria as the most recently created open convocatoria. When none is open, there is no current convocatoria.

#### Scenario: Filter defaults to current

- **WHEN** a reviewer opens the document list without a search term or explicit convocatoria selection and a convocatoria is open
- **THEN** the list defaults to showing only documents of the current convocatoria (search behavior is defined in review-experience "Student and NPA search")

#### Scenario: Most recent open convocatoria wins

- **WHEN** two convocatorias are open concurrently
- **THEN** the most recently created one is the current convocatoria
