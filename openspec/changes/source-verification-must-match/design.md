# Design

## Context

See proposal.md - Why. Current shape of the code:

- `verify_at_source` (`documents/services/verifiers.py`) resolves a verifier
  from the host of `certificate.verification_url` (`_resolve_verifier` →
  `_config_for_host`, which falls back to `configs[0]`), calls it, and sets
  `VERIFIED_AT_SOURCE` whenever `outcome.ok`. A `source_comparison` with
  status `mismatch` only appends the `source_mismatch` review reason.
  `documents/tests/test_verifier_config.py::test_source_comparison_mismatch_routes_to_review`
  locks this behavior in.
- `ok` is decided per verifier: `_config_verify` treats any PDF as ok when
  `require_pdf` is set (and falls through to markers when it is not a PDF),
  matches `_SUCCESS_MARKERS` by substring ("es válido" ⊂ "no es válido"),
  lets `outcome_map` relabel without changing `ok`, and treats the string
  `"false"` as truthy for `json_success_path`. No verifier checks the HTTP
  status. `_uv_verify` and `_siele_verify` accept any PDF; Cervantes, CELU and
  CILS accept generic words ("certific", "nivel", "cils"); Goethe crashes on a
  JSON list; telc returns ok when step 2 is skipped or non-200.
- `_compare_source_document` / `_comparison_record` mark the comparison
  `match` if every *found* field matches — a source without a name is a
  "match"; an empty certificate value compared as `""` is a mismatch; names
  are compared by exact casefold.
- `_request`, `_get`, and `_siele_verify` use `follow_redirects=True`.
  `VerifierConfig.clean` (`documents/models.py`) accepts IP literals, does
  not run for seeded rows (`seed_catalog.py` uses `update_or_create`, so the
  GVA `"{url}"` template never passes `clean`), and lets `auth` name any env
  var. `verifier_config_list` (`documents/views/catalog_admin.py`) restricts
  only the `auth` field to admins, so a reviewer can repoint a credentialed
  entry's host/template.
- Failed re-checks keep a previous `verified_at_source`; old
  `source_comparison` survives; `review_verify_now`
  (`documents/views/review.py`) has no exception handling and compares
  `auto.detail` against `"verification_missing_input"` while the detail is
  `"missing_input"`. Automatic checks write no `ReviewEvent`.
- Consumers of the status: `VerificationStatus` (`documents/models.py`),
  `veracity._SOURCE_VALUES`, `format_profile.VERIFIED_STATUSES`,
  `detail.html` verification panel, `filters.py` `verification=discrepancy`,
  `list.html` badges, `app.css` `.verification-badge.status-*`,
  `browse.py` (`verification_choices`), `review_display.REASON_LABELS`.

## Goals / Non-Goals

**Goals:**

- One central verdict function that every verifier (data-driven or built-in)
  feeds, so "verified" has a single definition.
- Name/code matching robust to formatting noise but not to a different person.
- Verifier request layer that cannot be steered to internal hosts or leak
  credentials, even by a reviewer editing configuration.
- Existing data reclassified without network calls.

**Non-Goals:**

- New issuer integrations or solving captchas (GVA stays
  `no_success_marker` → not verified).
- Fuzzy (edit-distance) name matching; OCR-noise tolerance stays a reviewer
  decision via warnings/mismatch display.
- Changing manual confirmation semantics (`manually_confirmed` is never
  touched by automation).
- Blocking approval on `source_mismatch`; it routes to review and lowers
  veracity, the reviewer decides.

## Decisions

### D1: Status set and verdict

`Certificate.VerificationStatus` gains two values (fit in `max_length=25`):

| status | meaning | counts as verified |
|---|---|---|
| `none` | no artifacts | no |
| `self_reported` | artifacts printed; no conclusive source verdict | no |
| `code_confirmed` | source answered positively but returned no comparable student name | no |
| `verified_at_source` | positive source response and required fields match | yes |
| `source_mismatch` | positive source response whose data contradicts a required field | no (negative) |
| `manually_confirmed` | reviewer confirmed | yes |

