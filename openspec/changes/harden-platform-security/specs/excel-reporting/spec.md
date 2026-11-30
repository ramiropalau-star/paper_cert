## ADDED Requirements

### Requirement: Report cells cannot inject spreadsheet formulas

Every text value written to any report sheet SHALL be stored as literal text. A text value that begins with `=`, `+`, `-`, `@`, a tab, or a carriage return SHALL be prefixed with a single quote so spreadsheet applications do not evaluate it. Dates, numbers, and empty values SHALL be written unchanged.

#### Scenario: Formula-like student name is neutralized
- **WHEN** a certificate's student name is `=HYPERLINK("http://example.invalid","x")`
- **THEN** the report cell contains `'=HYPERLINK("http://example.invalid","x")` as text
- **AND** the cell is not a formula

#### Scenario: All dangerous prefixes are covered
- **WHEN** an original filename, certificate code, or reject reason begins with `+`, `-`, `@`, a tab, or a carriage return
- **THEN** the written cell value starts with a single quote followed by the original text

#### Scenario: Every sheet is protected
- **WHEN** formula-like values appear in approved, pending, and rejected certificates
- **THEN** none of the cells in any of the three sheets is a formula

#### Scenario: Ordinary values are unchanged
- **WHEN** a value does not begin with a dangerous character, or is a date
- **THEN** it is written exactly as before
