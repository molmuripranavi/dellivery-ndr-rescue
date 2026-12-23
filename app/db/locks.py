"""Locks that work across all requests, threads and servers."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text

from app.db.session import get_lock_engine


@contextmanager
def one_at_a_time(awb: str) -> Iterator[None]:
    """Handle one request per shipment at a time, across all servers."""
    with get_lock_engine().connect() as connection:
        connection.execute(text("SELECT pg_advisory_lock(hashtextextended(:awb, 0))"), {"awb": awb})
        connection.commit()
        try:
            yield
        finally:
            connection.execute(
                text("SELECT pg_advisory_unlock(hashtextextended(:awb, 0))"), {"awb": awb}
            )
            connection.commit()


@contextmanager
def only_one_worker() -> Iterator[bool]:
    """Yields False if another server's background worker is already running."""
    with get_lock_engine().connect() as connection:
        name = {"name": "background-worker"}
        query = "SELECT pg_try_advisory_lock(hashtextextended(:name, 1))"
        acquired = bool(connection.execute(text(query), name).scalar())
        connection.commit()
        try:
            yield acquired
        finally:
            if acquired:
                query = "SELECT pg_advisory_unlock(hashtextextended(:name, 1))"
                connection.execute(text(query), name)
                connection.commit()
