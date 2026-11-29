# Spec Delta

## ADDED Requirements

### Requirement: Auto-created exams capture printed literal aliases

When catalog learning creates an `Exam` from an approved certificate's
unresolved exam literal, the system SHALL also register that literal as an
`ExamAlias` of the new exam when the normalized literal differs from the
exam name, so subsequent printing variants resolve to the same exam.

#### Scenario: Variant resolves after learning

- **WHEN** learning creates an exam named "Prova Homologada - Nivell A2"
  from literal "Prova homologada - Nivell A2"
- **THEN** an alias covering the printed variant exists
- **AND** a later certificate printing that variant resolves to the exam

#### Scenario: Alias creation is idempotent

- **WHEN** the same certificate is re-approved or reprocessed
- **THEN** no duplicate exam or exam alias is created

### Requirement: Learning alias conflicts are explicit outcomes

When a literal to be learned already maps to a different catalog entry, the
system SHALL record the conflict in the learning outcome (which is stored
with the review event) rather than skipping it silently, and SHALL NOT
create the conflicting alias.

#### Scenario: Conflicting alias is reported

- **WHEN** approval learns a literal that already aliases a different
  catalog entry
- **THEN** the learning outcome lists the conflict with both targets
- **AND** no alias is created or reassigned
