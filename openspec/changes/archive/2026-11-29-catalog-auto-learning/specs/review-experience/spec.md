# Spec Delta

## ADDED Requirements

### Requirement: Review detail surfaces catalog learning outcomes

After approval or validation, the review detail SHALL display what catalog
learning produced for that certificate — aliases, exams, equivalences, or
CEFR rule candidates created, and any alias conflicts — using human labels,
not raw JSON.

#### Scenario: Learned entries are visible

- **WHEN** a reviewer opens the detail of an approved certificate whose
  learning created an alias and an exam
- **THEN** the screen lists those learned entries in readable form

#### Scenario: Conflicts are visible for manual resolution

- **WHEN** learning recorded an alias conflict for the certificate
- **THEN** the review detail shows the conflicting literal and both
  catalog targets so the reviewer can resolve it manually

#### Scenario: Nothing learned is stated plainly

- **WHEN** learning produced no new catalog knowledge
- **THEN** the screen indicates that nothing new was learned rather than
  showing an empty or broken section
