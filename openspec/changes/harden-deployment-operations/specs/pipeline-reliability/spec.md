## ADDED Requirements

### Requirement: Documents failed by transient errors can be retried in bulk

The system SHALL provide an operator command that lists documents in `error` whose recorded failure is a transient downstream condition (request timeout or unreachable service) and, only when explicitly confirmed, requeues them through the normal reprocessing path. Each run SHALL be bounded by a configurable maximum number of documents.

#### Scenario: Dry run lists candidates
- **WHEN** an operator runs the command without the apply flag
- **THEN** it lists the matching documents with their failure reason and age
- **AND** no document state changes

#### Scenario: Apply requeues within the limit
- **WHEN** an operator runs the command with the apply flag and a limit of N
- **THEN** at most N matching documents are moved back into processing through the normal reprocess path
- **AND** no duplicate document or certificate is created

#### Scenario: Non-transient errors are excluded
- **WHEN** a document is in `error` for a non-transient reason such as invalid content or an exhausted recovery budget
- **THEN** the command neither lists nor requeues it
