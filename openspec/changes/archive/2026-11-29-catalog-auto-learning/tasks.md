# Tasks

## 1. Exam alias learning

- [x] 1.1 In `_learn_exam` (`documents/services/learning.py`), create an `ExamAlias` for the normalized literal when it differs from the normalized exam name; skip and record a conflict entry when the normalized alias already maps to a different exam. Verify with unit tests: alias created once, re-approval idempotent, conflict recorded without creating the alias.
- [x] 1.2 Normalize `outcome["conflicts"]` items to the stable shape `{kind, literal, normalized, existing, target}` for both alias and exam-alias conflicts. Verify existing conflict tests still pass.

## 2. Review detail surfacing

- [x] 2.1 Pass the latest `ReviewEvent.after["learning"]` outcome to the review/document detail template context; verify the view supplies it for both pending and approved documents.
- [x] 2.2 Render a "catalog learning" section listing created aliases/exams/equivalences/CEFR candidates and conflicts with human labels; tolerate missing keys for pre-change events. Verify with a template/view test covering created, conflict, and nothing-learned states.

## 3. Verification

- [x] 3.1 Run `pytest documents/tests catalog/tests -q` and `ruff check .`; all green.
- [x] 3.2 Approve or validate a test certificate that triggers exam creation and confirm the exam alias exists and the review detail shows the learning outcome.
