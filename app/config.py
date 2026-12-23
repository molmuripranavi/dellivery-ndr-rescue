"""Settings, read from environment variables (or a local .env file)."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # No default: a missing database should stop the app at startup, not later.
    # SecretStr keeps the password out of printed settings.
    database_url: SecretStr = Field(min_length=1)

    # Encrypts messages, addresses and TMS keys in the database.
    # Changing it makes existing data unreadable.
    pii_encryption_key: SecretStr = Field(min_length=32)

    tms_base_url: str = "https://d2fx6o52qv8n2b.cloudfront.net"
    # The longest one TMS operation may take, including every retry.
    tms_deadline_seconds: float = 40

    @model_validator(mode="after")
    def production_needs_its_own_key(self) -> Self:
        if self.app_env == "production" and "not-a-real-secret" in (
            self.pii_encryption_key.get_secret_value()
        ):
            raise ValueError("PII_ENCRYPTION_KEY is the public example value; generate a real one")
        return self

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: SecretStr) -> SecretStr:
        """Hosts hand out postgres:// URLs; SQLAlchemy needs the driver named."""
        url = value.get_secret_value()
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+psycopg://" + url.removeprefix(prefix)
        if not url.startswith("postgresql+psycopg://"):
            raise ValueError("DATABASE_URL must be a PostgreSQL URL")
        return SecretStr(url)


@lru_cache
def get_settings() -> Settings:
    return Settings()
