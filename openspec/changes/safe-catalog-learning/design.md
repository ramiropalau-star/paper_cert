# Design

## Context

`learn_from_certificate` (`documents/services/learning.py`) runs inside one
`transaction.atomic()` with four steps: `_learn_exam`, `_learn_aliases`,
`_learn_equivalence`, `_learn_cefr_rule`. `_run_learning`
(`documents/services/review.py`) calls it and then `learn_format_profile`
under a single `except Exception`, so any error replaces the whole outcome
with `{"error": ...}`. It is called from `approve_certificate` and
`validate_certificate`; `bulk_review` (`documents/views/review.py`) loops
over the selection and calls them one by one.

Concrete defects this design addresses (see proposal.md - Why):

- `_learn_equivalence` only checks `(exam, accredited_level)` existence and
  creates an active unbanded rule even when the equivalence was derived, not
  manual. `matching_equivalence` (`documents/services/classification.py`)
  returns the first unbanded rule in DB order, so two active unbanded rules
  are ambiguous; with only banded rules, a learned unbanded rule becomes a
  catch-all for every out-of-band score.
- `_learn_exam` never assigns `certificate.exam`, so the equivalence/CEFR
  steps that follow see `exam_id is None`. Its clash check only looks at
  active exams while `unique_exam_entity_name` also covers inactive ones.
- `LEARNED_REVIEW_STATUSES` in `documents/services/format_profile.py` and
  `learn_from_history` include `VALIDATED`. The state machine allows
  `APPROVED -> REJECTED` and reprocess resets an approved certificate to
  `PENDING`, but nothing undoes what it taught.
- `unique_format_profile_cohort` is `(entity, exam, year)` with nullable
  `exam`/`year`; NULLs are distinct in both PostgreSQL and SQLite, so the
  `.filter(...).first()` + `save()` in `_refresh_profile` can create
  duplicates under concurrency. Each `learn_format_profile` call reloads
  every approved certificate of the entity (twice: year cohort and pool).
- `rescore_entity_year` updates `format_score`/`format_cohort` only.

Constraints: production runs PostgreSQL 17.6 (`compose.yaml`), tests run on
SQLite (`config/settings_test.py`), Django 5.2. There is no task queue; the
`watcher` service runs `watch_inbox`. Recomputing certificate CEFR /
equivalence after edits or catalog changes belongs to the parallel
`derived-data-consistency` change; this change only governs what learning
writes into the catalog (and the format-profile side effects of learning).

## Goals / Non-Goals

**Goals:**
- Learning never leaves the catalog ambiguous or broader than what a human
  decided, and only approved certificates teach.
- Every learned row is traceable to its certificate and actor, and can be
  retracted when that approval is withdrawn.
- One failing learning step degrades only itself and is visible.
- One format profile per cohort; bulk approval cost grows with cohorts, not
  with certificates squared.

**Non-Goals:**
- Retracting learning produced before this change (no provenance exists;
  see Migration Plan).
- Truly incremental anchor maintenance (persisted per-anchor document
  frequencies). Cohort rebuilds stay full but are deduplicated.
- Re-deriving certificate equivalence/CEFR after learning changes a rule
  (`derived-data-consistency`).
- Changing field-label alias learning (`field-label-mapping`).

## Decisions

### D1: Only approval teaches

`validate_certificate` stops calling `_run_learning`; `approve_certificate`
keeps it. `LEARNED_REVIEW_STATUSES` becomes `(APPROVED,)` and
`learn_from_history` filters `APPROVED` only. Validation means "a human
checked the values", but the document still waits for approval and may be
rejected; teaching on validation is exactly what leaves residue after a
rejection. A validated certificate that is later approved learns at
approval time, so nothing is lost.

*Alternative:* keep validation learning and rely on retraction. Rejected:
retraction is a repair path, not the normal path, and the main spec already
says unapproved certificates must not contribute.

### D2: Learning provenance table

New model `documents.LearningRecord(certificate FK, actor FK null, kind,
target_model, target_pk, role ∈ {created, corroborated}, created_at,
retracted_at null, retraction_note)`. It lives in `documents` because
`catalog` must not depend on `documents`. Every step that creates a row
writes `role=created`; when a step finds that the row it would create
already exists *and* that row has a non-retracted `created` record from
another certificate, it writes `role=corroborated` (idempotent per
certificate+target). This satisfies the "references the approving actor and
the source certificate" requirement for equivalences, which have no actor
column, without adding provenance columns to four catalog models.

