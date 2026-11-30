## MODIFIED Requirements

### Requirement: Inbox intake resilience and failure recovery

The watched inbox folder processor SHALL support operational recovery for failed ingestions, enforce size limits before buffering payloads into memory, and provide administrative retry capabilities. When a file's size or modification time differs from its recorded signature, the attempt count SHALL restart so the changed file receives the full attempt budget.

#### Scenario: Admin resets attempts on failed inbox files
- **WHEN** an admin selects failed inbox ingestion records in Django Admin and triggers the retry action
- **THEN** their `attempts` count is reset to 0
- **AND** the watcher processes them again on its next scan cycle

#### Scenario: CLI command resets failed files
- **WHEN** an operator runs `manage.py retry_inbox`
- **THEN** matching failed `InboxIngest` records have their attempts reset to 0
- **AND** the command reports the count of reset records

#### Scenario: Oversized inbox file is rejected without full memory buffering
- **WHEN** a file in the inbox exceeds `request_max_bytes`
- **THEN** it is marked failed with error `file_too_large` without loading the entire payload into RAM

#### Scenario: Replaced file gets a fresh attempt budget
- **GIVEN** an inbox file whose record has exhausted its attempts
- **WHEN** the file is replaced so its size or modification time changes, and the new version is processed
- **THEN** the record's attempt count is 1 after that processing
- **AND** a failure of the new version is retried until the configured maximum is reached again

## ADDED Requirements

### Requirement: Inbox watcher health reflects successful scans

The inbox watcher's health status SHALL be derived from the time of its last successfully completed scan, not from process existence. The watcher SHALL report unhealthy when no scan has completed successfully within a bounded multiple of the poll interval, and SHALL exit with a non-zero status after a configurable number of consecutive failed scans.

#### Scenario: Repeated scan failures mark the watcher unhealthy
- **WHEN** every inbox scan raises an error for longer than the health window
- **THEN** the watcher's container healthcheck reports unhealthy
- **AND** the operator health view identifies the watcher as unhealthy

#### Scenario: Watcher exits after consecutive failures
- **WHEN** the number of consecutive failed scans reaches the configured limit
- **THEN** the watcher process exits with a non-zero status and logs the last error

#### Scenario: Healthy watcher stays healthy while idle
- **WHEN** scans complete without error and the inbox is empty
- **THEN** the watcher reports healthy

### Requirement: Inbox roots are verified at watcher startup

At startup the inbox watcher SHALL verify that the primary inbox root exists and is readable and traversable by the service user, and SHALL exit with a non-zero status and an actionable message (path, user id, permissions) when it is not. The deployment SHALL create the host inbox folder with permissions that let the service user read it.

#### Scenario: Unreadable primary inbox
- **WHEN** the watcher starts and cannot list the primary inbox root
- **THEN** it logs the path, its own user id, and the directory's owner and mode
- **AND** it exits with a non-zero status

#### Scenario: Deploy prepares the inbox
- **WHEN** `deploy.sh` creates or finds the host inbox folder
- **THEN** the folder is readable and traversable by the container's service user
