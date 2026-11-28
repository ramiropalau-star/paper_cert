# Design

## Context

`settings.APP` is a plain dict inside Django settings. pytest-django's `settings` fixture restores values assigned via `setattr(settings, ...)`, but it does not track in-place mutation of nested structures. `documents/tests/test_inbox.py:288` sets `settings.APP["upload_max_bytes"] = 100`, which leaks for the rest of the pytest process and breaks 21 downstream tests. The project already uses meta-tests for repo hygiene (e.g., `test_env_example_covers_every_settings_variable` in `tests/test_settings.py`), and `ruff` for lint.

## Goals / Non-Goals

**Goals:**

- Restore the full suite to green.
- Provide one canonical, discoverable way to override nested `APP` settings in tests.
- Prevent regression via an automated check consistent with existing repo-hygiene tests.

**Non-Goals:**

- Changing production settings handling or `config/settings.py`.
- Auditing non-test code for settings mutation (production code legitimately writes `settings.APP` at startup).
- Migrating every `settings.X = ...` top-level override (those are already restored correctly by pytest-django).

## Decisions

### Override mechanism: `monkeypatch.setitem`

Use pytest's built-in `monkeypatch.setitem(settings.APP, "key", value)` for nested overrides. It restores the original item on teardown with no new dependency.

Alternative considered: assigning `settings.APP = {**settings.APP, "k": v}` — works because the fixture restores `setattr`, but copies the dict and is less obvious; `monkeypatch.setitem` expresses intent directly.

### Shared helper: thin fixture, not a wrapper class

Add a small fixture (e.g., `app_settings` in the root `conftest.py`) that returns a helper wrapping `monkeypatch.setitem` for `settings.APP`. Keep it minimal — a function like `app_settings.set("upload_max_bytes", 100)` — rather than a settings abstraction layer. The codebase's test style is plain pytest functions; a heavy helper would fight the convention.

### Enforcement: meta-test, not a ruff plugin

Implement the lint check as a repo-hygiene test that scans test files for the pattern `settings.APP[...] =` / `settings.APP.update(` style mutations and fails with file/line diagnostics. This matches the existing `test_env_example_covers_every_settings_variable` pattern, requires no new dependency, and can whitelist the helper implementation itself.

Alternative considered: a custom ruff rule — more "correct" tooling-wise but adds plugin infrastructure the project doesn't have; a scan test is proportionate for one forbidden pattern.

## Risks / Trade-offs

- [Meta-test regex could false-positive on comments/strings] → Keep the pattern narrow (`settings\.APP\s*[\[\.]` followed by assignment) and only scan `test_*.py` / `conftest.py` files; allow an explicit `# noqa: settings-mutation` escape hatch if ever needed.
- [Other nested settings dicts may exist later] → The check scans for `settings.<DICT>[` assignments generically for known mutable dict settings, starting with `APP`.

## Migration Plan

1. Fix the leaking override in `test_inbox.py`.
2. Add the `app_settings` fixture and migrate remaining in-place `settings.APP` mutations in tests.
3. Add the meta-test; run full suite to confirm green.

No rollback concerns — test-only change.
