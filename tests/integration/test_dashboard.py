import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditEntry, Conversation
from app.db.session import get_engine
from app.web import ops


@pytest.fixture(autouse=True)
def reset_login_limit():
    ops._failed_logins.clear()


def audit() -> list[tuple[str, str]]:
    with Session(get_engine()) as session:
        rows = session.scalars(select(AuditEntry).order_by(AuditEntry.id))
        return [(row.actor, row.action) for row in rows]


def tile(page: str, name: str) -> str:
    return re.search(rf"<dt>{name}</dt><dd>(.*?)</dd>", page).group(1)


@pytest.mark.parametrize("path", ["/ops", "/ops/shipments/DLV1", "/ops/shipments/DLV1/thread"])
def test_needs_sign_in(client, chat, path):
    assert client.get(path).url.path == "/ops/login"
    part = client.get(path, headers={"HX-Request": "true"})
    assert part.status_code == 401
    assert part.headers["HX-Redirect"] == "/ops/login"


def test_actions_need_sign_in(client, chat, tms):
    tms.add()
    chat.start()
    client.post("/ops/shipments/DLV1/take-over")
    assert audit() == []


def test_wrong_password_and_too_many_attempts(client, chat):
    form = {"name": "Priya", "password": "wrong"}
    assert [client.post("/ops/login", data=form).status_code for _ in range(11)] == [401] * 10 + [
        429
    ]


def test_requests_from_other_sites_are_refused(desk, chat, tms):
    tms.add()
    chat.start()
    headers = {"Origin": "https://evil.example"}
    assert desk.post("/ops/shipments/DLV1/take-over", headers=headers).status_code == 403


def test_list_filters_and_metrics(desk, chat, tms):
    tms.add("DLVA", city="Pune")
    tms.add("DLVB", reason="CUSTOMER_REFUSED", city="Delhi")
    tms.add("DLVC", language="ta")
    chat.start("DLVA")
    chat.say("tomorrow morning")
    chat.say("yes")
    chat.start("DLVB")
    chat.say("I want a human")
    chat.start("DLVC")

    def shown(query=""):
        return set(re.findall(r">(DLV\w)</a>", desk.get(f"/ops?{query}").text))

    assert shown() == {"DLVA", "DLVB", "DLVC"}
    assert shown("view=rescued") == {"DLVA"}
    assert shown("view=attention") == {"DLVB"}
    assert shown("view=active") == {"DLVC"}
    assert shown("view=new") == set()
    assert shown("reason=CUSTOMER_REFUSED") == {"DLVB"}
    assert shown("language=ta") == {"DLVC"}
    assert shown("q=pune") == {"DLVA"}
    assert shown("q=%25") == set(), "search text is not treated as a pattern"
    page = desk.get("/ops").text
    assert tile(page, "Rescued") == "1"
    assert tile(page, "Contacted") == "3"
    assert tile(page, "Total NDR shipments") == "3"
    assert tile(page, "Resolved") == "1"
    assert tile(page, "Pending") == "2"
    assert "Sandbox data" in page
    assert tile(page, "Needs attention") == "1"
    assert tile(page, "Cost per rescue") == "₹0.00"
    assert "33% of contacted" in page
    assert "67% replied" in page


def test_takeover_reply_and_give_back(desk, chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    page = desk.post("/ops/shipments/DLV1/take-over").text
    assert "With a person" in page
    assert chat.say("yes") == "", "the agent stays silent while a person has the conversation"
    assert tms.events() == []

    page = desk.post("/ops/shipments/DLV1/message", data={"text": "Hello, this is Priya"}).text
    assert "Hello, this is Priya" in page
    assert "Hello, this is Priya" in desk.get(f"/chat/{chat.id}").text

    desk.post("/ops/shipments/DLV1/give-back")
    assert chat.say("yes").startswith("Done.")
    actions = ["TOOK_OVER", "SENT_MESSAGE", "GAVE_BACK"]
    assert audit() == [("Priya", action) for action in actions]


def test_desk_cannot_promise_money(desk, chat, tms):
    tms.add()
    chat.start()
    desk.post("/ops/shipments/DLV1/take-over")
    page = desk.post(
        "/ops/shipments/DLV1/message", data={"text": "We will give you a full refund"}
    ).text
    assert "Not sent" in page
    assert "full refund" not in page


def test_desk_must_take_over_before_writing(desk, chat, tms):
    tms.add()
    chat.start()
    page = desk.post("/ops/shipments/DLV1/message", data={"text": "hello"}).text
    assert "Take over the conversation first" in page


def test_stop_during_takeover_blocks_the_desk(desk, chat, tms):
    tms.add()
    chat.start()
    desk.post("/ops/shipments/DLV1/take-over")
    chat.say("STOP")
    assert tms.events() == ["CUSTOMER_OPTED_OUT"]
    for action in ("take-over", "message", "give-back"):
        response = desk.post(f"/ops/shipments/DLV1/{action}", data={"text": "one more thing"})
        assert response.status_code == 409


def test_phone_is_hidden_until_asked_for_and_that_is_recorded(desk, chat, tms):
    tms.add()
    chat.start()
    page = desk.get("/ops/shipments/DLV1").text
    assert "9876543210" not in page
    assert "98••••••10" in page
    assert desk.post("/ops/shipments/DLV1/phone").text == "9876543210"
    assert audit() == [("Priya", "VIEWED_PHONE")]


def test_shipment_history_and_live_timeline(desk, chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    chat.say("yes")
    page = desk.get("/ops/shipments/DLV1").text
    assert "Delivery slot: confirmed" in page
    assert "Reattempt scheduled" in desk.get("/ops/shipments/DLV1/timeline").text
    tms.faults = ["500"] * 100
    assert "not responding" in desk.get("/ops/shipments/DLV1/timeline").text


def test_customer_text_cannot_run_as_code(desk, chat, tms):
    tms.add()
    chat.start()
    chat.say("<script>alert(1)</script>")
    for path in ("/ops/shipments/DLV1", f"/chat/{chat.id}"):
        page = desk.get(path)
        assert "<script>alert" not in page.text
        assert "default-src 'self'" in page.headers["Content-Security-Policy"]


def test_create_test_delivery_and_chat_on_the_customer_page(desk, chat, tms):
    page = desk.post("/ops/test-ndr", data={"reason": "COD_NOT_READY", "language": "en"})
    awb = page.url.path.rsplit("/", 1)[1]
    desk.post(f"/ops/shipments/{awb}/start")
    with Session(get_engine()) as session:
        conversation_id = session.scalars(select(Conversation.id)).one()
    customer = TestClient(desk.app)  # not signed in
    for message in ("tomorrow morning", "yes"):
        page = customer.post(f"/chat/{conversation_id}", data={"text": message})
    assert "Done." in page.text
    assert 'hx-swap-oob="true"' in page.text, "the message box is cleared after sending"
    assert tms.events(awb) == ["REATTEMPT_SCHEDULED"]


def test_page_reloads_when_the_state_changes(desk, chat, tms):
    tms.add()
    chat.start()
    url = "/ops/shipments/DLV1/thread?state="
    assert "HX-Refresh" not in desk.get(url + "OPEN").headers
    chat.say("STOP")
    assert desk.get(url + "OPEN").headers["HX-Refresh"] == "true"


def test_unknown_pages(desk, chat):
    assert desk.get("/ops/shipments/NOPE").status_code == 404
    assert desk.get("/chat/00000000-0000-0000-0000-000000000000").status_code == 404
