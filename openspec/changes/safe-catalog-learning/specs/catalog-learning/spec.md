## MODIFIED Requirements

### Requirement: Approval teaches literal-to-catalog aliases
When a reviewer approves a certificate whose literal values were resolved or manually assigned to catalog entries, the system SHALL record the printed literal as an alias of the resolved catalog entry when no alias already covers it, so future documents printing the same or equivalent text resolve without review. Validation without approval SHALL NOT teach.

#### Scenario: Approved variant becomes an alias
- **WHEN** a certificate is approved and its printed entity literal differs from the canonical entity name but was resolved to that entity
- **THEN** an alias linking the printed literal to the entity exists in the catalog
- **AND** a later certificate printing the same literal resolves to that entity automatically

#### Scenario: Learning is idempotent
- **WHEN** the same certificate is approved again or reprocessed and re-approved
- **THEN** no duplicate alias, entity, exam, or rule is created

#### Scenario: Manual assignment of unknown literal
- **WHEN** a reviewer assigns a catalog entity or exam to a certificate whose literal did not previously resolve
- **THEN** on approval the literal is registered as an alias of the assigned catalog entry

#### Scenario: Validation does not teach
- **WHEN** a reviewer validates a certificate without approving it
- **THEN** no alias, catalog entry, equivalence, CEFR rule candidate, or format anchor is created from it
- **AND** learning runs when the certificate is later approved

### Requirement: Approval creates missing catalog entries
When a reviewer supplies catalog values that do not exist for an unknown literal, the system SHALL create the minimal catalog entries needed (entity and/or exam scoped to the resolved entity and language) so the assignment is reusable, and SHALL link the approved certificate to the exam it created or matched.

#### Scenario: New issuer enters the catalog
- **WHEN** a reviewer approves a certificate for an issuer absent from the catalog and selects or creates its entity
- **THEN** the entity exists in the catalog and the printed literal resolves to it on subsequent documents

#### Scenario: Learned exam is linked to its certificate
- **WHEN** approval creates an exam from the certificate's unresolved exam literal
- **THEN** the certificate references the new exam
- **AND** equivalence and CEFR learning for that approval use the new exam

#### Scenario: Same-name active exam is reused
- **WHEN** the entity already has an active exam whose name matches the literal case-insensitively
- **THEN** no exam is created and the certificate is linked to the existing exam

#### Scenario: Inactive same-name exam is a conflict
- **WHEN** the entity has an inactive exam whose name matches the literal case-insensitively
- **THEN** no exam is created, linked, or reactivated
- **AND** the learning outcome lists the conflict for manual resolution
- **AND** the other learning steps of that approval still run

### Requirement: Approval derives equivalence and CEFR rules with attribution
When an approved certificate carries a manually set equivalence or CEFR level that no active rule produces, the system SHALL record a rule tied to the approving actor and the source certificate. A learned equivalence SHALL be active only when its exam has no equivalence rules; otherwise it SHALL be an inactive candidate. Learning SHALL NOT create an active rule that overlaps or broadens an existing rule.

#### Scenario: Manual equivalence becomes a rule
- **WHEN** a reviewer approves a certificate whose equivalence was set manually and its exam has no equivalence rules
- **THEN** an active equivalence rule is recorded for that exam reflecting the approved value
- **AND** the rule's provenance references the approving actor and the source certificate

#### Scenario: Derived equivalence does not teach
- **WHEN** a certificate is approved with an equivalence that was resolved automatically rather than set manually
- **THEN** no equivalence rule is created from it

#### Scenario: Conflicting manual equivalence becomes an inactive candidate
- **WHEN** a reviewer approves a certificate whose manual equivalence differs from what the exam's existing active rules produce
- **THEN** an inactive equivalence candidate is recorded with provenance
- **AND** the learning outcome lists the conflict with the existing and the approved level
- **AND** classification of other certificates of that exam is unchanged

#### Scenario: Out-of-band score does not create a catch-all
- **WHEN** the exam has only score-banded rules and an approved certificate with a score outside every band carries a manual equivalence
- **THEN** no active unbanded rule is created
- **AND** an inactive candidate is recorded for review

#### Scenario: Matching manual value adds nothing
- **WHEN** the manual equivalence equals what the exam's active rules already produce for the certificate
- **THEN** no rule or candidate is created

#### Scenario: CEFR correction becomes a conversion rule
- **WHEN** a reviewer approves a certificate whose CEFR level was corrected manually and no approved conversion rule produces it
- **THEN** a CEFR conversion rule candidate is recorded with the approving actor as approver and the certificate as reference

#### Scenario: Learned rules do not bypass approval requirements
- **WHEN** a learned CEFR rule is created
- **THEN** it satisfies the same approval-metadata requirements as any other active conversion rule
- **AND** its provenance identifies it as review-derived

### Requirement: Learning never overrides human catalog decisions
Catalog learning SHALL only add entries, aliases, and inactive candidates; it SHALL NOT modify, deactivate, reactivate, or reassign existing catalog entries, aliases, equivalences, or rules. The only removal learning MAY perform is retracting rows it created itself, as defined by the retraction requirement.

