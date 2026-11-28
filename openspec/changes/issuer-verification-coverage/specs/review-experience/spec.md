# review-experience Delta

## ADDED Requirements

### Requirement: Document list surfaces source-verification outcome

The documents table SHALL mark each row's source-verification status
(`verified_at_source`, `manually_confirmed`, `self_reported`, `none`) and
SHALL visually flag — with a distinct, attention-grabbing style and a
filterable value — every certificate whose source comparison recorded a
mismatch or whose automated check found field divergence against the
issuer's source.

#### Scenario: Verified rows are identifiable at a glance

- **WHEN** browsing the documents list
- **THEN** each certificate row shows its verification status badge

#### Scenario: Source discrepancies stand out

- **WHEN** a certificate's source comparison status is `mismatch` or its
  automated check recorded a field divergence
- **THEN** the row carries a discrepancy badge and a filterable flag
- **AND** it is distinguishable from plain self-reported rows
