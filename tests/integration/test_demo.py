"""The public demo chat on the home page."""

import re

import pytest
from sqlalchemy import text

from app.db.session import get_engine
from app.web import demo
from app.web.demo import ADDRESS_SUGGESTION, SUGGESTIONS


@pytest.fixture
def visitor(client, chat):
    """Opens a demo chat and returns a function that sends messages in it."""

    def start(reason="CUSTOMER_NOT_REACHABLE", language="en"):
        page = client.post("/demo", data={"reason": reason, "language": language})
        assert page.status_code == 200
        visitor_id = re.search(r'hx-post="/demo/([0-9a-f-]+)"', page.text)[1]

        def say(message):
            return client.post(f"/demo/{visitor_id}", data={"text": message})

        say.page = page
        return say

    return start


@pytest.mark.parametrize("language", list(SUGGESTIONS))
@pytest.mark.parametrize(("choice", "event"), [
    (0, "REATTEMPT_SCHEDULED"), (1, "PAYMENT_LINK_SENT"), (2, "RTO_CONFIRMED"),
])  # fmt: skip
def test_each_suggestion_works_in_each_language(visitor, tms, language, choice, event):
    say = visitor(language=language)
    awb = list(tms.shipments)[-1]
    slot, pay, refuse, yes, _ = SUGGESTIONS[language]
    first = say([slot, pay, refuse][choice])
    assert tms.events(awb) == [], "nothing is saved before the yes"
    assert 'id="record"' not in first.text
    done = say(yes)
    assert tms.events(awb) == [event]
    assert 'id="record"' in done.text and event.replace("_", " ").capitalize() in done.text


def test_suggested_address_works(visitor, tms):
    say = visitor("ADDRESS_ISSUE")
    awb = list(tms.shipments)[-1]
    suggestion = ADDRESS_SUGGESTION + tms.shipments[awb]["address"]["pincode"]
    assert suggestion in say.page.text
    say(suggestion)
    say("Yes")
    assert tms.events(awb) == ["ADDRESS_UPDATED"]


def test_stop_ends_the_chat_but_not_other_demos(visitor, tms):
    say = visitor()
    page = say("STOP")
    assert "will not message this customer again" in page.text
    assert 'name="text"' not in page.text
    assert "Send" in visitor().page.text


def test_demo_chats_stay_out_of_the_dashboard(desk, visitor, tms):
    before = desk.get("/ops").text
    say = visitor()
    say(SUGGESTIONS["en"][0])
    say("Yes")
    after = desk.get("/ops").text
    assert list(tms.shipments)[-1] not in after
    tiles = re.compile(r"<dd>(.*?)</dd>", re.S)
    assert tiles.findall(before) == tiles.findall(after)


def test_visitor_text_is_escaped(visitor):
    assert "<script>x" not in visitor()("<script>x</script>").text


def test_limits(visitor, client, monkeypatch):
    monkeypatch.setattr(demo, "MESSAGES_PER_CHAT", 1)
    say = visitor()
    say("hello")
    assert "reached its limit" in say("hello").text
    monkeypatch.setattr(demo, "STARTS_PER_MINUTE", 1)
    page = client.post("/demo", data={"reason": "COD_NOT_READY", "language": "en"})
    assert "Many people" in page.text


def test_only_demo_chats_can_be_used(client, chat, tms):
    tms.add()
    chat.start()
    assert client.post(f"/demo/{chat.id}", data={"text": "hi"}).status_code == 404


def test_other_websites_cannot_start_chats(client, chat):
    form = {"reason": "COD_NOT_READY", "language": "en"}
    headers = {"origin": "https://elsewhere.example"}
    assert client.post("/demo", data=form, headers=headers).status_code == 403


def test_uses_its_own_sandbox_tenant(visitor):
    visitor()
    with get_engine().connect() as connection:
        names = connection.scalars(text("SELECT name FROM stored_secrets")).all()
    assert names == ["demo_tms_api_key"]


def test_status_follows_the_real_state(visitor, tms):
    def marks(page):
        return re.findall(r'<li class="(done|now|next|bad)">', page.text)

    say = visitor()
    assert marks(say.page) == ["done", "done", "now", "next", "next"]
    page = say(SUGGESTIONS["en"][0])
    assert marks(page) == ["done", "done", "done", "now", "next"]
    assert "Waiting for your yes" in page.text and "has not been saved yet" in page.text
    page = say("Yes")
    assert marks(page) == ["done"] * 5
    assert "Confirmed by the TMS" in page.text and "Waiting for your yes" not in page.text


def test_a_failed_save_is_never_shown_as_saved(visitor, tms):
    say = visitor()
    say(SUGGESTIONS["en"][0])
    tms.faults = ["500"] * 100
    page = say("Yes")
    assert tms.events(list(tms.shipments)[-1]) == []
    assert "Confirmed by the TMS" not in page.text
