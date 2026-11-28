import pytest
from django.conf import settings


@pytest.fixture
def app_settings(monkeypatch):
    """Override nested settings.APP values with automatic restore on teardown."""

    class _AppSettings:
        @staticmethod
        def set(key, value):
            monkeypatch.setitem(settings.APP, key, value)

    return _AppSettings()
