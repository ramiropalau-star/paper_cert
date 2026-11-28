# convocatorias Specification

## Purpose

Groups document uploads into named intake periods so reviewers can isolate the current convocatoria and consult historical submissions.

## ADDED Requirements

### Requirement: Convocatoria lifecycle

The system SHALL allow creating a named convocatoria at any time. Creating a new convocatoria SHALL automatically close the previously open one. At most one convocatoria SHALL be open (unclosed) at a time.

#### Scenario: Creating the next convocatoria closes the previous

- **WHEN** a reviewer creates "Convocatoria 2026-2" while "Convocatoria 2026-1" is open
- **THEN** "Convocatoria 2026-1" is marked closed at that moment
- **AND** "Convocatoria 2026-2" becomes the open convocatoria

#### Scenario: First convocatoria

- **WHEN** the first convocatoria is created and no convocatoria was open before
- **THEN** it becomes the open convocatoria without closing anything

### Requirement: Automatic document assignment

Every newly ingested document SHALL be assigned to the currently open convocatoria at intake time. Documents ingested while no convocatoria is open SHALL remain unassigned (NULL).

#### Scenario: Upload during an open convocatoria

- **WHEN** a document is uploaded while "Convocatoria 2026-1" is open
- **THEN** the document's convocatoria is "Convocatoria 2026-1"

#### Scenario: Upload before any convocatoria exists

- **WHEN** a document is uploaded and no convocatoria has ever been created
- **THEN** the document has no convocatoria assignment

#### Scenario: Upload after all convocatorias closed

- **WHEN** a document is uploaded and every convocatoria is closed (only possible via data import or edge cases, since creating a new one reopens)
- **THEN** the document has no convocatoria assignment

### Requirement: Current convocatoria resolution

The system SHALL define the "current" convocatoria as the most recently created open convocatoria. When none is open, there is no current convocatoria.

#### Scenario: Filter defaults to current

- **WHEN** a reviewer opens the document list and a convocatoria is open
- **THEN** the list defaults to showing only documents of the current convocatoria (or all, per configured default — see review-experience)

### Requirement: Historical preservation

Closing a convocatoria SHALL NOT delete or modify its documents. Historical convocatorias SHALL remain queryable by name.

#### Scenario: Past convocatoria stays browsable

- **WHEN** a reviewer selects a closed convocatoria in the document list
- **THEN** only documents assigned to it are shown, with their review and verification state intact
