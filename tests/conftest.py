"""Shared test setup. Tests use a real PostgreSQL database, not a stand-in."""

import os

import psycopg
import pytest
from sqlalchemy.engine import make_url

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://ndr:ndr@localhost:5432/ndr_test"
)
# Tests erase this database, so refuse to touch one that is not clearly for testing.
_url = make_url(TEST_DATABASE_URL)
if not (_url.database or "").endswith("_test"):
    raise RuntimeError("TEST_DATABASE_URL must name a database ending in _test")

# Set before any app module is imported, because app.main reads settings on import.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_ENV"] = "test"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db.session import get_engine  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config("alembic.ini")


@pytest.fixture(scope="session")
def database(alembic_config: Config) -> None:
    """Create an empty test database and apply every migration."""
    admin_url = _url.set(drivername="postgresql", database="postgres")
    with psycopg.connect(admin_url.render_as_string(hide_password=False), autocommit=True) as conn:
        name = psycopg.sql.Identifier(_url.database)
        conn.execute(psycopg.sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        conn.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(name))
    command.upgrade(alembic_config, "head")


@pytest.fixture
def session(database: None):
    """A database session whose changes are undone after each test."""
    with get_engine().connect() as connection:
        transaction = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as db_session:
            yield db_session
        transaction.rollback()


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())
