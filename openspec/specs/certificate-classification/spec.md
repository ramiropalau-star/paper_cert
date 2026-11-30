# certificate-classification Specification

## Purpose
Map literal certificate data to a maintained catalog of languages, certifying entities, and exams without losing the document's original wording, and apply only explicit or formally approved normalization rules.

## Requirements

### Requirement: Editable catalog without code changes
The system SHALL maintain an editable catalog of languages, certifying entities, exams, and aliases that authorized users can extend, and SHALL resolve classification from catalog data rather than hardcoded lists.

#### Scenario: New entity added
- **WHEN** an authorized user adds a certifying entity with one or more aliases
- **THEN** subsequent certificates referencing any of those aliases resolve to that entity
- **AND** no application code change or redeployment is required

#### Scenario: New language added
- **WHEN** an authorized user adds a language with its entities and exams
- **THEN** certificates in that language can be classified against the new catalog entries

### Requirement: Preserve literal and normalized entity values
The system SHALL store both the entity text exactly as printed in the document and the normalized catalog entity, and SHALL NOT replace the literal value with the normalized one.

#### Scenario: Alias resolved to canonical entity
- **WHEN** a document prints an alias or variant of a cataloged entity
- **THEN** the system stores the printed text as the literal entity
- **AND** stores the catalog entity as the normalized entity

#### Scenario: Original wording remains available
- **WHEN** a reviewer inspects a classified certificate
- **THEN** the literal entity text is visible alongside the normalized entity

### Requirement: Distinguish certifying entity roles
The system SHALL distinguish the examining entity, the issuing body, and the test center when the document provides enough information to tell them apart, and SHALL NOT assign a role that the document does not support.

#### Scenario: Roles differ and are recorded separately
- **WHEN** a certificate identifies different organizations as examining entity, issuing body, or test center
- **THEN** each role is stored in its own field

#### Scenario: Single organization not multiplied
- **WHEN** the document names only one organization and does not clarify its role
- **THEN** the system does not invent additional roles
- **AND** the ambiguity is available for review

### Requirement: Unknown entities remain pending identification
The system SHALL keep an unrecognized entity as printed and SHALL mark it as "Entidad pendiente de identificar" without assigning it to a similar catalog entity.

#### Scenario: Unknown entity preserved literally
- **WHEN** the printed entity does not match any catalog entity or alias
- **THEN** the literal text is stored unchanged
- **AND** the record is marked "Entidad pendiente de identificar"
- **AND** the record is routed to review

#### Scenario: No automatic fuzzy assignment
- **WHEN** a printed entity is similar but not identical to a catalog alias
- **THEN** the system does not automatically classify it as that entity
- **AND** the decision is left to a reviewer

### Requirement: Normalize the certified language
The system SHALL normalize the certified language using the catalog and SHALL route certificates whose language cannot be determined to review.

#### Scenario: Language variant normalized
- **WHEN** a certificate identifies a language through any cataloged name or alias
- **THEN** the system stores the normalized catalog language for that certificate

#### Scenario: Undetermined language
- **WHEN** the certified language cannot be determined from the document
- **THEN** the language remains unset
- **AND** the record is routed to review

### Requirement: Assign CEFR level only from explicit or approved rules
The system SHALL assign a normalized CEFR level only when the document states it explicitly or when a documented, approved conversion rule exists for that exam.

#### Scenario: Explicit CEFR level
- **WHEN** the document explicitly states a CEFR level
- **THEN** the system stores that CEFR level in the normalized field

#### Scenario: Approved conversion rule applied
- **WHEN** the document does not state a CEFR level but an approved conversion rule exists for that exam and score range
- **THEN** the system assigns the CEFR level produced by that rule
- **AND** records that the level was derived from the approved rule

#### Scenario: No conversion without approved rule
- **WHEN** no explicit CEFR level and no approved conversion rule apply
- **THEN** the CEFR field remains empty
- **AND** the literal level or score is preserved unchanged

