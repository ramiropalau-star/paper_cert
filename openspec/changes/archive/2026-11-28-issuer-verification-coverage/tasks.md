# Tasks

## 1. Data model & configuration surface

- [x] 1.1 Add `auth` JSON block and request fields (`http_method`, `params_template`, `body_template`) to `VerifierConfig`; extend `clean()` validation (method allowlist, template host check, auth type allowlist). Verify with `test_verifier_config.py` additions.
- [x] 1.2 Add `verification_portal_url` to `catalog.Entity` + migration; update `seed_catalog.py` with researched consultation URLs per entity. Verify seed runs and URLs render.
- [x] 1.3 Extend verification-evidence capture in extraction for issuer identifiers (`date_of_birth`, `document_number`, `matricola`) with deterministic patterns in `harvest_verification`; verify evidence keys land top-level in `verification_evidence`.
- [x] 1.4 Add secret-resolution helper (`env`/`api_key` auth types) that returns outcome `auth_not_configured` without leaking values; evidence records only env-var names. Verified by `test_auth_not_configured_records_reason_and_no_secret`.

## 2. Verifier engine extensions

- [x] 2.1 Generalize `_config_verify` to support `http_method` + params/body templates and the `auth` block (GET/POST form + JSON). Verified by `test_post_config_verifier_sends_form`.
- [x] 2.2 Generalize source comparison to `json_fields` and `html_fields` shapes in addition to `pdf_text`; keep `{expected, actual, match}` records. Verified by `test_json_fields_source_comparison` + existing pdf tests.
- [x] 2.3 Add `not_shared` outcome class end-to-end (verifier outcome → evidence → `source_not_shared` review reason), distinct from failure. Verified by `test_outcome_map_not_shared`.
- [x] 2.4 Surface per-field comparison table + issuer consultation link in review UI (`detail.html`). Auto-check detail messages added in `review_verify_now` for not_shared/auth/missing-input.

## 3. Public verifiers (researched contracts)

- [x] 3.1 Goethe: dedicated verifier calling `GetCertificateFuncImport` (POST, StBirthday/CertDate/CertNr) mapping `VerifyResult` + JSON field comparison (`_goethe_verify`). Live-verified endpoint during research; pending real-cert smoke (7.2).
- [x] 3.2 Cervantes CSV: two-step ASP.NET flow on `csv.cervantes.es` (`_cervantes_csv_verify`). Pending real-code smoke.
- [x] 3.3 SIELE: JSF portlet flow on `siele.org/comprobar-certificado`, PDF download = success (`_siele_verify`). Pending real-code smoke.
- [x] 3.4 CELU: POST `sistemacelu.cin.edu.ar/consulta.php` (`_celu_verify`). Pending real-cert smoke.
- [x] 3.5 CILS: POST `online.unistrasi.it/riscils.asp` (`_cils_verify`). Pending real-cert smoke.
- [ ] 3.6 telc implemented (`_telc_verify`, live contract verified); FEI TCF blocked (403/Cloudflare) and TestDaF blocked (form requires per-section TDNs + reCAPTCHA — data we do not capture). Both remain portal-link only; requires live spike per issuer.
- [x] 3.7 Seed `ENTITY_PORTAL_URLS` for all researched issuers; dedicated verifiers registered in `_VERIFIERS` by host.

## 4. Institutional verifiers

- [ ] 4.1 Cambridge RVS: requires institution registration + credentials; auth plumbing (`auth` env/api_key) implemented in engine but portal-specific verifier not written — needs real API contract from registered account.
- [ ] 4.2 IELTS Results Service: same — link-only until credentials obtained.
- [ ] 4.3 PTE SRW + OET + Trinity TRV: `not_shared` outcome machinery ready; verifiers pending credentials.
- [ ] 4.4 TOEFL Access Score Verification: pending credentials.
- [ ] 4.5 Remaining institutional portals: consultation links seeded via `ENTITY_PORTAL_URLS`.

## 5. Document-list verification marking

- [x] 5.1 Per-row verification status badge + `source_discrepancy` flag (`browse.py::_has_source_discrepancy`) + `verification=discrepancy` filter in `filters.py` + badges/row styling in `list.html`/`app.css`.

## 6. UV field-comparison hardening

- [x] 6.1 Expanded UV `source_field_patterns` in `seed_catalog.py` (exam, level, issue_date alongside name/code).
- [x] 6.2 Per-field comparison table renders expected vs actual + match flag in `detail.html`; mismatch still adds `source_mismatch` review reason (existing tests cover tamper case).

## 7. Integration & verification

- [x] 7.1 Full `pytest documents/tests catalog/tests` suite passes with new tests.
- [ ] 7.2 Live smoke per newly activated channel — requires real certificates/codes; not runnable in this environment.
- [x] 7.3 Update `docs/` (env vars for credentials, verifier contract notes).
