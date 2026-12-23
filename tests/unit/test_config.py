import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_postgres_urls_use_psycopg(scheme):
    settings = Settings(database_url=f"{scheme}://u:p@host/db", _env_file=None)
    assert settings.database_url.get_secret_value() == "postgresql+psycopg://u:p@host/db"


def test_other_databases_are_rejected():
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite:///x.db", _env_file=None)


def test_database_url_is_required(monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_password_is_not_shown_when_printed():
    assert "hunter2" not in repr(Settings(database_url="postgresql://u:hunter2@h/db"))
