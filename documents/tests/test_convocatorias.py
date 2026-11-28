"""Convocatoria lifecycle, intake assignment, and list filtering."""

import pytest
from django.contrib.auth.models import Group, User
from django.urls import reverse

from documents.models import Convocatoria
from documents.services.convocatorias import create_convocatoria, current_convocatoria
from documents.tests.factories import make_document

pytestmark = pytest.mark.django_db


def make_user(username: str, roles: tuple[str, ...] = ()) -> User:
    user = User.objects.create_user(username, password="password")
    for role in roles:
        group, _ = Group.objects.get_or_create(name=role)
        user.groups.add(group)
    return user


def test_create_convocatoria_closes_previous():
    first = create_convocatoria("Conv 2026-1")
    assert first.is_open
    assert current_convocatoria() == first

    second = create_convocatoria("Conv 2026-2")
    first.refresh_from_db()
    assert first.closed_at is not None
    assert second.is_open
    assert current_convocatoria() == second
    assert Convocatoria.objects.filter(closed_at__isnull=True).count() == 1


def test_create_convocatoria_requires_name():
    with pytest.raises(ValueError):
        create_convocatoria("   ")


def test_document_npa_populated_from_filename():
    doc = make_document(original_filename="2024ERASMUSWF29402-cert.pdf")
    assert doc.npa == "WF29402"
    doc2 = make_document(original_filename="plain.pdf")
    assert doc2.npa == ""


def test_list_defaults_to_current_convocatoria(client):
    reviewer = make_user("rev", ("reviewer",))
    conv = create_convocatoria("Actual")
    in_conv = make_document(original_filename="a.pdf", convocatoria=conv)
    make_document(original_filename="b.pdf")

    client.force_login(reviewer)
    response = client.get(reverse("documents:list"))
    assert response.status_code == 200
    rows = list(response.context["page"])
    assert [d.pk for d in rows] == [in_conv.pk]

    # Explicit "all" shows both.
    response = client.get(reverse("documents:list") + "?convocatoria=")
    assert len(list(response.context["page"])) == 2

    # "none" shows only unassigned.
    response = client.get(reverse("documents:list") + "?convocatoria=none")
    assert len(list(response.context["page"])) == 1


def test_npa_search_matches_documents(client):
    user = make_user("searcher", ("viewer",))
    make_document(original_filename="2024ERASMUSWF29402-one.pdf")
    make_document(original_filename="2024ERASMUSXX99999-two.pdf")
    make_document(original_filename="other.pdf")

    client.force_login(user)
    response = client.get(reverse("documents:list") + "?q=WF29402")
    rows = list(response.context["page"])
    assert len(rows) == 1
    assert rows[0].npa == "WF29402"


def test_convocatoria_admin_requires_reviewer(client):
    viewer = make_user("vc-viewer", ("viewer",))
    reviewer = make_user("vc-reviewer", ("reviewer",))
    url = reverse("documents:convocatorias")

    client.force_login(viewer)
    assert client.get(url).status_code == 403
    assert client.post(url, {"action": "create", "name": "X"}).status_code == 403

    client.force_login(reviewer)
    assert client.get(url).status_code == 200
    response = client.post(url, {"action": "create", "name": "Conv T"})
    assert response.status_code == 302
    assert Convocatoria.objects.filter(name="Conv T", closed_at__isnull=True).exists()
