# Design

## Context

See proposal.md (Why). The current shape that constrains the approach:

- `classify_certificate` (`documents/services/classification.py:618-699`) is the only place that computes derived values: FK resolution, `apply_cefr`, `apply_equivalence`, `apply_dates`, `score_document_format` + `_blend_format_confidence`, `aggregate_reasons`, `record_consistency`, `find_duplicate_certificate`, `maybe_compute_veracity`. It requires `processing_state == extracted`, so other callers fake that state (`reclassification.py:13` writes `EXTRACTED` directly).
- After saving and transitioning to `pending_review`, it calls `rerun_with_resolved_profile` (`consistency.py:77-167`), which re-runs the LLM and calls `extraction._persist_certificate` (`update_or_create`, `extraction.py:412-472`). That overwrites literals, `date_texts`, `confidence`, `field_confidence` (dropping `_extraction_confidence`) and `unverified_fields`, and nothing reclassifies afterwards. The same path runs synchronously inside the reviewer's catalog-resolution request (`catalog_resolution.py:121` → `reclassify_document`).
- `apply_manual_edit` (`review.py:95-152`) applies changed form values, calls full `certificate.save()`, refreshes only `duplicate_of`, tags and veracity. The form reposts the stored `cefr_level`/`equivalence`; the view passes no status guard or version.
- `transition_document`/`transition_certificate` (`state.py:66-120`) validate the in-memory state and save with `update_fields`; there is no `select_for_update`. Recovery (`recovery.py:110-135`) does lock, but only its own bookkeeping.
- `acquire_text` (`text.py:223-228, 298`) only skips a fixed state set; a run for `received`, `error`, or a certificate-less `pending_review` document reaches `transition_document(..., TEXT_READY)` and raises an uncaught `StateTransitionError` (HTTP 500 in `internal_acquire_text`). Confirmed at HEAD by reading the policy: `RECEIVED → {STORED, ERROR}`, `ERROR → {}`, `PENDING_REVIEW → {APPROVED, REJECTED}`.
- Tests run on in-memory SQLite (`config/settings_test.py`), where `select_for_update()` compiles to plain `SELECT`.

## Goals / Non-Goals

**Goals:**
- One derived-value computation, callable without a state change, used by every path that changes an input.
- Database-truth state checks under row locks; no direct state writes.
- Deterministic, testable parsing fixes for score and numeric dates.

**Non-Goals:**
- Moving the consistency rerun to an asynchronous worker or changing the n8n workflow graph.
- A "reopen approved certificate" transition (see Open Questions).
- Changing catalog-learning behavior (owned by `safe-catalog-learning`) or source-verification semantics (owned by `source-verification-must-match`). The recompute service calls the existing veracity scorer unchanged.

## Decisions

### D1: `recompute_derived()` is the single derived-value engine

New module `documents/services/derived.py`:

```python
DERIVED_FIELDS = ("language", "entity", "exam", "cefr_level", "cefr_source",
    "equivalence", "issue_date", "exam_date", "result_date", "detected_date",
    "date_texts", "format_score", "format_cohort", "confidence", "field_confidence",
    "pre_detection", "duplicate_of", "identity_code_key", "identity_name_key",
    "review_reasons")

@dataclass(frozen=True)
class RecomputeResult:
    changes: dict[str, dict]   # {field: {"before", "after"}} serialized like review._serialize
    skipped: str = ""          # "finalized" | "rejected" | ""

def recompute_derived(certificate, *, cause: str, actor=None,
                      include_approved=False, record_event=True) -> RecomputeResult
```

