# Tasks

## 1. Name and code matching (pure)

- [ ] 1.1 Create `documents/services/source_match.py` (no Django imports) with `normalize_name`, `compare_names` (`match`/`partial`/`mismatch`) and `normalize_code` per design D3. Verify with `documents/tests/test_source_match.py`: accents/case, "GARCIA LOPEZ, JOSE" vs "José García López" → match, missing second surname → partial, initials → partial, single shared token → mismatch, "Ana Pérez" vs "Luis Pérez" → mismatch, code `ab-12.34` vs `AB1234` → equal.

## 2. Status model and registry validation

- [ ] 2.1 Add `CODE_CONFIRMED = "code_confirmed"` and `SOURCE_MISMATCH = "source_mismatch"` to `Certificate.VerificationStatus` (`documents/models.py`) and a `VERIFIED_STATUSES` module constant (`verified_at_source`, `manually_confirmed`) reused by consumers. Verify `makemigrations --check` shows only the expected AlterField after 2.3.
- [ ] 2.2 Add `VerifierConfig.issuers` M2M to `catalog.Entity` (blank). Verify the admin form (`verifier_config_list`) saves and reloads issuers in a view test.
- [ ] 2.3 Generate the schema migration for 2.1–2.2 (next free number). Verify `python manage.py migrate` and `makemigrations --check` are clean.
- [ ] 2.4 Harden `VerifierConfig.clean`: reject IP-literal/`localhost`/port hosts; require `https` `url_template` on the host or a subdomain (or exactly `{url}`); restrict `auth.*_env` to `^VERIFIER_[A-Z0-9_]+$`; restrict `outcome_map` values to `not_shared`/`rejected`/`not_found`/`auth_failed`; limit regexes (`code_pattern`, `source_field_patterns`, `success_criteria.markers`/`negative_markers`) to 300 chars and reject nested quantifiers. Verify with tests in `documents/tests/test_verifier_config.py` for each rejection and for a valid config passing.
- [ ] 2.5 In `verifier_config_list` (`documents/views/catalog_admin.py`), reject reviewer changes to `host`, `url_template`, `http_method`, `params_template`, `body_template`, `entity`, `issuers` when the stored or submitted config has non-empty `auth`; admins may change them. Verify with view tests (reviewer rejected and config unchanged; admin succeeds).

## 3. Comparison record v2

- [ ] 3.1 Replace `_comparison_record`/`_compare_source_document` internals in `documents/services/verifiers.py` with `build_comparison(certificate, source_values)` producing the v2 record (D4): `required` flags, `result` per field, `not_compared` for absent source values and empty certificate values, `warnings`, status `match`/`mismatch`/`insufficient`/`unavailable`, per-field `match` bool kept. `certificate_code` falls back to `verification_code`. Verify with unit tests: name+code match → match; name absent → insufficient; code mismatch → mismatch; score mismatch only → match + warning; partial name → match + warning; empty certificate name → not_compared.
- [ ] 3.2 Route `_compare_json_fields` and `_compare_html_fields` through `build_comparison`, truncating text to 200 KB before regex matching. Verify existing Goethe/telc comparison tests still pass with updated assertions.

## 4. Safe request layer

- [ ] 4.1 Implement `_safe_request` replacing `_request`/`_get` and the inline client in `_siele_verify`: `follow_redirects=False`, manual follow of ≤ 3 `https` hops within the allowlisted host, credentials only to the exact configured host and no redirects for credentialed entries, IP-literal and non-global resolved addresses refused (`host_not_allowed`), redirect violations → `redirect_blocked`. Verify with tests using a fake transport: off-host redirect blocked, same-host redirect followed, credential header absent on hop, `127.0.0.1`/`10.x` resolution refused.
- [ ] 4.2 Stream bodies with size caps (`MAX_RESPONSE_BYTES` text, `MAX_DOCUMENT_BYTES` = 5 MB PDF) → `response_too_large`; PDF parsing limited to 5 pages. Verify with a test streaming an oversized body.
- [ ] 4.3 URL-encode placeholders in `_render_url_template`/`_render_template_fields` and enforce `code_pattern` fullmatch before any request (`missing_input`). Verify a code containing `&x=1/..` is encoded and a non-matching code makes no request.

## 5. Conservative response evaluation

- [ ] 5.1 Add `outcome_class` to `VerificationOutcome` (keep `ok` as derived property) and the default negative-marker list; remove `es válido`/`es valid` from `SUCCESS_MARKERS`; match positive markers on word boundaries over accent-normalized text after negative markers. Verify tests: "no es válido" → rejected; "documento válido" → confirmed; HTTP 500 with marker → `http_error`.
- [ ] 5.2 Update `_config_verify`: HTTP status checked first; `require_pdf` non-PDF → rejected with no marker fall-through; JSON success without `json_success_value` only on JSON `true`; mapped `outcome_map` always non-confirmed; parser output fed into `build_comparison`. Verify tests for each branch, including `"false"` string and an `outcome_map` mapping a success marker.
- [ ] 5.3 Update built-ins: `_uv_verify` requires `code_found_in_document` and compares with seeded UV patterns; `_goethe_verify` checks status and rejects non-dict JSON; `_cervantes_csv_verify`/`_celu_verify` require the queried code in the response and drop generic positive words; `_cils_verify` gains a name pattern; `_telc_verify` checks status before JSON and yields confirmed-with-unavailable-comparison when step 2 is skipped/non-200; `_siele_verify` compares PDF text. Verify with updated tests in `documents/tests/test_verification.py` (e.g. Goethe list payload → error, telc step-2 500 → `code_confirmed`).

