# Proposal

## Why

Certificates arrive in waves tied to convocatorias (intake periods of roughly one month). Today documents are only ordered by upload timestamp, so reviewers cannot isolate "what belongs to the current convocatoria" nor look up a student's previously validated certificates across convocatorias. As volume grows into the thousands, this becomes the primary navigation problem.

## What Changes

- New `Convocatoria` entity: created manually, receives all documents uploaded from its creation until the next convocatoria is created (which closes the previous one automatically).
- `Document.convocatoria` FK, auto-assigned at intake to the latest open convocatoria (NULL bucket for uploads before the first one or when none is open).
- Document list gains a convocatoria selector (current by default, plus historical by name) and a "Convocatoria" column.
- Student/NPA search (`q`) also matches `Document.npa` directly, enabling per-student history lookups across convocatorias.
- A student history view (or filtered list) showing all of a student's certificates grouped by convocatoria with their validation status.

## Capabilities

### New Capabilities

- `convocatorias`: lifecycle of intake periods — creation, automatic close on next creation, document assignment rules, and the "current convocatoria" concept.

### Modified Capabilities

- `document-ingestion`: intake assigns uploads to the open convocatoria.
- `review-experience`: document list filters/selects by convocatoria, shows a convocatoria column, and supports NPA search plus student history.

## Impact

- `documents/models.py` (new `Convocatoria`, `Document.convocatoria` FK), new migration.
- `documents/services/intake.py` / document creation path: auto-assignment.
- `documents/filters.py`, `documents/views/browse.py`, `documents/templates/documents/list.html`: selector, column, NPA search.
- New student-history view/template (or reuse list with filters).
- Seed/backfill: existing documents get NULL convocatoria or a "Histórico" bucket.
