## MODIFIED Requirements

### Requirement: Format evidence influences confidence and review
The system SHALL store the computed format score on the certificate, blend it into the certificate's stored confidence and review-reason computation together with extraction-reported confidence, and SHALL emit a `format_mismatch` review reason when the score falls below the configured threshold while an entity was resolved. Missing format evidence SHALL NOT penalize confidence.

#### Scenario: Format mismatch routes to review
- **WHEN** a certificate resolves to a known entity but its format score is below threshold
- **THEN** the certificate records a `format_mismatch` review reason
- **AND** it is routed to manual review

#### Scenario: Low format score lowers confidence
- **WHEN** a certificate's format score is low
- **THEN** the stored confidence reflects the weaker format evidence
- **AND** the `low_confidence` review reason applies when the blended value falls below the configured threshold

#### Scenario: Missing format evidence is neutral
- **WHEN** no format profile applies to the document's entity or cohort
- **THEN** the format score does not penalize the certificate's confidence

#### Scenario: Format score visible to reviewers
- **WHEN** a reviewer opens a certificate detail
- **THEN** the format score and, when available, the matched cohort are displayed alongside other confidence indicators

#### Scenario: Format evidence never approves by itself
- **WHEN** a document has a high format score
- **THEN** it does not bypass missing-field or low-extraction-confidence review reasons

### Requirement: Format score visible in the document list

The document list SHALL display each certificate's format score as a
visually distinct badge together with its cohort label when available,
and SHALL apply a warning treatment (color plus a non-color cue) to rows
whose format score is below the configured confidence threshold or is
absent while a profile exists for the entity. Documents without any
applicable profile SHALL be visually neutral, not flagged as errors.

#### Scenario: Low format score row is flagged

- **WHEN** a certificate's format score is below the confidence threshold
- **THEN** its row in the document list shows a warning-colored badge so
  it attracts reviewer attention

#### Scenario: Warning meaning is accessible

- **WHEN** a row is flagged for low format confidence
- **THEN** a tooltip, label, or badge text explains that the document's
  layout does not match the expected issuer format, without relying on
  color alone

#### Scenario: No applicable profile is neutral

- **WHEN** a certificate's entity has no learned profile with enough
  samples
- **THEN** the format badge is absent or neutral and the row is not
  flagged

#### Scenario: Score and cohort shown

- **WHEN** a certificate has a computed format score
- **THEN** the list shows the score and the cohort label (entity, year,
  exam when segmented)
