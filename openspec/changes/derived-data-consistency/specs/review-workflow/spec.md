## MODIFIED Requirements

### Requirement: Manual correction of extracted data
The system SHALL let an authorized reviewer edit extracted fields and SHALL preserve the previously stored values in the change history.

#### Scenario: Reviewer edits a value
- **WHEN** a reviewer changes an extracted field and saves
- **THEN** the corrected value becomes the record's current value
- **AND** the previous value, reviewer, and timestamp are recorded in the history

#### Scenario: Required fields validated
- **WHEN** a reviewer attempts to approve a record that lacks a required field
- **THEN** the system prevents approval and identifies the missing field

#### Scenario: Derived values follow the edit
- **WHEN** a reviewer changes the exam, score, level, or a catalog link of a pending certificate
- **THEN** the CEFR level, equivalence, review reasons, duplicate flag, and veracity are recomputed in the same save
- **AND** the history entry for the edit includes the recomputed values

#### Scenario: Finalized certificates are not editable
- **WHEN** a reviewer submits an edit for an approved or rejected certificate
- **THEN** the edit is refused with a user-visible error that directs the reviewer to reprocess the document
- **AND** no value or history entry changes

#### Scenario: Stale form is refused
- **WHEN** a reviewer submits an edit form rendered before another change to the same certificate was saved
- **THEN** the edit is refused with a user-visible error asking the reviewer to reload
- **AND** the newer stored values are kept

#### Scenario: Only edited fields are written
- **WHEN** a reviewer saves an edit that changes one field
- **THEN** only that field, the manual-field freezes, and the recomputed derived values are written
- **AND** concurrent changes to other certificate columns are not overwritten

#### Scenario: Inactive catalog entry is kept
- **WHEN** a certificate references a language, entity, or exam that has since been deactivated and the reviewer edits an unrelated field
- **THEN** the edit form offers the current inactive entry as the selected option
- **AND** the certificate keeps that catalog reference and it is not added to the manual-field freezes

### Requirement: Approve and reject records
The system SHALL let an authorized reviewer approve or reject a record, and SHALL record the decision with its actor and timestamp.

#### Scenario: Approval makes record reportable
- **WHEN** a reviewer approves a record
- **THEN** the record is eligible for inclusion in the main Excel report

#### Scenario: Rejection excludes record
- **WHEN** a reviewer rejects a record
- **THEN** the record is excluded from the main Excel report
- **AND** the rejection and its reason are recorded

#### Scenario: Decision is checked against the stored status
- **WHEN** one reviewer rejects a pending certificate and another reviewer then approves it from a page loaded before the rejection
- **THEN** the approval is refused with a user-visible error
- **AND** the certificate and document stay rejected with only the rejection recorded

#### Scenario: Learning skips a certificate that is no longer approved
- **WHEN** a certificate is rejected before the catalog learning of its earlier approval runs
- **THEN** catalog learning does not run for that certificate

### Requirement: Optional reclassification after resolution

After a successful resolution the reviewer SHALL be offered (or the action
SHALL perform) a reclassification of that document so dependent fields
(level, equivalence, format cohort, review reasons) are recomputed. Manual
field freezes SHALL still be respected. Reclassification SHALL NOT change
the document's processing state and SHALL NOT call the extraction model.

#### Scenario: Reclassify after resolving entity
- **WHEN** resolution completes and reclassification is triggered
- **THEN** classification re-runs against the updated catalog links
- **AND** review reasons are recomputed (e.g., `unknown_entity` clears)

#### Scenario: Reclassification keeps the document in review
- **WHEN** a pending-review document is reclassified after a resolution
- **THEN** the document remains in `pending_review` throughout and no intermediate state is persisted
- **AND** no model call is made during the request

## ADDED Requirements

### Requirement: Duplicate flags follow the certificates they reference

The system SHALL keep the `possible_duplicate` flag consistent on both certificates of a duplicate pair while they are not finalized, and SHALL clear or re-point the flag of every certificate that referenced a certificate when that certificate is rejected or its identity fields change.

#### Scenario: Original is flagged too
- **WHEN** a new certificate is detected as a duplicate of a pending certificate
- **THEN** both certificates show the `possible_duplicate` reason
- **AND** the new certificate references the earlier one

#### Scenario: Rejecting the original clears the flag
- **WHEN** the referenced certificate is rejected and no other live certificate matches
- **THEN** the duplicate reference and `possible_duplicate` reason are removed from the certificate that pointed to it

#### Scenario: Editing identity clears a stale flag
- **WHEN** a reviewer corrects the certificate code so the certificate no longer matches its referenced original
- **THEN** the duplicate reference and reason are removed from both certificates
