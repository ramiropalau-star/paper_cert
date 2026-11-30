## MODIFIED Requirements

### Requirement: Administrative services are not published by default

The default Compose configuration SHALL publish only the application entry point on a host-reachable address. The n8n UI SHALL be published on the host loopback interface only, unless the operator sets `N8N_BIND_ADDR` to opt into wider exposure. Paperless-ngx, Ollama, PostgreSQL, and the OCR service SHALL remain reachable only inside the Docker network unless an operator explicitly opts into a documented exposure.

#### Scenario: Default stack keeps Paperless internal
- **WHEN** the stack starts with the default Compose file
- **THEN** Paperless port 9090 is not reachable from the host
- **AND** the application can still reach Paperless over the Docker network

#### Scenario: n8n UI defaults to loopback
- **WHEN** the stack starts with the default Compose file and `N8N_BIND_ADDR` is unset
- **THEN** the n8n UI is reachable at `127.0.0.1:5678` on the host
- **AND** it is not reachable from other hosts

#### Scenario: n8n UI exposure is opt-in
- **WHEN** an operator sets `N8N_BIND_ADDR` to a non-loopback address
- **THEN** the n8n UI is published on that address
- **AND** the operations documentation records it as a security-relevant decision

#### Scenario: Extra exposure is explicit and documented
- **WHEN** an operator publishes an additional service port
- **THEN** the change is explicit in configuration
- **AND** the operations documentation records it as a security-relevant decision
