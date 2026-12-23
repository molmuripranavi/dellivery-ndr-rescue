"""NDR sync, first contact, the single reminder, and finishing uncertain TMS changes."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app import worker
from app.db.models import Conversation, Message, NdrEvent, TmsWrite
from app.db.session import get_engine
from app.tms import feed

pytestmark = pytest.mark.usefixtures("desk")


def sync(chat, tms_key="tms_test_key"):
    with Session(get_engine()) as session, chat.connect(tms_key) as tms:
        return feed.sync_all(session, tms, sleep=lambda _: None)


def conversation() -> Conversation:
    with Session(get_engine()) as session:
        return session.scalars(select(Conversation)).one()


def said() -> list[tuple[str, str]]:
    with Session(get_engine()) as session:
        return [(m.sender, m.body) for m in session.scalars(select(Message).order_by(Message.id))]


def time_passes(minutes: int) -> None:
    with get_engine().begin() as connection:
        delta = timedelta(minutes=minutes)
        connection.execute(
            update(Conversation).values(last_message_at=Conversation.last_message_at - delta)
        )
        connection.execute(update(TmsWrite).values(updated_at=TmsWrite.updated_at - delta))


def just_failed(tms, awb="DLV1", minutes_ago=5, **kwargs):
    tms.add(awb, **kwargs)
    at = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    tms.ndrs[awb]["attempted_at"] = at.isoformat()


def test_sync_reads_every_page_and_notices_closed_ndrs(chat, tms):
    for number in range(120):
        tms.add(f"DLV{number}")
    assert sync(chat) == 120
    tms.ndrs["DLV7"]["status"] = "closed"
    sync(chat)
    with Session(get_engine()) as session:
        closed = session.scalars(select(NdrEvent.ndr_id).where(NdrEvent.status == "closed")).all()
    assert closed == ["N-DLV7"]


def test_quick_sync_finds_new_ndrs_with_few_requests(chat, tms):
    for number in range(100):
        tms.add(f"DLV{number}")
    total = sync(chat)
    tms.add("DLVNEW")
    tms.requests.clear()
    with Session(get_engine()) as session, chat.connect("tms_test_key") as client:
        assert feed.sync_new(session, client, total) == 101
        assert session.get(NdrEvent, "N-DLVNEW")
    assert len(tms.requests) == 2


def test_contacts_recent_failures_once(chat, tms):
    just_failed(tms)
    just_failed(tms, "DLVOLD", minutes_ago=90)
    sync(chat)
    assert worker.contact_new_customers() == 1
    assert worker.contact_new_customers() == 0
    assert [sender for sender, _ in said()] == ["AGENT"]


def test_no_first_contact_at_night(chat, tms, clock):
    just_failed(tms)
    sync(chat)
    clock["now"] = clock["now"].replace(hour=22)
    assert worker.contact_new_customers() == 0


def test_one_reminder_then_the_desk(chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    worker.follow_up_silent_customers()
    assert len(said()) == 3, "too early for a reminder"

    time_passes(61)
    worker.follow_up_silent_customers()
    worker.follow_up_silent_customers()
    messages = said()
    assert len(messages) == 4
    assert messages[-1][1].startswith("A reminder about your order.")
    assert "Shall I" in messages[-1][1], "the reminder repeats the open question"

    time_passes(61)
    worker.follow_up_silent_customers()
    worker.follow_up_silent_customers()
    assert len(said()) == 4, "never a second reminder"
    assert (conversation().state, conversation().attention) == ("NEEDS_REVIEW", "NO_REPLY")
    assert tms.events() == []


def test_a_customer_can_still_confirm_after_the_reminder(chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    time_passes(61)
    worker.follow_up_silent_customers()
    assert chat.say("yes").startswith("Done.")
    assert conversation().outcome == "RESCUED"


@pytest.mark.parametrize("ending", [["STOP"], ["tomorrow morning", "yes"]])
def test_no_reminder_after_stop_or_a_finished_conversation(chat, tms, ending):
    tms.add()
    chat.start()
    for message in ending:
        chat.say(message)
    before = said()
    time_passes(500)
    worker.follow_up_silent_customers()
    assert said() == before


def test_no_reminder_at_night(chat, tms, clock):
    tms.add()
    chat.start()
    time_passes(61)
    clock["now"] = clock["now"].replace(hour=23)
    worker.follow_up_silent_customers()
    assert len(said()) == 1


def test_uncertain_change_is_finished_later_and_reported_once(chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    tms.write_faults = ["lost"] + ["500"] * 100
    assert "not confirmed it yet" in chat.say("yes")
    tms.write_faults = []
    time_passes(1)
    assert worker.retry_unfinished_writes() == 1
    assert worker.retry_unfinished_writes() == 0
    assert said()[-1][1].startswith("Done.")
    assert tms.events() == ["REATTEMPT_SCHEDULED"]
    assert conversation().outcome == "RESCUED"


def test_opt_out_is_retried_without_messaging_the_customer(chat, tms):
    tms.add()
    chat.start()
    tms.write_faults = ["500"] * 100
    chat.say("STOP")
    before = said()
    tms.write_faults = []
    time_passes(1)
    worker.retry_unfinished_writes()
    assert tms.events() == ["CUSTOMER_OPTED_OUT"]
    assert said() == before


def test_stop_covers_all_of_a_customers_orders(chat, tms, desk):
    just_failed(tms)
    just_failed(tms, "DLV2")  # same phone number
    sync(chat)
    desk.post("/ops/shipments/DLV1/start")
    chat.id = conversation().id
    chat.say("STOP")
    assert worker.contact_new_customers() == 0
    assert "has said STOP" in desk.post("/ops/shipments/DLV2/start").text
    assert conversation().state == "OPTED_OUT"


def test_unanswered_customer_reaches_the_desk(chat, tms):
    tms.add()
    chat.start()
    with get_engine().begin() as connection:
        connection.execute(text("UPDATE conversations SET last_sender = 'CUSTOMER'"))
    time_passes(6)
    assert worker.rescue_unanswered_messages() == 1
    assert conversation().attention == "NOT_ANSWERED"


def test_creates_and_encrypts_its_own_sandbox_key(chat):
    with Session(get_engine()) as session:
        assert feed.own_key(session) == "tms_test_key"
        assert feed.own_key(session) == "tms_test_key"
        stored = session.execute(text("SELECT value FROM stored_secrets")).scalar_one()
    assert "tms_test_key" not in stored