It (1) locks the certificate row (D4 helper) and reloads it; (2) applies the finalized policy (D2); (3) runs, in order, the existing pure steps moved out of `classify_certificate`: FK resolution unless frozen, `apply_cefr` unless `cefr_level` frozen, `apply_equivalence` unless `equivalence` frozen, `apply_dates`, format score + blend, `record_consistency`, `aggregate_reasons` + date reasons + consistency reason, duplicate lookup (D9); (4) merges classification-owned reasons into certificate and document `review_reasons` with `merge_review_reasons`; (5) saves with `update_fields=DERIVED_FIELDS + updated_at`, never touching literals or `manual_fields`; (6) runs `maybe_compute_veracity`; (7) when `record_event` and `changes` is non-empty, writes a `ReviewEvent(event_type=RECOMPUTE, reason=cause)` with before/after of the changed derived fields only.

`classify_certificate` becomes: state checks → optional consistency rerun (D5) → `recompute_derived(cause="classification", record_event=False)` → `transition_document(PENDING_REVIEW)` → labels. Classification does not write an event because the pipeline run itself is the audited unit (reprocess/reextract events already exist).

Alternatives: keep calling `classify_certificate` from every path (rejected: it requires `extracted`, which is why `reclassification.py` bypasses the state machine, and it would trigger the LLM rerun from reviewer requests); recompute lazily at display time (rejected: Excel, filters and approval checks read stored columns).

### D2: Finalized-certificate policy

| Status | Automatic recompute (edit, resolution, catalog change, rerun, command default) | Operator opt-in (`include_approved=True`) |
|---|---|---|
| `pending`, `validated` | yes | yes |
| `approved` | no — returns `skipped="finalized"` and counts as drift | yes, always with a `RECOMPUTE` event |
| `rejected` | no | no |

Justification: approval is a human attestation of the values shown at that time, and the main report must be reproducible from it; silently rewriting an approved row on a catalog edit would change the meaning of a past decision with no reviewer involved. But a corrected official CEFR or UV L2 table is sometimes meant to apply retroactively, so there is an explicit, audited opt-in (catalog command flags only, never the web views). Rejected certificates are excluded from reports and duplicate matching, so recomputing them has no benefit and would only add noise to the audit history. `validated` stays mutable because validation attests the printed literals, and derived values are catalog policy applied to those literals.

Manual edits follow the same rule: `apply_manual_edit` refuses `approved` and `rejected` with a user-visible error ("reprocess to correct"). Reprocess already resets to `pending` and preserves `manual_fields`, so edits made after reprocess survive.

### D3: Manual edit = locked partial save + recompute in one transaction

`apply_manual_edit(certificate, cleaned, actor, *, version)`:

1. `with transaction.atomic()`: lock the document then the certificate (D4 order) and reload.
2. Refuse if the status is finalized (D2) or if `version != locked.updated_at.isoformat()` (optimistic token rendered as a hidden `version` input by `_edit_initial`/`detail.html`). A mismatch returns `ReviewOutcome(ok=False, error="El certificado cambió mientras lo editabas; recargá la página.")`.
3. `_apply_edit` as today; save with `update_fields=[*changed attributes, "manual_fields", "unverified_fields", "updated_at"]`.
4. `recompute_derived(locked, cause="edit", record_event=False)`, then one `EDIT` event whose `after` contains `{"recomputed": result.changes}` next to the edited fields. One event keeps history readable.
5. After commit: tags, alias proposals (unchanged).

The version token also fixes the "form reposts old equivalence" problem: if a recompute ran between render and submit, the token no longer matches, so a stale displayed value can never be applied (and frozen) as a manual edit. When the token matches, an untouched `equivalence` equals the stored value, is not a change, and is recomputed from the new inputs.

Alternative: a hidden snapshot of every rendered value plus `form.changed_data` (rejected: more surface, and it still allows silently merging concurrent writes).

Inactive catalog entries: `CertificateEditForm.__init__(…, certificate=None)` widens each `ModelChoiceField` queryset to `Q(is_active=True) | Q(pk=current_fk)`, so the current value is always a valid choice and re-submitting the form never clears it.

### D4: Row-locked transitions on database truth

`state.py` gains:

