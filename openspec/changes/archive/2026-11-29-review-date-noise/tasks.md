# Tasks

## 1. Reason code and labels

- [x] 1.1 Add `unclear_date` to `CLASSIFICATION_REASON_CODES` and the review-reason label/explanation map; verify `merge_review_reasons` accepts and preserves the new code (unit test in `documents/tests/`).

## 2. Date escalation rework

- [x] 2.1 Restructure `apply_dates` in `documents/services/classification.py` into collect-then-escalate: role-mapped candidates assign typed fields as today; `unknown`-role parsed candidates and unparseable date-like text are collected for phase-2 decisions. Verify existing date tests still pass.
- [x] 2.2 Implement phase-2 escalation per design D1: unparseable -> `unclear_date`; ordering-ambiguous -> `ambiguous_date`; unknown-role parsed -> `ambiguous_date` only when no issue/exam/result date resolved. Verify with new unit tests covering all four spec scenarios.
- [x] 2.3 Confirm `detected_date`/`date_texts.originals` retention is unchanged for suppressed candidates. Verify via test asserting the original text is preserved.

## 3. Review UI label

- [x] 3.1 Add the `unclear_date` human label + explanation to the review reason mapping/template data; verify the review detail renders it distinctly from `ambiguous_date` (template or view test).

## 4. Verification

- [x] 4.1 Run `pytest documents/tests catalog/tests -q` and `ruff check .`; all green.
- [x] 4.2 Reclassify the 3 pending docs in the dev environment and confirm docs 46/47 shed `ambiguous_date` while doc 68 shows `unclear_date` for the OCR-broken date.
