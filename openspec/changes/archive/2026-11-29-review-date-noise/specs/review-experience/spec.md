# Spec Delta

## ADDED Requirements

### Requirement: Unclear-date reason is presented distinctly from ambiguous dates

The review screen SHALL present the `unclear_date` reason with its own
human label and explanation indicating the printed date text appears
corrupted or incomplete (for example by OCR), distinct from the
`ambiguous_date` explanation about unresolved day/month ordering.

#### Scenario: Unclear date explains corruption

- **WHEN** a certificate carries the `unclear_date` reason
- **THEN** the review screen shows a label and explanation describing
  unreadable or incomplete date text
- **AND** it does not reuse the ambiguous-date explanation

#### Scenario: Both date reasons can coexist legibly

- **WHEN** a certificate carries both `unclear_date` and `ambiguous_date`
- **THEN** each reason is shown once with its own label and explanation