Each verifier returns a `VerificationOutcome` with an `outcome_class`
(`confirmed`, `rejected`, `not_found`, `http_error`, `unreachable`,
`auth_failed`, `auth_not_configured`, `not_shared`, `missing_input`,
`redirect_blocked`, `host_not_allowed`, `response_too_large`,
`issuer_host_mismatch`, `entity_unresolved`, `error`) plus optional source
values. A single `decide_verdict(outcome, comparison)` in `verifiers.py`
maps them:

- `confirmed` + comparison `match` → `verified_at_source`
- `confirmed` + comparison `mismatch` → `source_mismatch`
- `confirmed` + comparison `insufficient`/`unavailable` → `code_confirmed`
- `rejected`/`not_found` → `self_reported` + review reason `source_rejected`
- anything else → inconclusive (see D7)

`VerificationOutcome.ok` is kept as a derived property
(`outcome_class == "confirmed"`) for compatibility but no longer decides
status.

Alternative considered: keep `verified_at_source` and add a separate
`verified_with_mismatch` flag. Rejected — every consumer would have to check
two fields, which is exactly the bug class being fixed.

### D2: Required fields and the "exposed" rule

Required fields are `student_name` and `certificate_code` (the comparison
field `certificate_code` is compared against `certificate.certificate_code`,
falling back to `verification_code` when empty).

- `student_name` is the identity anchor and MUST be compared and match for
  `verified_at_source`. If the source does not expose a name (or the
  certificate has no extracted name) the comparison is `insufficient` →
  `code_confirmed`.
- `certificate_code` must match when the source exposes it; when not
  exposed it is `not_compared` and does not block.
- Any required field compared with result `mismatch` → comparison
  `mismatch`, regardless of other fields.

Rationale: a portal that only echoes the code we queried proves the code
exists, not that this document belongs to it; requiring the name is what
makes the user decision ("data returned matches the uploaded certificate")
meaningful. Alternative: "at least one required field compared" — rejected
because the code is our own query input for most portals.

### D3: Normalization (new pure module `documents/services/source_match.py`)

No Django imports, so the data migration can import it.

- `normalize_name(value)`: NFKD + strip combining marks, casefold, replace
  punctuation (`.,'’-_/`) with spaces, collapse whitespace; if the raw value
  contains exactly one comma, reorder `"SURNAME(S), Given"` → `"Given
  SURNAME(S)"`; drop connector tokens (`de`, `del`, `la`, `y`, `i`, `van`,
  `von`, `da`, `di`, `dos`) for matching only. Returns a token list.
- `compare_names(expected, actual)` → `match` when token multisets are equal
  (order-insensitive); `partial` when the shorter side has ≥ 2 tokens and
  each of its tokens equals a token of the longer side or is a single-letter
  initial of one (missing second surname / middle name); otherwise
  `mismatch`. `partial` counts as matching for the verdict and is listed as a
  warning.
- `normalize_code(value)`: uppercase, strip whitespace, `-`, `.`, `/`.
- Dates use the existing `parse_date_text`; scores/levels use the existing
  whitespace/casefold normalization (warnings only, so precision matters
  less).

### D4: Comparison record v2

`source_comparison` becomes:

```json
{"version": 2, "status": "match|mismatch|insufficient|unavailable",
 "fields": {"student_name": {"expected": "...", "actual": "...",
            "result": "match|partial|mismatch|not_compared",
            "required": true, "match": true}},
 "warnings": ["score", "student_name"], "checked_at": "..."}
```

- A field absent from the source → `not_compared` (never `mismatch`).
- A field empty on the certificate → `not_compared` with
  `reason: "certificate_value_missing"` (fixes the `""` mismatch).
