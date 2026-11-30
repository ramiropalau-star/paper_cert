# Spec Delta

## MODIFIED Requirements

### Requirement: Verification status lifecycle

Each certificate SHALL carry a verification status: `none`,
`self_reported`, `code_confirmed`, `verified_at_source` (positive source
response whose data matches the required fields), `source_mismatch`, or
`manually_confirmed`. Status SHALL be visible in review and filterable in
the document list. Only `verified_at_source` and `manually_confirmed` SHALL
count as verified; `source_mismatch` SHALL count as negative evidence.

#### Scenario: Artifacts found set self_reported

- **WHEN** extraction finds a verification code or URL
- **THEN** status becomes `self_reported`

#### Scenario: Verified statuses are distinguishable

- **WHEN** one certificate was verified automatically and another was
  confirmed manually by a reviewer
- **THEN** review shows different badges/labels for each, including who
  confirmed and when for manual confirmation

#### Scenario: Code-only confirmation is not verified

- **WHEN** the source confirms the code but returns no student name to
  compare
- **THEN** status becomes `code_confirmed`
- **AND** the certificate is not counted as verified anywhere

#### Scenario: Contradicting source data is negative evidence

- **WHEN** the source returns a document whose student name differs from
  the uploaded certificate
- **THEN** status becomes `source_mismatch`, not `verified_at_source`

### Requirement: Automated verification where a pattern exists

The system SHALL attempt automated source verification only for issuers
whose verification endpoint follows a known programmatic pattern (CSV-style
GET verification). The attempt SHALL record the outcome (success/failure/
unreachable) and SHALL NOT mark a certificate verified when the source
cannot be reached, does not confirm the code, or returns data that does not
match the certificate's required fields. Issuers without a known pattern
SHALL NOT be auto-verified.

#### Scenario: CSV code verifies against source

- **WHEN** a certificate has a CSV-style code, the source endpoint confirms
  it, and the returned data matches the certificate's student name and code
- **THEN** status becomes `verified_at_source` with timestamp and evidence

#### Scenario: Source unreachable does not verify

- **WHEN** the verification endpoint times out or errors
- **THEN** status is not set to `verified_at_source` and the failure is
  recorded

#### Scenario: Portal-only issuer is not auto-verified

- **WHEN** the issuer only offers a web form (no known programmatic
  pattern)
- **THEN** no automated attempt is made and status stays `self_reported`

### Requirement: Source-document field comparison

When a verifier returns a source document, the system SHALL compare its fields with the extracted certificate and record matches and mismatches. The verified verdict SHALL depend on the required fields only (see "Required fields decide the source verdict"); a comparison SHALL NOT mark a certificate approved.

#### Scenario: Source fields match

- **WHEN** the source document returns the same student, issuer, level, and date as the certificate
- **THEN** the comparison records matches for those fields
- **AND** the result is stored as verification evidence

#### Scenario: Source fields mismatch

- **WHEN** the source document returns a different student
- **THEN** the comparison records the mismatch
- **AND** the certificate status becomes `source_mismatch` and it is routed to review

#### Scenario: Source document is unavailable

- **WHEN** the verifier confirms the code but returns no source document
- **THEN** status becomes `code_confirmed`, not `verified_at_source`
- **AND** the comparison is marked unavailable rather than failed

### Requirement: Automated verification covers configured public and institutional issuers

The system SHALL attempt automated source verification for every issuer with
an active registry entry — public endpoints and institution-authenticated
portals alike. The attempt SHALL record channel, outcome, and evidence, and
SHALL NOT mark a certificate verified without a positive source response
whose data matches the certificate's required fields. Issuers without any
registry entry or consultation link SHALL remain manual-only.

#### Scenario: Configured institutional portal verifies

- **WHEN** a certificate from an issuer with an authenticated registry entry
  matches a result shared with this institution, including the student name
- **THEN** status becomes `verified_at_source` with channel and evidence

#### Scenario: Unconfigured issuer stays manual

