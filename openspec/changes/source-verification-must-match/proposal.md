# Proposal

## Why

"Verified at source" currently means "the issuer's endpoint answered something
that looked positive": any `%PDF-` response, a substring like "es válido"
(which also matches "no es válido"), or a portal that echoes the queried code
is enough, and a certificate stays `verified_at_source` even when the document
returned by the issuer names a different student. The badge therefore cannot
be trusted, it doubles learning weight, and it raises the veracity score of
manipulated certificates. The verifier layer also fetches through unchecked
redirects, accepts private/IP hosts, and lets reviewers redirect
admin-configured credentials to arbitrary hosts.

## What Changes

- **BREAKING** `verified_at_source` SHALL mean: the issuer responded positively
  AND the data it returned matches the uploaded certificate on the required
  fields — `student_name` (always required) and certificate code (required
  where the source exposes it). Names are compared with normalization
  (accents, case, punctuation, token order, "SURNAME, Name").
- New verification statuses: `code_confirmed` (the source confirmed the code
  but returned no comparable student name; not counted as verified) and
  `source_mismatch` (the source returned data that contradicts a required
  field; negative evidence).
- Other compared fields (exam, level/CEFR, score, issue/exam/result date) are
  shown as non-blocking warnings and never decide the verdict.
- Response evaluation is hardened: non-2xx responses never succeed, negative
  markers are evaluated before positive markers, a PDF alone is not a
  confirmation, `outcome_map` can only downgrade, JSON success requires an
  explicit value, and built-in verifiers (UV, Goethe, Cervantes, SIELE, CELU,
  CILS, telc) feed the same comparison-based verdict.
- Verifier routing is tied to the classified issuing entity, not only to the
  host printed on the document; no "first config wins" fallback.
- Request safety: no automatic redirects (each hop re-checked against the
  entry's host and never carrying credentials off-host), HTTPS only, IP
  literals and non-public resolved addresses rejected, response size bounded
  while streaming, codes URL-encoded and validated, reviewer regexes
  bounded, credential env-var names restricted to a `VERIFIER_` namespace,
  and destination fields of credentialed entries editable only by admins.
- Stale state is removed: each completed check replaces the automatic verdict
  and comparison (a positive verdict is downgraded when a re-check no longer
  supports it; negative evidence is not erased by an inconclusive re-check),
  "Verify now" never returns a server error, and every automatic or
  on-demand check writes an audit event.
- Review and list show the new statuses, warnings, and human labels for all
  verification review reasons; veracity treats `source_mismatch` as negative
  evidence; only `verified_at_source` and `manually_confirmed` count as
  verified for learning weight.
- Existing certificates marked `verified_at_source` are re-evaluated offline
  from their stored comparison and reclassified, with an audit event.

## Capabilities

### New Capabilities

### Modified Capabilities

- `certificate-source-verification`: status lifecycle gains `code_confirmed`
  and `source_mismatch`; verified requires required-field match; comparison
  rules (required vs warning fields, name normalization); re-check
  replacement/downgrade; audit of automatic checks; veracity treatment of
  mismatch; migration of existing verdicts.
- `issuer-verification-registry`: positive-response rules (HTTP status,
  negative-first markers, PDF is not confirmation), routing bound to the
  classified entity, and hardened request safety (redirects, IP/private
  hosts, credential scoping and edit rights, bounded parsing).
- `review-experience`: verification panel and list show the new statuses,
  field warnings, and labels for every verification review reason;
  "Verify now" reports outcomes without errors.

## Impact

- `documents/services/verifiers.py` (verdict pipeline, comparison, request
  layer, built-in verifiers, routing), new `documents/services/source_match.py`
  (pure normalization/comparison).
- `documents/models.py` (`VerificationStatus`, `VerifierConfig.clean`,
  `VerifierConfig.issuers`), schema + data migration.
- `documents/views/review.py` (`review_verify_now`),
  `documents/views/catalog_admin.py` (edit rights),
  `documents/review_display.py`, `documents/filters.py`,
  `documents/templates/documents/detail.html`, `list.html`,
  `static/core/app.css`.
- `documents/services/veracity.py`, `documents/services/format_profile.py`.
- `catalog/management/commands/seed_catalog.py` (seeded verifier entries
  validated and bound to issuers).
- Tests: `documents/tests/test_verifier_config.py` (mismatch tests inverted),
  `documents/tests/test_verification.py`, new verdict/safety tests.
- Deploy: configured credential env vars must be renamed to the `VERIFIER_`
  prefix; overlaps with the parallel `harden-platform-security` change only
  in the verifier request layer (this change owns it).
