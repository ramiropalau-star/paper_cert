# Spec Delta: certificate-format-profiles

## ADDED Requirements

### Requirement: Synthetic test fixtures and bypass runs are excluded from profile learning
Documents flagged as synthetic test fixtures, smoke tests, or approved with learning explicitly disabled SHALL NOT contribute layout anchors, value shapes, or sample counts to format profiles.

#### Scenario: Smoke test certificate does not update format profile
- **WHEN** a certificate uploaded as part of a smoke test or test suite is approved
- **THEN** `learn_format_profile` ignores the document
- **AND** no text lines or layout anchors are added to the entity's format profile

#### Scenario: Explicit learning bypass during approval
- **WHEN** an approval is executed with learning bypassed (`skip_learning=True`)
- **THEN** the certificate transitions to approved status
- **AND** catalog aliases and format profiles remain completely unchanged

### Requirement: Purge and rebuild tools sanitize contaminated format profiles
The system SHALL provide administrative functionality to purge identified synthetic test certificates and rebuild format profiles strictly from genuine remaining approved certificates.

#### Scenario: Purge synthetic documents and rebuild profiles
- **WHEN** an administrator runs the purge command with `--rebuild-profiles`
- **THEN** known synthetic smoke certificates are purged
- **AND** format profiles for affected entities are rebuilt from scratch using only legitimate approved certificates
