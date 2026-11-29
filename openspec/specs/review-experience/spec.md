# review-experience Specification

## Purpose
Defines how the document review screen communicates reasons, confidence, warnings, status, and actions so a reviewer can decide without translating internal codes.

## Requirements

### Requirement: Review reasons use human labels and explanations

The review screen SHALL present each known review reason with a human label and a short explanation of what the reviewer should check. The raw reason code SHALL NOT be the primary visible text.

#### Scenario: Known reason is explained
- **WHEN** a certificate has the `low_confidence` reason
- **THEN** the screen shows a readable label and an explanation
- **AND** it does not show the raw code as the main text

#### Scenario: Multiple reasons are readable
- **WHEN** a certificate has several review reasons
- **THEN** each reason is shown once with its label and explanation
- **AND** duplicate codes are not repeated

### Requirement: Unknown reasons degrade without leaking codes

The review screen SHALL show a generic review message for a reason code it does not recognize. It MAY expose the raw code in a secondary detail for diagnostics, but the primary text SHALL remain understandable.

#### Scenario: Unknown reason is generic
- **WHEN** a review reason has no mapping
- **THEN** the screen shows a generic "requires manual review" message
- **AND** the raw code is not the primary text

### Requirement: Confidence is shown as a percentage with a quality label

The review screen SHALL display extraction confidence as a percentage and a high, medium, or low label. The raw decimal MAY remain available in a secondary detail, but it SHALL NOT be the only representation.

#### Scenario: Confidence is readable
- **WHEN** a certificate has confidence `0.87`
- **THEN** the screen shows `87%` and a quality label
- **AND** the raw decimal is not the primary value

#### Scenario: Missing confidence is explicit
- **WHEN** a certificate has no confidence value
- **THEN** the screen shows a clear "not available" state
- **AND** it does not show `0%` as if it were measured

### Requirement: Warnings point to the field they affect

The review screen SHALL associate each mapped warning with the field it concerns and SHALL provide an explicit "no observations" state when there are no review reasons.

#### Scenario: Warning points to its field
- **WHEN** the `unknown_language` reason is present
- **THEN** the warning is shown next to the language field or links to it
- **AND** the reviewer can find the affected field without guessing

#### Scenario: No observations are explicit
- **WHEN** a certificate has no review reasons
- **THEN** the screen shows a clear no-observations message
- **AND** it does not render an empty list

### Requirement: Destructive review actions require explicit confirmation

The review screen SHALL require an explicit confirmation before reprocessing a document. It SHALL keep the rejection reason required. A request without the confirmation SHALL NOT reprocess the document and SHALL show a clear message.

#### Scenario: Reprocess requires confirmation
- **WHEN** a reviewer submits the reprocess action without confirming
- **THEN** the document is not reprocessed
- **AND** the screen explains that confirmation is required

#### Scenario: Confirmed reprocess proceeds
- **WHEN** a reviewer confirms the reprocess action
- **THEN** the document is reprocessed through the existing pipeline

### Requirement: Status and actions are accessible and unambiguous

Every review status badge SHALL include text, not color alone. Every review action SHALL have an accessible name that states its effect, and the review screen SHALL remain operable by keyboard.

#### Scenario: Status is not color-only
- **WHEN** a document is shown as approved, rejected, pending, or in error
- **THEN** the status text is present in the badge
- **AND** the meaning does not depend on color alone

#### Scenario: Actions are keyboard operable
- **WHEN** a reviewer navigates the review actions with the keyboard
- **THEN** each action is reachable and has a visible focus state
- **AND** each action's accessible name states what it does

### Requirement: Catalog-pending badge on unresolved literals

The document list, gallery, and review detail SHALL mark records whose
`entity`, `exam`, or `language` literal failed catalog resolution with a
visible "catálogo pendiente" indicator, distinct from generic review
warnings. Resolved records SHALL NOT show the badge.

#### Scenario: Unresolved entity shows badge
- **WHEN** a certificate has `entity = NULL` and an `entity_literal`
- **THEN** the list row, gallery card, and detail page show the
  catalog-pending indicator

#### Scenario: Resolved entity hides badge
- **WHEN** the certificate's entity literal resolved to a catalog `Entity`
- **THEN** no catalog-pending indicator is shown for that field

