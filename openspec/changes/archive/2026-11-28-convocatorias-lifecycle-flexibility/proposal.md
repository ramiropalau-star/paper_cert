# Proposal

## Why

The current convocatoria implementation imposes an artificial constraint: creating a new convocatoria automatically closes the previous one, and there is no way to close a convocatoria manually without creating another one. In real-world university operations:
1. Multiple calls often run concurrently (e.g. Erasmus+ and Promoe overlapping intake windows).
2. An intake period may end and require manual closure before a successor call is defined.
3. Documents uploaded during an overlapping window, or misassigned during an ingestion gap, need to be reassigned to the proper convocatoria by reviewers.

## What Changes

- Extend `create_convocatoria` in `documents/services/convocatorias.py` with an optional `close_previous: bool = True` parameter, allowing operators to create concurrent convocatorias when desired while preserving the default single-active behavior.
- Add `close_convocatoria(convocatoria_id: int)` and `reopen_convocatoria(convocatoria_id: int)` in `documents/services/convocatorias.py`.
- Add `reassign_document_convocatoria(document: Document, convocatoria_id: int | None)` in `documents/services/convocatorias.py`.
- Update the admin view `convocatoria_list` and template `convocatorias.html` to offer close and reopen buttons, plus a toggle for `close_previous`.
- Add a view endpoint `reassign_convocatoria` for reviewers on document detail.

## Capabilities

### Modified Capabilities

- `convocatorias`: Expands lifecycle management to support explicit close/reopen actions, optional concurrent convocatorias, and per-document convocatoria reassignment.
