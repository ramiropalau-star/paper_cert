# Design

## Context

Most findings are spec-only: the code already does the right thing and the
specs disagree with it or with each other (published ports, evidence quotes,
alias scoping, format blending, pagination reset, alias reassignment,
OCR provenance). Four findings need code:

- `document_list` (`documents/views/browse.py`) injects
  `convocatoria=current` whenever the `convocatoria` param is absent, so an
  NPA search only sees the current convocatoria.
- `review_reextract` (`documents/views/review.py`) has no server-side
  confirmation; the detail template relies on a JS `confirm()`.
  `review_reprocess` already checks `confirm_reprocess == "on"` with a
  required checkbox in `_reprocess_form.html`.
- `reassign_document_convocatoria` (`documents/services/convocatorias.py`)
  saves the FK and writes nothing to `ReviewEvent`. `ReviewEvent.certificate`
  is a non-null FK, so documents without a certificate cannot get an event.
- No view module has a size check; the largest is `documents/views/review.py`
  at 594 lines.

OpenSpec refuses a MODIFIED block that drops or renames a scenario, so
requirements whose scenarios were wrong or misspelled are REMOVED and
re-ADDED under a new name (pipeline-reliability, review-experience
filter/sort, text-extraction provenance, extraction-evaluation history).

## Goals / Non-Goals

**Goals:**
- One owner per behavior; the other capability either references it or
  loses the duplicate requirement.
- Close the small code gaps the reconciled specs require, with tests.

**Non-Goals:**
- Verification requirements (certificate-extraction "Extraction captures
  verification artifacts" vs certificate-source-verification): overlap is
  noted only; owned by `source-verification-must-match`.
- Derived data / learning, deploy / backup / inbox hardening, security
  hardening, docs drift: owned by the parallel changes. The watched-folder
  baseline added here only states existing behavior.
- A web UI for extraction evaluation.

## Decisions

### D1: Port policy follows `compose.yaml`

`compose.yaml` binds n8n to `${N8N_BIND_ADDR:-127.0.0.1}:5678`. Both
platform-operations and platform-security now say: app published, n8n UI
loopback-only by default, opt-in via `N8N_BIND_ADDR`. platform-security
owns the full policy; platform-operations references it. Alternative
(publish n8n UI by default) rejected: weaker default, and it does not match
the code.

### D2: Search bypasses the default convocatoria

In `document_list`, apply the default `current` convocatoria only when the
`convocatoria` param is absent **and** `q` is empty. An explicit
`convocatoria` param (including empty = all) still wins. This makes the
existing list (convocatoria column, review status, verification column) the
student history view. Alternative (dedicated `/students/<npa>/` page)
rejected: duplicates list rendering for no extra information.

### D3: Reassignment audit

Add `ReviewEvent.EventType.CONVOCATORIA = "convocatoria"` (label
"Cambio de convocatoria") with a choices-only migration.
`reassign_document_convocatoria(document, convocatoria_id, actor=None)`:
- no-op (no save, no event) when the target equals the current assignment;
- otherwise saves and, inside one transaction, creates a `ReviewEvent` with
  `before={"convocatoria_id", "convocatoria"}` / `after={...}` when the
  document has a certificate;
- when it has none, emits a structured `logger.info("convocatoria_reassigned",
  extra={document_id, actor_id, before, after})`.
The view passes `request.user`. Alternative (make `ReviewEvent.certificate`
nullable and add a `document` FK) rejected: wider model change touching
history rendering and learning code for a rare case.

### D4: Re-extract confirmation mirrors reprocess

Add a `_reextract_form.html` partial with a required checkbox
`confirm_reextract` (same pattern as `_reprocess_form.html`) and drop the
JS `confirm()`. `review_reextract` returns early with
"Confirmá la re-extracción para continuar." when the field is not `"on"`,
before any state transition.

### D5: Evaluation stays CLI-only

`evaluate_extraction` already offers `list`, `show`, `compare`; runs are
long, call the LLM, and would block a web worker. Shell access to the app
container is already restricted to operators, which is the access control.
Spec is scoped to the CLI instead of adding a view and role check.
Alternative (read-only web list/compare view) rejected for now: no user
need beyond operators, and it adds a surface to secure.

### D6: Owners for duplicated requirements

| Behavior | Owner (kept / modified) | Removed from |
|---|---|---|
| Alias use in extraction | field-label-mapping "Extraction consumes active aliases" | certificate-extraction |
| Format confidence blending | certificate-format-profiles "Format evidence influences confidence and review" | certificate-classification |
| Low-format list warning | certificate-format-profiles "Format score visible in the document list" | review-experience |
| Bounded retries, safe logging, idempotency | pipeline-reliability | platform-operations |

The removed requirement's scenarios are folded into the owner so no
behavior is lost.

### D7: View module limit of 800 lines

Concrete, enforced by a test that walks `*/views.py` and `*/views/*.py`
under the project apps and fails naming any file above 800 lines. Current
maximum is 594, so the test passes today and leaves headroom.

## Risks / Trade-offs

- [Parallel changes edit the same capabilities, e.g. harden-platform-security
  on "Administrative services are not published by default", or
  harden-deployment-operations on platform-operations] → Archive this change
  first or rebase the other delta on the reconciled text; the validator
  catches header and scenario mismatches.
- [Search now returns more rows than before, across convocatorias] →
  Intended; the convocatoria column already identifies each row's period
  and an explicit selector narrows it.
- [Removing the JS confirm changes the re-extract UX] → The checkbox
  matches reprocess, so reviewers see one consistent pattern.

## Migration Plan

One choices-only migration for `ReviewEvent.event_type`; no data migration.
Rollback is reverting the commit and the migration (choices are not
enforced in the database).