### Requirement: Unresolved-catalog filter

The document queue SHALL offer a filter that lists only documents with at
least one unresolved catalog reference (`entity`, `exam`, or `language`
literal without a matching foreign key), combinable with existing filters.

#### Scenario: Filter pending catalog work
- **WHEN** a reviewer applies the unresolved-catalog filter
- **THEN** only documents with at least one unresolved catalog literal are
  listed
- **AND** the filter combines with state/search/other filters using AND
  semantics

### Requirement: Documents table offers quick document preview

The documents list SHALL show a lazy-loaded inline thumbnail for each document
that has an original, without requiring a click to reveal it. Activating the
thumbnail SHALL open the review detail. A separate zoom action SHALL open the
document in a modal overlay for enlargement, using the same rendered source as
the gallery view. The modal SHALL be dismissible via close control, backdrop
click, and keyboard, and SHALL NOT interfere with row navigation or existing
filters.

#### Scenario: Thumbnail is visible without a click

- **WHEN** the documents list renders a document with an original
- **THEN** its thumbnail is visible in the row
- **AND** no preview action is required to reveal it

#### Scenario: Thumbnail opens the review detail

- **WHEN** a reviewer activates a document thumbnail
- **THEN** the review detail for that document opens

#### Scenario: Preview opens from the list

- **WHEN** a reviewer activates the preview action on a document row
- **THEN** a modal shows the document render at a readable size
- **AND** closing it returns to the unchanged list with filters preserved

#### Scenario: Zoom opens the document overlay

- **WHEN** a reviewer activates the separate zoom action
- **THEN** a modal shows the document at a readable size
- **AND** closing it returns to the unchanged list with filters preserved

#### Scenario: Preview is keyboard accessible

- **WHEN** a reviewer opens the zoom overlay and presses Escape
- **THEN** the modal closes and focus returns to the triggering control

#### Scenario: Missing original shows a placeholder

- **WHEN** a document has no original available
- **THEN** the row shows a neutral placeholder instead of a broken thumbnail

### Requirement: Documents table columns are filterable and sortable

The documents table SHALL allow reviewers to filter rows by typing into per-column
text filters and to sort rows ascending or descending by activating a column
header. Filtering and sorting SHALL operate client-side over the rendered rows,
compose with each other and with the existing server-side GET filters, and SHALL
preserve the current page state.

#### Scenario: Column filter narrows rows

- **WHEN** a reviewer types text into a column filter
- **THEN** only rows whose cell in that column contains the text remain visible
- **AND** the row count reflects the visible subset

#### Scenario: Header click togggles sort direction

- **WHEN** a reviewer activates a sortable column header
- **THEN** rows reorder ascending by that column's value
- **AND** activating it again reverses to descending, with a visible indicator

#### Scenario: Client filters compose with server filters

- **WHEN** server-side filters are active and a reviewer applies a column filter
- **THEN** the visible rows are the intersection of both filter sets

### Requirement: Documents table paginates client-side

The documents table SHALL paginate the rendered rows client-side, showing 10
rows per page by default. A page-size control SHALL let the reviewer choose a
different number of rows per page or view all rows at once. Pagination SHALL
compose with column filters and sorting — filters and sort apply to the full
result set before paging — and SHALL reset to the first page when the result
set changes.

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

### Requirement: Teach-alias action on unresolved fields

The review detail page SHALL offer a teach-alias action next to fields that
are empty or marked unverified. The action SHALL let the reviewer enter the
label exactly as printed on the document and SHALL offer an entity scope
option only when the document's entity is resolved. Submitting SHALL create
the alias and offer to reprocess the document.

#### Scenario: Reviewer teaches alias from review

- **WHEN** a reviewer opens teach-alias on an empty student name field,
  enters the printed label, and confirms
- **THEN** an active alias is created for that field and the reviewer is
  offered a reprocess action

#### Scenario: Scope option only when entity is known

- **WHEN** the document's entity is unresolved
- **THEN** the teach-alias form does not offer entity scoping and the alias
  is saved globally

### Requirement: Reprocess surfaces mapping outcome

After reprocessing triggered from teach-alias, the review detail SHALL show
which fields changed value, so the reviewer can validate that the taught
mapping worked before approving. If the field remains empty, the reviewer
SHALL be able to teach another alias or edit the field manually.

