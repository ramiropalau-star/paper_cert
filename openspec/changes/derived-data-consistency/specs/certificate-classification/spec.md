## ADDED Requirements

### Requirement: Derived values are recomputed whenever their inputs change

The system SHALL recompute every derived certificate value (resolved language, entity and exam, CEFR level, equivalence, typed dates, format score and blended confidence, duplicate flag, veracity, and classification-owned review reasons) whenever an input changes: manual edit, catalog resolution, issuer-consistency re-extraction, re-extraction, or a catalog change. Fields frozen in `manual_fields` SHALL keep their values. Recomputation SHALL NOT change the document's processing state.

#### Scenario: Score edit updates CEFR and equivalence
- **WHEN** a reviewer changes the score of a pending certificate whose exam has an approved CEFR rule and banded equivalences
- **THEN** the stored CEFR level and equivalence match the rule and band for the new score
- **AND** review reasons such as `equivalence_not_found` and `cefr_discrepancy` are recomputed

#### Scenario: Exam literal edit re-resolves the exam
- **WHEN** a reviewer corrects the exam literal of a pending certificate to a known alias and does not set the exam manually
- **THEN** the certificate's exam is resolved from the catalog and its equivalence is recomputed

#### Scenario: Frozen fields survive recomputation
- **WHEN** a certificate has `equivalence` in its manual fields and its score changes
- **THEN** the equivalence keeps the manually entered value
- **AND** the other derived values are recomputed

#### Scenario: Recomputation is recorded
- **WHEN** a recomputation triggered by a catalog change or command changes at least one derived value
- **THEN** the review history records a recompute event with its cause and the previous and new derived values

### Requirement: Finalized certificates are not recomputed automatically

Automatic recomputation SHALL skip `approved` and `rejected` certificates and SHALL report the number of approved certificates whose stored values differ from what the current catalog would produce. Only an explicit operator option SHALL recompute approved certificates, and each change SHALL be recorded in the review history. Rejected certificates SHALL never be recomputed.

#### Scenario: Catalog change leaves approved certificate unchanged
- **WHEN** an equivalence used by an approved certificate is changed in the catalog
- **THEN** the approved certificate keeps its stored equivalence
- **AND** the operation reports it as one approved certificate with drift

#### Scenario: Operator recomputes approved certificates explicitly
- **WHEN** an operator runs the recompute command with the option that includes approved certificates
- **THEN** approved certificates with drift are updated
- **AND** each updated certificate has a recompute event in its history

#### Scenario: Rejected certificate is never recomputed
- **WHEN** a recomputation is requested for a rejected certificate, with or without the approved option
- **THEN** none of its values or its history change

### Requirement: Issuer-consistency re-extraction precedes derivation

When classification detects an issuer mismatch and runs the bounded re-extraction with the resolved issuer's profile, the system SHALL run it before computing derived values and before moving the document to `pending_review`, so the stored derived values and review reasons always correspond to the stored literals. Reclassification started from a reviewer action SHALL NOT run the re-extraction.

#### Scenario: Rerun output is classified
- **WHEN** classification detects an entity mismatch and the re-extraction returns different literals and dates
- **THEN** the certificate reaching `pending_review` has CEFR level, equivalence, dates, confidence and reasons computed from the re-extracted values
- **AND** the raw extraction confidence is preserved so format blending is not applied twice

#### Scenario: Reviewer resolution does not call the model
- **WHEN** a reviewer resolves a catalog field and the document is reclassified
- **THEN** no model call is made during the request
- **AND** an existing `entity_mismatch` reason remains visible until the reviewer re-extracts

### Requirement: Scores are parsed without misreading levels or separators

The system SHALL derive the numeric score used by CEFR rules and banded equivalences only from standalone numbers in the score text. Digits that are part of a level token such as `B2` SHALL be ignored, three-digit groups after a separator SHALL be read as thousands, and a number following a total label SHALL win. When several unlabelled numbers remain, the score SHALL be treated as unknown and the certificate SHALL receive the `ambiguous_score` review reason.

#### Scenario: Level token next to score
- **WHEN** the score text is `B2 185`
- **THEN** the parsed score is 185

#### Scenario: Thousands separator
- **WHEN** the score text is `1,234`
- **THEN** the parsed score is 1234
- **AND** `7,5` is parsed as 7.5

#### Scenario: Labelled total among section scores
- **WHEN** the score text is `Reading 25 Listening 28 Total 105`
- **THEN** the parsed score is 105

#### Scenario: Unlabelled multiple scores
- **WHEN** the score text is `Reading 25 Listening 28`
- **THEN** no score-based CEFR level or banded equivalence is applied
- **AND** the certificate has the `ambiguous_score` review reason

### Requirement: Numeric dates require a plausible year

A numeric date SHALL be accepted only when its year has two or four digits and the resulting year is between 1950 and the year after the current year. Otherwise the text SHALL be treated as an unparseable date and produce the `unclear_date` reason, and the system SHALL NOT store a date for it.

#### Scenario: Truncated year
- **WHEN** a date candidate reads `12/05/202`
- **THEN** no date is stored from that candidate
- **AND** the certificate has the `unclear_date` review reason

#### Scenario: Four-digit year accepted
- **WHEN** a date candidate reads `25/05/2023` with an `issue` role
- **THEN** the issue date is stored as 2023-05-25

#### Scenario: Implausible year rejected
- **WHEN** a date candidate reads `12/05/1890`
- **THEN** no date is stored from that candidate
- **AND** the certificate has the `unclear_date` review reason
