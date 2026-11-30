# Proposal

## Why

The 24 main specs were synced from many independent changes and now contradict each other or the implemented behavior in several places: the published-port policy differs between two capabilities, the evidence-quote rule in pipeline-reliability contradicts certificate-extraction, NPA search promises cross-convocatoria results that the default filter hides, and several requirements are duplicated across capabilities with diverging wording. Some implemented behavior (Paperless webhook intake, gallery bulk review, the `validated` status) is not specified at all, and a few small functional gaps (re-extract confirmation, convocatoria reassignment audit) leave code short of what the specs already require. Reconciling now keeps the specs usable as the single source of truth before further hardening changes land on top of them.

## What Changes

- Published ports: one policy across platform-operations and platform-security — only the application entry point is published; the n8n UI binds to loopback by default and is exposed only when the operator sets `N8N_BIND_ADDR`.
- NPA/name search in the document list SHALL ignore the default "current convocatoria" filter (an explicit convocatoria selection still applies); the student-history requirement is satisfied by that search instead of a dedicated view. Code change in the list view.
- Convocatorias: drop the stale "only possible via data import" wording now that explicit close exists; convocatoria reassignment SHALL be recorded as an audit event. Code change (new review event type).
- Extraction evaluation is scoped to the operator CLI (`evaluate_extraction list/show/compare`); the web reviewer list/compare and viewer-role scenarios are replaced by CLI-scoped ones.
- pipeline-reliability no longer says an unsupported evidence quote rejects the output; it defers to certificate-extraction (value kept, field flagged unverified).
- De-duplicate overlapping requirements, keeping one owner:
  - field-label-mapping owns alias use in extraction (certificate-extraction copy **REMOVED**; its stale "unclassified uses global only" scenario contradicted pre-detection scoping).
  - certificate-format-profiles owns format-confidence blending (certificate-classification copy **REMOVED**) and the low-format list warning (review-experience copy **REMOVED**).
  - pipeline-reliability owns bounded retries and idempotency (platform-operations copies **REMOVED**).
  - Verification-artifact overlap between certificate-extraction and certificate-source-verification is only noted; it is owned by the `source-verification-must-match` change.
- document-ingestion gains the Paperless "document added" webhook intake path and a baseline watched-folder intake requirement (read-only inbox, signature dedup, bounded attempts).
- review-workflow specifies the `validated` review status and gallery bulk validate/approve.
- Wording fixes: text-extraction provenance (per-page method, no OCR copy) and testable unusable-input criteria; code-health view module line limit; review-experience typo and pagination contradiction (sort/filter reset to page 1, page size persists); catalog-management alias reassignment is refused rather than "explicit confirmation path".
- Re-extract SHALL require server-side confirmation like reprocess. Code change.
- Where a scenario itself was wrong or misspelled, the requirement is REMOVED and re-ADDED under a new name (OpenSpec does not allow dropping scenarios from a MODIFIED block): pipeline-reliability "Invalid model output is repaired with feedback", review-experience "Documents table filters and sorts columns client-side", text-extraction "Text acquisition provenance is recorded per page", extraction-evaluation "Evaluation history is auditable from the command line".

## Capabilities

### New Capabilities

### Modified Capabilities

- `platform-operations`: published-port requirement aligned with platform-security; bounded-retry and idempotency requirements removed in favour of pipeline-reliability.
- `platform-security`: n8n UI loopback-only by default, opt-in via `N8N_BIND_ADDR`.
- `review-experience`: NPA search bypasses the default convocatoria filter; student history via search; re-extract confirmation; pagination wording; typo; low-format row warning removed (owned by certificate-format-profiles).
- `convocatorias`: closed-state scenario wording; reassignment audit; current-convocatoria default excludes NPA/name search.
- `extraction-evaluation`: history/compare scoped to the CLI.
- `pipeline-reliability`: evidence quote rule aligned; idempotency absorbs report rows and stored originals.
- `certificate-extraction`: alias requirement removed (owned by field-label-mapping).
- `field-label-mapping`: alias consumption absorbs the removed extraction requirement's details.
- `certificate-format-profiles`: absorbs format-confidence blending and accessible low-format cue.
- `certificate-classification`: format-aware confidence requirement removed.
- `document-ingestion`: Paperless webhook intake and watched-folder intake baseline.
- `review-workflow`: `validated` status and gallery bulk review.
- `text-extraction`: provenance and unusable-input wording.
- `code-health`: concrete view module size limit.
- `catalog-management`: alias reassignment refused.

## Impact

- `documents/views/browse.py` (search bypasses default convocatoria filter)
- `documents/views/review.py` (`review_reextract` confirmation, reassignment actor), `documents/templates/documents/detail.html` (re-extract confirmation control)
- `documents/services/convocatorias.py`, `documents/models.py` (new `ReviewEvent` event type + migration)
- Tests: `documents/tests/test_convocatorias.py`, `documents/tests/test_review.py`, `documents/tests/test_review_ui.py`, a view-size check under `tests/`
- No change to compose, deployment, verification, or learning code.