#### Scenario: Successful mapping is visible

- **WHEN** reprocessing fills the previously empty field via the taught
  alias
- **THEN** the detail page shows the new value and the change is recorded
  in the review history

#### Scenario: Failed mapping keeps manual path open

- **WHEN** reprocessing still leaves the field empty
- **THEN** the reviewer can teach another alias or enter the value manually
  without losing the document state

### Requirement: Review displays verification status and artifacts

The review detail page SHALL show the verification status badge
(`none`/`self_reported`/`verified_at_source`/`manually_confirmed`), the
verification code, and the verification URL as a clickable link, plus who
confirmed and when for manual confirmations.

#### Scenario: Reviewer sees verification panel

- **WHEN** a certificate has a verification code and URL
- **THEN** the detail page shows the status badge, code, and a link to the
  issuer verification page

### Requirement: Reviewer confirms source verification manually

The review detail page SHALL offer a "verified at source" action to
reviewer+ roles that records actor and timestamp, and SHALL allow
unconfirming while preserving history.

#### Scenario: Confirm action records actor

- **WHEN** a reviewer clicks "verified at source"
- **THEN** the certificate status becomes `manually_confirmed` and the
  review history records the actor and timestamp

### Requirement: Low format confidence is visually flagged in the table

The documents table SHALL visually distinguish rows whose certificate
format confidence is low (format score below threshold), using color or
an equivalent non-color cue, so reviewers can prioritize them without
opening each document.

#### Scenario: Warning row stands out

- **WHEN** scanning the document list
- **THEN** rows with low format confidence are immediately distinguishable
  from high-confidence rows

#### Scenario: Meaning is accessible

- **WHEN** a row is flagged for low format confidence
- **THEN** a tooltip, label, or badge explains that the document's layout
  does not match the expected issuer format

### Requirement: Numeric veracity is visible in list and detail

The document list and review detail SHALL display the certificate's veracity
score as a numeric value with a high, medium, or low quality label. The list
row color SHALL derive from the veracity band, not from format alone, while the
format score remains separately visible. A missing score SHALL be shown as
"not available", not as zero.

#### Scenario: List shows the veracity value

- **WHEN** a certificate has a veracity score
- **THEN** its row shows the numeric value and quality label
- **AND** the row color matches the veracity band

#### Scenario: Detail shows the veracity value

- **WHEN** a reviewer opens a certificate
- **THEN** the detail shows the numeric veracity score and its quality label
- **AND** the format score remains visible as a separate indicator

#### Scenario: Missing score is explicit

- **WHEN** a certificate has no veracity score
- **THEN** the UI shows "not available"
- **AND** it does not show `0` as if it were measured

### Requirement: Veracity breakdown uses human labels

The review detail SHALL show the veracity score's components — source
verification, format/profile match, label-value consistency, and extraction
evidence — with human labels and short explanations. The raw component codes
SHALL NOT be the primary visible text.

#### Scenario: Reviewer inspects the breakdown

- **WHEN** a reviewer opens the veracity breakdown
- **THEN** each component is shown with a readable label and value
- **AND** the weakest component is identifiable

#### Scenario: Unknown component degrades without leaking codes

- **WHEN** a component has no mapping
- **THEN** the screen shows a generic label
- **AND** the raw code is not the primary text

### Requirement: Source document is visible by default in review

The review detail SHALL display the source document alongside the extracted
data on initial load, without requiring an extra click to reveal it. A zoom or
open-original action MAY be offered for enlargement, but it SHALL NOT be the
only way to see the document. When no original is available, the screen SHALL
say so clearly.

#### Scenario: Review opens with the document visible

- **WHEN** a reviewer opens a document that has an original
- **THEN** the source document is rendered with the extracted data
- **AND** no "show image" click is required

#### Scenario: Zoom is optional

- **WHEN** a reviewer wants a larger view
- **THEN** a zoom or open-original action is available
- **AND** the default view already shows the document

#### Scenario: Missing original is explained

- **WHEN** a document has no original available
- **THEN** the review screen shows a clear message instead of an empty frame

### Requirement: Review layout keeps source and data together

On wide screens the review detail SHALL show the source document and the
extracted data side by side. On narrow screens the document MAY stack with the
data, but it SHALL still be rendered on initial load rather than hidden behind
a click.

