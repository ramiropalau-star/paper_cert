# certificate-extraction Delta

## ADDED Requirements

### Requirement: Extraction captures issuer verification identifiers

Extraction SHALL capture, when printed on the document, identifiers required
by configured verification channels — candidate/registration numbers,
appointment numbers, dates of birth, exam dates, and QR-embedded
verification URLs — into the certificate's verification evidence. Values
SHALL come from deterministic label-anchored patterns first and SHALL NOT
be fabricated.

#### Scenario: Candidate number captured for portal lookup

- **WHEN** the document prints a candidate or registration number used by
  the issuer's verification portal
- **THEN** the value is stored in verification evidence for the verifier

#### Scenario: Missing identifier is reported, not invented

- **WHEN** a configured channel needs a field the document does not print
- **THEN** the field stays empty
- **AND** the verifier outcome records the missing input honestly
