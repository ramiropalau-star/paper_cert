## MODIFIED Requirements

### Requirement: View modules stay focused

View modules SHALL keep HTTP handling concerns together and delegate filtering/query construction to dedicated helpers or modules. No individual view module SHALL exceed 800 lines, and an automated test SHALL enforce that limit. Larger view modules SHALL be split into focused packages or modules by concern.

#### Scenario: Document list filtering is extracted
- **WHEN** the document list view applies its filters
- **THEN** the filter logic lives outside the main view module or in a clearly separated helper
- **AND** view behavior is unchanged for valid parameters

#### Scenario: Oversized view module is split
- **WHEN** a view module grows beyond 800 lines
- **THEN** it is split into a package or focused modules by concern
- **AND** URL routes and view behavior are unchanged

#### Scenario: Size limit is enforced by the test suite
- **WHEN** the test suite runs and any view module exceeds 800 lines
- **THEN** the size check fails and names the offending module