#### Scenario: Wide screen shows both panels

- **WHEN** the review detail is opened on a wide screen
- **THEN** the source document and extracted data are visible together

#### Scenario: Narrow screen keeps the document rendered

- **WHEN** the review detail is opened on a narrow screen
- **THEN** the source document is rendered in the stacked layout
- **AND** the reviewer does not need a separate click to load it

### Requirement: High veracity never bypasses review

A high veracity score SHALL NOT approve, validate, or deliver a certificate by
itself. Approval SHALL require an explicit reviewer action, and the UI SHALL
keep the normal review reasons visible even when the veracity score is high.

#### Scenario: High score still requires a decision

- **WHEN** a certificate has a high veracity score
- **THEN** it remains in the review flow until a reviewer acts
- **AND** the review reasons are still shown

#### Scenario: High score does not hide warnings

- **WHEN** a certificate has a high veracity score but a missing or unverified
  critical field
- **THEN** the warning remains visible
- **AND** the certificate is not auto-approved

### Requirement: Convocatoria filtering in document list

The document list SHALL offer a convocatoria selector including "Todas", the current convocatoria, each historical convocatoria by name, and "Sin convocatoria". The selector SHALL combine with existing filters (state, entity, verification, dates).

#### Scenario: Default view shows current convocatoria

- **WHEN** a reviewer opens the document list and a convocatoria is open
- **THEN** documents are filtered to the current convocatoria by default, with an option to show all

#### Scenario: Historical convocatoria browsing

- **WHEN** a reviewer selects a closed convocatoria
- **THEN** only its documents are listed, preserving sort, filters, and pagination

### Requirement: Convocatoria column

The document list SHALL display the document's convocatoria (name or "—" when unassigned) as a column.

#### Scenario: Row shows its convocatoria

- **WHEN** browsing any convocatoria-filtered or unfiltered list
- **THEN** each row identifies its convocatoria

### Requirement: Student and NPA search

The document list search SHALL match student name, original filename, AND the document's NPA identifier, so a reviewer can find all certificates of a student across convocatorias.

#### Scenario: NPA lookup returns history

- **WHEN** a reviewer searches by a student's NPA
- **THEN** all documents carrying that NPA are listed regardless of convocatoria, each row showing its convocatoria so validated certificates from previous periods are visible

### Requirement: Student certificate history

The system SHALL provide a way to see all certificates of a single student (by NPA or name) grouped or filterable by convocatoria, including each certificate's validation status (verified at source, manually confirmed, self-reported, pending).

#### Scenario: History across convocatorias

- **WHEN** a reviewer looks up a student with certificates in multiple convocatorias
- **THEN** every certificate appears with its convocatoria, exam, and validation status

### Requirement: Document list surfaces source-verification outcome

The documents table SHALL mark each row source-verification status
(`verified_at_source`, `manually_confirmed`, `self_reported`, `none`) and
SHALL visually flag — with a distinct, attention-grabbing style and a
filterable value — every certificate whose source comparison recorded a
mismatch or whose automated check found field divergence against the
issuers source.

#### Scenario: Verified rows are identifiable at a glance

- **WHEN** browsing the documents list
- **THEN** each certificate row shows its verification status badge

#### Scenario: Source discrepancies stand out

- **WHEN** a certificate source comparison status is `mismatch` or its
  automated check recorded a field divergence
- **THEN** the row carries a discrepancy badge and a filterable flag
- **AND** it is distinguishable from plain self-reported rows

### Requirement: Unclear-date reason is presented distinctly from ambiguous dates

The review screen SHALL present the `unclear_date` reason with its own
human label and explanation indicating the printed date text appears
corrupted or incomplete (for example by OCR), distinct from the
`ambiguous_date` explanation about unresolved day/month ordering.

#### Scenario: Unclear date explains corruption

- **WHEN** a certificate carries the `unclear_date` reason
- **THEN** the review screen shows a label and explanation describing
  unreadable or incomplete date text
- **AND** it does not reuse the ambiguous-date explanation

#### Scenario: Both date reasons can coexist legibly

- **WHEN** a certificate carries both `unclear_date` and `ambiguous_date`
- **THEN** each reason is shown once with its own label and explanation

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
