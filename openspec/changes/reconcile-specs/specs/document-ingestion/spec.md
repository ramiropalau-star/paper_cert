## ADDED Requirements

### Requirement: Documents added in Paperless are ingested via webhook

The system SHALL accept a Paperless-ngx "document added" webhook on an internal endpoint authenticated by the internal token, download the original, validate it like an upload, and create a document already in `stored` state linked to the Paperless document, assigned to the current convocatoria, and queued for processing. Deduplication SHALL apply by Paperless document id and by content fingerprint.

#### Scenario: New Paperless document is ingested

- **WHEN** Paperless posts a "document added" webhook with a valid internal token for a document the application does not know
- **THEN** the application creates one document in `stored` state linked to that Paperless id and the current convocatoria
- **AND** processing is triggered for it

#### Scenario: Known Paperless document is not duplicated

- **WHEN** the webhook names a Paperless document already linked, or whose content fingerprint matches an existing document
- **THEN** no new document is created
- **AND** the response identifies the existing document as a duplicate

#### Scenario: Missing token is rejected

- **WHEN** the webhook request lacks a valid internal token
- **THEN** it is rejected with HTTP 401 and nothing is downloaded or created

#### Scenario: Invalid payload or file is refused

- **WHEN** the payload carries no document id, or the downloaded file fails upload validation
- **THEN** the request is refused with a client error and no document is created

#### Scenario: Paperless unavailable

- **WHEN** Paperless cannot return the document metadata or original
- **THEN** the request fails with a gateway error and no document is created

### Requirement: Watched-folder intake uses the normal pipeline

The system SHALL scan a configured inbox folder and ingest each settled supported file through the same validation, deduplication, storage, and convocatoria assignment as a web upload. The inbox SHALL be treated as read-only: files SHALL NOT be moved, renamed, or deleted. Each file SHALL be processed once per path, size, and modification-time signature, and failed files SHALL be retried only up to a configured attempt limit.

#### Scenario: Dropped file is ingested once

- **WHEN** a supported file settles in the inbox folder
- **THEN** it is ingested like a web upload and its signature is recorded as ingested
- **AND** later scans do not ingest it again while its signature is unchanged

#### Scenario: Inbox file is left in place

- **WHEN** a file is ingested from the inbox
- **THEN** the file remains at its original path, unmodified

#### Scenario: Changed file is reconsidered

- **WHEN** a previously ingested file's size or modification time changes
- **THEN** the next scan processes it again, with content deduplication preventing a duplicate document

#### Scenario: Failed file stops after the attempt limit

- **WHEN** a file has failed ingestion as many times as the configured attempt limit
- **THEN** later scans skip it until an operator resets its attempts