- Non-required fields that mismatch, and `partial` name matches, go to
  `warnings`. They never change `status`.
- `match` (bool) is kept per field so pre-existing template code and stored
  v1 records keep rendering.

`_compare_source_document`, `_compare_json_fields`, `_compare_html_fields`
collapse onto one `build_comparison(certificate, source_values)`.

### D5: Positive-response evaluation

Applied in `_config_verify` and every built-in verifier:

1. HTTP status: anything outside 2xx → `http_error` (404 → `not_found` when
   the entry's `outcome_map` maps `"404"` to it; telc keeps its documented
   404-means-try-next-type logic). Status is checked before JSON parsing.
2. Negative markers first: a default list (`no es válido`, `no válido`,
   `no valido`, `not valid`, `invalid`, `no se ha encontrado`,
   `no encontrado`, `not found`, `no existe`, `no s'ha trobat`, `no vàlid`,
   `non trovat`, `non esist`, `nicht gefunden`, `ungültig`) plus the entry's
   `success_criteria.negative_markers`. Any hit → `rejected`.
3. Positive markers: matched on word boundaries against the
   accent-normalized body; bare `es válido` / `es valid` are removed from
   `SUCCESS_MARKERS`.
4. `require_pdf`: a non-PDF response → `rejected` (`no_pdf_returned`) with no
   fall-through to markers; a PDF is `confirmed` only as "source document
   returned" — its verdict then comes from the comparison (D1), so a PDF with
   no parseable name is `code_confirmed`, not verified. For UV, the code must
   appear in the returned text (`code_found_in_document`), otherwise
   `rejected`.
5. `json_success_path`: without `json_success_value`, only JSON `true`
   counts; strings `"false"`, `"0"`, `""` never do.
6. `outcome_map` values are restricted (validated in `clean`) to non-success
   classes (`not_shared`, `rejected`, `not_found`, `auth_failed`); a mapped
   outcome always yields a non-`confirmed` class.

Built-ins: Goethe rejects non-dict payloads as `error` and compares
`StName`/`CertNr`; Cervantes/CELU require the queried code to appear in the
response and drop generic positive words; CILS gains a name pattern
(`Cognome`/`Nome`) or ends `code_confirmed`; telc returns `confirmed` with an
`unavailable` comparison (→ `code_confirmed`) when step 2 is skipped or
non-200; SIELE/UV PDFs go through `_compare_source_document` with seeded
patterns.

### D6: Routing bound to the classified entity

`_resolve_verifier(certificate)` replaces host-only routing:

- `certificate.entity_id is None` → outcome `entity_unresolved`, no request
  (unresolved entity already routes to review).
- The printed host is *bound* to the entity when: an active
  `VerifierConfig` with `entity == certificate.entity` matches the host; or a
  global `VerifierConfig` (entity null) whose new `issuers` M2M
  (`catalog.Entity`) contains the entity matches the host; or the entity's
  `verification_portal_url` host matches (suffix rule) — this covers the
  built-in handlers whose portals are already seeded in
  `ENTITY_PORTAL_URLS`.
- Unbound host → `issuer_host_mismatch`, no request, review reason
  `verification_host_mismatch`.
- `_config_for_host` returns only entity-scoped (same entity) or global
  bound configs; the `configs[0]` fallback is removed.

Alternative: route purely by entity and ignore the printed URL. Rejected —
several issuers expose multiple portals, and the printed host is the
reviewer-visible artifact; binding both is stricter.

### D7: Re-check replaces the automatic verdict

`verify_at_source` computes `new_status` from D1:

- Conclusive outcome (`verified_at_source`, `code_confirmed`,
  `source_mismatch`, or `rejected`/`not_found` → `self_reported`): replaces
  status and `source_comparison`; the previous `auto_check` and comparison
  are appended to `verification_evidence["history"]` (last 5).
