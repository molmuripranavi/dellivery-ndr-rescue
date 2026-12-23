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


def test_production_refuses_the_example_encryption_key():
    with pytest.raises(ValidationError, match="generate a real one"):
        Settings(
            app_env="production",
            database_url="postgresql://u:p@host/db",
            pii_encryption_key="local-development-only-not-a-real-secret",
            _env_file=None,
        )


def _url(value: str) -> str:
    settings = Settings(database_url=value, pii_encryption_key="k" * 32, _env_file=None)
    return settings.database_url.get_secret_value()


def test_neon_pooled_address_becomes_direct():
    pooled = (
        "postgresql://u:p-pooler.x@ep-a-1-pooler.ap-southeast-1.aws.neon.tech/db?sslmode=require"
    )
    assert _url(f" {pooled}\n") == (
        "postgresql+psycopg://u:p-pooler.x@ep-a-1.ap-southeast-1.aws.neon.tech/db?sslmode=require"
    )


@pytest.mark.parametrize("value", ["sqlite:///local.db", "psql 'postgresql://u:hunter2@h/db'"])
def test_other_databases_are_refused_without_showing_the_value(value):
    with pytest.raises(ValidationError) as error:
        _url(value)
    assert "must be a PostgreSQL URL" in str(error.value)
    assert "hunter2" not in str(error.value)
    assert "local.db" not in str(error.value)
