# certificate-source-verification Delta

## ADDED Requirements

### Requirement: Automated verification covers configured public and institutional issuers

The system SHALL attempt automated source verification for every issuer with
an active registry entry — public endpoints and institution-authenticated
portals alike. The attempt SHALL record channel, outcome, and evidence, and
SHALL NOT mark a certificate verified without a positive source response.
Issuers without any registry entry or consultation link SHALL remain
manual-only.

#### Scenario: Configured institutional portal verifies

- **WHEN** a certificate from an issuer with an authenticated registry entry
  matches a result shared with this institution
- **THEN** status becomes `verified_at_source` with channel and evidence

#### Scenario: Unconfigured issuer stays manual

- **WHEN** the issuer has neither a registry entry nor a consultation link
- **THEN** no automated attempt is made and status stays `self_reported`

### Requirement: Source comparison reports per-field results

When a verifier returns source data (document or structured response), the
system SHALL compare it field-by-field with the certificate's extracted
values and SHALL record, per field: expected value, source value, and match
result. Review SHALL display which fields the source confirmed, which
mismatched, and which could not be compared. Material mismatches SHALL route
the certificate to review.

#### Scenario: Reviewer sees exactly what was verified

- **WHEN** a source check succeeds and returns comparable fields
- **THEN** review lists each compared field with its match/mismatch status
- **AND** fields absent from the source are marked not-compared, not failed

#### Scenario: Manipulated certificate is flagged

- **WHEN** the source confirms the code but one or more compared fields
  differ from the uploaded certificate
- **THEN** the comparison records the mismatch
- **AND** the certificate is routed to review with a source-mismatch reason

### Requirement: Verification evidence distinguishes channel type

Verification evidence SHALL record whether the check was public,
institution-authenticated, or manual, including the registry entry used and
the outcome class (confirmed, rejected, unreachable, auth-failed,
not-shared). Evidence SHALL NOT contain secret values or credential material.

#### Scenario: Evidence shows how verification happened

- **WHEN** a certificate was verified through an authenticated portal
- **THEN** its evidence identifies the channel type and entry
- **AND** contains no credentials or secret material
