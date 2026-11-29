# Design

## Context

`learn_from_certificate` (`documents/services/learning.py`) runs on
approve/validate. `_learn_exam` creates an `Exam` from an unresolved
`exam_literal` but registers no `ExamAlias`; `_learn_aliases` already
records conflicts in `outcome["conflicts"]` yet nothing surfaces them —
the outcome only lands in `ReviewEvent.after["learning"]` JSON.

Inline catalog resolution (select/create entity/exam/language) already
exists via `catalog_resolve` view + `resolve_catalog_field`, so entity
creation from review is NOT in scope.

## Decisions

### D1: Exam alias on auto-creation

In `_learn_exam`, after `Exam.objects.create`, create an `ExamAlias` for
the normalized literal when it differs from the normalized exam name —
mirroring `_learn_aliases` semantics (skip on conflict, record conflict in
`outcome["conflicts"]` instead of silent return). Exam name stays the
whitespace-collapsed literal, so the alias mainly helps when future
variants normalize differently.

### D2: Surface learning outcome on review detail

The review detail view already loads the certificate's `ReviewEvent`s for
audit display. Extract the latest event's `after["learning"]` outcome and
pass it to the template; render a small "Aprendizaje de catálogo" section
listing created aliases/exams/equivalences/CEFR candidates and conflicts
with human labels (reuse the review-reason label style). Approved
documents remain reachable via document detail, so the section renders
there too when a learning outcome exists.

### D3: Conflict entries get structure

Extend `outcome["conflicts"]` items to a stable shape
`{kind, literal, normalized, existing, target}` so the template can render
"literal X already points to Y" without parsing strings.

## Risks

- Template rendering must tolerate outcomes from before this change
  (missing keys) — treat all lists as optional.
- Learning runs inside approval; display is read-only, so no write-path
  risk.
