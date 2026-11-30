## ADDED Requirements

### Requirement: OCR memory use is bounded by input limits

The OCR service SHALL reject an upload larger than its configured maximum without buffering more than that maximum, SHALL reject a document whose page or frame count exceeds the page limit before decoding its pages, SHALL reject images whose decoded size exceeds a configured pixel limit, and SHALL cap the rendered size of each PDF page by the same pixel limit.

#### Scenario: Oversized upload is rejected early
- **WHEN** a client uploads a file larger than the configured maximum upload size
- **THEN** the service responds with a structured `file_too_large` error
- **AND** it stops reading the body once the limit is exceeded

#### Scenario: Too many frames are rejected before decoding
- **WHEN** a multi-frame image has more frames than the page limit
- **THEN** the service responds with the too-many-pages error
- **AND** no frame is decoded

#### Scenario: Decompression bomb is rejected
- **WHEN** an image declares dimensions above the configured pixel limit
- **THEN** the service responds with a structured error instead of decoding it

#### Scenario: Large PDF page is rendered within the pixel limit
- **WHEN** a PDF page is large enough that the default render scale would exceed the pixel limit
- **THEN** the page is rendered at a reduced scale that stays within the limit
- **AND** its text is still returned

### Requirement: Clients cannot raise the OCR page limit

The OCR service SHALL treat a client-supplied page limit only as a further restriction. The effective limit SHALL be the smaller of the client value and the server's configured page limit.

#### Scenario: Larger client limit is clamped
- **WHEN** a client requests a page limit above the server's configured limit
- **THEN** the server's configured limit is enforced

#### Scenario: Smaller client limit is honored
- **WHEN** a client requests a page limit below the server's configured limit
- **THEN** the client's limit is enforced
