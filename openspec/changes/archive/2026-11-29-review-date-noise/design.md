# Design

## Context

`apply_dates` (`documents/services/classification.py`) iterates date
candidates once, assigning typed fields and appending review reasons
inline. Today three distinct situations collapse into `ambiguous_date`:

1. unparseable date-like text (OCR corruption)
2. `unknown`-role candidates that parse fine (birthdates, legal boilerplate)
3. day/month ordering ambiguity without entity `date_order`

Observed noise: doc 47 (DSD II) had a resolved `issue_date` yet went to
review because HRK/KMK footer dates carry role `unknown`; doc 68 had
`"7 de FEBRER de 19 94"` (OCR-broken year) treated as "ambiguous".

## Decisions

### D1: Gate unknown-role escalation on key-date resolution

Restructure `apply_dates` into two phases:

- Phase 1 (unchanged semantics): parse each candidate; role-mapped
  candidates assign `issue_date`/`exam_date`/`result_date`; ordering-
  ambiguous values still try `_entity_ordered_date`; everything else lands
  in `detected_date` via `assigned`/`originals`.
- Phase 2 (new): after the loop, decide escalation:
  - `key_resolved = any(f in assigned for f in ("issue_date","exam_date","result_date"))`
  - unparseable date-like text -> `unclear_date` (always escalates: it is
    corruption evidence, not ambiguity)
  - ordering-ambiguous -> `ambiguous_date` (unchanged)
  - `unknown`-role parsed -> `ambiguous_date` ONLY when `not key_resolved`;
    otherwise silent `detected_date`

Unknown-role candidates are collected during phase 1 (parsed value +
original text) instead of appending reasons inline; phase 2 emits reasons
once. Manual-field freezes (`manual_fields`) keep priority as today.

### D2: New `unclear_date` reason code

- Add `"unclear_date"` to `CLASSIFICATION_REASON_CODES` and the human
  label/explanation map used by the review screen (label conveys "date text
  looks corrupted/incomplete, check the source image").
- `merge_review_reasons` already filters by known codes, so adding the code
  is sufficient for persistence.

### D3: No new `birth` date role (rejected alternative)

A dedicated birth role was considered and rejected: harvesting already
excludes birth-marker lines, model-returned birthdates are covered by the
key-date gate, and a new role adds prompt/harvest complexity for marginal
gain. Revisit only if birthdates still leak through in practice.

### D4: Backfill behavior

Existing documents keep their stored `review_reasons` until reclassified;
`reclassify_certificates` recomputes reasons through the same path, so no
migration is needed. The 3 current pending docs will shed `ambiguous_date`
where the gate applies on next reclassify.

## Risks

- Suppressing unknown-role escalation could hide a real issue date printed
  without a label when typed dates resolved to something else. Mitigation:
  `detected_date` evidence is retained and visible in review; the gate only
  fires when a key date already resolved.
- Reason-code rename would break stored reasons; we add `unclear_date`
  alongside `ambiguous_date`, never rename.
