## ADDED Requirements

### Requirement: List and report show the same stored equivalence

The document list and the Excel report SHALL show the certificate's stored equivalence. When the current catalog would produce a different equivalence, the list SHALL indicate the difference and the level the current catalog would give, without changing the displayed or reported value.

#### Scenario: List matches the report
- **WHEN** a certificate's stored equivalence is B2 and a report is generated
- **THEN** the document list and the report both show B2 for that certificate

#### Scenario: Catalog drift is surfaced
- **WHEN** an approved certificate stores B2 and the current catalog rule for its exam and score gives C1
- **THEN** the list shows B2 with an indication that the current catalog would give C1
- **AND** the report shows B2
