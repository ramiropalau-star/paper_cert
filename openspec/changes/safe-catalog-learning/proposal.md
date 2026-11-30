# Proposal

## Why

Review-driven catalog learning can currently corrupt the catalog it is meant to grow. A manual equivalence on one certificate becomes a second active unbanded rule (or an out-of-band catch-all) that classification then picks by database order; validated-but-unapproved certificates teach, and a later rejection leaves everything they taught behind; auto-created exams are never linked to their certificate and an inactive same-name exam raises an `IntegrityError` that silently discards all learning for that approval, including the format profile. Format profiles can be duplicated per cohort under concurrent approvals (nullable cohort keys are distinct in the unique constraint), bulk approval rebuilds the whole entity pool once per certificate, and rescoring leaves blended confidence and the `format_mismatch` reason stale. Learning is now the main way the catalog grows, so these gaps need closing before more history is replayed through `learn_from_history`.

## What Changes

- Learning runs only for **approved** certificates; validation no longer teaches (**BREAKING** for the review-workflow "Validation also teaches" behavior and for `learn_from_history`, which stops replaying validated-only certificates).
- Learned equivalences are created only from manually set equivalence values, never produce a second active unbanded rule, and never become an out-of-band catch-all: the first rule of an exam with no equivalence rows is created active; otherwise a conflicting value becomes an **inactive candidate** plus an explicit conflict outcome. The catalog enforces at most one active unbanded equivalence per exam.
- Exam learning links the certificate to the created (or same-name active) exam so its equivalence and CEFR candidate can be learned in the same approval; an inactive same-name exam is reported as a conflict and never reactivated.
- Every learned catalog row is recorded with provenance (certificate, actor, kind, created vs. corroborated). Rejecting or reprocessing a previously approved certificate retracts what it alone taught when no human has since modified it, and reports what was kept.
- Learning steps run in independent savepoints: one failing step no longer drops the others or the format profile; failures are logged with traceback, recorded per step in the outcome, and surfaced on the review detail. Tests run with failures re-raised so programming errors are not hidden.
- Format profiles: one profile per cohort enforced by a unique index over coalesced cohort keys (works on PostgreSQL 17 and the SQLite test backend), get-or-create that tolerates concurrent approvals, cohorts built from approved certificates only, and bulk approval rebuilds each affected cohort once per request instead of once per certificate.
- Profile rescoring recomputes blended confidence and adds or clears the `format_mismatch` reason together with the stored format score.

## Capabilities

### New Capabilities

### Modified Capabilities

- `catalog-learning`: approval-only learning, conflict-safe equivalence candidates, exam linking and inactive-exam conflicts, provenance and retraction, independent learning steps, broadened conflict outcomes.
- `certificate-format-profiles`: approved-only cohorts with one profile per cohort, per-request cohort rebuild for bulk approval, rescoring keeps confidence and `format_mismatch` consistent.
- `catalog-management`: at most one active unbanded equivalence per exam; learned candidates are visible with provenance and activated by a reviewer.
- `review-workflow`: only approval feeds catalog learning; rejecting or reprocessing an approved certificate retracts its learning.

## Impact

- `documents/services/learning.py` (step isolation, equivalence policy, exam linking, provenance, retraction)
- `documents/services/review.py` (`_run_learning`, `approve_certificate`, `validate_certificate`, `reject_certificate`, `reprocess_document`)
- `documents/services/format_profile.py` (`LEARNED_REVIEW_STATUSES`, `_refresh_profile`, `learn_format_profile`, new cohort-batch entry point, `rescore_entity_year`)
- `documents/views/review.py` (`bulk_review`), `documents/review_display.py` and review detail template (step errors, retractions, new conflict kinds)
- `documents/management/commands/learn_from_history.py` (approved only, provenance)
- New model `documents.LearningRecord` + migration; `catalog` migrations for the partial unique equivalence index and the coalesced format-profile cohort index (with duplicate cleanup)
- Catalog equivalence form validation (`catalog` views/forms)
- Tests in `documents/tests/test_learning.py`, `documents/tests/test_format_profile_pool.py`, `documents/tests/test_review.py`, `catalog/tests/test_views.py`
- Out of scope: recomputing certificate CEFR/equivalence after edits or catalog changes (owned by `derived-data-consistency`).