#### Scenario: Conflicting alias already exists
- **WHEN** a literal to be learned already maps to a different catalog entry
- **THEN** the system does not create a conflicting alias
- **AND** the discrepancy is left for manual resolution

#### Scenario: Deactivated catalog entry stays deactivated
- **WHEN** learning would need an exam or rule that a human deactivated
- **THEN** the entry remains inactive
- **AND** the situation is reported as a conflict

### Requirement: Rejected certificates do not teach
Certificates that are rejected, or that are not approved, SHALL NOT contribute aliases, catalog entries, equivalences, CEFR rule candidates, or format-profile anchors. When an approved certificate is later rejected or reprocessed, what it taught SHALL be retracted as defined by the retraction requirement.

#### Scenario: Rejection leaves catalog untouched
- **WHEN** a certificate is rejected after manual review without having been approved
- **THEN** no alias, catalog entry, equivalence, CEFR rule, or format anchor is created from it

#### Scenario: Pending certificate does not teach
- **WHEN** a certificate sits in pending review or validated without approval
- **THEN** catalog learning does not run for it

#### Scenario: Rejection after approval withdraws its teaching
- **WHEN** an approved certificate is later rejected
- **THEN** its retractable learned entries are removed
- **AND** its format anchors no longer contribute to any format profile

### Requirement: Learning alias conflicts are explicit outcomes

When a literal, exam, or equivalence to be learned conflicts with an existing
catalog entry, the system SHALL record the conflict in the learning outcome
(which is stored with the review event) with its kind and both targets
rather than skipping it silently, and SHALL NOT create the conflicting active
entry.

#### Scenario: Conflicting alias is reported

- **WHEN** approval learns a literal that already aliases a different
  catalog entry
- **THEN** the learning outcome lists the conflict with both targets
- **AND** no alias is created or reassigned

#### Scenario: Equivalence conflict is reported

- **WHEN** approval learns a manual equivalence that differs from the
  exam's active rules
- **THEN** the learning outcome lists an equivalence conflict with the
  existing and the approved level

#### Scenario: Conflicts are visible to reviewers

- **WHEN** a reviewer opens the detail of a certificate whose approval
  recorded conflicts
- **THEN** each conflict is shown with its kind, the existing entry, and
  the approved target

## ADDED Requirements

### Requirement: Learned catalog rows carry provenance

Every alias, exam, equivalence, or CEFR rule candidate created by learning SHALL be recorded with the certificate and actor that taught it. When a later approval would teach an already learned row, the system SHALL record that certificate as corroborating the row instead of creating a duplicate.

#### Scenario: Provenance of a learned alias

- **WHEN** approval creates an alias from a certificate
- **THEN** the system records the certificate, the approving actor, and the alias as created by learning

#### Scenario: Corroboration by a second certificate

- **WHEN** a second certificate is approved that would teach the same alias
- **THEN** no duplicate alias is created
- **AND** the second certificate is recorded as corroborating the alias

### Requirement: Withdrawn approvals retract unshared learning

When an approved certificate is rejected or reprocessed, the system SHALL remove each catalog row that certificate's learning created, unless another non-withdrawn certificate also taught or corroborated it, a human modified or activated it after creation, or other records still reference it. Kept rows SHALL be reported. Retraction SHALL never block the rejection or reprocess.

#### Scenario: Unshared learned alias is removed

- **WHEN** an approved certificate that alone taught an alias is rejected
- **THEN** the alias is removed
- **AND** the rejection's history lists the retracted alias

#### Scenario: Corroborated row is kept

- **WHEN** an approved certificate is rejected but another approved certificate corroborated the same learned alias
- **THEN** the alias is kept

#### Scenario: Human-curated row is kept

- **WHEN** a learned rule was activated or edited by a reviewer before the teaching certificate is rejected
- **THEN** the rule is kept unchanged
- **AND** the retraction outcome reports it as kept because a human modified it

#### Scenario: Referenced exam is kept

- **WHEN** a learned exam is referenced by another certificate when its teaching certificate is rejected
- **THEN** the exam is kept and reported

### Requirement: Learning steps fail independently and visibly

Each learning step (exam, aliases, equivalence, CEFR candidate, format profile) SHALL succeed or fail on its own: a failing step SHALL NOT undo the others. Each failure SHALL be logged at error level with its traceback and recorded in the learning outcome with the failing step, and the review detail SHALL show it. Learning failures SHALL NOT block the approval.

#### Scenario: Exam step failure keeps alias learning

- **WHEN** the exam step fails during an approval
- **THEN** alias learning and the format-profile update of that approval are still applied
- **AND** the learning outcome names the exam step as failed

#### Scenario: Failure is visible to reviewers

- **WHEN** a reviewer opens a certificate whose learning recorded a failed step
- **THEN** the detail shows which learning step failed
