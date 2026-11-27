import importlib
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured


def reload_settings():
    sys.modules.pop("config.settings", None)
    return importlib.import_module("config.settings")


@pytest.fixture(autouse=True)
def _cleanup():
    yield
    sys.modules.pop("config.settings", None)


def test_missing_secret_key_in_production_raises(monkeypatch):
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    monkeypatch.setenv("DJANGO_DEBUG", "False")
    with pytest.raises(ImproperlyConfigured):
        reload_settings()


def test_database_url_selects_postgres(monkeypatch):
    monkeypatch.setenv("DJANGO_SECRET_KEY", "k")
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@dbhost:5432/inv")
    db = reload_settings().DATABASES["default"]
    assert "postgresql" in db["ENGINE"] and db["HOST"] == "dbhost" and db["NAME"] == "inv"


def test_default_database_is_sqlite(monkeypatch):
    monkeypatch.setenv("DJANGO_SECRET_KEY", "k")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert reload_settings().DATABASES["default"]["ENGINE"].endswith("sqlite3")
