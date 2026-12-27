"""Settings, read from environment variables (or a local .env file)."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        hide_input_in_errors=True,  # a mistyped password or key must not reach the logs
    )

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

    # The pilot's own TMS key, used for the live NDR list. If empty, the app creates a sandbox
    # tenant for itself on first use and stores that key encrypted. Evaluators send their own keys.
    tms_api_key: SecretStr | None = None

    # Shared password for the operations dashboard. Without it the dashboard stays closed.
    ops_password: SecretStr | None = Field(default=None, min_length=12)

    # Optional. With a key, an AI model helps with messages the rules cannot understand.
    anthropic_api_key: SecretStr | None = None
    ai_model: Literal["claude-opus-5-6", "claude-haiku-5-5"] = "claude-opus-5-6"
    # The evaluation API is public, so limit what a stranger could make us spend.
    ai_calls_per_day: int = Field(default=300, ge=0)
    ai_calls_per_conversation: int = Field(default=10, ge=0)
    inr_per_usd: float = 90  # approximate; used only for the dashboard's cost figure

    run_worker: bool = True
    # The brief asks for one reminder but gives no delay or hours, so these are our choices.
    reminder_after_minutes: int = 60
    contact_from_hour: int = 9
    contact_until_hour: int = 21
    # What one outgoing message costs. Our own chat page is free; set this for a paid channel such
    # as WhatsApp or SMS so the dashboard's cost per rescue stays correct.
    message_cost_inr: float = Field(default=0, ge=0)
    # The brief asks for contact within 30 minutes of a failed attempt.
    outreach_window_minutes: int = 30

    @field_validator("tms_api_key", "ops_password", "anthropic_api_key", mode="before")
    @classmethod
    def blank_means_unset(cls, value: object) -> object:
        return value or None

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
        url = value.get_secret_value().strip()
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+psycopg://" + url.removeprefix(prefix)
        if not url.startswith("postgresql+psycopg://"):
            raise ValueError("DATABASE_URL must be a PostgreSQL URL")
        return SecretStr(_without_neon_pooler(url))


def _without_neon_pooler(url: str) -> str:
    """Neon offers a pooled address by default, but its pooler does not support the session locks
    that stop double bookings. The same address without "-pooler" connects directly."""
    credentials, at, rest = url.rpartition("@")
    host, slash, database = rest.partition("/")
    if ".neon.tech" in host:
        host = host.replace("-pooler.", ".", 1)
    return credentials + at + host + slash + database


@lru_cache
def get_settings() -> Settings:
    return Settings()
