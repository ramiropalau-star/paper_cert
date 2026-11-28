# Design

## Context

See proposal.md — Why. Current state: `documents/services/verifiers.py`
has a small code registry (`_VERIFIERS`: uv.es, tramita.gva.es) plus
data-driven `VerifierConfig` rows resolved per host/entity. `_config_verify`
supports GET only, `url_template` placeholders `{code}`, `{document_id}`,
`{url}`; success via `require_pdf` or body `markers`; optional
`pdf_text` source-document comparison with `source_field_patterns` stored in
`certificate.source_comparison`. `verify_at_source` is invoked from the
extraction/review flow and records everything under
`verification_evidence.auto_check`. SSRF is already bounded: only hosts with
a registry/config entry are fetched.

## Goals / Non-Goals

Goals:

- Cover the researched public channels with working automated verification.
- Support institution-authenticated portals via referenced credentials.
- Make per-field verification results visible and manipulation detectable.
- Keep everything configurable as data where the contract allows.

Non-goals:

- Scraping arbitrary JS-heavy portals without an API (Cambridge RVS web UI,
  IELTS Results Service web UI) when an official API exists — prefer the API.
- Automating candidate-side actions (sharing results, registering accounts).
- QR decoding itself beyond feeding the decoded payload into
  `verification_url` (existing optional-phase requirement covers capture).

## Decisions

### D1. Three verifier tiers, chosen by contract complexity

```
TIER A - declarative (VerifierConfig, GET)
  telc portal (if plain form GET-able), simple marker/PDF endpoints,
  issuer consultation pages that double as checks.

TIER B - declarative with request spec (extend VerifierConfig)
  Add: http_method, params_template (query or form fields),
       body_template (JSON), auth block.
  Covers: Goethe OData POST, TestDaF/g.a.s.t. REST, FEI TCF form,
          LanguageCert-style POST forms without captcha.

TIER C - dedicated verifier functions (code)
  Stateful/multi-step contracts that a template cannot express:
  - goethe_verify      -> OData function import, VerifyResult + field compare
  - cervantes_csv_verify -> GET csv.cervantes.es (ViewState) -> POST txtCsv
  - siele_verify       -> GET siele.org/comprobar-certificado (jsessionid)
                          -> POST codeDiploma -> expect PDF download
  - celu_verify        -> POST sistemacelu.cin.edu.ar/consulta.php
  - cils_verify        -> POST online.unistrasi.it/riscils.asp
  - institutional_*    -> login -> search -> parse (Cambridge RVS API,
                          IELTS Results Service API, PTE SRW, TOEFL Access,
                          OET, Trinity TRV)
```

Rationale: templates stay for the long tail; dedicated functions only where
session state, multi-step flows, or non-HTTP semantics (PDF download =
success, JSON VerifyResult codes) make data-driven config dishonest.

### D2. Credentials are secret references, never values

`VerifierConfig` gains an `auth` JSON block, e.g.:

```json
{"type": "env", "username_env": "GOETHE_VERIFY_USER",
 "password_env": "GOETHE_VERIFY_PASS", "extra_env": {"ORG_ID": "..."}}
```

or `{"type": "api_key", "key_env": "CAMBRIDGE_RVS_API_KEY"}`.

- Values resolve from `os.environ` at request time; missing =>
  `auth_not_configured` outcome.
- Evidence records `auth.type` and the env-var NAMES only.
- Alternative considered: encrypted DB column — rejected; env/secret-store
  matches the existing docker-compose deployment and keeps secrets out of
  backups (`backups/` exists — DB dumps would leak them).

### D3. Institutional portals: API first, UI second, manual fallback

Per portal, in priority order:

1. Official API if the issuer offers one to registered orgs
   (Cambridge RVS "API integration", IELTS Results Service, Duolingo DET
   API). Highest fidelity, least brittle.
2. Authenticated web flow (login + query + parse) implemented as a
   dedicated verifier with the credential block from D2.
3. If neither is feasible in this change, the entity still gets
   `verification_portal_url` so review links the reviewer to the portal —
   the manual-confirm path already exists.

Candidate-consent portals (PTE, OET, Cambridge shared-results) treat
"no shared result" as `not_shared`, distinct from failure — the candidate
may simply not have shared yet.

### D4. Comparison generalizes beyond PDF text

`source_comparison` today parses PDF text via regex `source_field_patterns`.
Extend the comparison input to three source shapes:

- `pdf_text` (existing): UV signed PDF.
- `json_fields`: verifier maps response JSON keys to comparison fields
  (e.g. Goethe `StName`, `HeadExamDate`, `TotalGradesym`, `CertLevel`).
- `html_fields`: regex/label extraction over returned HTML (Cervantes
  shows the original certificate page; SIELE returns the PDF).

Each field record keeps `{expected, actual, match}`; `status` becomes
`match | mismatch | partial | unavailable`. A `partial` (some fields
not present in source) does NOT route to review by itself; `mismatch`
does. This directly answers "which fields were verified and was the
document manipulated?": review shows the per-field table, and any
divergence between uploaded cert and source doc is a review reason.

For UV specifically, `source_field_patterns` already covers
student_name + certificate_code; this change expands coverage to
entity/exam/level/score/dates where the signed PDF exposes them, and the
review UI renders the field table.

### D5. Issuer consultation links live on Entity

`catalog.Entity` gains `verification_portal_url` (single canonical
consultation URL; per-exam overrides deferred — YAGNI until a real case
needs it). Review template renders it when the certificate's host has no
automated verifier, next to the manual-confirm button.