*Alternative:* `learned_from_certificate` FK on each catalog model.
Rejected: catalog -> documents dependency cycle, and it cannot express
corroboration by several certificates.

### D3: Equivalence learning policy

Preconditions: certificate `APPROVED`, `"equivalence" in manual_fields`,
`exam_id` set, value is a valid CEFR level. Then:

1. If `matching_equivalence` over the exam's active rules already yields the
   same level -> nothing (record `corroborated` if the rule is learned).
2. If the exam has **no** `Equivalence` rows at all (any state) -> create an
   **active unbanded** rule (`source="review"`,
   `label="review:certificate:<pk>"`). It cannot conflict with anything.
3. Otherwise -> create an **inactive unbanded candidate** with that level
   unless an equivalent candidate (same exam, level, unbanded, inactive)
   already exists, and append a conflict
   `{kind: "equivalence", literal: <score or "">, existing: <levels of
   active rules>, target: <level>}`.

A partial unique constraint `unique_active_unbanded_equivalence`
(`exam`, condition `is_active AND score_min IS NULL AND score_max IS
NULL`) guarantees step 2 cannot race into two active rules: the create runs
in a savepoint and an `IntegrityError` falls back to step 3. Partial unique
indexes work on PostgreSQL and SQLite. The catalog equivalence add/update
views and entity-create flow validate the same rule and show a form error
instead of a 500.

*Alternatives:* always inactive candidates (safe but removes the main
benefit for brand-new exams, which is the common case); banded learned
rules from the observed score (a single score is not a band; CEFR
candidates already show that humans must widen it).

### D4: Exam learning links and never reactivates

`_learn_exam` looks up `Exam.objects.filter(entity_id=..., name__iexact=name)`
across active **and** inactive rows:

- active match -> assign `certificate.exam` to it (`exams_linked` outcome);
- inactive match -> conflict `{kind: "exam_inactive", existing: <name>,
  target: <literal>}`, nothing created or linked; reactivation would
  override a human deactivation;
- no match -> create in a savepoint (on `IntegrityError` from a concurrent
  approval, re-fetch and link), assign `certificate.exam`, record
  provenance.

The certificate is saved with `update_fields=["exam", "updated_at"]` and the
in-memory instance is updated so the equivalence and CEFR steps see the
exam. Learning does not recompute the certificate's derived equivalence or
CEFR (the reviewer's approved values stand; recomputation is
`derived-data-consistency`).

### D5: Independent learning steps

`learn_from_certificate` runs each step as
`with transaction.atomic(): step(...)` (a savepoint) inside a helper that
catches `Exception`, calls `logger.exception("learning step %s failed for
certificate %s", ...)` and appends `{"step": name, "error":
type(exc).__name__}` to `outcome["errors"]`. Steps that depend on the exam
simply no-op when the exam step failed. `_run_learning` keeps an outer guard
only for the format-profile step, also recorded as a step error, so the
catalog outcome survives. A setting `APP["learning_raise_errors"]` (default
`False`, `True` in `config/settings_test.py`) re-raises inside the helper
so tests surface programming errors. `catalog_learning_display` renders
step errors, `exams_linked`, retractions and the new conflict kinds; old
outcomes without these keys still render.

*Alternative:* letting non-DB exceptions propagate. Rejected: the approval
is already committed, so propagating only produces a 500 after success.

### D6: Retraction on rejection or reprocess of an approved certificate

`reject_certificate` and `reprocess_document`, when the prior status was
`APPROVED`, call `retract_learning(certificate, actor)` after their state
transaction (same never-block guard as learning) and store the outcome in
the event's `after["learning_retraction"]`. For each non-retracted record of
the certificate (newest first):

- if another certificate holds a non-retracted record for the same target
  -> keep (still corroborated), mark this record retracted;
- if the target's `updated_at` is later than the record's `created_at`, or
  a CEFR rule / equivalence candidate was activated -> keep, report as
  "kept: modified by a human";
- an exam still referenced by any other certificate, alias, rule or
  profile -> keep and report;
- otherwise delete the target (for an exam, first unlink this certificate's
  `exam` if learning had linked it) and mark the record retracted.

Then the affected format cohorts are rebuilt (D8), which drops the
certificate's anchors because it is no longer approved. A rejection of a
*validated* certificate needs no retraction under D1.

*Alternative:* never retract and leave it to humans. Rejected: the main
spec promises rejected certificates do not teach, and residue is
invisible.

