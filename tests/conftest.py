"""Shared test setup. Tests use a real PostgreSQL database, not a stand-in."""

import os
from datetime import datetime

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
os.environ["OPS_PASSWORD"] = "test-password-123"
os.environ["RUN_WORKER"] = "false"
os.environ["ANTHROPIC_API_KEY"] = ""  # tests never call the real AI model
os.environ["REMINDER_AFTER_MINUTES"] = "60"
os.environ["CONTACT_UNTIL_HOUR"] = "21"
os.environ["PII_ENCRYPTION_KEY"] = "test-key-test-key-test-key-test-key"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.api.eval import get_tms_factory  # noqa: E402
from app.conversation import schedule  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.db.session import get_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.tms import feed  # noqa: E402
from app.tms.client import TmsClient  # noqa: E402
from tests.fake_tms import KEY, FakeTms  # noqa: E402

MONDAY_10AM = datetime(2026, 12, 21, 10, tzinfo=schedule.INDIA)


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


@pytest.fixture
def clock(monkeypatch):
    """The current time in India. Tests change it with clock["now"] = ..."""
    current = {"now": MONDAY_10AM}
    monkeypatch.setattr(schedule, "india_now", lambda: current["now"])
    return current


@pytest.fixture
def tms(clock) -> FakeTms:
    return FakeTms(clock["now"].date())


class Chat:
    """Talks to the real evaluation endpoints, backed by the fake TMS."""

    def __init__(self, client: TestClient, tms: FakeTms):
        self.client, self.tms = client, tms
        elapsed = [0.0]

        def sleep(seconds: float) -> None:
            elapsed[0] += seconds

        def connect(key: str) -> TmsClient:
            return TmsClient(
                "https://tms.test",
                key,
                transport=tms.transport,
                sleep=sleep,
                clock=lambda: elapsed[0],
            )

        self.connect = connect
        client.app.dependency_overrides[get_tms_factory] = lambda: connect

    def start(self, awb: str = "DLV1", key: str = KEY) -> str:
        response = self.client.post(
            "/api/eval/conversations", json={"awb": awb, "tms_api_key": key}
        )
        assert response.status_code == 200, response.text
        self.id = response.json()["conversation_id"]
        return " ".join(message["text"] for message in response.json()["messages"])

    def say(self, text: str) -> str:
        response = self.client.post(
            f"/api/eval/conversations/{self.id}/messages", json={"text": text}
        )
        assert response.status_code == 200, response.text
        return " ".join(message["text"] for message in response.json()["messages"])


@pytest.fixture
def chat(client, tms, database):
    yield Chat(client, tms)
    with get_engine().begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())


@pytest.fixture
def desk(client, chat, monkeypatch) -> TestClient:
    """A signed-in dashboard user, with the dashboard and worker using the fake TMS."""
    monkeypatch.setattr(feed, "connect", chat.connect)
    form = {"name": "Priya", "password": "test-password-123"}
    assert client.post("/ops/login", data=form).url.path == "/ops"
    return client
