import pytest
from sqlalchemy import create_engine

from app.api import health


def test_live(client):
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-ID"]


def test_ready_with_migrated_database(client, database):
    assert client.get("/health/ready").status_code == 200


@pytest.mark.parametrize("problem", ["unreachable", "not_migrated"])
def test_not_ready(client, database, monkeypatch, problem):
    if problem == "unreachable":
        engine = create_engine("postgresql+psycopg://x:x@127.0.0.1:1/x")
    else:
        # A schema with no tables looks like a database that was never migrated.
        engine = create_engine(
            health.get_engine().url, connect_args={"options": "-c search_path=empty"}
        )
    monkeypatch.setattr(health, "get_engine", lambda: engine)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    engine.dispose()