- **WHEN** the issuer has neither a registry entry nor a consultation link
- **THEN** no automated attempt is made and status stays `self_reported`

### Requirement: Source comparison reports per-field results

When a verifier returns source data (document or structured response), the
system SHALL compare it field-by-field with the certificate extracted
values and SHALL record, per field: expected value, source value, whether the
field is required, and result (match, partial, mismatch, not compared).
Review SHALL display them. Required-field mismatches SHALL route the
certificate to review; other mismatches SHALL be warnings.

#### Scenario: Reviewer sees exactly what was verified

- **WHEN** a source check succeeds and returns comparable fields
- **THEN** review lists each compared field with its result
- **AND** fields absent from the source are marked not-compared, not failed

#### Scenario: Manipulated certificate is flagged

- **WHEN** the source confirms the code but the student name or the
  certificate code it returns differs from the uploaded certificate
- **THEN** the comparison records the mismatch
- **AND** the certificate is routed to review with a source-mismatch reason

#### Scenario: Empty certificate value is not a mismatch

- **WHEN** the source returns a field the certificate has no extracted value
  for
- **THEN** that field is recorded as not compared, not as a mismatch

### Requirement: Veracity score combines independent evidence

The system SHALL compute a veracity score between 0 and 1 for each certificate that combines independent evidence: source-verification status, format/profile match, label-value consistency, and extraction evidence coverage. The score SHALL store its component values and weights version, SHALL NOT be treated as proof of authenticity, and SHALL NOT auto-approve or bypass review. A `source_mismatch` status SHALL lower the score as negative evidence.

#### Scenario: Verified source raises the score

- **WHEN** a certificate is `verified_at_source` and its format and evidence are consistent
- **THEN** its veracity score is high and its source-verification component is recorded as verified

#### Scenario: High format without source verification is limited

- **WHEN** a certificate has a high format score but verification status is `none`, `self_reported`, or `code_confirmed`
- **THEN** its veracity score remains below the verified range
- **AND** the source-verification component shows unverified

#### Scenario: Source mismatch caps the score

- **WHEN** a certificate's status is `source_mismatch`
- **THEN** its source component is zero and its veracity score is capped in the low range regardless of format score
- **AND** the breakdown states that the source contradicted the certificate

#### Scenario: Missing evidence lowers the score

- **WHEN** extracted fields lack supporting evidence or label consistency
- **THEN** those components reduce the veracity score
- **AND** the breakdown shows which component is weak

#### Scenario: Score never auto-approves

- **WHEN** a certificate has a high veracity score
- **THEN** it still requires the normal review decision
- **AND** no approval or delivery action is taken automatically

### Requirement: Verified samples are eligible for learning

Verified samples SHALL be eligible as higher-weight learning input for format profiles and aliases. Only `verified_at_source` and `manually_confirmed` SHALL count as verified for this purpose. Rejected or unapproved documents SHALL NOT contribute, and verification SHALL NOT bypass corroboration or conflict rules.

#### Scenario: Verified sample is eligible

- **WHEN** a certificate is `verified_at_source` or `manually_confirmed`
- **THEN** its sample is eligible for profile and alias learning with higher weight

#### Scenario: Unapproved sample is excluded

- **WHEN** a document is rejected or never approved
- **THEN** it does not contribute to learning even if it has verification artifacts

#### Scenario: Code-confirmed or mismatched sample gets no extra weight

- **WHEN** an approved certificate is `code_confirmed` or `source_mismatch`
- **THEN** it contributes with normal (unverified) weight only

## ADDED Requirements

### Requirement: Required fields decide the source verdict

`verified_at_source` SHALL require a positive source response where the student name is compared and matches, and the certificate code matches whenever the source exposes it. Any required-field mismatch SHALL yield `source_mismatch`. A positive response with no comparable student name SHALL yield `code_confirmed`.

#### Scenario: Name and code match

- **WHEN** the source returns the same student name and certificate code as the certificate
- **THEN** status becomes `verified_at_source`

