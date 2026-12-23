import json

import pytest

from app.logging import JsonFormatter


@pytest.fixture
def lines(caplog, client):
    caplog.set_level("INFO")
    return lambda: [JsonFormatter().format(r) for r in caplog.records if r.name == "app.main"]


def test_url_values_are_not_logged(client, lines):
    client.get("/health/live?address=12-MG-Road")
    client.get("/unknown/12-MG-Road")
    output = lines()
    assert [json.loads(line)["route"] for line in output] == ["/health/live", "unmatched"]
    assert "MG-Road" not in "".join(output)


def test_crash_returns_safe_error(client, lines):
    @client.app.get("/crash")
    def crash():
        raise RuntimeError("customer lives at 12 MG Road")

    response = client.get("/crash")
    assert response.status_code == 500
    assert response.json()["detail"] == "Internal server error"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert "MG Road" not in response.text + "".join(lines())
