# document-ingestion Specification Delta

## Requirements

### Requirement: Inbox intake resilience and failure recovery

The watched inbox folder processor SHALL support operational recovery for failed ingestions, enforce size limits before buffering payloads into memory, and provide administrative retry capabilities.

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