```python
def lock_document(pk) -> Document: return Document.objects.select_for_update().get(pk=pk)
def lock_certificate(pk) -> Certificate: return Certificate.objects.select_for_update().get(pk=pk)
```

`transition_document`/`transition_certificate` require an open atomic block (`transaction.get_connection().in_atomic_block`, else they open one), lock the row, validate against the **locked** row's state, save the locked row, and copy the new state and fields onto the caller's instance. Lock order is always document → certificate. `approve_certificate`/`reject_certificate`/`validate_certificate` lock both up front, compute `before` and `missing_required_fields` from the locked rows, and return the existing refusal outcome when the persisted state forbids the move. Learning runs after commit and re-reads the status, skipping if the certificate is no longer approved/validated.

Direct writes removed:
- `reclassify_document` no longer touches `processing_state`; it calls `recompute_derived(cause="reclassification")` (pending-review documents only) and syncs labels. `catalog_resolution._maybe_reclassify` and the `reclassify_certificates` command use it, so reviewer requests never invoke the LLM.
- New `documents/services/reextraction.py::reextract_document(document, actor)` holds the body of `review_reextract` (reprocess transition to `stored`, `REEXTRACT` event, `stored → text_ready`, extract, classify, diff). The view and `reclassify_certificates --reextract` both call it.
- `classified` is removed from `Document.ProcessingState`, `SKIPPED_STATES` (text, extraction, classification), `documents/filters.py`, and `browse.py`; a data migration maps any row still in `classified` to `pending_review`.

Testing locks on SQLite: (a) unit tests assert `lock_document(pk)`'s queryset has `query.select_for_update is True` (Django sets this flag regardless of backend) and patch `state.lock_document`/`lock_certificate` with `wraps=` to assert approve/reject/edit/recompute call them; (b) stale-instance tests: load two `Certificate` instances, reject through one, approve through the other (in-memory `pending`) and assert refusal — this checks database truth and works on SQLite; (c) `documents/tests/test_locking_postgres.py`, marked `@pytest.mark.postgres` and skipped unless `connection.vendor == "postgresql"`, runs approve and reject in two threads under `TransactionTestCase` with a barrier, asserting exactly one terminal state and a consistent document/certificate pair. `settings_test.py` switches to Postgres when `TEST_DATABASE_URL` is set, and the marker is registered in `pytest.ini`.

### D5: Consistency rerun before derivation; never from reviewer requests

`classify_certificate(document, *, allow_rerun=True)`:

1. Resolve FKs into a scratch evaluation (`issuer_consistency` on the in-memory certificate, no save).
2. If mismatch, `allow_rerun`, and no prior `issuer_consistency` run: call `rerun_with_resolved_profile`; on success, `refresh_from_db()` so the new literals, `date_texts`, raw `confidence` and `field_confidence` are the inputs.
3. `recompute_derived` then sees fresh inputs. `_blend_format_confidence` already treats a missing `_extraction_confidence` as "confidence is raw", which holds after `_persist_certificate`, so blending stays idempotent.
4. Transition and labels.

The rerun is still a synchronous LLM call inside the n8n classify request. That request already belongs to the pipeline worker and is bounded to one attempt per document by the `issuer_consistency` marker, so we accept it. Reviewer paths pass through `reclassify_document`, which never reruns; the `entity_mismatch` reason remains visible and the reviewer can use "Re-extraer".

Alternative: return the document to `text_ready` and let n8n run extraction again (rejected: requires a workflow loop and would otherwise wait for recovery for up to 30 minutes).

### D6: Re-extraction leaves no stale derived values