- Inconclusive outcome (unreachable, http_error 5xx, auth, missing input,
  not_shared, blocked/limits, routing): a prior `verified_at_source` or
  `code_confirmed` is downgraded to `self_reported` (an automatic positive
  claim must be backed by the latest attempt) and its comparison moves to
  history; a prior `source_mismatch` is kept (absence of evidence does not
  erase negative evidence).
- `verified_at` is set on `verified_at_source`/`code_confirmed`, cleared on
  downgrade; `verified_by` stays null for automatic verdicts.
- Review reasons owned by verification (`source_mismatch`,
  `source_rejected`, `source_not_shared`, `auth_not_configured`,
  `verification_missing_input`, `verification_host_mismatch`) are recomputed
  on each check: stale ones removed, the current one added.
- `manually_confirmed` is never modified (unchanged guard).

### D8: Audit events

Every completed attempt that changes status, comparison status, or owned
review reasons writes `ReviewEvent(event_type=VERIFY)` with
`before={"verification_status", "comparison_status"}`,
`after={..., "outcome_class", "detail", "host", "config_id"}`, actor `None`
for pipeline checks and `request.user` for "Verify now" (actor passed as an
optional argument to `verify_at_source`). Unchanged repeats are not logged,
which keeps reprocessing loops from flooding history.

### D9: Request safety (`_safe_request` replaces `_request`/`_get`)

- `follow_redirects=False`; up to 3 redirects followed manually. Each hop
  must be `https`, its host must equal or be a subdomain of the entry's
  allowlisted host (config host, or built-in handler host), else
  `redirect_blocked`. Credential headers are sent only to the exact
  configured host and dropped on any hop to another host; credentialed
  entries do not follow redirects at all.
- Before each hop, resolve the host and reject if any address is not
  globally routable (`ipaddress.ip_address(...).is_global` false) →
  `host_not_allowed`. IP-literal hosts are rejected outright.
- Bodies are read with `client.stream` and aborted past the cap:
  `MAX_RESPONSE_BYTES` (512 KB) for text/JSON, `MAX_DOCUMENT_BYTES` (5 MB) for
  PDFs → `response_too_large`. PDF parsing reads at most 5 pages.
- Template placeholders are URL-encoded (`quote(..., safe="")`); when the
  entry has a `code_pattern`, the code must `fullmatch` it before any request
  (else `missing_input`). `{url}` is allowed only as a full template when the
  printed URL host is bound (D6) and passes the same hop checks.
- `VerifierConfig.clean`: host must be a DNS name (no IP literal, no port,
  not `localhost`), `url_template` must be `https` with host equal to or
  under `host` (unless exactly `{url}`), `auth.*_env` names must match
  `^VERIFIER_[A-Z0-9_]+$`, `outcome_map` values restricted (D5), regexes
  (`code_pattern`, `source_field_patterns`, marker lists) limited to 300
  characters and rejected when they contain a quantified group that itself
  contains a quantifier (nested-quantifier ReDoS heuristic); regex matching at
  runtime runs on text truncated to 200 KB.
- `seed_catalog` calls `full_clean()` before saving each seeded entry.
- `verifier_config_list`: when the stored or submitted entry has non-empty
  `auth`, changes to `host`, `url_template`, `http_method`,
  `params_template`, `body_template`, `entity`, or `issuers` require
  `can_manage_users`; a reviewer attempt is rejected with a form error.

### D10: Consumers

- `veracity._SOURCE_VALUES`: `code_confirmed` 0.6, `source_mismatch` 0.0;
  when status is `source_mismatch` the final score is capped at
  `APP["veracity_mismatch_cap"]` (default 0.3) and the breakdown says why.
- `format_profile.VERIFIED_STATUSES` stays `{verified_at_source,
  manually_confirmed}`; tests assert `code_confirmed`/`source_mismatch` get
  weight 1.0.
- `filters.py` `verification=discrepancy` also matches
  `verification_status="source_mismatch"`.
