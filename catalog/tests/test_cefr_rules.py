from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from catalog.models import CefrConversionRule, Entity, Exam, Language
from documents.models import Certificate, Document
from documents.services.classification import apply_cefr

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
    )
    cert = Certificate.objects.create(
        document=doc,
        student_name="Sandra Test",
        exam=exam,
        score_literal="181",
        level_literal="2 Certificate in ESOL International (First)*",
        cefr_level="",
    )

    out = StringIO()
    call_command("load_official_cefr_rules", reclassify=True, stdout=out)

    cert.refresh_from_db()
    assert cert.cefr_level == "C1"
    assert cert.cefr_source == Certificate.CefrSource.APPROVED_RULE