## 6. Entity-bound routing

- [ ] 6.1 Rewrite `_resolve_verifier`/`_config_for_host` per D6: no request when `entity_id` is null (`entity_unresolved`); host must be bound via entity-scoped config, global config `issuers`, or `entity.verification_portal_url` host; remove `configs[0]` fallback; unbound → `issuer_host_mismatch`. Verify tests: foreign-portal URL on another entity's certificate makes no request; entity-scoped beats global; config scoped to another entity never used.

## 7. Verdict, re-check, audit

- [ ] 7.1 Add `decide_verdict(outcome, comparison)` and rewrite `verify_at_source(certificate, actor=None)` per D1/D7: conclusive outcomes replace status/comparison with history (last 5); inconclusive outcomes downgrade `verified_at_source`/`code_confirmed` but keep `source_mismatch`; `verified_at` set/cleared; owned review reasons recomputed (`source_mismatch`, `source_rejected`, `source_not_shared`, `auth_not_configured`, `verification_missing_input`, `verification_host_mismatch`); `manually_confirmed` untouched. Verify tests: invert `test_source_comparison_mismatch_routes_to_review` (expects `source_mismatch`) and `test_source_comparison_unavailable_without_document` (expects `code_confirmed`); add re-check downgrade, outage keeps mismatch, stale reason cleared.
- [ ] 7.2 Write `ReviewEvent(event_type=VERIFY)` when status, comparison status, or owned reasons change, actor `None` for pipeline and the reviewer for on-demand; no secrets in `before`/`after`. Verify tests: pipeline change logs one event, identical repeat logs none, evidence contains no env values.

## 8. Consumers and review UI

- [ ] 8.1 `documents/services/veracity.py`: `code_confirmed` 0.6, `source_mismatch` 0.0, cap at `APP["veracity_mismatch_cap"]` (default 0.3) with breakdown note. Verify tests: mismatch with high format score ≤ 0.3; code_confirmed below verified range.
- [ ] 8.2 `documents/services/format_profile.py`: use the shared `VERIFIED_STATUSES`. Verify test that `code_confirmed` and `source_mismatch` get weight 1.0.
- [ ] 8.3 `documents/filters.py`: `verification=discrepancy` also matches `verification_status="source_mismatch"`. Verify filter test.
- [ ] 8.4 `documents/review_display.py`: labels for `source_rejected`, `source_not_shared`, `auth_not_configured`, `verification_missing_input`, `verification_host_mismatch`; update `source_mismatch` text. Verify test asserting every verification-owned reason has a label.
- [ ] 8.5 `detail.html`: status-specific badge, comparison table with result (match/partial/mismatch/not compared) and required marker, warnings list; tolerate v1 records. `list.html` + `static/core/app.css`: badges for `code_confirmed` and `source_mismatch`. Verify view tests rendering a v1 and a v2 comparison and the list badge classes.
- [ ] 8.6 `review_verify_now` (`documents/views/review.py`): wrap in `try/except Exception` with logging and error message; messages keyed by new status/outcome class (fix `missing_input`); pass `actor=request.user`. Verify tests: verifier raising → redirect with error and status unchanged; `code_confirmed` message; event actor is the reviewer.

## 9. Seed and data migration

- [ ] 9.1 `catalog/management/commands/seed_catalog.py`: run `full_clean()` on each seeded `VerifierConfig`, add GVA negative markers, bind `issuers` (UV → UV entity; GVA → EOI, Generalitat Valenciana). Verify `seed_catalog` runs twice idempotently in a test and the seeded configs validate.
- [ ] 9.2 Data migration (RunPython, historical models, `source_match` functions): re-evaluate `verified_at_source` certificates from stored `source_comparison.fields` into `verified_at_source`/`code_confirmed`/`source_mismatch`, add/remove `source_mismatch` reason, write a `ReviewEvent(VERIFY, actor=None)` per change, bind seeded UV/GVA configs; reverse maps new statuses back. Verify with a migration test (django-test-migrations or `MigrationExecutor`) covering mismatch, match, and no-comparison rows.
- [ ] 9.3 Add `manage.py reevaluate_source_verification [--dry-run] [--recompute-veracity]` (offline, idempotent). Verify command test: dry-run reports counts without writing; normal run recomputes veracity.
- [ ] 9.4 Document the `VERIFIER_*` env-var rename and the post-deploy command in the deployment docs (`docs/` or README section that lists env vars). Verify the documented command runs as written.

## 10. Integration checks

- [ ] 10.1 Run `pytest -q` and `ruff check .`; all green.
- [ ] 10.2 On a local stack, run "Verify now" on a UV certificate whose name matches (→ `verified_at_source`) and on one with an edited name (→ `source_mismatch`); confirm badges, warnings, audit events, and list filter.
