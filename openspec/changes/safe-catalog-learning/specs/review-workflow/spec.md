## ADDED Requirements

### Requirement: Only approval feeds catalog learning
Approving a certificate SHALL trigger catalog learning as part of the same operation, and the review history SHALL record that learning occurred. Validating a certificate without approving it SHALL NOT trigger learning. Rejecting or reprocessing a previously approved certificate SHALL retract its learning, and the review history SHALL record what was retracted or kept.

#### Scenario: Approval records learning outcome
- **WHEN** a reviewer approves a certificate
- **THEN** catalog learning runs for that certificate
- **AND** the review history records which catalog entries, aliases, or rules were learned (or that none were needed)

#### Scenario: Learning failure does not block approval
- **WHEN** catalog learning encounters an error
- **THEN** the approval still completes
- **AND** the learning failure is recorded for follow-up with the failing step

#### Scenario: Validation does not teach
- **WHEN** a reviewer validates a manually corrected certificate without approving it
- **THEN** catalog learning does not run
- **AND** it runs with the same rules when the certificate is later approved

#### Scenario: Rejecting an approved certificate retracts learning
- **WHEN** a reviewer rejects a certificate that was previously approved
- **THEN** the rejection completes even if retraction fails
- **AND** the review history records which learned entries were retracted and which were kept

#### Scenario: Reprocessing an approved certificate retracts learning
- **WHEN** a user reprocesses a document whose certificate was approved
- **THEN** the certificate's learning is retracted as it returns to pending review
- **AND** the review history records the retraction outcome

## REMOVED Requirements

### Requirement: Approval feeds catalog learning
**Reason**: Its "Validation also teaches" scenario let unapproved certificates contribute catalog knowledge, contradicting catalog-learning, and it had no answer for approvals that are later withdrawn.
**Migration**: Replaced by "Only approval feeds catalog learning", which keeps the approval-outcome and failure scenarios, stops learning on validation, and retracts learning when an approved certificate is rejected or reprocessed.
