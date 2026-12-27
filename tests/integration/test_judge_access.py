"""The judges' login and the switch for the evaluation API."""

import pytest
from pydantic import SecretStr

from app.config import get_settings
from app.tms import feed
from app.web import ops
from tests.fake_tms import KEY

JUDGE = "judge-password-1"


@pytest.fixture
def judge(client, chat, monkeypatch):
    ops._failed_logins.clear()
    monkeypatch.setattr(feed, "connect", chat.connect)
    monkeypatch.setattr(get_settings(), "judge_password", SecretStr(JUDGE))
    client.post("/ops/login", data={"name": "Asha", "password": JUDGE})
    return client


def test_judge_can_use_the_dashboard(judge, chat, tms):
    tms.add()
    chat.start()
    assert "DLV1" in judge.get("/ops").text
    assert judge.get("/ops/analytics").status_code == 200
    page = judge.post("/ops/shipments/DLV1/take-over").text
    assert "With a person" in page
    assert "Asha (judge): took over" in page
    judge.post("/ops/shipments/DLV1/message", data={"text": "Hello from the desk"})
    assert "Hello from the desk" in judge.get(f"/chat/{chat.id}").text


def test_judge_cannot_reveal_phone_numbers(judge, chat, tms):
    tms.add()
    chat.start()
    page = judge.get("/ops/shipments/DLV1").text
    assert "98••••••10" in page
    assert ">Show</button>" not in page
    refused = judge.post("/ops/shipments/DLV1/phone")
    assert refused.status_code == 403
    assert "9876543210" not in refused.text


def test_signing_in_as_the_desk_afterwards_removes_the_limit(judge, chat, tms):
    tms.add()
    chat.start()
    judge.post("/ops/login", data={"name": "Priya", "password": "test-password-123"})
    assert judge.post("/ops/shipments/DLV1/phone").text == "9876543210"


def test_judge_login_is_off_without_a_password(client, chat):
    ops._failed_logins.clear()
    for password in (JUDGE, "", "None"):
        response = client.post("/ops/login", data={"name": "Asha", "password": password})
        assert response.status_code in (401, 422), password
    ops._failed_logins.clear()


def test_evaluation_api_can_be_switched_off(client, chat, tms, monkeypatch):
    tms.add()
    chat.start()
    monkeypatch.setattr(get_settings(), "eval_api_enabled", False)
    start = client.post("/api/eval/conversations", json={"awb": "DLV1", "tms_api_key": KEY})
    message = client.post(f"/api/eval/conversations/{chat.id}/messages", json={"text": "yes"})
    assert (start.status_code, message.status_code) == (404, 404)


def test_evaluation_api_is_on_unless_switched_off():
    assert type(get_settings()).model_fields["eval_api_enabled"].default is True
