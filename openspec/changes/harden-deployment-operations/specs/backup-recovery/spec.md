## MODIFIED Requirements

### Requirement: Restore procedure is documented and verified

The project SHALL document the exact steps to restore a backup into the stack, including database restore order and volume restoration, and the procedure SHALL be verified against a real backup. The restore SHALL be provided as a script that restores into empty database storage, stops at the first error with a non-zero exit, and never leaves the database as a mix of pre-restore and restored data.

#### Scenario: Operator follows the restore doc
- **WHEN** an operator restores the most recent backup following the documentation
- **THEN** the application, documents, and reports are available again without manual data fixes

#### Scenario: Restore stops on error
- **WHEN** any database statement or volume extraction fails during restore
- **THEN** the restore script exits with a non-zero status naming the failed step
- **AND** it does not start the full stack

#### Scenario: Restore replaces rather than merges
- **WHEN** a backup is restored onto a host whose database already contains data
- **THEN** after restore the database contains exactly the backed-up data and none of the previous rows

#### Scenario: Corrupted backup is rejected
- **WHEN** a file in the backup set does not match its manifest checksum
- **THEN** the restore script refuses to proceed before modifying any data

#### Scenario: Legacy backup remains restorable
- **WHEN** an operator restores a backup set created before the per-database format
- **THEN** the restore script restores it into empty database storage with stop-on-error semantics

## ADDED Requirements

### Requirement: Backup set is self-describing and includes secrets needed to restore

Each backup set SHALL contain the database roles, one restorable dump per database, the environment file holding the encryption keys needed to read restored service state, and a manifest with checksums. Backup sets SHALL be readable only by the owning user.

#### Scenario: Encryption keys are captured
- **WHEN** a backup completes
- **THEN** the set contains the environment file with the workflow-credential encryption key and application secret key
- **AND** the backup directory and that file are not readable by other users

#### Scenario: Manifest describes the set
- **WHEN** a backup completes
- **THEN** a manifest lists the databases, volumes, code revision, per-table row counts of the application database, and a checksum per file

### Requirement: Restore drill verifies a backup end to end

The project SHALL provide a restore drill that restores a given backup into an isolated stack, without touching the production stack or publishing ports, and verifies that schema, row counts, stored documents, and workflow definitions match the backup manifest.

#### Scenario: Successful drill
- **WHEN** an operator runs the restore drill against a valid backup
- **THEN** the isolated stack starts healthy with no pending migrations
- **AND** application row counts, document-store document count, workflow count, and a sample original's checksum match the manifest
- **AND** the drill exits zero and removes the isolated stack

#### Scenario: Mismatch fails the drill
- **WHEN** any verified quantity differs from the manifest
- **THEN** the drill exits with a non-zero status and reports the difference

#### Scenario: Production is untouched
- **WHEN** the drill runs on a host with the production stack running
- **THEN** production containers, volumes, and published ports are unchanged
