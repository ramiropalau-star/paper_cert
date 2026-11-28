# document-ingestion Delta

## ADDED Requirements

### Requirement: Convocatoria assignment at intake

When a document is created through any intake path (web upload, inbox watcher, Paperless webhook), the system SHALL assign it to the currently open convocatoria if one exists. Assignment SHALL happen once, at creation; later convocatoria changes SHALL NOT retroactively move documents.

#### Scenario: Web upload joins open convocatoria

- **WHEN** a reviewer uploads a certificate while a convocatoria is open
- **THEN** the created document records that convocatoria

#### Scenario: Inbox file joins open convocatoria

- **WHEN** the inbox watcher ingests a file while a convocatoria is open
- **THEN** the created document records that convocatoria

#### Scenario: Reprocessed document keeps its convocatoria

- **WHEN** an existing document is re-extracted or reprocessed
- **THEN** its convocatoria assignment is unchanged
