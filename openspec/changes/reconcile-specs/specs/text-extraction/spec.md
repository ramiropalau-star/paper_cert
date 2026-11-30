## ADDED Requirements

### Requirement: Text acquisition provenance is recorded per page
The system SHALL record, for each processed document and each of its pages, whether text came from embedded PDF text or from OCR. The application's OCR stage SHALL NOT produce or store a replacement copy of the document; the original SHALL remain available and unchanged.

#### Scenario: Provenance exposed to users
- **WHEN** a user views a processed document
- **THEN** the interface clearly indicates whether the text was obtained from the PDF or through OCR

#### Scenario: Per-page method recorded
- **WHEN** a multi-page document has some pages with embedded text and others recognized by OCR
- **THEN** each stored page records the method that produced its text

#### Scenario: Original unchanged after OCR
- **WHEN** a document's text is obtained through OCR
- **THEN** the OCR stage stores only page text, not a processed copy of the file
- **AND** the original file remains available and unchanged

## MODIFIED Requirements

### Requirement: Flag unusable input for manual review
The system SHALL flag a document for manual review, with a specific reason, when its acquired text has fewer usable characters than the configured minimum, when the OCR engine reports low quality or a mean confidence below the configured threshold, or when OCR does not return every page in order.

#### Scenario: Insufficient OCR result routed to review
- **WHEN** OCR or embedded-text extraction yields fewer usable characters than the configured minimum
- **THEN** the document is marked for manual review with the `insufficient_text` reason
- **AND** the document is not presented as successfully extracted

#### Scenario: Low OCR confidence is flagged
- **WHEN** OCR returns text whose quality is reported low or whose mean confidence is below the configured threshold
- **THEN** the document records the `low_ocr_confidence` reason, which is shown to the reviewer

#### Scenario: Missing OCR pages are flagged
- **WHEN** OCR does not return every page of the document in order
- **THEN** the document records the `incomplete_ocr` reason
- **AND** it is not presented as successfully extracted

#### Scenario: Review retains the original
- **WHEN** a document is flagged for manual review because its text is unusable
- **THEN** the original file remains accessible to the reviewer

## REMOVED Requirements

### Requirement: Record text acquisition provenance
**Reason**: Required relating a generated OCR copy to its original, but the OCR stage produces no copy; only page text is stored.
**Migration**: Replaced by "Text acquisition provenance is recorded per page"; the original stays the only stored file.
