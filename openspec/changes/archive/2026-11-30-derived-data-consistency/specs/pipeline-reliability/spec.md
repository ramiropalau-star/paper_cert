## MODIFIED Requirements

### Requirement: State transitions are validated and consistent

The system SHALL validate certificate and document state changes against one transition policy. Illegal transitions SHALL be refused with a user-visible error and SHALL NOT persist partial changes. Approving or rejecting a certificate SHALL keep the document and certificate states consistent. Every transition SHALL be validated against the persisted state while holding a lock on the affected rows, and no code path SHALL change a processing state or review status outside this policy.

#### Scenario: Approving a rejected certificate is refused
- **WHEN** an operator attempts to approve a certificate whose review status is `rejected`
- **THEN** the action is refused with a user-visible error
- **AND** neither the certificate nor the document state changes

#### Scenario: Validating an approved certificate is refused
- **WHEN** an operator attempts to validate a certificate whose review status is `approved`
- **THEN** the action is refused with a user-visible error

#### Scenario: Approval updates both records atomically
- **WHEN** a pending certificate with all required fields is approved
- **THEN** the certificate becomes `approved` and the document becomes `approved` in the same transaction

#### Scenario: Reprocess resets both records
- **WHEN** an operator reprocesses a document
- **THEN** the document returns to `stored` and the certificate returns to `pending`
- **AND** the previous states are preserved in the review event

#### Scenario: Concurrent decisions cannot both win
- **WHEN** an approval and a rejection of the same pending certificate are submitted at the same time
- **THEN** exactly one decision is applied first and the other is evaluated against the resulting stored state
- **AND** the final certificate and document states are consistent with each other and with the recorded events

#### Scenario: Re-extraction command uses the policy
- **WHEN** an operator re-extracts pending-review documents from the command line
- **THEN** each document moves through the same reprocess and re-extraction transitions and events as the review action

#### Scenario: Unused intermediate state is retired
- **WHEN** the processing states are listed or filtered
- **THEN** no `classified` state is offered, and any document previously stored as `classified` is shown as `pending_review`

## ADDED Requirements

### Requirement: Pipeline stages claim a document before working on it

A pipeline stage SHALL NOT start work on a document while another execution is still running a stage for it. A claim SHALL expire after a configurable lease so a crashed execution cannot block the document permanently.

#### Scenario: Duplicate execution is skipped
- **WHEN** a second n8n execution calls a pipeline stage for a document while a stage of the first execution is still running
- **THEN** the second call returns a skipped response marked in progress
- **AND** no text acquisition or model extraction is repeated

#### Scenario: Expired claim is taken over
- **WHEN** a stage claim is older than the configured lease because its execution crashed
- **THEN** a later execution can claim the document and continue the pipeline


### Requirement: Recovery waits for documents still queued in n8n

A document whose last processing trigger was delivered and that no pipeline stage has started since SHALL be treated as still queued. Recovery SHALL neither requeue it nor consume a recovery attempt until a configurable maximum queue wait has passed.

#### Scenario: Document still waiting in the n8n queue
- **WHEN** a document's trigger was delivered longer ago than the stale threshold but less than the maximum queue wait, and no stage has started it
- **THEN** recovery does not requeue it and does not increase its attempt count
- **AND** the recovery status report lists it as queued

#### Scenario: Queue wait exceeded
- **WHEN** a delivered document has not been started by any stage within the maximum queue wait
- **THEN** recovery requeues it and consumes one attempt


### Requirement: Text acquisition refuses documents it cannot advance

Text acquisition SHALL run only for documents in `stored` or `text_ready`. For any other state it SHALL return a skipped or refused result without changing the document and SHALL NOT fail with a server error.

#### Scenario: Errored document is refused
- **WHEN** text acquisition is triggered for a document in `error`
- **THEN** the response reports the request as refused with the current state
- **AND** the document's state, pages, and reasons are unchanged

#### Scenario: Received document is refused
- **WHEN** text acquisition is triggered for a document still in `received`
- **THEN** the response reports the request as refused without a server error

#### Scenario: Pending-review document without certificate is skipped
- **WHEN** text acquisition is triggered for a `pending_review` document that has no certificate
- **THEN** the document is not moved and the response reports it as skipped

### Requirement: Re-extraction leaves no stale derived values

When re-extraction of a document that already has a certificate completes, every derived value SHALL be recomputed from the new extraction, including when the document is identified as not a language certificate. When re-extraction fails without producing new values, the previous values SHALL be kept and the certificate and document SHALL receive the `stale_extraction` review reason until a later extraction succeeds.

#### Scenario: Re-extraction finds a non-certificate
- **WHEN** a document previously classified as a certificate is re-extracted and the model reports it is not a language certificate
- **THEN** the certificate's catalog links, CEFR level, equivalence, dates, and duplicate flag reflect the new extraction
- **AND** the document is in `pending_review` with the `non_certificate` reason

#### Scenario: Re-extraction fails on missing text
- **WHEN** a reprocessed document with an existing certificate has no acquired text
- **THEN** the previous certificate values are kept
- **AND** the certificate and document carry the `stale_extraction` reason

#### Scenario: Later success clears the stale flag
- **WHEN** a document flagged `stale_extraction` is re-extracted and classified successfully
- **THEN** the `stale_extraction` reason is removed
