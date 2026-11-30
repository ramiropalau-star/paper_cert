## ADDED Requirements

### Requirement: Manual validation is a distinct review status

The system SHALL let an authorized reviewer mark a pending certificate as `validated`, meaning a human checked its extracted values, without approving it for the main report. Validation SHALL be recorded as a review event with actor and timestamp, SHALL clear the certificate's unverified-field marks, and SHALL feed catalog learning like approval. A `validated` certificate SHALL remain eligible for approval or rejection, and its document SHALL stay pending review until approved.

#### Scenario: Reviewer validates a pending certificate

- **WHEN** a reviewer validates a pending certificate
- **THEN** its review status becomes `validated` and a validation event records the reviewer and time
- **AND** its document remains pending review and is not included in the main report

#### Scenario: Validated certificate can still be approved or rejected

- **WHEN** a reviewer approves or rejects a `validated` certificate
- **THEN** the transition is accepted and recorded like any approval or rejection

#### Scenario: Validating again is a no-op

- **WHEN** a reviewer validates a certificate that is already `validated`
- **THEN** no state changes and no duplicate event is created

#### Scenario: Approved or rejected certificate cannot be validated

- **WHEN** a reviewer tries to validate an `approved` or `rejected` certificate
- **THEN** the action is refused with a user-visible error

### Requirement: Bulk validate or approve from the gallery

The gallery SHALL let an authorized reviewer select several documents and apply validate or approve to all of them in one action. Each document SHALL go through the same rules as the single-document action; documents that fail SHALL NOT block the others. The result SHALL report how many succeeded and why failures occurred, and SHALL return to the gallery with the active filters preserved.

#### Scenario: Bulk approve applies per document

- **WHEN** a reviewer selects three documents in the gallery and chooses approve, and one lacks a required field
- **THEN** the other two are approved
- **AND** the reviewer sees that two succeeded and one failed with its reason

#### Scenario: Empty selection is refused

- **WHEN** a reviewer submits the bulk action without selecting any document or without a valid action
- **THEN** nothing changes and the gallery shows an error message

#### Scenario: Viewer cannot bulk review

- **WHEN** a user with the viewer role submits a bulk action
- **THEN** the request is refused and no certificate changes

#### Scenario: Filters survive the bulk action

- **WHEN** a bulk action completes on a filtered gallery
- **THEN** the reviewer returns to the gallery with the same filters applied
