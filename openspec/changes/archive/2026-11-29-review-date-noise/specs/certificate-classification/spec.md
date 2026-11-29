# Spec Delta

## ADDED Requirements

### Requirement: Date review escalation is proportional to missing key dates

Date evidence SHALL escalate to review only when genuinely unresolved:
ordering ambiguity keeps `ambiguous_date`, unparseable text produces
`unclear_date`, and `unknown`-role candidates that parse escalate only
when no key date resolved.

#### Scenario: Unknown-role dates do not block a complete certificate

- **WHEN** a certificate has a resolved issue date and additional
  `unknown`-role candidates (e.g. birthdates, legal-footer dates) that
  parse successfully
- **THEN** no date-related review reason is added for those candidates
- **AND** they remain stored as detected-date evidence

#### Scenario: Unknown-role dates escalate when nothing resolved

- **WHEN** no issue, exam, or result date resolved and an `unknown`-role
  candidate parsed successfully
- **THEN** the `ambiguous_date` review reason applies so a human assigns
  the date's meaning

#### Scenario: Unparseable text is not called ambiguous

- **WHEN** a date-like candidate cannot be parsed at all (e.g. OCR-broken
  "19 94")
- **THEN** the `unclear_date` review reason applies
- **AND** the `ambiguous_date` reason does not apply for that candidate

#### Scenario: Ordering ambiguity still escalates

- **WHEN** a candidate parses but its day/month order cannot be determined
  and the entity provides no `date_order`
- **THEN** the `ambiguous_date` review reason applies
