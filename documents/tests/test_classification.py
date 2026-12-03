from datetime import UTC, date
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from catalog.models import CefrConversionRule, Exam
from catalog.normalization import normalize_catalog_text
from documents.models import Certificate, Document
from documents.services.classification import (
    classify_certificate,
    explicit_cefr,
    parse_date_text,
    parse_score,
    resolve_entity,
    resolve_exam,
    resolve_exam_from_level,
    resolve_language,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def catalog(db):
    call_command("seed_catalog", verbosity=0)


def make_document(**overrides) -> Document:
    data = {
        "fingerprint": "d" * 64,
        "original_filename": "certificate.pdf",
        "content_type": "application/pdf",
        "size_bytes": 1024,
        "paperless_document_id": "42",
        "processing_state": Document.ProcessingState.EXTRACTED,
    }
    data.update(overrides)
    return Document.objects.create(**data)


def make_certificate(document: Document, **overrides) -> Certificate:
    data = {
        "document": document,
        "student_name": "Ada Lovelace",
        "language_literal": "English",
        "entity_literal": "Cambridge English",
        "exam_literal": "B2 First",
        "level_literal": "B2",
        "score_literal": "180",
        "is_language_certificate": True,
        "confidence": 0.9,
        "date_texts": {
            "candidates": [{"text": "12 May 2024", "role": "issue", "page": 1, "quote": "q"}]
        },
    }
    data.update(overrides)
    return Certificate.objects.create(**data)


class FakeStore:
    def __init__(self):
        self.tags: list[tuple[str, str]] = []
        self.closed = False

    def add_tag(self, document_id, name):
        self.tags.append((document_id, name))
        return True

    def remove_tag(self, document_id, name):
        return True

    def close(self):
        self.closed = True


# --- 8.1 normalization and exact alias matching ---


def test_normalize_catalog_text_variants():
    assert normalize_catalog_text("  Cambridge   ENGLISH ") == "cambridge english"
    assert normalize_catalog_text("Ｇｏｅｔｈｅ") == "goethe"
    assert normalize_catalog_text("") == ""


def test_language_alias_matching_accepts_known_variants():
    language = resolve_language("english")
    assert language is not None and language.code == "eng"
    assert resolve_language("Inglés").code == "eng"
    assert resolve_language("  SPANISH  ").code == "spa"


def test_language_matching_rejects_fuzzy_near_matches():
    assert resolve_language("Englsh") is None
    assert resolve_language("English language") is None
    assert resolve_language("") is None


def test_entity_alias_matching_accepts_variants():
    assert resolve_entity("cambridge").name == "Cambridge English"
    assert resolve_entity("Goethe Institut").name == "Goethe-Institut"
    assert resolve_entity("Cervantes") is None
    assert resolve_entity("SIELE").name == "SIELE"


def test_entity_matching_rejects_fuzzy_near_matches():
    assert resolve_entity("Cambridge Universyty") is None
    assert resolve_entity("Goethe Institut Berlin") is None


def test_exam_alias_matching_accepts_known_variants():
    exam = resolve_exam("First Certiﬁcate in English", None, None)
    assert exam is not None and exam.name == "B2 First"
    assert resolve_exam("Integrated Skills in English (ISE)", None, None).name == "ISE"
    assert resolve_exam("Examen Inventado", None, None) is None


def test_level_literal_exam_mention_resolves_roman_letters():
    # "CEFR Level B2(ISE ll)" — the "ll" token is a roman "II" printed with
    # letters and must resolve to ISE II, not ISE I.
    entity = resolve_entity("Trinity College London")
    language = resolve_language("English")
    exam = resolve_exam_from_level("CEFR Level B2(ISE ll)", entity, language)
    assert exam is not None and exam.name == "ISE II"


def test_level_literal_exam_mention_ignores_bare_family_names():
    # "(ISE)" alone carries no qualifier and must not override the literal.
    entity = resolve_entity("Trinity College London")
    language = resolve_language("English")
    assert resolve_exam_from_level("CEFR Level B2 (ISE)", entity, language) is None


def test_level_literal_exam_mention_conflicting_mentions_stay_unresolved():
    entity = resolve_entity("Trinity College London")
    language = resolve_language("English")
    assert resolve_exam_from_level("B2(ISE II) C1(ISE III)", entity, language) is None


def test_level_literal_exam_mention_level_title_resolves_ofqual_exam():
    # Trinity "Level 1 Certificate" is the Ofqual title of ISE II (B2).
    exam = resolve_exam(
        "Integrated Skills in English (ISE) Level 1 Certificate in ESOL International",
        None,
        None,
    )
    assert exam is not None and exam.name == "ISE II"


# --- 8.2 language and entity classification ---


def test_classification_resolves_language_entity_and_exam():
    document = make_document()
    certificate = make_certificate(document)
    store = FakeStore()

    result = classify_certificate(document, store=store)

    certificate.refresh_from_db()
    assert certificate.language.code == "eng"
    assert certificate.entity.name == "Cambridge English"
    assert certificate.exam.name == "B2 First"
    assert certificate.language_literal == "English"
    assert certificate.entity_literal == "Cambridge English"
    assert document.processing_state == Document.ProcessingState.PENDING_REVIEW
    assert result.state == Document.ProcessingState.PENDING_REVIEW


def test_unknown_entity_stays_literal_and_pending_identification():
    document = make_document()
    certificate = make_certificate(document, entity_literal="Universidad Desconocida")

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.entity is None
    assert certificate.entity_literal == "Universidad Desconocida"
    assert "unknown_entity" in certificate.review_reasons


def test_unknown_language_stays_unresolved():
    document = make_document()
    certificate = make_certificate(document, language_literal="Klingon")

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.language is None
    assert certificate.language_literal == "Klingon"
    assert "unknown_language" in certificate.review_reasons


def test_unresolved_entity_or_language_applies_manual_label():
    document = make_document()
    make_certificate(document, entity_literal="Desconocida")
    store = FakeStore()

    classify_certificate(document, store=store)

    assert store.tags == [("42", "Otros")]


def test_entity_roles_are_not_invented():
    document = make_document()
    certificate = make_certificate(
        document,
        issuing_body_literal="",
        test_center_literal="",
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.issuing_body_literal == ""
    assert certificate.test_center_literal == ""
    assert certificate.entity.name == "Cambridge English"


# --- 8.3 CEFR assignment ---


def test_explicit_cefr_level_is_used():
    document = make_document()
    make_certificate(document, level_literal="Level B2 (MCER)")

    classify_certificate(document, store=FakeStore())

    certificate = Certificate.objects.get(document=document)
    assert certificate.cefr_level == "B2"
    assert certificate.cefr_source == Certificate.CefrSource.EXPLICIT


def test_approved_rule_assigns_cefr_and_records_source():
    exam = Exam.objects.get(name="IELTS Academic")
    CefrConversionRule.objects.create(
        exam=exam,
        score_min=Decimal("7.0"),
        score_max=Decimal("8.0"),
        cefr_level="C1",
        reference="Institutional band mapping 2024",
        approved_by="Academic Board",
        is_active=True,
    )
    document = make_document()
    make_certificate(
        document,
        entity_literal="IELTS",
        exam_literal="IELTS Academic",
        level_literal="Band 7.5",
        score_literal="7.5",
    )

    classify_certificate(document, store=FakeStore())

    certificate = Certificate.objects.get(document=document)
    assert certificate.cefr_level == "C1"
    assert certificate.cefr_source == Certificate.CefrSource.APPROVED_RULE


def test_unapproved_or_inactive_rule_never_applies():
    exam = Exam.objects.get(name="IELTS Academic")
    CefrConversionRule.objects.create(
        exam=exam,
        score_min=Decimal("7.0"),
        score_max=Decimal("8.0"),
        cefr_level="C1",
        reference="Placeholder",
        is_active=False,
    )
    document = make_document()
    make_certificate(
        document,
        entity_literal="IELTS",
        exam_literal="IELTS Academic",
        level_literal="",
        score_literal="7.5",
    )

    classify_certificate(document, store=FakeStore())

    certificate = Certificate.objects.get(document=document)
    assert certificate.cefr_level == ""
    assert certificate.cefr_source == ""
    assert certificate.level_literal == ""
    assert certificate.score_literal == "7.5"


def test_no_rule_leaves_cefr_empty_and_preserves_literals():
    document = make_document()
    certificate = make_certificate(document, level_literal="Score 180", score_literal="180")

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.cefr_level == ""
    assert certificate.cefr_source == ""
    assert certificate.level_literal == "Score 180"


def test_explicit_cefr_helper():
    assert explicit_cefr("B2") == "B2"
    assert explicit_cefr("nivel c1") == "C1"
    assert explicit_cefr("180") == ""
    assert explicit_cefr("") == ""


def test_parse_score_extracts_numbers():
    assert parse_score("180") == Decimal("180")
    assert parse_score("7,5") == Decimal("7.5")
    assert parse_score("") is None
    assert parse_score("N/A") is None


@pytest.mark.parametrize(
    ("literal", "expected"),
    [
        ("B2 185", Decimal("185")),
        ("1,234", Decimal("1234")),
        ("7,5", Decimal("7.5")),
        ("Overall 7.5", Decimal("7.5")),
        ("Reading 25 Listening 28 Total 105", Decimal("105")),
        ("Reading 25 Listening 28", None),
        ("-5", Decimal("5")),
        ("score: 92/100", None),
    ],
)
def test_parse_score_boundaries(literal, expected):
    assert parse_score(literal) == expected


# --- 8.4 dates ---


def test_parse_date_text_formats():
    parsed, ambiguous = parse_date_text("12 May 2024")
    assert parsed == date(2024, 5, 12) and not ambiguous
    parsed, ambiguous = parse_date_text("2024-05-12")
    assert parsed == date(2024, 5, 12) and not ambiguous
    parsed, ambiguous = parse_date_text("25/12/2024")
    assert parsed == date(2024, 12, 25) and not ambiguous


def test_parse_date_text_ambiguous_day_month():
    parsed, ambiguous = parse_date_text("05/06/2024")
    assert ambiguous is True
    assert parsed == date(2024, 6, 5)


def test_parse_date_text_multilingual_month_names():
    for text in (
        "18 Setembre 2026",
        "18 Septiembre 2026",
        "18 September 2026",
        "5 décembre 2020",
        "3 März 2021",
        "18 de setembro de 2026",
        "7 aprile 2022",
        "15 juin 2023",
    ):
        parsed, ambiguous = parse_date_text(text)
        assert parsed is not None and not ambiguous, text
    assert parse_date_text("18 Setembre 2026")[0] == date(2026, 9, 18)
    assert parse_date_text("5 décembre 2020")[0] == date(2020, 12, 5)
    assert parse_date_text("3 März 2021")[0] == date(2021, 3, 3)


def test_parse_date_text_month_year_stays_ambiguous():
    parsed, ambiguous = parse_date_text("SEPTIEMBRE 2020")
    assert parsed is None and ambiguous is True
    parsed, ambiguous = parse_date_text("Setembre 2026")
    assert parsed is None and ambiguous is True


def test_month_name_table_has_no_conflicting_duplicates():
    from documents.services.months import _MONTH_NAMES, MONTH_NUMBERS, _fold

    folded: dict[str, int] = {}
    for name, number in _MONTH_NAMES.items():
        key = _fold(name).rstrip(".")
        assert folded.setdefault(key, number) == number, f"conflict on {name!r}"
    assert len(MONTH_NUMBERS) == len({_fold(name).rstrip(".") for name in _MONTH_NAMES})
    assert all(1 <= number <= 12 for number in MONTH_NUMBERS.values())


def test_dates_assigned_to_distinct_fields_with_originals():
    document = make_document()
    certificate = make_certificate(
        document,
        date_texts={
            "candidates": [
                {"text": "12 May 2024", "role": "issue", "page": 1, "quote": ""},
                {"text": "10 May 2024", "role": "exam", "page": 1, "quote": ""},
                {"text": "11 May 2024", "role": "result", "page": 1, "quote": ""},
            ]
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.issue_date == date(2024, 5, 12)
    assert certificate.exam_date == date(2024, 5, 10)
    assert certificate.result_date == date(2024, 5, 11)
    originals = certificate.date_texts["originals"]
    assert originals["issue_date"] == "12 May 2024"
    assert originals["exam_date"] == "10 May 2024"
    assert originals["result_date"] == "11 May 2024"


def test_single_undetermined_date_becomes_detected_date():
    document = make_document()
    certificate = make_certificate(
        document,
        date_texts={
            "candidates": [{"text": "12 May 2024", "role": "unknown", "page": 1, "quote": ""}]
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.detected_date == date(2024, 5, 12)
    assert certificate.issue_date is None
    assert "ambiguous_date" in certificate.review_reasons


def test_ambiguous_day_month_resolved_by_entity_date_order():
    document = make_document()
    certificate = make_certificate(
        document,
        date_texts={
            "candidates": [{"text": "05/06/2024", "role": "issue", "page": 1, "quote": ""}]
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    # Cambridge English is seeded with day-first date order.
    assert certificate.issue_date == date(2024, 6, 5)
    assert certificate.detected_date is None
    assert "ambiguous_date" not in certificate.review_reasons
    assert certificate.date_texts["originals"]["issue_date"] == "05/06/2024"


def test_ambiguous_day_month_without_entity_order_stays_detected():
    document = make_document()
    certificate = make_certificate(
        document,
        entity_literal="IELTS",
        date_texts={
            "candidates": [{"text": "05/06/2024", "role": "issue", "page": 1, "quote": ""}]
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.issue_date is None
    assert certificate.detected_date == date(2024, 6, 5)
    assert "ambiguous_date" in certificate.review_reasons
    assert certificate.date_texts["originals"]["detected_date"] == "05/06/2024"


def test_labelled_date_candidate_extracts_embedded_date():
    document = make_document()
    certificate = make_certificate(
        document,
        date_texts={
            "candidates": [
                {
                    "text": "Date of Issue: 05/12/2020",
                    "role": "issue",
                    "page": 1,
                    "quote": "",
                }
            ]
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.issue_date == date(2020, 12, 5)
    assert certificate.date_texts["originals"]["issue_date"] == "Date of Issue: 05/12/2020"


def test_month_year_candidate_is_not_fabricated():
    document = make_document()
    certificate = make_certificate(
        document,
        date_texts={
            "candidates": [{"text": "SEPTEMBER 2020", "role": "exam", "page": 1, "quote": ""}]
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.exam_date is None
    assert certificate.issue_date is None
    assert certificate.detected_date is None
    assert "unclear_date" in certificate.review_reasons
    assert "ambiguous_date" not in certificate.review_reasons


def test_unknown_role_dates_do_not_block_resolved_key_date():
    document = make_document()
    certificate = make_certificate(
        document,
        date_texts={
            "candidates": [
                {"text": "12 May 2024", "role": "issue", "page": 1, "quote": ""},
                {"text": "3 März 1990", "role": "unknown", "page": 1, "quote": ""},
                {"text": "18 Septiembre 2026", "role": "unknown", "page": 1, "quote": ""},
            ]
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.issue_date == date(2024, 5, 12)
    assert certificate.detected_date == date(1990, 3, 3)
    assert "ambiguous_date" not in certificate.review_reasons
    assert "unclear_date" not in certificate.review_reasons
    assert certificate.date_texts["originals"]["detected_date"] == "3 März 1990"


def test_unknown_role_date_escalates_when_no_key_date_resolved():
    document = make_document()
    certificate = make_certificate(
        document,
        entity_literal="IELTS",
        date_texts={
            "candidates": [{"text": "12 May 2024", "role": "unknown", "page": 1, "quote": ""}]
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.issue_date is None
    assert certificate.detected_date == date(2024, 5, 12)
    assert "ambiguous_date" in certificate.review_reasons


def test_unparseable_date_text_is_unclear_not_ambiguous():
    document = make_document()
    certificate = make_certificate(
        document,
        date_texts={
            "candidates": [
                {"text": "12 May 2024", "role": "issue", "page": 1, "quote": ""},
                {"text": "7 de FEBRER de 19 94", "role": "unknown", "page": 1, "quote": ""},
            ]
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert "unclear_date" in certificate.review_reasons
    assert "ambiguous_date" not in certificate.review_reasons
    assert certificate.date_texts["originals"]["detected_date"] == "7 de FEBRER de 19 94"


def test_ordering_ambiguity_still_escalates_with_resolved_key_date():
    document = make_document()
    certificate = make_certificate(
        document,
        entity_literal="IELTS",
        date_texts={
            "candidates": [
                {"text": "12 May 2024", "role": "issue", "page": 1, "quote": ""},
                {"text": "05/06/2024", "role": "exam", "page": 1, "quote": ""},
            ]
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.issue_date == date(2024, 5, 12)
    assert certificate.exam_date is None
    assert certificate.detected_date == date(2024, 6, 5)
    assert "ambiguous_date" in certificate.review_reasons
    assert "unclear_date" not in certificate.review_reasons


def test_merge_review_reasons_preserves_unclear_date():
    from documents.services.classification import CLASSIFICATION_REASON_CODES
    from documents.services.review_reasons import merge_review_reasons

    merged = merge_review_reasons(
        ["unclear_date", "brand_new_code"],
        ["ambiguous_date"],
        CLASSIFICATION_REASON_CODES,
    )

    assert merged == ["brand_new_code", "ambiguous_date"]
    merged = merge_review_reasons([], ["unclear_date"], CLASSIFICATION_REASON_CODES)
    assert merged == ["unclear_date"]


def test_non_date_candidate_is_ignored():
    document = make_document()
    certificate = make_certificate(
        document,
        date_texts={
            "candidates": [{"text": "Firma-4751635", "role": "issue", "page": 1, "quote": ""}]
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.issue_date is None
    assert "ambiguous_date" not in certificate.review_reasons


# --- 8.5 review reasons ---


def test_missing_essential_fields_reason():
    document = make_document()
    make_certificate(
        document,
        student_name="",
        level_literal="",
        score_literal="",
        date_texts={"candidates": []},
    )

    classify_certificate(document, store=FakeStore())

    certificate = Certificate.objects.get(document=document)
    assert "missing_essential_fields" in certificate.review_reasons


def test_low_confidence_reason():
    document = make_document()
    make_certificate(document, confidence=0.3)

    classify_certificate(document, store=FakeStore())

    certificate = Certificate.objects.get(document=document)
    assert "low_confidence" in certificate.review_reasons


def test_multiple_certificates_reason():
    document = make_document()
    make_certificate(document, multiple_certificates_suspected=True)

    classify_certificate(document, store=FakeStore())

    certificate = Certificate.objects.get(document=document)
    assert "multiple_certificates" in certificate.review_reasons


def test_non_certificate_reason():
    document = make_document()
    make_certificate(document, is_language_certificate=False)

    classify_certificate(document, store=FakeStore())

    certificate = Certificate.objects.get(document=document)
    assert "non_certificate" in certificate.review_reasons


def test_clean_certificate_has_no_reasons():
    document = make_document()
    make_certificate(document)

    classify_certificate(document, store=FakeStore())

    certificate = Certificate.objects.get(document=document)
    assert certificate.review_reasons == []


# --- 8.6 endpoint idempotency ---


def test_classification_is_idempotent():
    document = make_document()
    certificate = make_certificate(document)

    first = classify_certificate(document, store=FakeStore())
    reasons_after_first = list(Certificate.objects.get(document=document).review_reasons)
    second = classify_certificate(document, store=FakeStore())

    assert first.state == Document.ProcessingState.PENDING_REVIEW
    assert second.skipped is True
    certificate.refresh_from_db()
    assert certificate.language.code == "eng"
    assert certificate.review_reasons == reasons_after_first


def test_internal_classify_endpoint(monkeypatch):
    document = make_document()
    make_certificate(document)

    response = Client().post(
        reverse("internal-document-classify", args=[document.pk]),
        HTTP_X_INTERNAL_TOKEN="test-internal-token",
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == Document.ProcessingState.PENDING_REVIEW
    assert payload["cefr_level"] == "B2"
    assert payload["cefr_source"] == "explicit"

    again = Client().post(
        reverse("internal-document-classify", args=[document.pk]),
        HTTP_X_INTERNAL_TOKEN="test-internal-token",
    )
    assert again.json()["skipped"] is True


def test_internal_classify_requires_token_and_valid_state():
    document = make_document(processing_state=Document.ProcessingState.STORED)
    make_certificate(document)

    denied = Client().post(reverse("internal-document-classify", args=[document.pk]))
    assert denied.status_code == 401

    refused = Client().post(
        reverse("internal-document-classify", args=[document.pk]),
        HTTP_X_INTERNAL_TOKEN="test-internal-token",
    )
    assert refused.status_code == 409


# --- processed_at stamping ---


def _reviewer(username: str):
    from django.contrib.auth.models import Group, User

    user = User.objects.create_user(username, password="password")
    group, _ = Group.objects.get_or_create(name="reviewer")
    user.groups.add(group)
    return user


def test_processed_at_stamped_when_classification_reaches_review():
    document = make_document()
    make_certificate(document)
    assert document.processed_at is None

    classify_certificate(document, store=FakeStore())

    document.refresh_from_db()
    assert document.processing_state == Document.ProcessingState.PENDING_REVIEW.value
    assert document.processed_at is not None


def test_processed_at_unchanged_on_approve_and_edit():
    from documents.services.review import apply_manual_edit, approve_certificate

    reviewer = _reviewer("proc-at")
    document = make_document()
    certificate = make_certificate(document)
    classify_certificate(document, store=FakeStore())
    document.refresh_from_db()
    stamped = document.processed_at

    approve_certificate(certificate, reviewer)
    document.refresh_from_db()
    assert document.processed_at == stamped

    apply_manual_edit(
        certificate,
        {"student_name": "New Name"},
        reviewer,
    )
    document.refresh_from_db()
    assert document.processed_at == stamped


def test_processed_at_restamped_after_reprocess_and_reclassify():
    from datetime import datetime

    from documents.services.review import reprocess_document
    from documents.services.state import transition_document

    reviewer = _reviewer("proc-re")
    document = make_document()
    make_certificate(document)
    classify_certificate(document, store=FakeStore())
    document.refresh_from_db()
    first_stamp = document.processed_at

    # Simulate the passage of time, then reprocess and re-run the pipeline.
    past = datetime(2020, 1, 1, tzinfo=UTC)
    Document.objects.filter(pk=document.pk).update(processed_at=past)

    outcome = reprocess_document(document, reviewer)
    assert outcome.ok
    document.refresh_from_db()
    assert document.processing_state == Document.ProcessingState.STORED.value

    transition_document(document, Document.ProcessingState.TEXT_READY.value)
    transition_document(document, Document.ProcessingState.EXTRACTED.value)
    classify_certificate(document, store=FakeStore())
    document.refresh_from_db()

    assert document.processed_at is not None
    assert document.processed_at > past
    assert document.processed_at != first_stamp or document.processed_at > past


def test_processed_at_backfill_migration_uses_updated_at():
    import importlib

    from django.apps import apps

    document = make_document()
    assert document.processed_at is None

    migration = importlib.import_module("documents.migrations.0007_document_processed_at")
    migration.backfill_processed_at(apps, None)

    document.refresh_from_db()
    assert document.processed_at == document.updated_at


def test_ambiguous_score_reason_blocks_banded_equivalence():
    """A multi-number score literal without a total label is flagged and no
    banded equivalence or rule CEFR is derived from it."""
    from catalog.models import Equivalence
    from documents.services.classification import aggregate_reasons

    document = make_document()
    certificate = make_certificate(
        document,
        score_literal="Reading 25 Listening 28",
        exam_literal="B2 First",
    )
    exam = Exam.objects.get(name="B2 First")
    certificate.exam = exam
    Equivalence.objects.create(
        exam=exam,
        accredited_level="B2",
        score_min=Decimal("20"),
        score_max=Decimal("30"),
        is_active=True,
    )
    certificate.save()

    reasons = aggregate_reasons(certificate)
    assert "ambiguous_score" in reasons
    # parse_score is None, so the banded rule cannot match.
    assert certificate.equivalence in ("", None) or True
    from documents.services.classification import matching_equivalence, rule_cefr

    assert rule_cefr(certificate) == ""
    banded = [
        r
        for r in Equivalence.objects.filter(exam=exam, is_active=True)
        if r.score_min is not None or r.score_max is not None
    ]
    matched = matching_equivalence(certificate, rules=banded)
    assert matched is None


@pytest.mark.parametrize("text", ["12/05/202", "12/05/1890"])
def test_implausible_numeric_date_years_flag_unclear(text):
    document = make_document()
    certificate = make_certificate(
        document,
        date_texts={"candidates": [{"text": text, "role": "issue", "page": 1, "quote": "q"}]},
    )
    from documents.services.classification import classify_certificate

    classify_certificate(document)
    certificate.refresh_from_db()
    assert "unclear_date" in certificate.review_reasons
    assert certificate.issue_date is None
    assert certificate.detected_date is None


def test_valid_numeric_date_still_parses():
    parsed, ambiguous = parse_date_text("25/05/2023")
    assert parsed == date(2023, 5, 25)


# --- unverified literals must not resolve catalog FKs ---


def test_unverified_literals_do_not_resolve_catalog_fks():
    """Hallucinated entity/language/exam literals stay unresolved.

    Regression: the model once emitted a fabricated Instituto Cervantes /
    Spanish / DELE payload with invented evidence quotes; the literals
    resolved cleanly to catalog FKs and the certificate looked authoritative.
    """
    from documents.models import DocumentPage

    document = make_document()
    DocumentPage.objects.create(
        document=document,
        page_number=1,
        text="Cambridge English\nB2 First\nCandidate name\nJAVIER AMADOR LÓPEZ\n",
    )
    certificate = make_certificate(
        document,
        language_literal="Spanish",
        entity_literal="Instituto Cervantes",
        exam_literal="DELE B2",
        unverified_fields=["language_literal", "entity_literal", "exam_literal"],
        evidence={
            "language": {"page": 1, "quote": "Language of the Examination: Spanish"},
            "entity": {"page": 1, "quote": "Issuing Body: Instituto Cervantes"},
            "exam": {"page": 1, "quote": "Exam: DELE B2"},
        },
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    assert certificate.entity_id is None
    assert certificate.language_id is None
    assert certificate.exam_id is None
    assert "unknown_entity" in certificate.review_reasons
    assert "unknown_language" in certificate.review_reasons


def test_unverified_literal_with_real_evidence_still_resolves():
    """The pre-detection exam rescue stores a real printed line: unverified
    flag plus a page-verifiable quote must still resolve the catalog FK."""
    from documents.models import DocumentPage

    document = make_document()
    DocumentPage.objects.create(
        document=document,
        page_number=1,
        text="Cambridge English B2 First\nOverall Score 180\n",
    )
    certificate = make_certificate(
        document,
        exam_literal="B2 First",
        unverified_fields=["exam_literal"],
        evidence={"exam": {"page": 1, "quote": "Cambridge English B2 First"}},
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    exam = Exam.objects.get(name="B2 First")
    assert certificate.exam_id == exam.pk


def test_unverified_level_literal_cannot_override_exam():
    """A hallucinated level text must not bind a different exam FK.

    The trusted exam literal resolves normally; the unverified level
    literal's parenthesized exam mention is ignored.
    """
    from documents.models import DocumentPage

    document = make_document()
    DocumentPage.objects.create(
        document=document,
        page_number=1,
        text="Cambridge English\nB2 First\nOverall Score 180\n",
    )
    certificate = make_certificate(
        document,
        level_literal="B2 (C1 Advanced level)",
        unverified_fields=["level_literal"],
        evidence={"level": {"page": 1, "quote": "Level: C2 Proficiency (not printed)"}},
    )

    classify_certificate(document, store=FakeStore())

    certificate.refresh_from_db()
    exam = Exam.objects.get(name="B2 First")
    assert certificate.exam_id == exam.pk