- Non-certificate branch (`extraction.py:1288-1292`): before `_save(... PENDING_REVIEW)`, call `recompute_derived(cause="extraction", record_event=False)` on the persisted certificate so FK/CEFR/equivalence/dates/duplicate reflect the new literals.
- `missing_text`, `input_too_large`, `invalid_extraction` with an existing certificate: keep the previous values (destroying reviewed data on a transient failure is worse) but add `stale_extraction` to certificate and document reasons through a reason merge owned by extraction. A later successful extraction + classification removes it because classification owns the code. Add `stale_extraction` to `CLASSIFICATION_REASON_CODES` and to the review-reason label map.

### D7: Queue-aware recovery and stage claims

New `Document` fields: `enqueued_at` (set by `notify_processing` only when the trigger is delivered), `stage_started_at` (last time any stage claimed the document; never cleared) and `stage_lease_until` (set on claim, cleared when the stage returns).

- Stage claim: `internal_acquire_text`/`extract`/`classify` call `claim_stage(document)` inside a short locked transaction. If `stage_lease_until > now`, another execution is working on the document, and the request returns `{"skipped": true, "reason": "in_progress"}` with HTTP 200. Otherwise it stamps `stage_started_at=now` and `stage_lease_until=now + pipeline_stage_lease_seconds` (default 900). The view clears the lease in a `finally`. Sequential stages of one execution never collide because each releases its lease before the next starts. Together with the existing state-based skips, this prevents a duplicate n8n execution from doing OCR or LLM work twice.
- Recovery: in `_recover_document`, when `enqueued_at` is set, `stage_started_at` is null or older than `enqueued_at`, and `now - enqueued_at < recovery_max_queue_wait_seconds` (default 21600), the document is treated as *still queued*: it is not requeued and no attempt is consumed (action `"queued"`, reported in `RecoveryReport.queued_documents` and in the status command). Otherwise behavior is unchanged: requeue and count an attempt, failing after the budget.

### D8: Parsing fixes

`parse_score(value) -> Decimal | None` and `score_ambiguous(value) -> bool`:
- Number token: `(?<![A-Za-z0-9.,])\d{1,3}(?:[.,]\d{3})+(?![\d])|(?<![A-Za-z0-9.,])\d+(?:[.,]\d{1,2})?(?![A-Za-z0-9])`. The first branch is a thousands group (`1,234` → 1234), and the second excludes digits glued to letters (`B2`, `C1`). No sign.
- When the text has a label from `TOTAL_LABELS` (`total`, `overall`, `global`, `puntuación total`, `gesamt`, `totale`, `score final`, compared normalized), the number following the label wins.
- Otherwise exactly one number → it; several → `None`, and `aggregate_reasons` adds `ambiguous_score` when `score_literal` is non-empty and ambiguous.

`NUMERIC_DATE` / `EMBEDDED_DATE_TOKEN` / `_looks_like_date` use `(\d{2}|\d{4})` for years. `_numeric_date` rejects years outside `[1950, today.year + 1]`. A 3-digit or implausible year falls through to "looks like a date but unparseable" → `unclear_date`.

### D9: Duplicate detection with indexed keys and lifecycle

- `Certificate.identity_code_key` and `identity_name_key` (indexed `CharField`, `_compact()` values) are written by `recompute_derived`; a data migration backfills them. `find_duplicate_certificate` queries `entity_id=…, identity_code_key=…` (or `identity_name_key=…` plus corroboration on the narrowed set) excluding rejected certificates, with deterministic `order_by("pk")`.
- Bidirectional while pending: when A resolves to `duplicate_of=B` and B is `pending`/`validated`, B receives `possible_duplicate` (reason only; `duplicate_of` stays pointing from newer to older, so no cycles).
- On rejection (in `reject_certificate`, after commit) and on edits that change identity, every live certificate with `duplicate_of = this` or flagged because of it is recomputed through `recompute_duplicate_flags(certificate)`, which clears or re-points the flag.

### D10: Catalog edits validate and propagate

