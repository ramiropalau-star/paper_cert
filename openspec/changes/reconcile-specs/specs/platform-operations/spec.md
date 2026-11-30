## MODIFIED Requirements

### Requirement: Internal services are not publicly exposed by default
The default Compose configuration SHALL publish only the ports required for users to reach the application. The n8n UI SHALL bind to the host loopback interface by default and SHALL become reachable from other hosts only when the operator sets `N8N_BIND_ADDR`. The full exposure policy is owned by platform-security ("Administrative services are not published by default").

#### Scenario: Administrative interfaces remain internal
- **WHEN** the stack is started with the default configuration
- **THEN** administrative interfaces, databases, Ollama, and internal services are not reachable from outside the host
- **AND** only the application entry point is published on a non-loopback address

#### Scenario: n8n UI is loopback-only by default
- **WHEN** the stack is started without `N8N_BIND_ADDR` set
- **THEN** the n8n UI port is bound to `127.0.0.1` only
- **AND** it is not reachable from other hosts

#### Scenario: Exposure requires explicit configuration
- **WHEN** an operator publishes an additional service port or sets `N8N_BIND_ADDR` to a non-loopback address
- **THEN** that change is explicit in configuration and documented as a security-relevant decision

## REMOVED Requirements

### Requirement: Bounded retries and safe error logging
**Reason**: Duplicates pipeline-reliability, which owns bounded retry budgets ("Stuck documents are recovered within a bounded budget", "Transient Paperless failures retry with backoff", "Invalid extraction output is repaired with feedback") and safe failure logging ("Failures are observable without leaking content") with more precise, testable scenarios.
**Migration**: Refer to the pipeline-reliability requirements listed above; no behavior change.

### Requirement: Idempotent pipeline processing
**Reason**: Duplicates pipeline-reliability "Recovery preserves pipeline idempotency", which is extended in this change to cover report rows and stored originals.
**Migration**: Refer to pipeline-reliability "Recovery preserves pipeline idempotency"; no behavior change.
