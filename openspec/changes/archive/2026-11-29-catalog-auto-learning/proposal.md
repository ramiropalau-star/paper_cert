# Proposal

## Why

Catalog learning already runs automatically on approval/validation and review already offers inline catalog resolution (select or create entity/exam/language). The remaining gaps are narrower: exams auto-created from literals carry no aliases, so minor printing variants of the same exam still miss; and the learning outcome is recorded in the review event but never surfaced, so reviewers cannot see the catalog growing or spot conflicts.

## What Changes

- Exams auto-created by learning SHALL register the approved printed literal as an alias (in addition to the exam name) so normalized variants resolve to the same exam.
- When learning creates catalog entries or hits alias conflicts, the review detail SHALL surface the outcome (what was learned, what conflicted) instead of leaving it buried in the audit JSON.
- Alias conflicts detected during learning SHALL be listed for manual resolution rather than silently skipped.
- Learning SHALL remain additive and idempotent: no existing catalog entry, alias, equivalence, or rule is modified or deactivated.

## Capabilities

### New Capabilities

### Modified Capabilities

- `catalog-learning`: auto-created exams gain alias coverage; conflict outcomes become explicit review-visible data.
- `review-experience`: review detail surfaces catalog-learning outcomes and conflicts.

## Impact

- `documents/services/learning.py` (exam alias creation, conflict reporting)
- `documents/services/review.py` / review detail view and templates (learning outcome display)
- Tests for exam-alias learning and conflict surfacing
