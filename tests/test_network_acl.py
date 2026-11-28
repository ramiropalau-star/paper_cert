import pytest

pytestmark = pytest.mark.django_db


@pytest.fixture
def allowed_networks(settings):
    settings.APP["allowed_networks"] = ["10.0.0.0/8", "192.168.1.10"]
    yield
    settings.APP["allowed_networks"] = []


def test_no_allowed_networks_permits_everyone(client):
    assert client.get("/").status_code == 302


def test_allowed_network_permits_matching_ip(client, allowed_networks):
    response = client.get("/", REMOTE_ADDR="10.20.30.40")
    assert response.status_code == 302


def test_allowed_network_blocks_other_ips(client, allowed_networks):
    response = client.get("/", REMOTE_ADDR="172.16.0.5")
    assert response.status_code == 403


def test_single_ip_entry_matches_exact_host(client, allowed_networks):
    assert client.get("/", REMOTE_ADDR="192.168.1.10").status_code == 302
    assert client.get("/", REMOTE_ADDR="192.168.1.11").status_code == 403


def test_x_forwarded_for_is_used_when_present(client, allowed_networks):
    response = client.get(
        "/",
        REMOTE_ADDR="127.0.0.1",
        HTTP_X_FORWARDED_FOR="10.1.2.3, 10.9.9.9",
    )
    assert response.status_code == 302


def test_internal_and_health_endpoints_are_exempt(client, allowed_networks):
    # Internal endpoints are token-guarded; the ACL must not break them.
    assert client.get("/internal/healthz", REMOTE_ADDR="172.16.0.5").status_code != 403
    assert client.get("/healthz", REMOTE_ADDR="172.16.0.5").status_code == 200
    assert client.get("/readyz", REMOTE_ADDR="172.16.0.5").status_code != 403


def test_invalid_network_entries_do_not_crash(client, settings):
    settings.APP["allowed_networks"] = ["not-a-network", "10.0.0.0/8"]
    try:
        assert client.get("/", REMOTE_ADDR="10.1.1.1").status_code == 302
        assert client.get("/", REMOTE_ADDR="8.8.8.8").status_code == 403
    finally:
        settings.APP["allowed_networks"] = []
