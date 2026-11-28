# issuer-verification-registry Specification

## Purpose

Maintain a data-driven registry of issuer verification channels — public
endpoints and institution-authenticated portals — so certificates can be
checked against their issuing source automatically wherever a programmatic
contract exists, and reviewers get a direct consultation link where it does
not.

## ADDED Requirements

### Requirement: Registry entries are configured per issuer as data

Each verification channel SHALL be represented as a per-issuer registry entry
storing: issuing entity, host(s), request definition (method, URL template,
parameters/body), success criteria, optional source-document parser, and
optional credential reference. Entries SHALL be editable by authorized
reviewers without code changes and SHALL be rejected when invalid (bad host,
bad template, uncompilable pattern).

#### Scenario: New public issuer added without deployment

- **WHEN** an authorized reviewer adds a registry entry for an issuer whose
  public verification endpoint is known
- **THEN** certificates from that issuer use the configured channel
- **AND** no deployment or code change is required

#### Scenario: Entry scoped to one entity wins over global

- **WHEN** both a global and an entity-scoped entry match a certificate's
  verification host
- **THEN** the entity-scoped entry is used

### Requirement: Public verification channels verify automatically

Entries backed by a public endpoint (no credentials) SHALL be attempted
automatically when a certificate carries matching verification artifacts.
Success SHALL be decided only by the configured success criteria; any other
outcome SHALL be recorded honestly and SHALL NOT verify the certificate.

#### Scenario: Public endpoint confirms the code

- **WHEN** a configured public channel returns a response meeting its
  success criteria for the certificate's code/identifiers
- **THEN** the certificate status becomes `verified_at_source` with evidence

#### Scenario: Public endpoint rejects or is unreachable

- **WHEN** the endpoint returns a negative response, times out, or errors
- **THEN** the outcome is recorded and status stays `self_reported`

### Requirement: Institution-authenticated channels use referenced credentials

Entries for portals that require an institutional account SHALL declare an
authentication method and reference credentials by secret name (environment
variable or secret-store key). Secret values SHALL NOT be stored in the
database, SHALL NOT appear in evidence, logs, or review output, and SHALL be
injectable per environment.

#### Scenario: Authenticated query succeeds

- **WHEN** an entry references valid institutional credentials and the
  portal confirms the candidate's result
- **THEN** the certificate is verified with evidence identifying the channel

#### Scenario: Missing or rejected credentials do not verify

- **WHEN** referenced credentials are absent, expired, or rejected by the
  portal
- **THEN** the outcome is recorded as an auth failure and the certificate
  is not verified
- **AND** no secret material is written to evidence

### Requirement: Candidate-consent outcomes are distinct from failures

Channels where the candidate must share results with the institution
(e.g. score-report portals) SHALL report `not_shared` (or equivalent) as a
distinct outcome when the portal shows no shared result for the candidate.
`not_shared` SHALL NOT be treated as a verification failure, SHALL NOT mark
the certificate invalid, and SHALL be visible to reviewers as "awaiting
candidate share" rather than an error.

#### Scenario: Candidate has not shared the result

- **WHEN** an authenticated query finds no result shared with this
  institution
- **THEN** the outcome is recorded as not-shared
- **AND** review can distinguish this from a rejected or fake certificate

### Requirement: Issuer consultation links are surfaced for manual checks

Each entity SHALL be able to carry one or more issuer verification/consultation
URLs (e.g. the portal where a human can check a code). When a certificate has
no automated channel or automated verification is unavailable, review SHALL
offer the issuer consultation link alongside the manual-confirm action.

#### Scenario: Portal-only issuer shows consultation link

- **WHEN** a certificate's issuer has a configured consultation URL but no
  automated verifier
- **THEN** review displays a link to the issuer's verification page next to
  the verification artifacts

### Requirement: Verification requests are bounded and safe

All automated verification SHALL use allowlisted hosts from registry entries
(never arbitrary URLs from documents), bounded timeouts, bounded response
sizes, and SHALL NOT follow credentials to hosts outside the configured
entry. Redirects to non-allowlisted hosts SHALL be rejected.

#### Scenario: Document-supplied URL is not fetched blindly

- **WHEN** a certificate's verification URL points to a host with no registry
  entry
- **THEN** no request is made and no verification is attempted
