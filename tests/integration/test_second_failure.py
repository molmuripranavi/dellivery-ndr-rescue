"""A parcel that was rescued, and then failed again."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import worker
from app.db.models import Conversation, Message
from app.db.session import get_engine
from tests.integration.test_worker import just_failed, sync, time_passes


def rescue(chat):
    chat.say("tomorrow morning")
    assert chat.say("yes").startswith("Done.")


def fails_again(tms, clock, **kwargs):
    clock["now"] += timedelta(days=1)
    tms.today = clock["now"].date()
    tms.fail_again(at=datetime.now(UTC).isoformat(), **kwargs)


def conversations() -> list[Conversation]:
    with Session(get_engine()) as session:
        return list(session.scalars(select(Conversation).order_by(Conversation.created_at)))


@pytest.mark.parametrize("keep_slot", [False, True])
def test_agent_books_again_through_the_evaluation_api(chat, tms, clock, keep_slot):
    tms.add()
    chat.start()
    rescue(chat)
    assert "already booked" in chat.start(), "still booked, so nothing to solve"
    fails_again(tms, clock, keep_slot=keep_slot)
    assert "already booked" not in chat.start()
    rescue(chat)
    assert tms.shipments["DLV1"]["next_attempt"] == {"date": "2026-12-23", "slot": "morning"}
    assert tms.events() == ["REATTEMPT_SCHEDULED"] * 2


def test_second_failure_is_still_booked_only_once(chat, tms, clock):
    tms.add()
    chat.start()
    rescue(chat)
    fails_again(tms, clock)
    chat.start()
    chat.say("tomorrow morning")
    first = chat.id
    chat.start()
    chat.say("tomorrow evening")
    assert chat.say("yes").startswith("Done.")
    chat.id = first
    assert "already booked" in chat.say("yes")
    assert tms.events() == ["REATTEMPT_SCHEDULED"] * 2


def test_customer_is_contacted_again_on_the_same_link(desk, chat, tms, clock):
    just_failed(tms)
    sync(chat)
    assert worker.contact_new_customers() == 1
    link = f"/chat/{conversations()[0].id}"
    customer = TestClient(desk.app)
    for message in ("tomorrow morning", "yes"):
        customer.post(link, data={"text": message})
    sync(chat)
    assert worker.contact_new_customers() == 0

    fails_again(tms, clock)
    sync(chat)
    page = desk.get("/ops/shipments/DLV1").text
    assert "failed again" in page
    assert "Start conversation" in page
    assert len(re.findall(r">DLV1</a>", desk.get("/ops").text)) == 2, "one row per failure"
    assert worker.contact_new_customers() == 1
    assert worker.contact_new_customers() == 0
    customer.post(link, data={"text": "tomorrow evening"})
    assert "Done." in customer.post(link, data={"text": "yes"}).text
    assert tms.events() == ["REATTEMPT_SCHEDULED"] * 2
    assert [c.outcome for c in conversations()] == ["RESCUED", "RESCUED"]
    assert "Conversation 2" in desk.get("/ops/shipments/DLV1").text


def test_old_unanswered_conversation_gets_no_reminder(desk, chat, tms, clock):
    just_failed(tms)
    sync(chat)
    worker.contact_new_customers()
    fails_again(tms, clock)
    sync(chat)
    worker.contact_new_customers()
    time_passes(61)
    worker.follow_up_silent_customers()
    with Session(get_engine()) as session:
        assert len(session.scalars(select(Message)).all()) == 3, "two greetings, one reminder"
    assert conversations()[0].state == "RESOLVED"


def test_agent_does_not_write_over_a_person(desk, chat, tms, clock):
    just_failed(tms)
    sync(chat)
    worker.contact_new_customers()
    desk.post("/ops/shipments/DLV1/take-over")
    fails_again(tms, clock)
    sync(chat)
    assert worker.contact_new_customers() == 0


def test_stop_still_applies_after_another_failure(desk, chat, tms, clock):
    just_failed(tms)
    sync(chat)
    worker.contact_new_customers()
    chat.id = conversations()[0].id
    chat.say("STOP")
    fails_again(tms, clock)
    sync(chat)
    assert worker.contact_new_customers() == 0
    assert "Start conversation" not in desk.get("/ops/shipments/DLV1").text


def test_unconfirmed_earlier_booking_goes_to_the_desk(chat, tms, clock):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    tms.write_faults = ["500"] * 100
    chat.say("yes")
    tms.write_faults = []
    fails_again(tms, clock)
    chat.start()
    chat.say("tomorrow morning")
    chat.say("yes")
    assert tms.events() == []
    assert conversations()[-1].state == "NEEDS_REVIEW"


def test_database_refuses_a_second_booking_for_one_failure(chat, tms):
    tms.add()
    chat.start()
    rescue(chat)
    copy = """INSERT INTO tms_writes (id, conversation_id, shipment_id, ndr_id, action, payload,
              idempotency_key, status, attempts) SELECT gen_random_uuid(), conversation_id,
              shipment_id, ndr_id, action, payload, 'other', 'PENDING', 0 FROM tms_writes"""
    with pytest.raises(IntegrityError), get_engine().begin() as connection:
        connection.execute(text(copy))
