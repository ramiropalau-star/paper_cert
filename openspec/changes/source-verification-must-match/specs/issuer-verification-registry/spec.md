# Spec Delta

## MODIFIED Requirements

### Requirement: Registry entries are configured per issuer as data

Each verification channel SHALL be represented as a per-issuer registry entry
storing: issuing entity or bound issuers, host(s), request definition
(method, URL template, parameters/body), success criteria, optional
source-document parser, and optional credential reference. Entries SHALL be
editable by authorized reviewers without code changes and SHALL be rejected
when invalid (bad host, bad template, uncompilable pattern).

#### Scenario: New public issuer added without deployment

- **WHEN** an authorized reviewer adds a registry entry for an issuer whose
  public verification endpoint is known
- **THEN** certificates from that issuer use the configured channel
- **AND** no deployment or code change is required

#### Scenario: Entry scoped to one entity wins over global

- **WHEN** both a global entry bound to the certificate's entity and an
  entity-scoped entry for that entity match the verification host
- **THEN** the entity-scoped entry is used

#### Scenario: Entry scoped to another entity is never used

- **WHEN** the only entry matching the verification host is scoped to a
  different entity than the certificate's classified entity
- **THEN** no request is made and the outcome is recorded as an issuer/host
  mismatch

### Requirement: Public verification channels verify automatically

Entries backed by a public endpoint (no credentials) SHALL be attempted
automatically when a certificate carries matching verification artifacts.
A positive response SHALL be decided only by the configured success
criteria evaluated conservatively, and the verified verdict additionally
requires matching source data; any other outcome SHALL be recorded honestly
and SHALL NOT verify the certificate.

#### Scenario: Public endpoint confirms the code

- **WHEN** a configured public channel returns a response meeting its
  success criteria for the certificate's code/identifiers and the returned
  data matches the certificate's required fields
- **THEN** the certificate status becomes `verified_at_source` with evidence

#### Scenario: Public endpoint rejects or is unreachable

- **WHEN** the endpoint returns a negative response, times out, or errors
- **THEN** the outcome is recorded and the certificate is not verified

### Requirement: Verification requests are bounded and safe

All automated verification SHALL use allowlisted hosts from registry entries
(never arbitrary URLs from documents), HTTPS, bounded timeouts, and response
sizes bounded while downloading. Redirects SHALL be followed only to the
entry's allowlisted host, credentials SHALL never be sent to another host,
and hosts that are IP literals or resolve to non-public addresses SHALL be
rejected.

#### Scenario: Document-supplied URL is not fetched blindly

- **WHEN** a certificate's verification URL points to a host with no registry
  entry
- **THEN** no request is made and no verification is attempted

#### Scenario: Redirect off the allowlist is blocked

- **WHEN** an allowlisted endpoint redirects to a different host
- **THEN** the redirect is not followed and the outcome is recorded as
  blocked without verifying

#### Scenario: Internal address is refused

- **WHEN** an entry's host is an IP literal or resolves to a private,
  loopback, or link-local address
- **THEN** the entry is rejected on save or the request is refused at run
  time

#### Scenario: Oversized response is aborted

- **WHEN** a source response exceeds the configured size limit
- **THEN** the download stops and the outcome is recorded as too large

## ADDED Requirements

### Requirement: Source responses are evaluated conservatively

A response SHALL count as positive only when its HTTP status is 2xx, no negative marker (built-in or configured) is present, and a configured success criterion matches as a whole word or explicit JSON value. A returned PDF alone SHALL NOT confirm; outcome mappings SHALL only downgrade.

#### Scenario: Negated success text is rejected

- **WHEN** the source page says "El documento no es válido"
- **THEN** the outcome is rejected even though "es válido" appears in the text

#### Scenario: Error status is not success

- **WHEN** the source returns HTTP 500 with a page containing a success marker
- **THEN** the outcome is an HTTP error and the certificate is not verified

#### Scenario: PDF without matching data is not verified

- **WHEN** the source returns a PDF whose text exposes no comparable student name
- **THEN** the certificate becomes `code_confirmed`, not `verified_at_source`

#### Scenario: JSON false string is not success

- **WHEN** a JSON success path resolves to the string "false"
- **THEN** the response is not positive

### Requirement: Verification routing follows the classified issuer

An automated check SHALL run only when the printed verification host is bound to the certificate's classified entity, through an entity-scoped entry, a global entry listing that entity as an issuer, or the entity's consultation URL host. Certificates without a classified entity SHALL NOT be auto-checked.

#### Scenario: Foreign portal printed on a certificate

- **WHEN** a certificate classified as one issuer prints a verification URL of another issuer's portal
- **THEN** no request is made and the certificate is routed to review with a host-mismatch reason

#### Scenario: Unclassified entity is not auto-checked

- **WHEN** a certificate has a verification URL but no classified entity
- **THEN** no automated request is made

### Requirement: Credential references are scoped and protected

Credential references SHALL name only environment variables in a dedicated verifier namespace. For entries that reference credentials, only administrators SHALL change destination fields (host, URL template, method, parameters, body, entity, issuers); reviewers SHALL be rejected.

#### Scenario: Application secret cannot be referenced

- **WHEN** an entry's credential reference names an application secret outside the verifier namespace
- **THEN** the entry is rejected with a clear error

#### Scenario: Reviewer cannot repoint a credentialed entry

- **WHEN** a reviewer changes the host or URL template of an entry that references credentials
- **THEN** the change is rejected and the entry is unchanged

### Requirement: Configured inputs are validated before use

Verification codes SHALL be URL-encoded when rendered into requests and, when the entry defines a code pattern, SHALL fully match it before any request. Configured regular expressions SHALL be length-limited and reject nested quantifiers, and SHALL run only on size-bounded text. Seeded entries SHALL pass the same validation.

#### Scenario: Code with reserved characters

- **WHEN** a code contains characters such as "&" or "/"
- **THEN** it is encoded in the request and cannot inject extra parameters or path segments

#### Scenario: Catastrophic pattern is rejected

- **WHEN** a reviewer saves a field pattern with a nested quantifier such as "(a+)+"
- **THEN** the entry is rejected with a clear error
