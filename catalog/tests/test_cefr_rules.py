from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from catalog.models import CefrConversionRule, Entity, Exam, Language
from documents.models import Certificate, Document

pytestmark = pytest.mark.django_db


def test_load_official_cefr_rules_creates_active_rules():
    # Setup test entities and exams
    lang, _ = Language.objects.get_or_create(code="eng", defaults={"name": "English"})
    entity, _ = Entity.objects.get_or_create(name="IELTS")
    Exam.objects.get_or_create(entity=entity, name="IELTS Academic", defaults={"language": lang})

    cambridge, _ = Entity.objects.get_or_create(name="Cambridge English")
    Exam.objects.get_or_create(entity=cambridge, name="B2 First", defaults={"language": lang})

    out = StringIO()
    call_command("load_official_cefr_rules", stdout=out)

    rules = CefrConversionRule.objects.effective().filter(exam__entity__name="IELTS")
    assert rules.exists()
    assert all(r.is_active for r in rules)
    assert all(r.approved_by == "Official Issuer Documentation" for r in rules)

    # Check IELTS 7.0-8.0 -> C1
    c1_rule = rules.get(score_min=Decimal("7.00"), score_max=Decimal("8.00"))
    assert c1_rule.cefr_level == "C1"

    # Check idempotency
    call_command("load_official_cefr_rules", stdout=StringIO())
    assert CefrConversionRule.objects.filter(exam__entity__name="IELTS", score_min=Decimal("7.00")).count() == 1


def test_load_official_cefr_rules_reclassifies_certificate():
    lang, _ = Language.objects.get_or_create(code="eng", defaults={"name": "English"})
    cambridge, _ = Entity.objects.get_or_create(name="Cambridge English")
    exam, _ = Exam.objects.get_or_create(entity=cambridge, name="B2 First", defaults={"language": lang})

    doc = Document.objects.create(
        fingerprint="c" * 64,
        original_filename="cambridge_fce.pdf",
        processing_state=Document.ProcessingState.PENDING_REVIEW,
    )
    cert = Certificate.objects.create(
        document=doc,
        student_name="Sandra Test",
        entity=cambridge,
        entity_literal="Cambridge English",
        exam=exam,
        exam_literal="B2 First",
        score_literal="181",
        level_literal="2 Certificate in ESOL International (First)*",
        cefr_level="",
    )

    out = StringIO()
    call_command("load_official_cefr_rules", reclassify=True, stdout=out)

    cert.refresh_from_db()
    assert cert.cefr_level == "C1"
    assert cert.cefr_source == Certificate.CefrSource.APPROVED_RULE


def test_reclassify_records_recompute_events_and_skips_approved():
    from documents.models import ReviewEvent

    lang, _ = Language.objects.get_or_create(code="eng", defaults={"name": "English"})
    cambridge, _ = Entity.objects.get_or_create(name="Cambridge English")
    exam, _ = Exam.objects.get_or_create(
        entity=cambridge, name="B2 First", defaults={"language": lang}
    )

    def make_cert(status, fingerprint):
        doc = Document.objects.create(
            fingerprint=fingerprint,
            original_filename="c.pdf",
            processing_state=Document.ProcessingState.PENDING_REVIEW,
        )
        return Certificate.objects.create(
            document=doc,
            student_name="T",
            entity=cambridge,
            entity_literal="Cambridge English",
            exam=exam,
            exam_literal="B2 First",
            score_literal="181",
            level_literal="2 Certificate in ESOL International (First)*",
            cefr_level="",
            review_status=status,
        )

    pending = make_cert("pending", "d" * 64)
    approved = make_cert("approved", "e" * 64)
    rejected = make_cert("rejected", "f" * 64)

    call_command("load_official_cefr_rules", reclassify=True, stdout=StringIO())

    pending.refresh_from_db()
    approved.refresh_from_db()
    rejected.refresh_from_db()
    assert pending.cefr_level == "C1"
    assert approved.cefr_level == ""
    assert rejected.cefr_level == ""
    assert ReviewEvent.objects.filter(
        certificate=pending, event_type=ReviewEvent.EventType.RECOMPUTE
    ).exists()
    assert not ReviewEvent.objects.filter(certificate=approved).exists()
    assert not ReviewEvent.objects.filter(certificate=rejected).exists()

    call_command(
        "load_official_cefr_rules",
        reclassify=True,
        include_approved=True,
        stdout=StringIO(),
    )
    approved.refresh_from_db()
    assert approved.cefr_level == "C1"
    assert ReviewEvent.objects.filter(
        certificate=approved, event_type=ReviewEvent.EventType.RECOMPUTE
    ).exists()
