# Spec Delta

## MODIFIED Requirements

### Requirement: Review displays verification status and artifacts

The review detail page SHALL show the verification status badge
(`none`/`self_reported`/`code_confirmed`/`verified_at_source`/`source_mismatch`/`manually_confirmed`),
the verification code, and the verification URL as a clickable link, plus
who confirmed and when for manual confirmations, and the source comparison
with required fields and warnings marked.

#### Scenario: Reviewer sees verification panel

- **WHEN** a certificate has a verification code and URL
- **THEN** the detail page shows the status badge, code, and a link to the
  issuer verification page

#### Scenario: Reviewer sees why verification failed or warned

- **WHEN** a certificate has a source comparison with a required-field
  mismatch and a score warning
- **THEN** the panel shows the `source_mismatch` badge, marks the required
  field that differs, and lists the score difference as a warning

### Requirement: Document list surfaces source-verification outcome

The documents table SHALL mark each row source-verification status
(`verified_at_source`, `manually_confirmed`, `code_confirmed`,
`source_mismatch`, `self_reported`, `none`) and SHALL visually flag — with a
distinct, attention-grabbing style and a filterable value — every
certificate whose status is `source_mismatch` or whose automated check found
field divergence against the issuers source.

#### Scenario: Verified rows are identifiable at a glance

- **WHEN** browsing the documents list
- **THEN** each certificate row shows its verification status badge

#### Scenario: Source discrepancies stand out

- **WHEN** a certificate status is `source_mismatch` or its source
  comparison status is `mismatch`
- **THEN** the row carries a discrepancy badge and a filterable flag
- **AND** it is distinguishable from plain self-reported rows

#### Scenario: Code-only confirmation is not shown as verified

- **WHEN** a certificate is `code_confirmed`
- **THEN** its badge is distinct from the verified badges

## ADDED Requirements

### Requirement: Verification review reasons have human labels

Every review reason produced by source verification (source mismatch, source rejected, result not shared, credentials not configured, missing verification input, verification host mismatch) SHALL be shown in review with a human label and explanation, never as a raw code.

#### Scenario: Missing input reason is readable

- **WHEN** a certificate carries the missing-verification-input reason
- **THEN** review shows a label explaining which kind of data the source requires

### Requirement: On-demand verification reports its outcome safely

The "Verify now" action SHALL report the resulting status or outcome class with a specific message and SHALL NOT return a server error when the verifier fails unexpectedly; the failure SHALL be reported and logged.

#### Scenario: Verifier raises an unexpected error

- **WHEN** a reviewer runs "Verify now" and the verifier raises an exception
- **THEN** the reviewer is redirected to the detail page with an error message
- **AND** the certificate status is unchanged

#### Scenario: Code-only confirmation message

- **WHEN** "Verify now" ends with `code_confirmed`
- **THEN** the message says the source confirmed the code but returned no data to match