Seed values (researched 2026-11):

| Entity | Channel | Tier |
|---|---|---|
| Goethe-Institut | verify.goethe.de OData `GetCertificateFuncImport` (POST, params in query: StBirthday, CertDate, CertNr) + `CertificateVerificationFuncImport` for full compare | C (API-like) |
| Instituto Cervantes (DELE/CCSE) | csv.cervantes.es ASP.NET POST `txtCsv` | C |
| SIELE | siele.org/comprobar-certificado JSF `codeDiploma` -> PDF | C |
| telc gGmbH | verification-telc.net form (Geburtsdatum, Teilnehmernummer, Ausstellungsdatum); digital certs also signature-verifiable | B/C (spike needed — host unreachable from dev net) |
| TestDaF-Institut (g.a.s.t.) | gast.de/portal/certificate Angular app -> REST API | C (needs JS bundle RE spike) |
| France Éducation intl (TCF/DELF/DALF) | controle.france-education-international.fr (QR auth) + TCF verification.html | C (unreachable from dev net; captcha-sum is arithmetic, automatable) |
| Università per Stranieri di Siena / Perugia (CILS) | online.unistrasi.it/riscils.asp (matricola + DOB -> riepilogo PDF) | C |
| CELU | sistemacelu.cin.edu.ar/consulta.php (documento + apellido + código) | C |
| Cambridge English | verifier.cambridgeenglish.org RVS (registered) + API option | C-auth |
| IELTS | results-service.ielts.org (registered orgs) | C-auth |
| Pearson PTE | SRW score review website (login; candidate must share) | C-auth |
| ETS TOEFL | TOEFL Access Score Verification (login; appointment#+DOB) | C-auth |
| OET | results verification portal (registered + candidate permission) | C-auth |
| Trinity College London | TRV (registered) or verification@trinitycollege.com | C-auth / link |
| LanguageCert | languagecert.org certificate-verification (public but CAPTCHA) | link only |
| Duolingo English Test | shareable cert link / institutional dashboard API | link / C-auth |
| TOEIC (IIBC) | digital cert QR -> CloudCerts public page | QR-dependent |
| ÖSD | cert QR -> Cert Checker app | QR-dependent |
| APTIS (British Council) | cert QR/URL -> Accredible public credential | QR-dependent |
| CELPE-Bras (INEP) | "Confirmação de Autenticidade" por protocolo (inside participant system) | C (spike: auth?) |
| CAPLE | result lookup by candidate code; cert has unique code | link / C |
| HSK (Hanban/CTI) | chinesetest.cn verify a certificate (CAPTCHA) | link only |
| Michigan ECPE, PLIDA, UNICERT, TOLES, CLES, DSH, Alliance Française, Diplômes d'Université, AQA, GCSE, EOI, esPro, Roma Tre, Anglia Ascentis, Edexcel, g.a.s.t. DTZ, TRKI | no public/automatable channel found | consultation link where one exists, else none |

### D6. Extraction additions are identifier-scoped

New deterministic patterns capture, into `verification_evidence`:
`candidate_number`, `date_of_birth`, `appointment_number`,
`registration_id`, `exam_date` (when printed near a verification label).
Model-assisted capture allowed with evidence, same rules as existing
verification artifacts. Nothing is fabricated; missing inputs make the
verifier outcome `missing_input`.

### D7. QR payloads feed verification_url

When QR capture (existing optional phase) decodes a URL, it is stored as
`verification_url`; host matching then routes it through the normal
registry — no special-casing. This is what makes TOEIC/ÖSD/APTIS/telc
digital certs verifiable without new per-issuer code.

## Risks / Trade-offs

- [Issuer portals change or add bot detection] → Every verifier failure is
  honest evidence (`unreachable`, `no_success_marker`, `auth_failed`);
  never marks verified on ambiguity. Quarterly re-validation of live
  contracts documented in `verifiers.py` header comment.
- [Institutional credentials expire / portal ToS] → `auth_failed` outcome
  + review visibility; credentials are env vars so rotation is a deploy
  concern, not a code change.
- [Sending candidate PII (DOB, name) to issuer portals] → Only fields the
  portal contract requires are sent; evidence stores field NAMES not
  values beyond what the certificate already holds; HTTPS only; hosts
  allowlisted.
- [CAPTCHA-gated public portals (LanguageCert, HSK)] → Not automated;
  consultation link + manual confirm. Deliberate — bypassing CAPTCHA is
  out of scope and fragile.
- [telc / FEI hosts unreachable from this dev network] → Implement behind
  the same contract; mark configs `is_active=False` until a reachable
  environment validates them.
- [Source comparison false mismatches from OCR/extraction noise] →
  comparison uses normalized text; `partial` status doesn't route to
  review; mismatch requires the field to be present on BOTH sides.

## Migration Plan

1. Ship model/config extensions + new verifiers behind `is_active`
   defaults; existing UV/GVA behavior unchanged.
2. Seed new `VerifierConfig`/entity portal URLs inactive where the live
   contract is unverified from this environment.
3. Rollback = deactivate configs; no data migration needed (evidence JSON
   is additive).

## Open Questions

- Exact request shapes for g.a.s.t. TestDaF REST API and FEI TCF form —
  resolvable during implementation by reading the SPA bundles; both are
  Tier C spikes with a fallback to consultation links.
- Whether Cambridge/IELTS APIs require per-institution contracting beyond
  self-serve registration — business step, not code.
