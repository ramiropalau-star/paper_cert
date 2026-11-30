## ADDED Requirements

### Requirement: Documents table filters and sorts columns client-side

The documents table SHALL allow reviewers to filter rows by typing into per-column
text filters and to sort rows ascending or descending by activating a column
header. Filtering and sorting SHALL operate client-side over the rendered rows,
compose with each other and with the existing server-side GET filters, and SHALL
preserve the reviewer's chosen page size. Changing a column filter or the sort
SHALL return the table to its first page.

#### Scenario: Column filter narrows rows

- **WHEN** a reviewer types text into a column filter
- **THEN** only rows whose cell in that column contains the text remain visible
- **AND** the row count reflects the visible subset

#### Scenario: Header click toggles sort direction

- **WHEN** a reviewer activates a sortable column header
- **THEN** rows reorder ascending by that column's value
- **AND** activating it again reverses to descending, with a visible indicator

#### Scenario: Client filters compose with server filters

- **WHEN** server-side filters are active and a reviewer applies a column filter
- **THEN** the visible rows are the intersection of both filter sets

#### Scenario: Sorting returns to the first page

- **WHEN** a reviewer is on a later page and changes the sort column or direction
- **THEN** the table shows the first page of the re-sorted rows
- **AND** the selected page size is unchanged

## MODIFIED Requirements

### Requirement: Destructive review actions require explicit confirmation

The review screen SHALL require an explicit confirmation before reprocessing or re-extracting a document, and the server SHALL enforce that confirmation; a client-side dialog alone SHALL NOT be sufficient. It SHALL keep the rejection reason required. A request without the confirmation SHALL NOT reprocess or re-extract the document and SHALL show a clear message.

#### Scenario: Reprocess requires confirmation
- **WHEN** a reviewer submits the reprocess action without confirming
- **THEN** the document is not reprocessed
- **AND** the screen explains that confirmation is required

#### Scenario: Confirmed reprocess proceeds
- **WHEN** a reviewer confirms the reprocess action
- **THEN** the document is reprocessed through the existing pipeline

#### Scenario: Re-extract without confirmation is refused server-side
- **WHEN** a re-extract request reaches the server without the confirmation field (for example with JavaScript disabled or from a crafted request)
- **THEN** the document is not re-extracted and its states and fields are unchanged
- **AND** the screen explains that confirmation is required

#### Scenario: Confirmed re-extract proceeds
- **WHEN** a reviewer confirms the re-extract action
- **THEN** the document is re-extracted directly as specified by certificate-extraction

### Requirement: Documents table paginates client-side

The documents table SHALL paginate the rendered rows client-side, showing 10
rows per page by default. A page-size control SHALL let the reviewer choose a
different number of rows per page or view all rows at once. Pagination SHALL
compose with column filters and sorting — filters and sort apply to the full
result set before paging — and SHALL reset to the first page when the result
set or its order changes, while keeping the chosen page size.

#### Scenario: Default page size is ten rows

- **WHEN** the documents list renders more than ten rows
- **THEN** only the first ten are visible with pagination controls
- **AND** the controls indicate the current page and total pages

#### Scenario: Reviewer changes page size or views all

- **WHEN** the reviewer selects a different page size or "view all"
- **THEN** the table renders that many rows per page, or every filtered row
- **AND** the choice persists for the session

#### Scenario: Filtering resets pagination

- **WHEN** a column filter or server-side filter changes the result set
- **THEN** the table returns to the first page of the new result set

### Requirement: Convocatoria filtering in document list

The document list SHALL offer a convocatoria selector including "Todas", the current convocatoria, each historical convocatoria by name, and "Sin convocatoria". The selector SHALL combine with existing filters (state, entity, verification, dates). When no convocatoria is selected explicitly, the list SHALL default to the current convocatoria, except when a search term is present (see "Student and NPA search").

#### Scenario: Default view shows current convocatoria

- **WHEN** a reviewer opens the document list without a search term and a convocatoria is open
- **THEN** documents are filtered to the current convocatoria by default, with an option to show all

#### Scenario: Historical convocatoria browsing

- **WHEN** a reviewer selects a closed convocatoria
- **THEN** only its documents are listed, preserving the other filters, the sort, and the chosen page size

### Requirement: Student and NPA search

The document list search SHALL match student name, original filename, AND the document's NPA identifier, so a reviewer can find all certificates of a student across convocatorias. A search SHALL NOT apply the default current-convocatoria filter; a convocatoria the reviewer selected explicitly SHALL still apply.

#### Scenario: NPA lookup returns history

- **WHEN** a reviewer searches by a student's NPA without selecting a convocatoria
- **THEN** all documents carrying that NPA are listed regardless of convocatoria, each row showing its convocatoria so validated certificates from previous periods are visible

#### Scenario: Name search ignores the default convocatoria

- **WHEN** a convocatoria is open and a reviewer searches by student name without selecting a convocatoria
- **THEN** matching documents from every convocatoria, including unassigned ones, are listed

#### Scenario: Explicit convocatoria narrows a search

- **WHEN** a reviewer searches by NPA and explicitly selects a convocatoria
- **THEN** only matching documents of that convocatoria are listed

### Requirement: Student certificate history

The system SHALL provide a way to see all certificates of a single student (by NPA or name) filterable by convocatoria, including each certificate's convocatoria, exam, review status, and source-verification status. The document list search defined in "Student and NPA search" SHALL satisfy this requirement; no separate history page is required.

#### Scenario: History across convocatorias

- **WHEN** a reviewer searches the document list for a student with certificates in multiple convocatorias
- **THEN** every certificate appears with its convocatoria, exam, review status, and source-verification status

#### Scenario: History narrowed to one convocatoria

- **WHEN** the reviewer then selects one convocatoria
- **THEN** only that student's certificates in that convocatoria remain listed

## REMOVED Requirements

### Requirement: Low format confidence is visually flagged in the table
**Reason**: Duplicates certificate-format-profiles "Format score visible in the document list", which owns the low-format row warning; its non-color accessible cue is folded into that requirement in this change.
**Migration**: Refer to certificate-format-profiles "Format score visible in the document list"; no behavior change.

### Requirement: Documents table columns are filterable and sortable
**Reason**: Its description required preserving the current page state, contradicting "Documents table paginates client-side" (reset to the first page), and a scenario name contained a typo.
**Migration**: Replaced by "Documents table filters and sorts columns client-side", which keeps the same filter and sort behavior and resets to the first page while keeping the page size.
