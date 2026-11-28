# platform-security Specification Delta

## Requirements

### Requirement: Network ACL validates client IP integrity

The `AllowedNetworksMiddleware` SHALL evaluate client IP addresses securely against configured network CIDRs and reject forged client headers.

#### Scenario: Forged X-Forwarded-For from untrusted remote address is ignored
- **WHEN** a client outside the allowed network sends a forged `X-Forwarded-For` containing an allowed IP
- **AND** the request connection `REMOTE_ADDR` is not a trusted proxy
- **THEN** the middleware evaluates the actual `REMOTE_ADDR`
- **AND** the request is rejected with HTTP 403

#### Scenario: Valid request from trusted proxy forwards client IP
- **WHEN** a request arrives from a trusted proxy IP with `X-Forwarded-For`
- **THEN** the forwarded client IP is evaluated against `allowed_networks`

#### Scenario: IPv4-mapped IPv6 address matches IPv4 CIDR
- **WHEN** an allowed client connects via dual-stack notation (e.g. `::ffff:192.168.1.10`)
- **THEN** the address is unmapped to IPv4 before CIDR matching
- **AND** the request is granted access
