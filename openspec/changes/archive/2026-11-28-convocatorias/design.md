# Design: convocatorias

## Context

Documents arrive in waves tied to ~monthly review periods. Today `Document` has only `created_at`; there is no grouping concept. Intake paths: web upload (`documents/views/uploads.py`), inbox watcher (`services/inbox.py`), Paperless webhook. All converge on document creation; `Document.npa` already exists (parsed from filename). List filtering lives in `documents/filters.py::filter_documents`; the list template already does client-side sort/pagination over server pages.

## Goals / Non-Goals

- Goal: named intake periods with automatic close-on-next-create, auto-assignment at intake, list filtering defaulting to current, NPA search, student history.
- Non-goal: editing/moving documents between convocatorias after assignment (assignment is write-once at intake; a manual reassignment tool is out of scope).
- Non-goal: changing how verified historical certificates feed validation — that pipeline (veracity, format profiles, aliases) is convocatoria-agnostic by design.

## Decisions

### D1: `Convocatoria` model, close-by-next-create

Fields: `name` (CharField, unique-ish not required), `created_at` (auto_now_add), `closed_at` (DateTimeField null). "Open" = `closed_at IS NULL`; "current" = open row with max `created_at`. Creating a new row runs in a transaction: `UPDATE ... SET closed_at=now WHERE closed_at IS NULL`, then insert. Alternative considered: explicit `is_open` boolean + `ends_at` — rejected, redundant state that can contradict itself.

### D2: Assignment at document creation, NULL when no open convocatoria

`Document.convocatoria` FK null=True, db_index. A helper `current_convocatoria()` returns the open row or None; intake paths call it once at creation. Existing documents stay NULL — they are effectively "pre-convocatorias history" and remain reachable via "Sin convocatoria" / "Todas". A data migration could optionally create a "Histórico" convocatoria, but NULL is simpler and the selector already covers it.

### D3: List filter param `convocatoria`

Values: `current`, `none`, `<pk>`, empty = default behavior. Default when param absent: `current` if an open convocatoria exists, else all — implemented in `filter_documents` by resolving `current` to the open pk. Selector options built in the view from `Convocatoria.objects.order_by('-created_at')`.

### D4: NPA in `q`

Extend the existing `q` Q-object with `certificate__document`... actually `Document.npa__icontains` (npa lives on Document). One-line change in `filters.py`; no new endpoint needed for basic history. A dedicated student-history view is a thin convenience: reuse `filter_documents` with `q=<npa>` + a grouped-by-convocatoria presentation, or simply rely on the convocatoria column + sort. Decision: start with list-only (column + NPA search); a separate history page only if reviewers ask for grouping.

### D5: Column add via existing table mechanics

Add "Convocatoria" column to `list.html`; client-side sort/filter indices shift — acceptable since column filters are positional today; new column gets a `data-col-filter` input like the others. (Column reorder/hide from earlier discussion is explicitly out of scope.)

## Risks / Trade-offs

- [Documents uploaded between convocatorias closing and next creation] → impossible by construction: creation closes previous atomically then opens new.
- [Timezone/edge: "current" at midnight boundaries] → `created_at` is server UTC; convocatoria boundaries are instants, not dates — no ambiguity.
- [Naming collisions / typos in convocatoria names] → name is free text; UI lists them ordered by creation, reviewers see the name they typed. Optional `description` field deferred.
- [Backfill temptation] → resisted: pre-feature documents stay NULL; "Sin convocatoria" is a first-class filter value.

## Migration Plan

1. Migration: create `Convocatoria`, add `Document.convocatoria` FK (null, indexed).
2. Deploy; first convocatoria created manually by admin/reviewer when the next intake period starts.
3. Rollback: drop column/FK; documents unaffected.

## Open Questions

- Should creating a convocatoria require a reviewer/admin role, or any authenticated user? (Default: reviewer+, consistent with other config surfaces.)
- Do convocatorias need an optional note/description field for the call details (e.g., "convocatoria transparencia 2026")? Deferrable — name alone suffices for filtering.