- `detail.html` shows a distinct badge per status, the comparison table with
  per-field result (match / partial / mismatch / not compared) and a
  required marker, and a warnings list; `list.html` badges via
  `.verification-badge.status-code_confirmed` / `status-source_mismatch`
  (`app.css`).
- `review_display.REASON_LABELS` gains `source_rejected`,
  `source_not_shared`, `auth_not_configured`, `verification_missing_input`,
  `verification_host_mismatch`; `source_mismatch` text updated to "required
  field differs".
- `review_verify_now` wraps the call in `try/except Exception`, logs, shows
  "the check failed, try again or confirm manually", and maps messages from
  the new status/outcome class (fixing the `missing_input` key).

### D11: Data migration

Migration `00NN_verification_status_must_match` (next free number at
implementation time; other changes may add migrations in parallel):

1. `AlterField` for the new choices; add `VerifierConfig.issuers`.
2. `RunPython` over certificates with `verification_status =
   "verified_at_source"`, using historical models and the pure
   `source_match` functions on the *stored* `source_comparison.fields`
   (expected/actual are stored, so no network is needed):
   - required field mismatch under D3 rules → `source_mismatch` (+ reason)
   - name compared and matching → stays `verified_at_source` (comparison
     rewritten to v2 with warnings)
   - otherwise (no comparison, unavailable, name not compared) →
     `code_confirmed`
   - each changed row gets a `ReviewEvent(VERIFY, actor=None,
     reason="re-evaluated: verified requires matching source data")`.
   Reverse: map `code_confirmed`/`source_mismatch` back to
   `verified_at_source` (lossy but safe).
3. Bind seeded global configs: UV config `issuers` = UV entity; GVA config
   `issuers` = EOI and Generalitat Valenciana entities (by name, skipped when
   absent).

Veracity is recomputed after deploy by the existing scoring path: a
follow-up `manage.py reevaluate_source_verification --recompute-veracity`
command (also usable for a dry run with `--dry-run`) iterates affected
certificates and calls `compute_veracity`.

## Risks / Trade-offs

- [Previously verified certificates drop to `code_confirmed`, reducing the
  verified count] → intended; the migration logs every change as an audit
  event and the dry-run command reports counts before deploy.
- [Name normalization false negatives (transliteration, OCR errors) produce
  `source_mismatch` for genuine certificates] → mismatch never blocks
  approval; review shows both values side by side; reviewer can manually
  confirm.
- [Partial name matching could accept a different person sharing two
  tokens] → partial requires all tokens of the shorter name (≥ 2) to match
  and is always surfaced as a warning.
- [DNS rebinding between resolution check and connect] → residual; mitigated
  by HTTPS-only (certificate must match the hostname) and allowlisted hosts.
- [Renaming credential env vars to `VERIFIER_*` breaks configured
  institutional channels] → `clean` rejects old names with a clear message;
  deploy notes list the rename; outcome is `auth_not_configured`, never a
  false verify.
- [Routing requires an entity binding; issuers without one lose automation]
  → seed binds every built-in through `verification_portal_url` and the
  migration binds UV/GVA; unbound hosts surface `verification_host_mismatch`
  so gaps are visible.
- [Overlap with `harden-platform-security`] → this change owns the verifier
  request layer and `VerifierConfig` validation; the other change should
  reference rather than duplicate it.

## Migration Plan

1. Deploy code + migration (schema + re-evaluation + bindings).
2. Rename institutional credential env vars to `VERIFIER_*` and update
   affected `VerifierConfig.auth` entries (admin).
3. Run `manage.py reevaluate_source_verification --dry-run`, then without
   `--dry-run` with `--recompute-veracity`.
4. Rollback: reverse migration maps new statuses back to
   `verified_at_source`; previous code ignores `history` and v2 fields.

## Open Questions

- Exact entity names for the GVA binding beyond EOI / Generalitat Valenciana
  (data only; can be adjusted in the admin without code changes).
