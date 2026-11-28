# review-experience Delta

## ADDED Requirements

### Requirement: Convocatoria filtering in document list

The document list SHALL offer a convocatoria selector including "Todas", the current convocatoria, each historical convocatoria by name, and "Sin convocatoria". The selector SHALL combine with existing filters (state, entity, verification, dates).

#### Scenario: Default view shows current convocatoria

- **WHEN** a reviewer opens the document list and a convocatoria is open
- **THEN** documents are filtered to the current convocatoria by default, with an option to show all

#### Scenario: Historical convocatoria browsing

- **WHEN** a reviewer selects a closed convocatoria
- **THEN** only its documents are listed, preserving sort, filters, and pagination

### Requirement: Convocatoria column

The document list SHALL display the document's convocatoria (name or "—" when unassigned) as a column.

#### Scenario: Row shows its convocatoria

- **WHEN** browsing any convocatoria-filtered or unfiltered list
- **THEN** each row identifies its convocatoria

### Requirement: Student and NPA search

The document list search SHALL match student name, original filename, AND the document's NPA identifier, so a reviewer can find all certificates of a student across convocatorias.

#### Scenario: NPA lookup returns history

- **WHEN** a reviewer searches by a student's NPA
- **THEN** all documents carrying that NPA are listed regardless of convocatoria, each row showing its convocatoria so validated certificates from previous periods are visible

### Requirement: Student certificate history

The system SHALL provide a way to see all certificates of a single student (by NPA or name) grouped or filterable by convocatoria, including each certificate's validation status (verified at source, manually confirmed, self-reported, pending).

#### Scenario: History across convocatorias

- **WHEN** a reviewer looks up a student with certificates in multiple convocatorias
- **THEN** every certificate appears with its convocatoria, exam, and validation status
