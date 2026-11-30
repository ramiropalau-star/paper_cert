## MODIFIED Requirements

### Requirement: Manage equivalences per exam

Reviewers SHALL be able to add, update, and deactivate `Equivalence` rows
for an exam from the catalog UI, including score bands and the accredited
CEFR level. Inactive equivalences SHALL NOT apply during classification.
An exam SHALL have at most one active equivalence without a score band, and
equivalence candidates recorded by catalog learning SHALL be listed as
inactive with their source certificate so a reviewer can activate them.

#### Scenario: Add equivalence to new exam
- **WHEN** a reviewer defines an accredited level (optionally score-banded)
  for an exam
- **THEN** an active `Equivalence` is created and visible in the exam's
  equivalence list
- **AND** subsequent classifications can resolve it

#### Scenario: Deactivate an equivalence
- **WHEN** a reviewer marks an equivalence inactive
- **THEN** it remains visible but flagged inactive
- **AND** classification stops applying it

#### Scenario: Second active unbanded equivalence is refused
- **WHEN** a reviewer adds or activates an unbanded equivalence for an exam
  that already has an active unbanded equivalence
- **THEN** the change is refused with a form error naming the existing rule
- **AND** no equivalence is changed

#### Scenario: Learned candidate is reviewable
- **WHEN** catalog learning recorded an inactive equivalence candidate for
  an exam
- **THEN** the exam's equivalence list shows it as inactive and
  review-derived with its source certificate
- **AND** a reviewer can activate it subject to the same constraints as any
  other equivalence