### D7: One format profile per cohort

Replace `unique_format_profile_cohort` with an expression unique constraint
`UniqueConstraint(F("entity"), Coalesce("exam", 0), Coalesce("year", 0),
name="unique_format_profile_cohort")`. PostgreSQL 17 would also support
`nulls_distinct=False`, but Django ignores that option on SQLite, so tests
would not exercise it; coalesced expression indexes work on both (ids and
years are never 0). `_refresh_profile` loads the profile with
`select_for_update()` and, when absent, creates it inside a savepoint; on
`IntegrityError` it re-reads the winner and continues the rebuild on it.
The migration first merges duplicates per coalesced key: keep the row with
the highest `version` (ties: latest `last_rebuilt_at`, then lowest pk),
preserving `is_active=False` if any duplicate was deactivated by a human,
and delete the rest (profiles are derived data and are rebuilt anyway).

### D8: Cohort-deduplicated rebuilds

Add `cohorts_for(certificate)` returning the cohort keys a certificate
affects (`(entity, year, None)`, `(entity, None, None)`, and
`(entity, year, exam)` when exam samples suffice) and
`refresh_cohorts(keys)` that rebuilds each distinct key once.
`learn_format_profile(certificate)` becomes `refresh_cohorts(cohorts_for(
certificate))`. `approve_certificate` gains `defer_format_learning=False`;
`bulk_review` passes `True`, collects cohort keys from successful approvals
and calls `refresh_cohorts` once after the loop, recording per-certificate
"profile refresh deferred to batch" in the outcome. `_cohort_certificates`
filters by year in the query when possible (`issue_date__year` etc. is not
exact because of the fallback chain, so the Python filter remains, but the
pool query is shared per entity within one `refresh_cohorts` call via a
small per-call cache).

Cost goes from O(N × entity size) to O(distinct cohorts × entity size) per
bulk request.

*Alternative:* deferred rebuild in the watcher loop with a dirty queue.
Rejected for now: adds a new persistent queue and makes profiles lag behind
approvals; the per-request dedupe removes the quadratic behavior.

### D9: Rescore keeps derived format fields consistent

`rescore_entity_year` reuses the classification helpers (imported lazily to
avoid the `classification -> format_profile` import cycle): it recomputes
`format_score`/`format_cohort`, re-blends confidence with
`_blend_format_confidence` (idempotent via `_extraction_confidence`), and
for certificates still `PENDING` or `VALIDATED` adds or removes
`format_mismatch` via `_merge_reasons`. Approved/rejected certificates get
score and confidence updated but their review reasons are left untouched
(their review is finished).

## Risks / Trade-offs

- [Existing duplicate active unbanded equivalences block the new partial
  unique index] -> the migration lists them; it deactivates only duplicates
  with `source="review"` (learned) keeping the oldest, and aborts with a
  clear message naming exams when two human-created rules collide, so an
  operator resolves them in the catalog UI first.
- [Learning that already ran on validated-only or later-rejected
  certificates has no provenance and cannot be retracted] -> documented;
  `rebuild_format_profiles` fixes profiles because cohorts become
  approved-only; catalog residue is visible in the catalog with
  `source="review"` / review labels for manual cleanup.
- [Linking an approved certificate to a learned exam mutates an approved
  record] -> the change is recorded in the review event outcome and only
  fills an empty `exam`; the printed literal is preserved.
- [Deleting learned rows on retraction could remove something a human
  relied on] -> only rows untouched since creation and not corroborated or
  referenced are deleted; everything else is kept and reported.
- [`learning_raise_errors=True` in tests may surface failures in existing
  tests that relied on swallowing] -> intended; fix those tests or the code.
- [`select_for_update` on SQLite is a no-op] -> concurrency safety in tests
  is asserted through the unique constraint and the IntegrityError
  fallback, not the lock.

## Migration Plan

1. Deploy migrations: `documents` (LearningRecord), `catalog`
   (format-profile duplicate merge + coalesced unique constraint;
   learned-equivalence duplicate cleanup + partial unique constraint).
2. Run `python manage.py rebuild_format_profiles` so profiles drop
   validated-only samples.
3. Optionally run `learn_from_history --dry-run` to review what approved
   history would now teach (it records provenance on real runs).
4. Rollback: revert code; the reverse migrations drop the new constraints
   and the `LearningRecord` table (merged duplicate profiles are not
   restored, which is harmless because profiles are rebuilt).
