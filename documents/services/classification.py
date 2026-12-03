"""Catalog classification: languages, entities, exams, CEFR, and dates.

Matching is exact after Unicode normalization (NFKC, casefold, whitespace
collapse). Literal printed values are always preserved next to the resolved
catalog entries; unknown values stay unresolved and route to review.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from dateutil import parser as date_parser
from django.conf import settings
from django.db import transaction

from catalog.models import (
    CefrConversionRule,
    Entity,
    EntityAlias,
    Equivalence,
    Exam,
    ExamAlias,
    Language,
    LanguageAlias,
)
from catalog.normalization import normalize_catalog_text
from documents.models import Certificate, Document
from documents.services.consistency import (
    record_consistency,
    rerun_with_resolved_profile,
)
from documents.services.format_profile import score_document_format
from documents.services.labels import (
    apply_manual_review_label,
    sync_classification_tags,
)
from documents.services.months import (
    DAY_MONTH_YEAR_RE,
    MONTH_DAY_YEAR_RE,
    MONTH_NAME_RE,
    MONTH_YEAR_RE,
    month_number,
)
from documents.services.paperless import DocumentStore
from documents.services.review_reasons import merge_review_reasons
from documents.services.state import transition_document

UNKNOWN_ENTITY_LABEL = "Entidad pendiente de identificar"

logger = logging.getLogger(__name__)

CLASSIFICATION_REASON_CODES = {
    "missing_essential_fields",
    "unknown_language",
    "unknown_entity",
    "ambiguous_date",
    "unclear_date",
    "low_confidence",
    "multiple_certificates",
    "non_certificate",
    "manual_label_failed",
    "equivalence_not_found",
    "format_mismatch",
    "entity_mismatch",
    "possible_duplicate",
    "cefr_discrepancy",
    "ambiguous_score",
    "stale_extraction",
}

SKIPPED_STATES = {
    Document.ProcessingState.PENDING_REVIEW.value,
    Document.ProcessingState.APPROVED.value,
    Document.ProcessingState.REJECTED.value,
}

RUNNABLE_STATES = {Document.ProcessingState.EXTRACTED.value}

CEFR_TOKEN = re.compile(r"(?<![A-Za-z0-9])[ABC][12](?![A-Za-z0-9])", re.IGNORECASE)
# Boundary-aware score token: a thousands group ("1,234"/"1.234") or a plain
# number with at most two decimals ("7,5"/"7.5"). Digits glued to letters
# ("B2", "C1") and signs are excluded.
SCORE_TOKEN = re.compile(
    r"(?<![A-Za-z0-9.,])\d{1,3}(?:[.,]\d{3})+(?!\d)"
    r"|(?<![A-Za-z0-9.,])\d+(?:[.,]\d{1,2})?(?![A-Za-z0-9])"
)
TOTAL_SCORE_LABEL_RE = re.compile(
    r"(?<![A-Za-z])(?:total|overall|global|puntuaci[oó]n\s+total|gesamt"
    r"|totale|score\s+final)(?![A-Za-z])",
    re.IGNORECASE,
)
NUMERIC_DATE = re.compile(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2}|\d{4})$")
ISO_DATE = re.compile(r"^(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})$")
EMBEDDED_DATE_TOKEN = re.compile(
    r"\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}"
    r"|\d{1,2}[/\-.]\d{1,2}[/\-.](?:\d{2}|\d{4})(?!\d)"
    r"|\d{1,2}(?:st|nd|rd|th)?\s+(?:de\s+)?[A-Za-zÀ-ÿ.]+\s+(?:de\s+)?\d{4}"
    r"|[A-Za-zÀ-ÿ]+\s+\d{1,2},?\s+\d{4}",
    re.IGNORECASE,
)
MONTH_NAME = MONTH_NAME_RE

EXPLICIT_DATE_FORMATS = (
    "%d %B %Y",
    "%d %b %Y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%d de %B de %Y",
    "%d.%m.%Y",
    "%d/%m/%Y",
    "%Y-%m-%d",
)


@dataclass(frozen=True)
class ClassificationResult:
    document: Document
    certificate: Certificate | None
    skipped: bool = False
    refused: bool = False
    error: str = ""
    state: str = ""
    review_reasons: tuple[str, ...] = ()


def _norm(value: str | None) -> str:
    return normalize_catalog_text(value or "")


def resolve_language(literal: str) -> Language | None:
    """Resolve a literal language name through catalog aliases, exact only."""
    normalized = _norm(literal)
    if not normalized:
        return None
    alias = (
        LanguageAlias.objects.filter(language__is_active=True)
        .select_related("language")
        .filter(normalized_alias=normalized)
        .first()
    )
    if alias is not None:
        return alias.language
    for language in Language.objects.filter(is_active=True):
        if _norm(language.name) == normalized or _norm(language.name_es) == normalized:
            return language
    return None


def resolve_entity(literal: str) -> Entity | None:
    """Resolve a literal entity name through catalog aliases, exact only."""
    normalized = _norm(literal)
    if not normalized:
        return None
    alias = (
        EntityAlias.objects.filter(entity__is_active=True)
        .select_related("entity")
        .filter(normalized_alias=normalized)
        .first()
    )
    if alias is not None:
        return alias.entity
    for entity in Entity.objects.filter(is_active=True):
        if _norm(entity.name) == normalized:
            return entity
    return None


def resolve_exam(literal: str, entity: Entity | None, language: Language | None) -> Exam | None:
    """Resolve an exam through catalog aliases, then exact normalized name."""
    normalized = _norm(literal)
    if not normalized:
        return None
    alias = (
        ExamAlias.objects.filter(exam__is_active=True)
        .select_related("exam")
        .filter(normalized_alias=normalized)
        .first()
    )
    if alias is not None:
        exam = alias.exam
        entity_ok = entity is None or exam.entity_id in (None, entity.pk)
        language_ok = language is None or exam.language_id in (None, language.pk)
        if entity_ok and language_ok:
            return exam
    candidates = [
        exam
        for exam in Exam.objects.filter(is_active=True).select_related("entity", "language")
        if _norm(exam.name) == normalized
    ]
    if not candidates:
        return None
    if entity is not None:
        scoped = [exam for exam in candidates if exam.entity_id == entity.pk]
        if scoped:
            candidates = scoped
    if language is not None:
        scoped = [exam for exam in candidates if exam.language_id == language.pk]
        if scoped:
            candidates = scoped
    if len(candidates) == 1:
        return candidates[0]
    return None


# Exam mentions embedded in level text, e.g. "CEFR Level B2(ISE ll)".
# Parenthesized/bracketed fragments are candidates; a fragment only counts
# when it carries an exam qualifier (digit, "level"/"grade"/"module"/"entry")
# or a roman-numeral token, so bare family names like "(ISE)" never override
# the exam literal.
_LEVEL_EXAM_PARENS_RE = re.compile(r"[\(\[\{]([^()\[\]{}]{2,60})[\)\]\}]")
_ROMAN_TOKEN_MAP = {"l": "i", "ll": "ii", "lll": "iii"}
_EXAM_QUALIFIER_RE = re.compile(
    r"\d|\blevel\b|\bgrade\b|\bmodule\b|\bentry\b", re.IGNORECASE
)
_ROMAN_TOKEN_RE = re.compile(
    r"^(?:i{1,3}|iv|vi{1,3}|ix|x|l{1,3})$", re.IGNORECASE
)


def _level_exam_candidates(level_literal: str) -> list[str]:
    """Extract exam-mention candidates from parenthesized level text."""
    candidates: list[str] = []
    for match in _LEVEL_EXAM_PARENS_RE.finditer(level_literal or ""):
        inner = match.group(1).strip()
        tokens = [
            _ROMAN_TOKEN_MAP.get(token.strip(".,;:").casefold(), token)
            for token in inner.split()
        ]
        candidate = " ".join(tokens).strip()
        if not candidate:
            continue
        has_qualifier = bool(_EXAM_QUALIFIER_RE.search(candidate)) or any(
            _ROMAN_TOKEN_RE.match(token.strip(".,;:").casefold()) for token in tokens
        )
        if has_qualifier:
            candidates.append(candidate)
    return candidates


def resolve_exam_from_level(
    level_literal: str, entity: Entity | None, language: Language | None
) -> Exam | None:
    """Resolve an exam explicitly named inside the level text.

    Some issuers embed the exam variant in the level field, e.g.
    "CEFR Level B2(ISE ll)" where "ll" is a roman "II" printed with
    letters. Returns the exam only when every resolvable mention agrees on
    a single catalog entry.
    """
    resolved: list[Exam] = []
    seen: set[str] = set()
    for candidate in _level_exam_candidates(level_literal):
        key = _norm(candidate)
        if key in seen:
            continue
        seen.add(key)
        exam = resolve_exam(candidate, entity, language)
        if exam is not None and exam not in resolved:
            resolved.append(exam)
    if len(resolved) == 1:
        return resolved[0]
    return None


def explicit_cefr(level_literal: str) -> str:
    """Return an explicit CEFR token printed in the level text, if any."""
    match = CEFR_TOKEN.search(_norm(level_literal))
    if match is None:
        return ""
    return match.group(0).upper()


def _score_token_value(raw: str) -> Decimal | None:
    try:
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw):
            return Decimal(raw.replace(",", "").replace(".", ""))
        return Decimal(raw.replace(",", "."))
    except InvalidOperation:
        return None


def parse_score(value: str) -> Decimal | None:
    """Extract the certificate's overall score from a literal string.

    A number following a total-style label ("Total", "Overall", ...) wins;
    otherwise exactly one number token is required.
    """
    text = value or ""
    tokens = list(SCORE_TOKEN.finditer(text))
    if not tokens:
        return None
    label_ends = [match.end() for match in TOTAL_SCORE_LABEL_RE.finditer(text)]
    if label_ends:
        earliest_end = min(label_ends)
        for match in tokens:
            if match.start() >= earliest_end:
                return _score_token_value(match.group(0))
    if len(tokens) == 1:
        return _score_token_value(tokens[0].group(0))
    return None


def score_ambiguous(value: str) -> bool:
    """True when the literal holds several numbers and none resolves."""
    text = value or ""
    if parse_score(text) is not None:
        return False
    return len(list(SCORE_TOKEN.finditer(text))) > 1


def rule_cefr(certificate: Certificate) -> str:
    """Return the CEFR level from a single approved rule matching the score."""
    if certificate.exam_id is None:
        return ""
    score = parse_score(certificate.score_literal)
    if score is None:
        return ""
    levels = list(
        CefrConversionRule.objects.effective()
        .filter(
            exam_id=certificate.exam_id,
            score_min__lte=score,
            score_max__gte=score,
        )
        .values_list("cefr_level", flat=True)
        .distinct()
    )
    return levels[0] if len(levels) == 1 else ""


def _numeric_date(year: int, month: int, day: int) -> date | None:
    if year < 1950 or year > date.today().year + 1:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _parse_numeric_date(text: str) -> tuple[date | None, bool]:
    """Parse d/m/y style dates; flag ambiguous day/month ordering.

    Ambiguous dates are interpreted day-first so they can be stored as
    ``detected_date`` while still triggering review.
    """
    match = NUMERIC_DATE.match(text.strip())
    if match is None:
        return None, False
    first, second, year = (int(part) for part in match.groups())
    if len(match.group(3)) == 2:
        year += 2000 if year < 70 else 1900
    if first > 12:
        return _numeric_date(year, second, first), False
    if second > 12:
        return _numeric_date(year, first, second), False
    if first == second:
        return _numeric_date(year, first, second), False
    return _numeric_date(year, second, first), True


def _parse_iso_date(text: str) -> date | None:
    match = ISO_DATE.match(text.strip())
    if match is None:
        return None
    year, month, day = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _parse_named_month_date(text: str) -> tuple[date | None, bool] | None:
    """Parse dates built on multilingual month names.

    Returns ``(date, False)`` for full dates, ``(None, True)`` for
    month+year-only text (kept as ambiguous evidence), and ``None`` when no
    month-name pattern matches so other parsers can try.
    """
    cleaned = text.strip()
    for regex, day_first in (
        (DAY_MONTH_YEAR_RE, True),
        (MONTH_DAY_YEAR_RE, False),
    ):
        match = regex.search(cleaned)
        if match is None:
            continue
        day_s, month_s, year_s = (
            match.groups() if day_first else (match.group(2), match.group(1), match.group(3))
        )
        month = month_number(month_s)
        if month is None:
            continue
        parsed = _numeric_date(int(year_s), month, int(day_s))
        if parsed is not None:
            return parsed, False
    month_year = MONTH_YEAR_RE.search(cleaned)
    if month_year is not None and month_number(month_year.group(1)) is not None:
        return None, True
    return None


def parse_date_text(text: str) -> tuple[date | None, bool]:
    """Return (date, ambiguous). Ambiguous means day/month cannot be decided."""
    cleaned = (text or "").strip()
    if not cleaned:
        return None, False
    iso = _parse_iso_date(cleaned)
    if iso is not None:
        return iso, False
    numeric, ambiguous = _parse_numeric_date(cleaned)
    if numeric is not None:
        return numeric, ambiguous
    if NUMERIC_DATE.match(cleaned) is not None:
        # Date-shaped but unparseable (bad day/month or implausible year).
        return None, True
    named = _parse_named_month_date(cleaned)
    if named is not None:
        return named
    for fmt in EXPLICIT_DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date(), False
        except ValueError:
            continue
    # dateutil fills missing day/month/year components with today's date,
    # so only trust it when the text carries both a day and a year.
    has_day = re.search(r"\b\d{1,2}(?:st|nd|rd|th)?\b", cleaned)
    has_year = re.search(r"\b\d{4}\b", cleaned)
    if not (has_day and has_year):
        return None, True
    try:
        parsed = date_parser.parse(cleaned, dayfirst=True, fuzzy=False)
    except (ValueError, OverflowError):
        return None, True
    return parsed.date(), False


def _extract_date_substring(text: str) -> str:
    """Find a date-like token inside a labelled candidate (e.g. "Date of
    Issue: 05/12/2020") and return the first one that parses as a date."""
    for match in EMBEDDED_DATE_TOKEN.finditer(text or ""):
        token = match.group(0).strip(" .,;:")
        parsed, _ambiguous = parse_date_text(token)
        if parsed is not None:
            return token
    return ""


def _looks_like_date(text: str) -> bool:
    """Heuristic: the candidate mentions a date even if it cannot be parsed
    (e.g. "SEPTEMBER 2020"). Filters out non-date noise like "Firma-123"."""
    if MONTH_NAME.search(text or ""):
        return True
    return bool(
        re.search(r"\d{1,2}[/\-.]\d{1,2}[/\-.](?:\d{2}|\d{4})", text or "")
    )


def _entity_ordered_date(token: str, certificate: Certificate) -> date | None:
    """Re-parse an ambiguous numeric date using the issuing entity's
    day/month convention (Entity.date_order)."""
    match = NUMERIC_DATE.match(token.strip())
    if match is None:
        return None
    entity = certificate.entity
    if entity is None or entity.date_order not in (
        Entity.DateOrder.DAY_FIRST,
        Entity.DateOrder.MONTH_FIRST,
    ):
        return None
    first, second, year = (int(part) for part in match.groups())
    if len(match.group(3)) == 2:
        year += 2000 if year < 70 else 1900
    dayfirst = entity.date_order == Entity.DateOrder.DAY_FIRST
    if dayfirst:
        return _numeric_date(year, second, first)
    return _numeric_date(year, first, second)


DATE_FIELD_BY_ROLE = {
    "issue": "issue_date",
    "exam": "exam_date",
    "result": "result_date",
    "unknown": "detected_date",
}

DATE_FIELDS = ("issue_date", "exam_date", "result_date", "detected_date")


def apply_dates(certificate: Certificate) -> list[str]:
    """Normalize extracted date candidates into typed date fields.

    Candidates whose role is ``unknown`` or whose day/month order is
    ambiguous are stored as ``detected_date`` (when the value itself is
    known) and always keep their original text in ``date_texts``.
    """
    reasons: list[str] = []
    date_texts = certificate.date_texts or {}
    candidates = date_texts.get("candidates") or []
    originals = dict(date_texts.get("originals") or {})
    manual = set(certificate.manual_fields or [])
    assigned: dict[str, date] = {}
    unclear_date_seen = False
    ordering_ambiguous_seen = False
    unknown_role_seen = False
    for field_name in DATE_FIELDS:
        if field_name not in manual:
            setattr(certificate, field_name, None)

    for candidate in candidates:
        text = str(candidate.get("text") or "").strip()
        if not text:
            continue
        role = str(candidate.get("role") or "unknown")
        field_name = DATE_FIELD_BY_ROLE.get(role, "detected_date")
        token = text
        parsed, ambiguous = parse_date_text(token)
        if parsed is None:
            token = _extract_date_substring(text)
            if token:
                parsed, ambiguous = parse_date_text(token)

        if parsed is None:
            if _looks_like_date(text):
                originals.setdefault("detected_date", text)
                unclear_date_seen = True
            continue

        if ambiguous:
            ordered = _entity_ordered_date(token, certificate)
            if ordered is not None:
                parsed, ambiguous = ordered, False

        if ambiguous:
            ordering_ambiguous_seen = True
        if role == "unknown":
            unknown_role_seen = True
        if ambiguous or role == "unknown":
            field_name = "detected_date"

        if field_name in assigned or field_name in manual:
            continue
        assigned[field_name] = parsed
        originals[field_name] = text

    key_resolved = any(
        field_name in assigned
        for field_name in ("issue_date", "exam_date", "result_date")
    )
    if unclear_date_seen:
        reasons.append("unclear_date")
    if ordering_ambiguous_seen or (unknown_role_seen and not key_resolved):
        reasons.append("ambiguous_date")

    for field_name, value in assigned.items():
        setattr(certificate, field_name, value)
    certificate.date_texts = {**date_texts, "originals": originals}
    return reasons


def apply_cefr(certificate: Certificate) -> None:
    """Assign CEFR from an explicit statement or an approved rule."""
    explicit = explicit_cefr(certificate.level_literal)
    if explicit:
        certificate.cefr_level = explicit
        certificate.cefr_source = Certificate.CefrSource.EXPLICIT
        return
    level = rule_cefr(certificate)
    if level:
        certificate.cefr_level = level
        certificate.cefr_source = Certificate.CefrSource.APPROVED_RULE
        return
    certificate.cefr_level = ""
    certificate.cefr_source = ""


def matching_equivalence(certificate: Certificate, rules: list | None = None) -> Equivalence | None:
    """Return the UV L2 rule that determines the certificate's equivalence.

    Score-banded rules win over unbanded ones; unbanded rules act as a
    fallback. Returns None when no rule applies.
    """
    if certificate.exam_id is None:
        return None
    if rules is None:
        rules = list(Equivalence.objects.filter(exam_id=certificate.exam_id, is_active=True))
    score = parse_score(certificate.score_literal)
    if score is not None:
        for rule in rules:
            low_ok = rule.score_min is None or rule.score_min <= score
            high_ok = rule.score_max is None or score <= rule.score_max
            if (rule.score_min is not None or rule.score_max is not None) and low_ok and high_ok:
                return rule
    for rule in rules:
        if rule.score_min is None and rule.score_max is None:
            return rule
    return None


def apply_equivalence(certificate: Certificate) -> None:
    """Resolve the UV L2 accredited level from the matched exam."""
    certificate.equivalence = ""
    rule = matching_equivalence(certificate)
    if rule is not None:
        certificate.equivalence = rule.accredited_level


def equivalence_tooltip(certificate: Certificate, rules: list | None = None) -> str:
    """Human-readable explanation of how the equivalence was computed."""
    if certificate.exam_id is None:
        return "Sin examen asignado: no hay equivalencia que calcular."
    exam_name = certificate.exam.name if certificate.exam_id else certificate.exam_literal
    rule = matching_equivalence(certificate, rules)
    lines = [f"Examen: {exam_name}"]
    score_text = certificate.score_literal.strip() or "(sin puntuación)"
    lines.append(f"Puntuación del certificado: {score_text}")
    if rule is None:
        lines.append("Ninguna regla de la tabla UV L2 aplica a este examen/banda.")
        return "\n".join(lines)
    band = ""
    if rule.score_min is not None or rule.score_max is not None:
        band = f" (banda {rule.score_min if rule.score_min is not None else '−∞'}–{rule.score_max if rule.score_max is not None else '∞'})"
    else:
        band = " (regla general, sin banda)"
    lines.append(f"Regla aplicada{band}: {rule.exam.name} → {rule.accredited_level}")
    lines.append(f"Fuente: {rule.source}")
    return "\n".join(lines)


FORMAT_CONFIDENCE_WEIGHT = 0.3
EXTRACTION_CONFIDENCE_KEY = "_extraction_confidence"


def _blend_format_confidence(certificate: Certificate, format_score: float | None) -> None:
    """Blend the format score into stored confidence, idempotently.

    The raw extraction confidence is preserved under
    ``field_confidence["_extraction_confidence"]`` so reprocessing does not
    blend repeatedly.
    """
    field_confidence = dict(certificate.field_confidence or {})
    raw = field_confidence.get(EXTRACTION_CONFIDENCE_KEY)
    if raw is None and certificate.confidence is not None:
        raw = certificate.confidence
        field_confidence[EXTRACTION_CONFIDENCE_KEY] = raw
    certificate.field_confidence = field_confidence
    if format_score is None or raw is None:
        return
    blended = (1 - FORMAT_CONFIDENCE_WEIGHT) * float(raw) + (
        FORMAT_CONFIDENCE_WEIGHT * format_score
    )
    certificate.confidence = round(blended, 4)


def aggregate_reasons(certificate: Certificate) -> list[str]:
    """Compute review reasons from the classified certificate."""
    reasons: list[str] = []
    if certificate.is_language_certificate is False:
        reasons.append("non_certificate")
    if certificate.multiple_certificates_suspected:
        reasons.append("multiple_certificates")
    if certificate.language_id is None and certificate.language_literal:
        reasons.append("unknown_language")
    if certificate.entity_id is None and certificate.entity_literal:
        reasons.append("unknown_entity")
    missing: list[str] = []
    if not certificate.student_name.strip():
        missing.append("student_name")
    if certificate.language_id is None:
        missing.append("language")
    if certificate.entity_id is None:
        missing.append("entity")
    if not certificate.level_literal.strip() and not certificate.score_literal.strip():
        missing.append("level_or_score")
    if certificate.score_literal.strip() and score_ambiguous(certificate.score_literal):
        reasons.append("ambiguous_score")
    if certificate.issue_date is None:
        missing.append("issue_date")
    if certificate.exam_id is not None and not certificate.equivalence:
        reasons.append("equivalence_not_found")
    printed_cefr = explicit_cefr(certificate.level_literal)
    if printed_cefr and certificate.cefr_level and printed_cefr != certificate.cefr_level:
        reasons.append("cefr_discrepancy")
    if (
        certificate.entity_id is not None
        and certificate.format_score is not None
        and certificate.format_score < float(settings.APP.get("format_score_threshold", 0.4))
    ):
        reasons.append("format_mismatch")
    if missing:
        reasons.append("missing_essential_fields")
    confidence = certificate.confidence
    threshold = float(settings.APP["confidence_review_threshold"])
    if confidence is not None and confidence < threshold:
        reasons.append("low_confidence")
    return list(dict.fromkeys(reasons))


def _merge_reasons(existing: list, fresh: list[str]) -> list[str]:
    return merge_review_reasons(existing, fresh, CLASSIFICATION_REASON_CODES)


def _catalog_literal_trusted(certificate: Certificate, literal_attr: str) -> bool:
    """Whether a literal may resolve to a catalog FK.

    Literals marked ``unverified_fields`` (model evidence failed page
    verification, or deterministic fallback/rescue) resolve only when their
    stored evidence quote still verifies verbatim against the cited page —
    e.g. the pre-detection exam rescue stores a real printed line. A
    hallucinated literal with a fabricated quote stays unresolved and routes
    to review instead of silently binding the wrong catalog entry.
    """
    if literal_attr not in (certificate.unverified_fields or []):
        return True
    from documents.services import extraction

    field_name = {value: key for key, value in extraction.LITERAL_FIELDS.items()}.get(literal_attr)
    evidence = (certificate.evidence or {}).get(field_name or "") or {}
    quote = str(evidence.get("quote") or "")
    page = evidence.get("page")
    if not quote or page is None:
        return False
    page_texts = extraction._page_texts(certificate.document)
    page_text = page_texts.get(page)
    return page_text is not None and extraction._quote_in_page(quote, page_text)


def classify_certificate(
    document: Document,
    *,
    store: DocumentStore | None = None,
) -> ClassificationResult:
    """Classify an extracted certificate against the catalog, idempotently."""
    certificate = getattr(document, "certificate", None)
    if certificate is None:
        return ClassificationResult(
            document=document,
            certificate=None,
            refused=True,
            error="Document has no extracted certificate to classify",
        )

    if document.processing_state in SKIPPED_STATES:
        return ClassificationResult(
            document=document,
            certificate=certificate,
            skipped=True,
        )
    if document.processing_state not in RUNNABLE_STATES:
        return ClassificationResult(
            document=document,
            certificate=certificate,
            refused=True,
            error=(f"Classification requires extracted state, got {document.processing_state}"),
        )

    with transaction.atomic():
        manual = set(certificate.manual_fields or [])

        def _resolve_fks() -> None:
            if "language" not in manual:
                certificate.language = (
                    resolve_language(certificate.language_literal)
                    if _catalog_literal_trusted(certificate, "language_literal")
                    else None
                )
            if "entity" not in manual:
                certificate.entity = (
                    resolve_entity(certificate.entity_literal)
                    if _catalog_literal_trusted(certificate, "entity_literal")
                    else None
                )
            if "exam" not in manual:
                if not _catalog_literal_trusted(certificate, "exam_literal"):
                    certificate.exam = None
                else:
                    # An exam named inside the level text (e.g. "B2(ISE ll)") is
                    # more specific than the exam literal and wins when it
                    # resolves to a single catalog entry.
                    level_exam = (
                        resolve_exam_from_level(
                            certificate.level_literal,
                            certificate.entity,
                            certificate.language,
                        )
                        if _catalog_literal_trusted(certificate, "level_literal")
                        else None
                    )
                    certificate.exam = level_exam or resolve_exam(
                        certificate.exam_literal, certificate.entity, certificate.language
                    )

        _resolve_fks()

        # Issuer-consistency check and its bounded re-extraction run BEFORE
        # derived values are computed, so stored CEFR/equivalence/dates always
        # correspond to the stored literals.
        check = record_consistency(certificate)
        if (check["entity_mismatch"] or check["exam_mismatch"]) and not check.get("rerun"):
            try:
                if rerun_with_resolved_profile(document, certificate):
                    certificate.refresh_from_db()
                    _resolve_fks()
                    check = record_consistency(certificate)
            except Exception as exc:  # noqa: BLE001 - rerun must not break classification
                logger.info(
                    "consistency_rerun_failed",
                    extra={"outcome": "skipped", "error": str(exc)[:200]},
                )

        if "cefr_level" not in manual:
            apply_cefr(certificate)
        if "equivalence" not in manual:
            apply_equivalence(certificate)
        date_reasons = apply_dates(certificate)
        format_score, cohort = score_document_format(certificate)
        certificate.format_score = format_score
        certificate.format_cohort = cohort or ""
        _blend_format_confidence(certificate, format_score)
        reasons = aggregate_reasons(certificate) + date_reasons
        if check["entity_mismatch"] or check["exam_mismatch"]:
            reasons.append("entity_mismatch")
        from documents.services.duplicates import find_duplicate_certificate

        duplicate = find_duplicate_certificate(certificate)
        certificate.duplicate_of = duplicate
        if duplicate is not None:
            reasons.append("possible_duplicate")
        certificate.review_reasons = _merge_reasons(certificate.review_reasons, reasons)
        certificate.save()
        from documents.services.veracity import maybe_compute_veracity

        maybe_compute_veracity(certificate)

        transition_document(
            document,
            Document.ProcessingState.PENDING_REVIEW.value,
            fields={
                "review_reasons": _merge_reasons(document.review_reasons, reasons),
                "error_reason": "",
            },
        )

    needs_label = (
        certificate.is_language_certificate is False
        or certificate.language_id is None
        or certificate.entity_id is None
    )
    if needs_label:
        apply_manual_review_label(document, store=store)
        document.refresh_from_db()
    sync_classification_tags(document, store=store)

    return ClassificationResult(
        document=document,
        certificate=certificate,
        state=document.processing_state,
        review_reasons=tuple(certificate.review_reasons or ()),
    )