### Requirement: Normalize and distinguish certificate dates
The system SHALL store dates in YYYY-MM-DD format, SHALL retain the original detected date text when useful for review, and SHALL keep issue date, exam date, and result date as separate fields.

#### Scenario: Issue date normalized
- **WHEN** the document states an issue date
- **THEN** the system stores it in YYYY-MM-DD format in the issue-date field
- **AND** retains the original date wording when it helps review

#### Scenario: Distinct exam and result dates
- **WHEN** the document states an exam date and a result date that differ from the issue date
- **THEN** each date is stored in its corresponding field

#### Scenario: Single undetermined date
- **WHEN** only one date appears and its category cannot be determined
- **THEN** the system stores it as a detected date without assigning issue, exam, or result meaning

### Requirement: Seed catalog covers common certifying entities
The delivered seed catalog SHALL include the specified English, French, German, Spanish, Italian, and Portuguese entities and exams, and SHALL support entities and exams for any other language through catalog data.

#### Scenario: English entities seeded
- **WHEN** the catalog is initialized
- **THEN** it includes ETS (TOEFL), Cambridge English, IELTS, Pearson (PTE), LanguageCert, Duolingo English Test, TOEIC, Trinity College London, and OET with their common aliases

#### Scenario: French, German, Spanish, Italian, and Portuguese entities seeded
- **WHEN** the catalog is initialized
- **THEN** it includes France Éducation international (DELF, DALF, TCF), CCI Paris Île-de-France (TEF), Goethe-Institut, telc, TestDaF, ÖSD, DSH, DTZ/g.a.s.t., Instituto Cervantes (DELE), SIELE, CELU, CILS, CELI, PLIDA, Cert.IT, CAPLE, and CELPE-Bras

#### Scenario: Additional languages supported
- **WHEN** an authorized user adds entities or exams for Japanese, Chinese, Korean, Dutch, Russian, Swedish, or another language
- **THEN** the catalog accepts and classifies them without code changes

### Requirement: Format-aware confidence scoring
Classification SHALL incorporate the document's format score into the certificate's stored confidence and review-reason computation, in addition to extraction-reported confidence.

#### Scenario: Low format score lowers confidence
- **WHEN** a certificate's format score is low
- **THEN** the stored confidence reflects the weaker format evidence
- **AND** the `low_confidence` review reason applies when the blended value falls below the configured threshold

#### Scenario: Missing format evidence is neutral
- **WHEN** no format profile applies to the document's entity or cohort
- **THEN** the format score does not penalize the certificate's confidence

### Requirement: Date review escalation is proportional to missing key dates

Date evidence SHALL escalate to review only when genuinely unresolved:
ordering ambiguity keeps `ambiguous_date`, unparseable text produces
`unclear_date`, and `unknown`-role candidates that parse escalate only
when no key date resolved.

#### Scenario: Unknown-role dates do not block a complete certificate

- **WHEN** a certificate has a resolved issue date and additional
  `unknown`-role candidates (e.g. birthdates, legal-footer dates) that
  parse successfully
- **THEN** no date-related review reason is added for those candidates
- **AND** they remain stored as detected-date evidence

#### Scenario: Unknown-role dates escalate when nothing resolved

- **WHEN** no issue, exam, or result date resolved and an `unknown`-role
  candidate parsed successfully
- **THEN** the `ambiguous_date` review reason applies so a human assigns
  the date's meaning

#### Scenario: Unparseable text is not called ambiguous

- **WHEN** a date-like candidate cannot be parsed at all (e.g. OCR-broken
  "19 94")
- **THEN** the `unclear_date` review reason applies
- **AND** the `ambiguous_date` reason does not apply for that candidate

#### Scenario: Ordering ambiguity still escalates

- **WHEN** a candidate parses but its day/month order cannot be determined
  and the entity provides no `date_order`
- **THEN** the `ambiguous_date` review reason applies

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
