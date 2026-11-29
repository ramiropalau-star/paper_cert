# Proposal

## Why

`ambiguous_date` fires on almost every certificate: birthdates, legal boilerplate dates, and OCR-corrupted dates all collapse into a single review reason, so reviewers must manually clear noise even when the dates that matter (issue, exam, result) resolved cleanly. Real example: a DSD II certificate with a perfect `issue_date` was pushed to review solely because HRK/KMK resolution dates printed in the legal footer have role `unknown`.

## What Changes

- Unknown-role date candidates that parse successfully SHALL NOT escalate to review when the certificate's key dates (issue/exam/result) already resolved; they remain stored as `detected_date` evidence.
- Unknown-role candidates SHALL still escalate when they are the only date evidence or when key dates are missing, preserving the conservative behavior where it matters.
- Unparseable date-like text (OCR corruption, e.g. `"19 94"`) SHALL be distinguished from ordering ambiguity: a separate review reason (e.g. `unclear_date`) so reviewers know the text is broken rather than merely ambiguous.
- Day/month ordering ambiguity keeps the existing `ambiguous_date` reason and entity `date_order` resolution path.

## Capabilities

### New Capabilities

### Modified Capabilities

- `certificate-extraction`: date-candidate role handling and review-reason escalation rules change (unknown-role gating, unparseable vs ambiguous split).
- `certificate-classification`: date review-reason escalation becomes proportional to unresolved key dates.
- `review-experience`: review reason taxonomy gains/clarifies the unparseable-date reason so the review UI can present it distinctly.

## Impact

- `documents/services/classification.py` (`apply_dates`, reason aggregation)
- `documents/services/extraction.py` / `candidates.py` (date role harvest, possibly a `birth` role or context signal)
- Review reason code registries (`documents/services/review_reasons.py`, labels)
- Tests covering date escalation; spec deltas for `certificate-extraction` and `review-experience`
