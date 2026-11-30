## MODIFIED Requirements

### Requirement: Manage entity metadata and aliases

Reviewers SHALL be able to edit an entity's `date_order` and `is_active`
flag and add new aliases from the entity detail page. Alias additions SHALL
be idempotent: re-adding an existing normalized alias SHALL NOT create a
duplicate. An alias whose normalized form already belongs to another entity
SHALL be refused with a message naming that entity; reassigning it SHALL
NOT be possible from this page.

#### Scenario: Add an alias variant
- **WHEN** a reviewer submits a new alias spelling for the entity
- **THEN** an `EntityAlias` is created pointing to that entity
- **AND** the alias list on the page reflects it

#### Scenario: Duplicate alias is harmless
- **WHEN** a reviewer submits an alias whose normalized form already exists for the same entity
- **THEN** no duplicate row is created
- **AND** the existing assignment is preserved

#### Scenario: Alias owned by another entity is refused
- **WHEN** a reviewer submits an alias whose normalized form belongs to a different entity
- **THEN** no alias is created or reassigned
- **AND** the page shows an error naming the entity that owns the alias
