## MODIFIED Requirements

### Requirement: Extraction consumes active aliases

The extraction pipeline SHALL incorporate the active aliases applicable to a document, as scoped by "Aliases can be scoped globally or per entity", when building the model instruction and when running deterministic field fallbacks, so a newly taught label can recover a field that was previously empty or unverified. Aliases SHALL be presented to the model as additional label examples for their field and SHALL NOT weaken verbatim-evidence validation.

#### Scenario: Taught alias recovers an empty field on reprocess

- **WHEN** a reviewer teaches an alias for a field that was empty and
  reprocesses the document
- **THEN** the extraction considers the alias and, if the label is present
  in the document text, fills the field

#### Scenario: Alias does not fabricate data

- **WHEN** an alias is configured but the document does not contain the
  label or a plausible value near it
- **THEN** the field remains empty and no value is inferred

#### Scenario: Global alias appears in the extraction instruction

- **WHEN** an active global alias exists for the student name field
- **THEN** the extraction instruction lists it as an additional label
  example for that field

#### Scenario: Alias-derived values still require evidence

- **WHEN** a value is recovered through an alias
- **THEN** it carries evidence from the document text like any other
  extracted value, and unverifiable evidence still marks the field
  unverified rather than discarding the value
