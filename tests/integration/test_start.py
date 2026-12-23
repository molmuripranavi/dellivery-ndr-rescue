import pytest
import uvicorn

from app import start


def test_updates_the_database_then_serves_on_the_given_port(database, monkeypatch):
    served = {}
    monkeypatch.setenv("PORT", "10000")
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: served.update(options, app=app))
    start.main()
    assert served == {"app": "app.main:app", "host": "0.0.0.0", "port": 10000}  # noqa: S104


def test_does_not_serve_if_the_update_fails(monkeypatch):
    def fail(*_):
        raise RuntimeError("update failed")

    monkeypatch.setattr(start.command, "upgrade", fail)
    monkeypatch.setattr(uvicorn, "run", lambda *_, **__: pytest.fail("must not serve"))
    with pytest.raises(RuntimeError):
        start.main()
