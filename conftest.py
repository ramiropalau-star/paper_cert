import pytest
from django.conf import settings
from django.db import connection


@pytest.fixture(autouse=True)
def _skip_postgres_marked_tests(request):
    """Skip ``postgres``-marked tests unless the test database is Postgres."""
    if request.node.get_closest_marker("postgres") and connection.vendor != "postgresql":
        pytest.skip("postgres-marked test requires TEST_DATABASE_URL")


@pytest.fixture
def app_settings(monkeypatch):
    """Override nested settings.APP values with automatic restore on teardown."""

    class _AppSettings:
        @staticmethod
        def set(key, value):
            monkeypatch.setitem(settings.APP, key, value)

    return _AppSettings()
