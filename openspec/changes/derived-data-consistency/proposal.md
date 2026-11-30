# Proposal

## Why

Derived certificate values (resolved catalog links, `cefr_level`, `equivalence`, typed dates, `review_reasons`, `format_score`/confidence, `duplicate_of`, veracity) are only recomputed by a full classification run, yet manual edits, the issuer-consistency rerun, re-extraction, catalog edits and the CEFR rule loader all change their inputs without recomputing them. Reviewers therefore approve, and Excel reports export, values that contradict the certificate's own literals or the current catalog. State transitions check stale in-memory status without row locks (approve vs. reject races, direct `processing_state` writes), recovery can double-run documents still queued in n8n, and score/date parsing misreads common inputs (`"B2 185"` → score 2, `"12/05/202"` → year 202).

## What Changes

- Introduce one **recompute-derived-fields** service that every input-changing path calls (manual edit, catalog resolution, consistency rerun, re-extraction, equivalence/entity catalog edits, rule loader, a new `recompute_derived` command). It respects `manual_fields`, writes only derived columns under a row lock, and records the derived before/after in the review history.
- Define an explicit **finalized-certificate policy**: `approved` and `rejected` certificates are snapshots. Automatic recomputation skips them and reports drift; only an explicit operator option recomputes approved certificates, always with an audit event. Rejected certificates are never recomputed.
- Manual edits SHALL be refused on `approved`/`rejected` certificates, SHALL carry an optimistic-concurrency token so a stale form cannot overwrite newer values, SHALL save only the edited columns, and SHALL recompute derived values afterwards. The edit form SHALL list the certificate's current catalog entries even when inactive.
- Classification SHALL run the bounded issuer-consistency re-extraction **before** computing derived values and transitioning to `pending_review`; reviewer-initiated reclassification SHALL NOT make a synchronous LLM call.
- Re-extraction SHALL leave no stale derived values: non-certificate results are recomputed, and failed re-extractions of a document that already has a certificate are flagged `stale_extraction`.
- **BREAKING (internal)**: State transitions SHALL lock the rows and validate against the persisted state; no code path SHALL write `processing_state` directly. Reclassification no longer moves a document back to `extracted`; re-extraction uses one shared service. The unused `classified` state is retired.
- Text acquisition SHALL refuse (not crash on) documents in states it cannot advance from.
- Recovery SHALL NOT requeue or burn attempts for documents whose last trigger was delivered and that n8n has not started yet; pipeline stages SHALL claim a document so duplicate executions are skipped.
- Score parsing SHALL ignore digits embedded in tokens such as `B2`, treat 3-digit groups as thousands, prefer a labelled total, and flag ambiguous multi-score text (`ambiguous_score`). Numeric dates SHALL require a 2- or 4-digit plausible year.
- Catalog equivalence edits SHALL reject malformed or out-of-range decimals instead of silently dropping them, and SHALL propagate to non-finalized certificates.
- Duplicate detection SHALL use indexed identity keys instead of a Python scan, SHALL flag both sides while they are pending, and SHALL clear flags pointing at a certificate that becomes rejected.
- The document list SHALL show the same stored equivalence as the Excel report, with a drift hint when the current catalog would give a different value.

## Capabilities

### New Capabilities

### Modified Capabilities

- `certificate-classification`: derived-field recomputation contract and finalized policy; score parsing; numeric date year validation; consistency rerun ordering.
- `review-workflow`: manual-edit rules (status guard, optimistic concurrency, recompute, inactive catalog entries); approve/reject race safety; reclassification after resolution without state rewrite or LLM call; duplicate flag lifecycle.
- `pipeline-reliability`: locked transitions and no direct state writes; text acquisition refusal; queue-aware recovery and stage claims; re-extraction leaves no stale derived data.
- `catalog-management`: validated equivalence input and propagation of equivalence/entity changes to certificates; rule loader recompute with audit.
- `reporting-integrity`: list and report agree on the stored equivalence, with drift surfaced rather than recomputed at display time.

## Impact

- New `documents/services/derived.py`; refactors in `documents/services/classification.py`, `review.py`, `consistency.py`, `extraction.py`, `reclassification.py`, `state.py`, `recovery.py`, `text.py`, `duplicates.py`, `catalog_resolution.py`.
- `documents/forms.py`, `documents/views/review.py`, `documents/views/browse.py`, `documents/views/internal.py`, `documents/templates/documents/detail.html`, list template.
- `catalog/views.py`, `catalog/management/commands/load_official_cefr_rules.py`, `documents/management/commands/reclassify_certificates.py`, new `documents/management/commands/recompute_derived.py`.
- Migrations: `ReviewEvent.EventType.RECOMPUTE`; certificate identity keys (indexed, backfilled); document `enqueued_at`/`stage_started_at`; retire `classified` (data migration to `pending_review`).
- Tests: new and updated tests in `documents/tests/` and `catalog/tests/`; an opt-in Postgres-marked test module for row locking. Docs: `docs/review.md`, pipeline/ops docs.
