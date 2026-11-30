## ADDED Requirements

### Requirement: Invalid model output is repaired with feedback

When model output fails JSON or schema validation, the system SHALL retry with the validation failure and the invalid output included as repair context, within the existing bounded attempt budget. Confidence values outside the range 0..1 SHALL be rejected as invalid output. An evidence quote absent from the cited page SHALL NOT make the output invalid; it SHALL be handled as defined in certificate-extraction "Unverifiable evidence retains the value flagged as unverified".

#### Scenario: Invalid JSON is retried with feedback
- **WHEN** the model returns malformed JSON
- **THEN** the next attempt includes the validation error and the invalid output as repair context

#### Scenario: Out-of-range confidence is rejected
- **WHEN** the model returns a confidence value below 0 or above 1
- **THEN** the output is rejected as invalid and the repair path applies

#### Scenario: Unsupported evidence quote does not trigger repair
- **WHEN** the model cites a page and quote that does not appear in that page's text, in otherwise valid output
- **THEN** the output is accepted without a repair attempt
- **AND** the affected field keeps its value and is marked unverified

#### Scenario: Repair budget is exhausted
- **WHEN** all attempts produce invalid output
- **THEN** the document is routed to review with the `invalid_extraction` reason

## MODIFIED Requirements

### Requirement: Recovery preserves pipeline idempotency

Recovery, retries, and reprocessing SHALL preserve pipeline idempotency. Reprocessing or retrying a document SHALL update its existing certificate and SHALL NOT create duplicate documents, certificates, stored originals, report jobs, or report rows. This requirement is the single owner of pipeline idempotency.

#### Scenario: Recovery after partial success does not duplicate
- **WHEN** recovery re-triggers a document that already has a certificate
- **THEN** the existing certificate is updated
- **AND** no second document or certificate is created

#### Scenario: Report recovery reuses the job
- **WHEN** recovery retries a report job
- **THEN** the existing job is updated
- **AND** no second report job is created

#### Scenario: Retried processing keeps a single report row
- **WHEN** a processing step is retried or a document is reprocessed
- **THEN** the report still contains a single row for that certificate
- **AND** the original is not stored a second time in the document store

## REMOVED Requirements

### Requirement: Invalid extraction output is repaired with feedback
**Reason**: Its "Unsupported evidence quote is rejected" scenario contradicted certificate-extraction "Unverifiable evidence retains the value flagged as unverified", which is the implemented behavior.
**Migration**: Replaced by "Invalid model output is repaired with feedback", which keeps the JSON/schema/confidence repair rules and defers evidence-quote handling to certificate-extraction.