#### Scenario: Code not exposed by source

- **WHEN** the source returns a matching student name but no certificate code
- **THEN** status becomes `verified_at_source` and the code is recorded as not compared

#### Scenario: Code mismatch

- **WHEN** the source returns a matching name but a different certificate code
- **THEN** status becomes `source_mismatch`

#### Scenario: Name not exposed by source

- **WHEN** the source returns a matching code but no student name
- **THEN** status becomes `code_confirmed`

### Requirement: Non-required field differences are warnings

Differences in exam, level or CEFR, score, and issue, exam or result dates between source and certificate SHALL be recorded and shown as warnings. They SHALL NOT change the verification status and SHALL NOT add the source-mismatch review reason.

#### Scenario: Score differs but identity matches

- **WHEN** the source returns matching name and code but a different score
- **THEN** status becomes `verified_at_source`
- **AND** the score difference is listed as a warning in review

### Requirement: Student names are compared after normalization

Student names SHALL be compared ignoring case, accents, punctuation, token order, connector words, and the "SURNAME, Given" layout. A name whose tokens are all contained in the other (at least two tokens, initials allowed) SHALL count as a partial match that satisfies the requirement and is shown as a warning.

#### Scenario: Formatting differences still match

- **WHEN** the certificate reads "José García López" and the source returns "GARCIA LOPEZ, JOSE"
- **THEN** the student name is recorded as a match

#### Scenario: Missing second surname is a partial match

- **WHEN** the certificate reads "María García López" and the source returns "María García"
- **THEN** the student name is a partial match, the verdict is not blocked, and a warning is shown

#### Scenario: Different person does not match

- **WHEN** the certificate reads "Ana Pérez" and the source returns "Luis Pérez"
- **THEN** the student name is recorded as a mismatch

### Requirement: Re-checks replace the automatic verdict

Each automated check SHALL replace the previous automatic verdict and comparison, keeping the prior ones in evidence history. An inconclusive check SHALL downgrade a prior `verified_at_source` or `code_confirmed` to `self_reported` but SHALL keep a prior `source_mismatch`. `manually_confirmed` SHALL never be changed by automation.

#### Scenario: Re-check no longer confirms

- **WHEN** a `verified_at_source` certificate is re-checked and the source now rejects the code
- **THEN** status becomes `self_reported` and the old comparison moves to history

#### Scenario: Outage does not erase negative evidence

- **WHEN** a `source_mismatch` certificate is re-checked and the source is unreachable
- **THEN** status stays `source_mismatch`

#### Scenario: Stale review reasons are cleared

- **WHEN** a re-check fully matches after an earlier mismatch
- **THEN** the source-mismatch review reason is removed

### Requirement: Source verification checks are audited

Every automated or on-demand source check that changes the verification status, comparison result, or verification review reasons SHALL record an audit event with before and after status, outcome class, and channel, attributed to the reviewer for on-demand checks and to the system otherwise, without secret values.

#### Scenario: Pipeline check is audited

- **WHEN** a pipeline check changes a certificate from `self_reported` to `code_confirmed`
- **THEN** the review history shows a verification event without an actor and with both statuses

#### Scenario: Reviewer check is attributed

- **WHEN** a reviewer runs "Verify now" and the status changes
- **THEN** the event records that reviewer as actor

### Requirement: Existing verified certificates are re-evaluated

On upgrade, every certificate marked `verified_at_source` SHALL be re-evaluated from its stored comparison under the required-field rules, without contacting sources, and reclassified as `verified_at_source`, `code_confirmed`, or `source_mismatch`, recording an audit event for each change.

#### Scenario: Stored mismatch is reclassified

- **WHEN** a certificate was `verified_at_source` with a stored comparison whose student name differs
- **THEN** after upgrade its status is `source_mismatch` and an audit event explains the change

#### Scenario: Stored code-only verification is reclassified

- **WHEN** a certificate was `verified_at_source` without any compared student name
- **THEN** after upgrade its status is `code_confirmed`
