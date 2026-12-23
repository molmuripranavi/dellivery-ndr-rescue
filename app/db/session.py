"""Database connection."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return _create_engine()


@lru_cache
def get_lock_engine() -> Engine:
    """Connections used only to hold per-shipment locks.

    They are separate because a request holds its lock while it uses a normal connection. With one
    shared pool, enough simultaneous requests could take every connection and wait forever.
    """
    return _create_engine()


def _create_engine() -> Engine:
    return create_engine(
        get_settings().database_url.get_secret_value(),
        pool_size=5,
        max_overflow=15,
        pool_timeout=60,
        pool_pre_ping=True,  # replace connections the server has dropped
        hide_parameters=True,  # keep customer data out of database error messages
        # A free Neon database sleeps when idle and needs a moment to wake.
        connect_args={"connect_timeout": 15},
    )


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request. Callers commit explicitly."""
    with Session(get_engine()) as session:
        yield session
