## ADDED Requirements

### Requirement: Equivalence score bounds are validated

When a reviewer adds or updates an equivalence, each score bound SHALL be empty or a non-negative decimal with at most four integer digits and two decimal places. Any other value SHALL be rejected with a visible error, and the equivalence SHALL NOT be saved or have that bound replaced by an empty value.

#### Scenario: Typo in a band bound is rejected
- **WHEN** a reviewer submits `16O` as the minimum score of a banded equivalence
- **THEN** the change is refused with a visible error naming the invalid bound
- **AND** the stored equivalence keeps its previous bounds

#### Scenario: Out-of-range bound is rejected without a server error
- **WHEN** a reviewer submits `1e7` or a negative number as a score bound
- **THEN** the change is refused with a visible error
- **AND** no server error occurs


### Requirement: Catalog changes propagate to certificates

After a reviewer adds, updates, or deactivates an equivalence, or changes an entity's date order, the system SHALL recompute the derived values of the affected non-finalized certificates and SHALL report how many were updated and how many approved certificates now differ from the catalog. Loading official CEFR rules with reclassification SHALL use the same recomputation, including CEFR discrepancy and equivalence, and SHALL record each change in the review history.

#### Scenario: Equivalence edit updates pending certificates
- **WHEN** a reviewer changes the accredited level of an equivalence used by a pending certificate
- **THEN** the pending certificate's stored equivalence equals the new level
- **AND** the confirmation message states the number of updated certificates

#### Scenario: Approved certificates are reported, not changed
- **WHEN** the same change affects an approved certificate
- **THEN** the approved certificate keeps its stored equivalence
- **AND** the confirmation message states the number of approved certificates with drift

#### Scenario: Date order change re-parses ambiguous dates
- **WHEN** a reviewer changes an entity's date order to day-first
- **THEN** pending certificates of that entity with ambiguous numeric dates are re-parsed with the new order and their date reasons are recomputed

#### Scenario: Rule loader recomputes with audit
- **WHEN** an operator loads official CEFR rules with reclassification
- **THEN** non-finalized certificates have their CEFR level, equivalence, and review reasons (including `cefr_discrepancy`) recomputed
- **AND** each changed certificate has a recompute event in its history
- **AND** approved and rejected certificates are left unchanged unless the operator explicitly includes approved certificates
