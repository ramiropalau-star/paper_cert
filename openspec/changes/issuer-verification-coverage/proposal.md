# Proposal

## Why

Today only two issuers are verifiable automatically (UV via `webges.uv.es`,
GVA via marker check). The catalog tracks ~39 issuing entities with UV L2
equivalences, but most certificates stay `self_reported` forever because:

- Public verification portals (Goethe OData API, Cervantes CSV, SIELE, telc,
  TestDaF/g.a.s.t., FEI/TCF, CILS, CELU, CAPLE, HSK, CELPE-Bras, APTIS,
  LanguageCert) exist but are not wired into the verifier registry.
- Institutional portals (Cambridge RVS, IELTS Results Service, PTE SRW,
  TOEFL Access/OSVS, OET, Trinity TRV, Linguaskill RVS) require the
  receiving institution's account — this deployment IS an institution, so
  those credentials can and should be used.
- Even for UV, it is unclear WHICH fields the source document confirmed and
  whether the uploaded certificate matches the signed source document or was
  manipulated after issuance.

## What Changes

- Extend `VerifierConfig` (data-driven, per-entity) to express non-GET
  verification: HTTP method, request parameters/body templates, and
  authenticated sessions backed by secret references (env var / secret-store
  names — never secret values in the DB).
- Add dedicated verifiers for portals whose contracts are stateful or
  non-trivial: Goethe OData (`ZOSKA_CERT_VERIFY_SRV`), Cervantes
  `csv.cervantes.es` (ASP.NET ViewState POST), SIELE (JSF portlet), telc,
  TestDaF/g.a.s.t., FEI TCF, CILS (unistrasi), CELU, and the institutional
  portals listed above.
- Add per-issuer `verification_portal_url` on `catalog.Entity` so review can
  offer "consult at issuer" for portal-only/manual channels.
- Capture issuer-side identifiers needed by those portals during extraction
  (candidate number, date of birth when printed, appointment/registration
  IDs) into verification evidence.
- Strengthen source-document comparison so review shows exactly which fields
  were confirmed by the source, which mismatched, and flags suspected
  manipulation — generalizing the UV `pdf_text` comparison to JSON/HTML
  source responses.
- Handle "candidate did not share result" (PTE/OET/Cambridge shared-results)
  as an honest `not_shared` outcome, never a verification failure.
- Mark verification status and source-verification discrepancies directly in
  the documents list so verified certificates and mismatches are visible
  without opening each document.

## Capabilities

### New Capabilities

- `issuer-verification-registry`: data-driven catalog of issuer verification
  channels — public and institution-authenticated — including credential
  references, request templates, success criteria, and per-field comparison
  rules; plus the issuer consultation link surfaced in review.

### Modified Capabilities

- `certificate-source-verification`: automated verification SHALL cover
  configured public and institution-authenticated issuers; outcomes must
  report per-field comparison detail; manipulation suspicion routes to review.
- `certificate-extraction`: SHALL extract issuer verification identifiers
  required by configured verifiers when printed on the document.
- `review-experience`: SHALL surface per-row source-verification status and
  source-comparison discrepancies in the documents list.

## Impact

- `documents/services/verifiers.py` — registry resolution, new verifier
  implementations, POST/session support, comparison generalization.
- `documents/models.py` — `VerifierConfig` auth/params fields; possibly new
  credential-reference model or secret indirection.
- `catalog/models.py` + seed — `Entity.verification_portal_url`, new
  `VerifierConfig` seed rows for researched issuers.
- `documents/services/extraction.py` + `field_aliases.py` — new identifier
  fields.
- `documents/templates/` + `review.py`/`review_display.py` — per-field
  verification detail and issuer portal link in review UI.
- `tests/` — verifier unit tests, config validation, extraction tests.
- Dependencies: `httpx` already present; possibly a session-capable client
  (same lib). No new heavy deps expected.
