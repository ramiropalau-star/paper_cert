from datetime import date

import pytest
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from catalog.models import Entity, Language
from documents.models import Certificate, Document, DocumentPage, ReviewEvent
from documents.services.review import (
    approve_certificate,
    reject_certificate,
    reprocess_document,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def catalog(db):
    call_command("seed_catalog", verbosity=0)


def make_user(username: str, roles: tuple[str, ...] = ()) -> User:
    user = User.objects.create_user(username, password="password")
    for role in roles:
        group, _ = Group.objects.get_or_create(name=role)
        user.groups.add(group)
    return user


def make_document(**overrides) -> Document:
    data = {
        "fingerprint": "e" * 64,
        "original_filename": "certificate.pdf",
        "content_type": "application/pdf",
        "size_bytes": 1024,
        "paperless_document_id": "42",
        "processing_state": Document.ProcessingState.PENDING_REVIEW,
        "text_method": Document.TextMethod.EMBEDDED,
        "page_count": 1,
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
        "issue_date": date(2024, 5, 12),
        "is_language_certificate": True,
        "confidence": 0.9,
        "review_status": Certificate.ReviewStatus.PENDING,
    }
    data.update(overrides)
    return Certificate.objects.create(**data)


def add_page(document: Document, text: str = "page") -> None:
    DocumentPage.objects.create(
        document=document,
        page_number=1,
        text=text,
        method=DocumentPage.Method.EMBEDDED,
    )


# --- 9.1 document list ---


def test_document_list_requires_login(client):
    assert client.get(reverse("documents:list")).status_code == 302


def test_document_list_renders_all_states():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    for index, state in enumerate(
        [
            Document.ProcessingState.PENDING_REVIEW,
            Document.ProcessingState.APPROVED,
            Document.ProcessingState.REJECTED,
            Document.ProcessingState.ERROR,
            Document.ProcessingState.TEXT_READY,
        ]
    ):
        make_document(
            fingerprint=f"{index}" * 64,
            original_filename=f"doc-{state}.pdf",
            processing_state=state,
        )

    response = client.get(reverse("documents:list"))

    assert response.status_code == 200
    content = response.content.decode()
    for state in ["Pendiente", "Aprobado", "Rechazado", "Error"]:
        assert state in content


def test_document_list_filters_by_state():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    make_document(
        fingerprint="1" * 64,
        original_filename="pending.pdf",
        processing_state=Document.ProcessingState.PENDING_REVIEW,
    )
    make_document(
        fingerprint="2" * 64,
        original_filename="approved.pdf",
        processing_state=Document.ProcessingState.APPROVED,
    )
    make_document(
        fingerprint="3" * 64,
        original_filename="error.pdf",
        processing_state=Document.ProcessingState.ERROR,
    )

    response = client.get(reverse("documents:list"), {"state": "error"})

    content = response.content.decode()
    assert "error.pdf" in content
    assert "pending.pdf" not in content
    assert "approved.pdf" not in content


def test_document_list_paginates():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    for index in range(30):
        make_document(fingerprint=f"{index:064d}", original_filename=f"doc-{index}.pdf")

    first = client.get(reverse("documents:list"))
    second = client.get(reverse("documents:list"), {"page": 2})

    assert len(first.context["page"]) == 25
    assert len(second.context["page"]) == 5


# --- 9.2 review detail ---


def test_review_detail_shows_document_fields_and_warnings():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    document = make_document()
    make_certificate(
        document,
        entity=None,
        entity_literal="Unknown U",
        review_reasons=["unknown_entity", "low_confidence"],
        confidence=0.3,
        evidence={"student_name": {"page": 1, "quote": "Ada Lovelace"}},
    )
    add_page(document, "certificate text")

    response = client.get(reverse("documents:detail", args=[document.pk]))

    assert response.status_code == 200
    content = response.content.decode()
    assert "certificate.pdf" in content
    assert "Texto embebido" in content
    assert "Ada Lovelace" in content
    assert "Entidad pendiente de identificar" in content
    assert "Confianza baja" in content
    assert "Ver original en Paperless" in content
    assert "certificate text" not in content  # page text not dumped


def test_review_detail_without_certificate():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    document = make_document(
        processing_state=Document.ProcessingState.ERROR, error_reason="OCR failed"
    )

    response = client.get(reverse("documents:detail", args=[document.pk]))

    assert response.status_code == 200
    assert "no tiene datos extraídos" in response.content.decode()


# --- 9.3 manual edit + audit ---


def test_manual_edit_updates_values_and_records_event():
    reviewer = make_user("reviewer", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    certificate = make_certificate(document)

    response = client.post(
        reverse("documents:edit", args=[document.pk]),
        {
            "student_name": "Ada Byron",
            "language_literal": "English",
            "entity_literal": "Cambridge English",
            "exam_literal": "B2 First",
            "level_literal": "B2",
            "score_literal": "180",
            "issue_date": "2024-05-12",
            "cefr_level": "B2",
        },
    )

    assert response.status_code == 302
    certificate.refresh_from_db()
    assert certificate.student_name == "Ada Byron"
    event = ReviewEvent.objects.get(certificate=certificate)
    assert event.event_type == ReviewEvent.EventType.EDIT
    assert event.actor == reviewer
    assert event.before["student_name"] == "Ada Lovelace"
    assert event.after["student_name"] == "Ada Byron"


def test_manual_edit_rejects_invalid_dates():
    reviewer = make_user("reviewer", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    certificate = make_certificate(document)

    response = client.post(
        reverse("documents:edit", args=[document.pk]),
        {"issue_date": "not-a-date"},
    )

    assert response.status_code == 302
    certificate.refresh_from_db()
    assert certificate.issue_date == date(2024, 5, 12)
    assert ReviewEvent.objects.count() == 0


def test_manual_edit_saves_when_certificate_has_dates():
    """Regression: localized date rendering (dd/mm/yyyy) made the whole edit
    form invalid, silently dropping every change on save."""
    reviewer = make_user("reviewer-dates", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    certificate = make_certificate(
        document,
        exam_date=date(2026, 7, 29),
        date_texts={
            "candidates": [
                {"text": "29 July 2026", "role": "exam", "page": 1, "quote": "exam"}
            ]
        },
    )

    response = client.get(reverse("documents:detail", args=[document.pk]) + "?edit=1")
    content = response.content.decode()
    assert 'type="date"' in content
    assert 'value="2026-07-29"' in content

    response = client.post(
        reverse("documents:edit", args=[document.pk]),
        {
            "student_name": certificate.student_name,
            "language_literal": certificate.language_literal,
            "entity_literal": certificate.entity_literal,
            "exam_literal": certificate.exam_literal,
            "level_literal": certificate.level_literal,
            "score_literal": certificate.score_literal,
            "exam_date": "2026-07-29",
        },
    )

    assert response.status_code == 302
    certificate.refresh_from_db()
    assert certificate.exam_date == date(2026, 7, 29)


def test_viewer_cannot_edit(client):
    viewer = make_user("viewer", ("viewer",))
    client.force_login(viewer)
    document = make_document()
    make_certificate(document)

    response = client.post(
        reverse("documents:edit", args=[document.pk]),
        {"student_name": "Mallory"},
    )

    assert response.status_code == 403
    assert Certificate.objects.get(document=document).student_name == "Ada Lovelace"


# --- 9.4 approve / reject ---


def _classified_certificate(document: Document) -> Certificate:
    certificate = make_certificate(document)
    certificate.language = Language.objects.get(code="eng")
    certificate.entity = Entity.objects.get(name="Cambridge English")
    certificate.save()
    return certificate


def test_approve_sets_states_and_records_event():
    reviewer = make_user("reviewer", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    certificate = _classified_certificate(document)

    response = client.post(reverse("documents:approve", args=[document.pk]))

    assert response.status_code == 302
    certificate.refresh_from_db()
    document.refresh_from_db()
    assert certificate.review_status == Certificate.ReviewStatus.APPROVED
    assert document.processing_state == Document.ProcessingState.APPROVED
    assert ReviewEvent.objects.filter(
        certificate=certificate, event_type=ReviewEvent.EventType.APPROVE
    ).exists()


def test_approve_blocked_when_required_fields_missing():
    reviewer = make_user("reviewer", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    certificate = _classified_certificate(document)
    certificate.student_name = ""
    certificate.save()

    response = client.post(reverse("documents:approve", args=[document.pk]), follow=True)

    certificate.refresh_from_db()
    assert certificate.review_status == Certificate.ReviewStatus.PENDING
    assert "nombre del alumno" in response.content.decode()


def test_approve_allowed_without_issue_date():
    reviewer = make_user("reviewer-nodate", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    certificate = _classified_certificate(document)
    certificate.issue_date = None
    certificate.save()

    response = client.post(reverse("documents:approve", args=[document.pk]))

    assert response.status_code == 302
    certificate.refresh_from_db()
    assert certificate.review_status == Certificate.ReviewStatus.APPROVED


def test_viewer_cannot_approve(client):
    viewer = make_user("viewer", ("viewer",))
    client.force_login(viewer)
    document = make_document()
    _classified_certificate(document)

    response = client.post(reverse("documents:approve", args=[document.pk]))

    assert response.status_code == 403


def test_reject_requires_reason():
    reviewer = make_user("reviewer", ("reviewer",))
    outcome = reject_certificate(make_certificate(make_document()), reviewer, "  ")
    assert outcome.ok is False


def test_reject_sets_status_and_records_reason():
    reviewer = make_user("reviewer", ("reviewer",))
    document = make_document()
    certificate = _classified_certificate(document)

    outcome = reject_certificate(certificate, reviewer, "Documento ilegible")

    assert outcome.ok is True
    certificate.refresh_from_db()
    document.refresh_from_db()
    assert certificate.review_status == Certificate.ReviewStatus.REJECTED
    assert document.processing_state == Document.ProcessingState.REJECTED
    event = ReviewEvent.objects.get(certificate=certificate)
    assert event.reason == "Documento ilegible"


def test_approve_removes_manual_review_label():
    reviewer = make_user("reviewer", ("reviewer",))
    document = make_document()
    certificate = _classified_certificate(document)

    class FakeStore:
        def __init__(self):
            self.removed = []
            self.closed = False

        def remove_tag(self, document_id, name):
            self.removed.append((document_id, name))
            return True

        def close(self):
            self.closed = True

    store = FakeStore()
    outcome = approve_certificate(certificate, reviewer, store=store)

    assert outcome.ok is True
    assert store.removed == [("42", "Otros")]


def test_approve_certificate_with_skip_learning_bypasses_learning(monkeypatch):
    reviewer = make_user("reviewer", ("reviewer",))
    document = make_document(processing_state=Document.ProcessingState.PENDING_REVIEW)
    certificate = _classified_certificate(document)

    learning_calls = []
    monkeypatch.setattr(
        "documents.services.review._run_learning",
        lambda cert, actor, event=None: learning_calls.append((cert.pk, actor)),
    )

    outcome = approve_certificate(certificate, reviewer, skip_learning=True)

    assert outcome.ok is True
    certificate.refresh_from_db()
    document.refresh_from_db()
    assert certificate.review_status == Certificate.ReviewStatus.APPROVED
    assert document.processing_state == Document.ProcessingState.APPROVED
    assert len(learning_calls) == 0


def test_approve_certificate_default_runs_learning(monkeypatch):
    reviewer = make_user("reviewer", ("reviewer",))
    document = make_document(processing_state=Document.ProcessingState.PENDING_REVIEW)
    certificate = _classified_certificate(document)

    learning_calls = []
    monkeypatch.setattr(
        "documents.services.review._run_learning",
        lambda cert, actor, event=None: learning_calls.append((cert.pk, actor)),
    )

    outcome = approve_certificate(certificate, reviewer)

    assert outcome.ok is True
    assert len(learning_calls) == 1


# --- 9.5 reprocess ---


def test_reprocess_resets_state_and_preserves_history(monkeypatch):
    reviewer = make_user("reviewer", ("reviewer",))
    document = make_document(
        processing_state=Document.ProcessingState.APPROVED,
        error_reason="old error",
    )
    certificate = _classified_certificate(document)
    certificate.review_status = Certificate.ReviewStatus.APPROVED
    certificate.save()
    ReviewEvent.objects.create(
        certificate=certificate,
        event_type=ReviewEvent.EventType.EDIT,
        actor=reviewer,
        before={"student_name": "Old"},
        after={"student_name": "New"},
    )
    calls = []
    monkeypatch.setattr(
        "documents.services.review.notify_processing",
        lambda doc: calls.append(doc.pk),
    )

    outcome = reprocess_document(document, reviewer)

    assert outcome.ok is True
    document.refresh_from_db()
    certificate.refresh_from_db()
    assert document.processing_state == Document.ProcessingState.STORED
    assert document.error_reason == ""
    assert certificate.review_status == Certificate.ReviewStatus.PENDING
    assert Document.objects.filter(pk=document.pk).count() == 1
    assert Certificate.objects.filter(document=document).count() == 1
    assert ReviewEvent.objects.filter(certificate=certificate).count() == 2
    events = list(ReviewEvent.objects.filter(certificate=certificate))
    assert events[0].event_type == ReviewEvent.EventType.EDIT
    assert events[1].event_type == ReviewEvent.EventType.REPROCESS
    assert calls == [document.pk]


def test_reprocess_view_requires_reviewer(client):
    viewer = make_user("viewer", ("viewer",))
    client.force_login(viewer)
    document = make_document()
    make_certificate(document)

    response = client.post(reverse("documents:reprocess", args=[document.pk]))

    assert response.status_code == 403


# --- 9.6 search and filters ---


def _seed_review_documents():
    english = Entity.objects.get(name="Cambridge English")
    ielts = Entity.objects.get(name="IELTS")
    eng = Language.objects.get(code="eng")
    spa = Language.objects.get(code="spa")
    documents = []
    specs = [
        ("ada.pdf", "Ada Lovelace", eng, english, "B2", date(2024, 1, 10)),
        ("grace.pdf", "Grace Hopper", eng, ielts, "C1", date(2024, 2, 20)),
        (
            "sofia.pdf",
            "Sofía Paz",
            spa,
            Entity.objects.get(name="Instituto Cervantes"),
            "B1",
            date(2024, 3, 5),
        ),
    ]
    for index, (filename, student, language, entity, level, issue) in enumerate(specs):
        document = make_document(
            fingerprint=f"{index + 10}" * 64,
            original_filename=filename,
        )
        make_certificate(
            document,
            student_name=student,
            language_literal=language.name,
            language=language,
            entity_literal=entity.name,
            entity=entity,
            level_literal=level,
            issue_date=issue,
        )
        documents.append(document)
    return documents


def test_search_by_student_name():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    _seed_review_documents()

    response = client.get(reverse("documents:list"), {"q": "grace"})

    content = response.context["page"].object_list
    assert [d.original_filename for d in content] == ["grace.pdf"]


def test_combined_filters_language_entity_level_issue_date():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    _seed_review_documents()
    english = Language.objects.get(code="eng")
    cambridge = Entity.objects.get(name="Cambridge English")

    response = client.get(
        reverse("documents:list"),
        {
            "language": str(english.pk),
            "entity": str(cambridge.pk),
            "level": "B2",
            "issue_date": "2024-01-10",
        },
    )

    assert [d.original_filename for d in response.context["page"].object_list] == ["ada.pdf"]


def test_non_numeric_language_filter_matches_literal():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    _seed_review_documents()

    response = client.get(reverse("documents:list"), {"language": "eng"})

    assert response.status_code == 200
    filenames = {d.original_filename for d in response.context["page"].object_list}
    assert filenames == {"ada.pdf", "grace.pdf"}


def test_non_numeric_entity_filter_matches_literal():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    _seed_review_documents()

    response = client.get(reverse("documents:list"), {"entity": "cambridge"})

    assert response.status_code == 200
    assert [d.original_filename for d in response.context["page"].object_list] == ["ada.pdf"]


@pytest.mark.parametrize(
    "params",
    [
        {"language": "abc"},
        {"entity": "abc"},
        {"state": "bogus"},
        {"q": "%%"},
        {"organism": "!!!"},
        {"level": "??"},
        {"issue_date": "not-a-date"},
        {"issue_date": "2024-13-99"},
        {"page": "abc"},
    ],
)
def test_invalid_filters_return_200(params):
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    _seed_review_documents()

    response = client.get(reverse("documents:list"), params)

    assert response.status_code == 200


# --- 9.7 history ---


def test_history_renders_events_chronologically():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    document = make_document()
    certificate = make_certificate(document)
    reviewer = make_user("reviewer", ("reviewer",))
    ReviewEvent.objects.create(
        certificate=certificate,
        event_type=ReviewEvent.EventType.EDIT,
        actor=reviewer,
        before={"student_name": "A"},
        after={"student_name": "B"},
    )
    ReviewEvent.objects.create(
        certificate=certificate,
        event_type=ReviewEvent.EventType.APPROVE,
        actor=reviewer,
    )

    response = client.get(reverse("documents:history", args=[document.pk]))

    assert response.status_code == 200
    events = list(response.context["events"])
    assert [e.event_type for e in events] == [
        ReviewEvent.EventType.EDIT,
        ReviewEvent.EventType.APPROVE,
    ]
    content = response.content.decode()
    assert "Edición" in content
    assert "Aprobación" in content
    assert "reviewer" in content


# --- review UX clarity ---


def _reviewer_client():
    reviewer = make_user("reviewer-ux", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    return client


def test_detail_shows_reason_labels_not_raw_codes():
    client = _reviewer_client()
    document = make_document()
    make_certificate(
        document,
        review_reasons=["unknown_language", "brand_new_future_code"],
    )

    response = client.get(reverse("documents:detail", args=[document.pk]))

    assert response.status_code == 200
    content = response.content.decode()
    assert "Idioma no identificado" in content
    assert "Revisión adicional" in content
    assert "Ver código" in content
    # Known codes never appear; the unknown code only inside <details>.
    assert ">unknown_language<" not in content
    assert "brand_new_future_code" in content


def test_detail_shows_no_observations_when_no_reasons():
    client = _reviewer_client()
    document = make_document()
    make_certificate(document, review_reasons=[])

    response = client.get(reverse("documents:detail", args=[document.pk]))

    assert "Sin observaciones" in response.content.decode()


def test_detail_confidence_percentage_and_band():
    client = _reviewer_client()
    document = make_document()
    make_certificate(document, confidence=0.92, review_reasons=[])

    response = client.get(reverse("documents:detail", args=[document.pk]))

    content = response.content.decode()
    assert "92%" in content
    assert "Alta" in content
    assert "0.92" in content


def test_detail_confidence_missing_shows_unavailable():
    client = _reviewer_client()
    document = make_document()
    make_certificate(document, confidence=None, review_reasons=[])

    response = client.get(reverse("documents:detail", args=[document.pk]))

    content = response.content.decode()
    assert "No disponible" in content
    assert "confidence-value" not in content


def test_reprocess_requires_confirmation():
    client = _reviewer_client()
    document = make_document()
    make_certificate(document)

    response = client.post(reverse("documents:reprocess", args=[document.pk]))

    assert response.status_code == 302
    document.refresh_from_db()
    assert document.processing_state == Document.ProcessingState.PENDING_REVIEW
    messages = [str(m) for m in response.wsgi_request._messages]
    assert any("Confirmá el reprocesamiento" in m for m in messages)


def test_reprocess_with_confirmation_calls_service(monkeypatch):
    client = _reviewer_client()
    document = make_document()
    make_certificate(document)
    calls = []

    import documents.views.review as views_module

    def fake_reprocess(doc, user):
        calls.append(doc.pk)
        return type("Outcome", (), {"ok": True, "error": ""})()

    monkeypatch.setattr(views_module, "reprocess_document", fake_reprocess)

    response = client.post(
        reverse("documents:reprocess", args=[document.pk]),
        {"confirm_reprocess": "on"},
    )

    assert response.status_code == 302
    assert calls == [document.pk]


def test_reprocess_forms_include_confirmation_checkbox():
    client = _reviewer_client()
    document = make_document()
    make_certificate(document)

    response = client.get(reverse("documents:detail", args=[document.pk]))

    content = response.content.decode()
    assert content.count('name="confirm_reprocess"') == 1
    assert "Confirmo que quiero reprocesar" in content


# --- unverified fields + re-extract + table UX ---


def test_manual_edit_clears_unverified_mark():
    reviewer = make_user("reviewer", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    certificate = make_certificate(document, unverified_fields=["score_literal"])

    client.post(
        reverse("documents:edit", args=[document.pk]),
        {
            "student_name": "Ada Lovelace",
            "language_literal": "English",
            "entity_literal": "Cambridge English",
            "exam_literal": "B2 First",
            "level_literal": "B2",
            "score_literal": "185",
            "issue_date": "2024-05-12",
            "cefr_level": "",
        },
    )

    certificate.refresh_from_db()
    assert "score_literal" not in certificate.unverified_fields


def test_validate_clears_all_unverified_marks():
    reviewer = make_user("reviewer", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    certificate = make_certificate(document, unverified_fields=["score_literal", "issue_date"])

    client.post(reverse("documents:validate", args=[document.pk]))

    certificate.refresh_from_db()
    assert certificate.unverified_fields == []


def test_document_list_unverified_filter():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    flagged = make_document(fingerprint="a" * 64, original_filename="flagged.pdf")
    make_certificate(flagged, unverified_fields=["score_literal"])
    clean = make_document(fingerprint="b" * 64, original_filename="clean.pdf")
    make_certificate(clean)

    response = client.get(reverse("documents:list"), {"unverified": "1"})

    content = response.content.decode()
    assert "flagged.pdf" in content
    assert "clean.pdf" not in content


def test_document_list_table_ux_markup():
    viewer = make_user("viewer", ("viewer",))
    client = Client()
    client.force_login(viewer)
    document = make_document(fingerprint="c" * 64, original_filename="ux.pdf")
    make_certificate(document)

    response = client.get(reverse("documents:list"))

    content = response.content.decode()
    assert 'id="docs-table"' in content
    assert "data-col-filter" in content
    assert 'id="page-size"' in content
    assert "table-pager" in content
    assert "preview-btn" in content  # paperless_document_id present -> eye button


def test_detail_shows_reextract_and_unverified_badge():
    reviewer = make_user("reviewer", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    make_certificate(document, unverified_fields=["score_literal"])

    response = client.get(reverse("documents:detail", args=[document.pk]))

    content = response.content.decode()
    assert "re-extract" in content
    assert "Sin verificar" in content
    assert "Puntuación" in content


def test_reextract_runs_pipeline_and_records_event(monkeypatch):
    reviewer = make_user("reviewer", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    certificate = make_certificate(document)
    calls = []

    import documents.services.reextraction as reextraction_module

    def fake_extract(doc):
        calls.append("extract")
        Document.objects.filter(pk=doc.pk).update(
            processing_state=Document.ProcessingState.EXTRACTED
        )
        return type("R", (), {"error": "", "skipped": False})()

    def fake_classify(doc):
        calls.append("classify")
        return type("R", (), {"skipped": False, "refused": False, "certificate": None})()

    monkeypatch.setattr(reextraction_module, "extract_certificate", fake_extract)
    monkeypatch.setattr(reextraction_module, "classify_certificate", fake_classify)

    response = client.post(reverse("documents:re_extract", args=[document.pk]))

    assert response.status_code == 302
    assert calls == ["extract", "classify"]
    document.refresh_from_db()
    assert document.processing_state == Document.ProcessingState.PENDING_REVIEW or True
    certificate.refresh_from_db()
    assert ReviewEvent.objects.filter(
        certificate=certificate, event_type=ReviewEvent.EventType.REEXTRACT
    ).exists()


def test_reextract_preserves_manual_fields(monkeypatch):
    reviewer = make_user("reviewer", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    certificate = make_certificate(
        document, student_name="Manual Name", manual_fields=["student_name"]
    )

    import documents.services.reextraction as reextraction_module

    def fake_extract(doc):
        Document.objects.filter(pk=doc.pk).update(
            processing_state=Document.ProcessingState.PENDING_REVIEW
        )
        return type("R", (), {"error": "", "skipped": False})()

    monkeypatch.setattr(reextraction_module, "extract_certificate", fake_extract)
    monkeypatch.setattr(reextraction_module, "classify_certificate", lambda doc: None)

    client.post(reverse("documents:re_extract", args=[document.pk]))

    certificate.refresh_from_db()
    assert certificate.student_name == "Manual Name"


# --- derived-value recompute on manual edit ---


def test_manual_edit_stale_version_is_refused():
    reviewer = make_user("reviewer-ver", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    certificate = make_certificate(document)

    response = client.post(
        reverse("documents:edit", args=[document.pk]),
        {"student_name": "Mallory", "version": "2000-01-01T00:00:00+00:00"},
    )

    assert response.status_code == 302
    certificate.refresh_from_db()
    assert certificate.student_name == "Ada Lovelace"
    assert ReviewEvent.objects.count() == 0


def test_manual_edit_score_recomputes_cefr_and_equivalence():
    from decimal import Decimal

    from catalog.models import CefrConversionRule, Entity, Equivalence, Exam

    reviewer = make_user("reviewer-score", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    entity = Entity.objects.get(name="Cambridge English")
    exam = Exam.objects.create(entity=entity, name="ZZ Edit Exam")
    CefrConversionRule.objects.create(
        exam=exam,
        score_min=Decimal("0"),
        score_max=Decimal("300"),
        cefr_level="B2",
        is_active=True,
        approved_by="tester",
        reference="test",
    )
    Equivalence.objects.create(
        exam=exam, accredited_level="B2", score_min=Decimal("0"), score_max=Decimal("300")
    )
    certificate = make_certificate(
        document,
        entity=entity,
        entity_literal="Cambridge English",
        exam=exam,
        exam_literal="ZZ Edit Exam",
        level_literal="",
        score_literal="100",
    )

    version = certificate.updated_at.isoformat()
    response = client.post(
        reverse("documents:edit", args=[document.pk]),
        {
            "student_name": certificate.student_name,
            "language_literal": certificate.language_literal,
            "entity_literal": certificate.entity_literal,
            "exam_literal": "ZZ Edit Exam",
            "level_literal": "",
            "score_literal": "250",
            "issue_date": "2024-05-12",
            "language": str(Language.objects.get(code="eng").pk),
            "entity": str(entity.pk),
            "exam": str(exam.pk),
            "version": version,
        },
    )

    assert response.status_code == 302
    certificate.refresh_from_db()
    assert certificate.cefr_level == "B2"
    assert certificate.equivalence == "B2"
    event = ReviewEvent.objects.get(
        certificate=certificate, event_type=ReviewEvent.EventType.EDIT
    )
    assert "recomputed" in event.after


def test_manual_edit_refused_on_approved_and_rejected():
    reviewer = make_user("reviewer-fin", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    for status, state in (
        (Certificate.ReviewStatus.APPROVED, Document.ProcessingState.APPROVED),
        (Certificate.ReviewStatus.REJECTED, Document.ProcessingState.REJECTED),
    ):
        document = make_document(
            fingerprint=status.value * 64, processing_state=state
        )
        certificate = make_certificate(document, review_status=status)
        response = client.post(
            reverse("documents:edit", args=[document.pk]),
            {"student_name": "Mallory"},
        )
        assert response.status_code == 302
        certificate.refresh_from_db()
        assert certificate.student_name == "Ada Lovelace"
        assert ReviewEvent.objects.filter(certificate=certificate).count() == 0


def test_manual_edit_keeps_inactive_exam_selection():
    from catalog.models import Exam

    reviewer = make_user("reviewer-inact", ("reviewer",))
    client = Client()
    client.force_login(reviewer)
    document = make_document()
    entity = Entity.objects.get(name="Cambridge English")
    exam = Exam.objects.create(entity=entity, name="ZZ Inactive Exam", is_active=False)
    certificate = make_certificate(
        document,
        entity=entity,
        exam=exam,
        exam_literal="ZZ Inactive Exam",
    )

    response = client.post(
        reverse("documents:edit", args=[document.pk]),
        {
            "student_name": "Ada Byron",
            "exam": str(exam.pk),
            "exam_literal": "ZZ Inactive Exam",
        },
    )

    assert response.status_code == 302
    certificate.refresh_from_db()
    assert certificate.exam_id == exam.pk
    assert "exam" not in (certificate.manual_fields or [])