- `_parse_decimal` returns `(value, error)`; it accepts `^\d{1,4}(?:[.,]\d{1,2})?$` only (fits `max_digits=6, decimal_places=2`), so `16O`, `1e7`, `-5` and `NaN` produce a Spanish form error and no save. Used by `equivalence_update`, `equivalence_add`, and `entity_create`.
- After a successful save, the views call `recompute_for_exam(exam_id, cause="catalog:equivalence", actor=request.user)`. `entity_update` calls `recompute_for_entity(entity_id, cause="catalog:date_order")` when `date_order` changes. Both iterate non-finalized certificates (D2) with `iterator()`, run in the request (the affected set is per exam/entity, typically tens of rows), and return counts `{updated, unchanged, finalized_drift}` shown in the success message.
- `load_official_cefr_rules --reclassify` uses `recompute_derived` (fixing `cefr_discrepancy`/equivalence) for non-finalized certificates and gains `--include-approved`, which passes `include_approved=True` (audited per D2).
- New command `recompute_derived [--exam ID] [--entity ID] [--include-approved] [--dry-run]` for changes made in Django admin (e.g. `CefrConversionRule`). `--dry-run` runs inside a rolled-back transaction and prints the would-be changes.

### D11: List and report agree on the stored equivalence

`_attach_equivalence_info` (`browse.py:45-59`) keeps the live rule lookup but uses it only for a drift hint: the displayed value is always `certificate.equivalence` (as in Excel), and when `matching_equivalence(...)` gives a different level, the tooltip appends "La tabla vigente daría X" and the row gets an `equivalence_drift` marker. For non-finalized rows drift can only appear transiently, because D10 propagates catalog changes.

## Risks / Trade-offs

- [Lock contention or deadlocks from new `select_for_update` calls] → one global order (document → certificate), short transactions, and no network I/O (Paperless tags, n8n, LLM) inside locked blocks; label sync and learning run after commit.
- [Catalog edit request becomes slow for very popular exams] → bounded by exam scope; use `iterator()`. If counts grow, `recompute_derived` can be moved to the command with the view enqueueing it. The view reports counts so slowness is visible.
- [Optimistic token rejects legitimate edits after background veracity/verification saves] → the error explains that the reviewer should reload; edits are small. Any certificate save bumps `updated_at`, which we accept as a coarse token.
- [Approved drift accumulates silently] → drift is counted in catalog messages and the `recompute_derived --dry-run` output, and shown as a list hint (D11).
- [`ambiguous_score` increases review volume for multi-section score reports] → total-label preference covers the common layouts (TOEFL/IELTS/Cambridge "Overall"/"Total"); the reason explains what to check.
- [Retiring `classified` breaks saved filter URLs] → the filter ignores unknown states (existing tolerant-filter requirement).
- [Stage lease blocks a legitimate retry after a crashed stage] → lease expiry (15 min) is below the recovery threshold, so recovery's requeue is accepted once the lease lapses.

## Migration Plan

1. Schema migration: `Certificate.identity_code_key`/`identity_name_key` (indexed, default `""`), `Document.enqueued_at`/`stage_started_at`/`stage_lease_until` (nullable), `ReviewEvent.EventType.RECOMPUTE` choice.
2. Data migrations: backfill identity keys; map `classified` → `pending_review`, then remove the choice.
3. Deploy code. Run `manage.py recompute_derived --dry-run`, review drift, then `manage.py recompute_derived` (non-finalized only) to repair certificates edited or rerun before this change.
4. Rollback: code rollback is safe because the new columns are additive and nullable or defaulted. The `classified` removal is one-way but has no rows in practice; the reverse migration is a no-op.

## Open Questions

- Should approved certificates get a lightweight "reopen for correction" transition (`approved → pending` without a pipeline rerun)? Until then, D2 directs correction through reprocess. Adding it later changes neither this design nor its tasks.
- Default values for `recovery_max_queue_wait_seconds` and `pipeline_stage_lease_seconds` should be tuned from production n8n backlog metrics. They are settings, so tuning needs no code change.
