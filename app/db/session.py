"""Database connection."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url.get_secret_value(),
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True,  # replace connections the server has dropped
        hide_parameters=True,  # keep customer data out of database error messages
        connect_args={"connect_timeout": 5},
    )


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request. Callers commit explicitly."""
    with Session(get_engine()) as session:
        yield session
