## MODIFIED Requirements

### Requirement: Format profiles learned per issuer and issuance period
The system SHALL maintain format profiles for certifying entities, segmented by issuance year (cohort) and optionally by exam when enough approved samples exist, built exclusively from approved certificates. Each cohort (entity, year or all years, exam or none) SHALL have at most one profile, including under concurrent approvals.

#### Scenario: Approval contributes to the cohort profile
- **WHEN** a certificate is approved
- **THEN** its page text contributes format anchors to the profile of its entity and issuance-year cohort
- **AND** profiles for other cohorts are unaffected

#### Scenario: Insufficient samples keep the profile permissive
- **WHEN** a cohort has fewer approved certificates than the corroboration threshold
- **THEN** the profile contributes no negative evidence and only weakly positive evidence to the format score

#### Scenario: Rejected or unapproved documents never contribute
- **WHEN** a document is rejected, validated without approval, or never approved
- **THEN** its text is never added to any format profile

#### Scenario: Concurrent approvals share one cohort profile
- **WHEN** two certificates of the same cohort are approved at the same time
- **THEN** exactly one profile exists for that cohort afterwards
- **AND** it reflects both approved samples once rebuilt

#### Scenario: Withdrawn approval leaves the cohort
- **WHEN** an approved certificate is rejected or reprocessed
- **THEN** the profiles of its cohorts are rebuilt without it

### Requirement: Format profiles are manageable

Authorized reviewers SHALL be able to list format profiles (entity,
year, exam cohort, sample count, anchors), deactivate or reactivate a
profile, and trigger rescoring of documents affected by the change.
Deactivation SHALL exclude the profile from scoring without deleting it,
and the action SHALL be recorded for audit. Only reviewers or admins
SHALL manage profiles. Rescoring SHALL keep blended confidence and the
`format_mismatch` reason consistent with the new format score.

#### Scenario: Reviewer deactivates a wrong profile

- **WHEN** a reviewer deactivates a profile learned from bad data
- **THEN** subsequent format scoring ignores that profile, documents
  keep their stored scores until rescored, and the deactivation is
  recorded with actor and timestamp

#### Scenario: Viewer cannot manage profiles

- **WHEN** a viewer attempts to deactivate a profile
- **THEN** the request is rejected

#### Scenario: Rescore after reactivation

- **WHEN** a reviewer reactivates a profile and requests rescoring
- **THEN** affected certificates' format scores are recomputed against
  the current active profiles

#### Scenario: Rescore updates confidence and mismatch reason

- **WHEN** rescoring changes a pending or validated certificate's format
  score across the configured threshold
- **THEN** its blended confidence reflects the new score
- **AND** the `format_mismatch` review reason is added or cleared
  accordingly

#### Scenario: Rescore does not reopen finished reviews

- **WHEN** rescoring changes the format score of an approved or rejected
  certificate
- **THEN** its stored score and confidence are updated
- **AND** its review reasons and review status are unchanged

## ADDED Requirements

### Requirement: Bulk approval rebuilds each cohort once

When several certificates are approved in one bulk action, the system SHALL rebuild each affected format-profile cohort once after the approvals rather than once per certificate, and the resulting profiles SHALL equal those produced by approving the certificates one at a time.

#### Scenario: Bulk approval of one cohort

- **WHEN** a reviewer bulk-approves several certificates of the same entity and year
- **THEN** that cohort's profile is rebuilt once for the whole batch
- **AND** its anchors and sample count match sequential approval of the same certificates

#### Scenario: Failed approvals do not contribute

- **WHEN** some certificates in a bulk approval fail to approve
- **THEN** only the cohorts of successfully approved certificates are rebuilt
