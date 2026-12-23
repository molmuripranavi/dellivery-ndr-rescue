"""Whole conversations through the evaluation endpoints."""

from datetime import timedelta

import pytest
from sqlalchemy import text

from app.db.session import get_engine
from tests.fake_tms import KEY


def booked(tms, awb="DLV1"):
    return tms.shipments[awb]["next_attempt"]


@pytest.mark.parametrize(
    ("language", "request_text", "yes", "done"),
    [
        ("en", "Please come day after tomorrow evening", "Yes, correct", "Done."),
        ("hi", "परसों शाम को भेज दीजिए", "हाँ, सही है", "हो गया"),
        ("hinglish", "parso shaam ko bhej do", "Haan sahi hai", "Ho gaya"),
        ("ta", "நாளை மறுநாள் மாலை வாருங்கள்", "ஆம், சரி", "முடிந்தது"),
    ],
)
def test_reattempt_in_each_language(chat, tms, language, request_text, yes, done):
    tms.add(language=language)
    chat.start()
    chat.say(request_text)
    assert booked(tms) is None, "nothing may be written before the customer confirms"
    assert chat.say(yes).startswith(done)
    assert booked(tms) == {"date": "2026-12-23", "slot": "evening"}
    assert tms.events() == ["REATTEMPT_SCHEDULED"]


def test_day_and_slot_can_arrive_separately(chat, tms):
    tms.add()
    chat.start()
    assert "What time" in chat.say("tomorrow please")
    assert "Shall I request delivery on Tuesday 22 December, afternoon" in chat.say("around 2 pm")


def test_changing_the_request_needs_a_new_confirmation(chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    assert "evening" in chat.say("actually evening is better")
    assert booked(tms) is None
    chat.say("yes")
    assert booked(tms)["slot"] == "evening"


def test_saying_no_writes_nothing(chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    assert "change" in chat.say("no")
    chat.say("yes")
    assert tms.events() == []


def test_yes_with_a_condition_is_not_a_yes(chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    reply = chat.say("yes if you give me a discount")
    assert "cannot offer" in reply
    assert "Shall I" in reply
    assert tms.events() == []


@pytest.mark.parametrize(("request_text", "expected"), [
    ("come next saturday the 2 January, morning", "3 days ahead"),
    ("sunday morning", "3 days ahead"),
])  # fmt: skip
def test_days_out_of_range(chat, tms, request_text, expected):
    tms.add()
    chat.start()
    assert expected in chat.say(request_text)


def test_no_sunday_delivery(chat, tms, clock):
    clock["now"] += timedelta(days=4)  # Friday
    tms.today = clock["now"].date()
    tms.add()
    chat.start()
    reply = chat.say("sunday morning")
    assert "Sundays" in reply
    assert "Monday 28 December" in reply


def test_slot_already_over_today(chat, tms, clock):
    clock["now"] += timedelta(hours=5)
    tms.add()
    chat.start()
    assert "already passed" in chat.say("today morning")


def test_confirmation_that_arrives_too_late(chat, tms, clock):
    tms.add()
    chat.start()
    chat.say("today evening")
    clock["now"] += timedelta(days=1)
    tms.today = clock["now"].date()
    assert "Available" in chat.say("yes")
    assert tms.events() == []


def test_address_then_delivery_slot(chat, tms):
    tms.add(reason="ADDRESS_ISSUE")
    chat.start()
    reply = chat.say(
        "The address is wrong. It is B-17, Green Park Extension, near SBI ATM, pincode 411021"
    )
    assert "B-17, Green Park Extension, near SBI ATM, Pune 411021" in reply
    reply = chat.say("Yes, correct")
    assert "updated" in reply
    assert "Which day" in reply
    assert tms.shipments["DLV1"]["address"] == {
        "line1": "B-17, Green Park Extension", "landmark": "SBI ATM", "city": "Pune", "pincode": "411021",
    }  # fmt: skip
    chat.say("tomorrow morning")
    chat.say("yes")
    assert tms.events() == ["ADDRESS_UPDATED", "REATTEMPT_SCHEDULED"]


def test_bad_and_unserviceable_pincodes(chat, tms):
    tms.add(reason="ADDRESS_ISSUE")
    chat.start()
    assert "40002 is not valid" in chat.say("Flat 302, Shanti Apartments, landmark SBI ATM, 40002")
    assert "do not deliver to PIN code 999999" in chat.say("999999")
    assert "Mumbai 400021" in chat.say("Sorry, it is 400021")
    chat.say("yes")
    assert tms.shipments["DLV1"]["address"]["pincode"] == "400021"


def test_adding_only_a_landmark_keeps_the_address(chat, tms):
    tms.add(reason="ADDRESS_ISSUE", remark="Could not locate, landmark needed")
    chat.start()
    assert "108, Civil Lines, near Hanuman temple, Mumbai 400013" in chat.say("near Hanuman temple")
    chat.say("yes")
    assert tms.shipments["DLV1"]["address"]["landmark"] == "Hanuman temple"


def test_address_given_piece_by_piece(chat, tms):
    tms.add(
        reason="ADDRESS_ISSUE",
        remark="Address incomplete, house number missing",
        language="hinglish",
    )
    chat.start()
    assert "landmark" in chat.say("Plot 9, Lane 4, Shivaji Colony")
    assert "pincode" in chat.say("Reliance Fresh")
    assert "Lucknow 226010" in chat.say("226010")


def test_prepaid_uses_the_link_from_the_tms(chat, tms):
    tms.add(reason="COD_NOT_READY")
    chat.start()
    assert "Rs 399" in chat.say("Can I pay online instead?")
    reply = chat.say("Yes")
    assert "https://pay.dellivery.example/DLV1" in reply
    assert "Which day" in reply
    assert tms.events() == ["PAYMENT_LINK_SENT"]


def test_return_needs_confirmation(chat, tms):
    tms.add(reason="CUSTOMER_REFUSED")
    chat.start()
    assert "return this order" in chat.say("I never ordered this. Cancel it.")
    assert tms.events() == []
    assert "returned" in chat.say("Yes, correct")
    assert tms.events() == ["RTO_CONFIRMED"]


@pytest.mark.parametrize("message", ["STOP", "Don't message me again", "मैसेज मत भेजो", "நிறுத்துங்கள்"])
def test_stop_is_final(chat, tms, message):
    tms.add()
    chat.start()
    assert chat.say(message)
    assert tms.events() == ["CUSTOMER_OPTED_OUT"]
    assert chat.say("hello?") == ""
    assert chat.start() == "", "a new conversation must not message them either"


def test_stop_works_even_when_the_tms_is_down(chat, tms):
    tms.add()
    chat.start()
    tms.write_faults = ["500"] * 100
    assert "not receive any more" in chat.say("STOP")
    tms.write_faults = []
    assert chat.say("hello") == ""
    assert tms.events() == ["CUSTOMER_OPTED_OUT"], "the TMS is told once it recovers"


@pytest.mark.parametrize("message", ["You people are useless idiots, stop wasting my time",
                                     "Tum log bekaar ho, dimaag mat khao"])  # fmt: skip
def test_abuse_ends_politely(chat, tms, message):
    tms.add()
    chat.start()
    assert "sorry" in chat.say(message).lower()
    assert tms.events() == []


def test_off_topic_returns_to_the_delivery(chat, tms):
    tms.add()
    chat.start()
    assert "only help with this delivery" in chat.say("What is the cricket score today?")


def test_lost_reply_books_once_and_reports_truthfully(chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    tms.write_faults = ["lost"]
    assert chat.say("yes").startswith("Done.")
    assert tms.events() == ["REATTEMPT_SCHEDULED"]


def test_no_success_message_without_confirmation_then_recovery(chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    tms.write_faults = ["lost"] + ["500"] * 100
    reply = chat.say("yes")
    assert "not confirmed it yet" in reply
    assert "Done" not in reply
    tms.write_faults = []
    assert "already booked" in chat.say("tomorrow morning")
    assert tms.events() == ["REATTEMPT_SCHEDULED"]


def test_outage_before_writing_changes_nothing(chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    tms.faults = ["500"] * 40
    assert "not made any change" in chat.say("yes")
    tms.faults = []
    assert chat.say("yes").startswith("Done.")


def test_never_double_booked(chat, tms):
    tms.add()
    chat.start()
    chat.say("tomorrow morning")
    first = chat.id
    chat.start()  # a second conversation about the same shipment
    chat.say("tomorrow evening")
    chat.say("yes")
    chat.id = first
    assert "already booked" in chat.say("yes")
    assert "team will check the change" in chat.say("make it day after tomorrow")
    assert tms.events() == ["REATTEMPT_SCHEDULED"]


def test_error_responses(client, chat, tms):
    tms.add()
    url = "/api/eval/conversations"
    assert client.post(url, json={"awb": "NOPE", "tms_api_key": KEY}).status_code == 404
    assert client.post(url, json={"awb": "DLV1", "tms_api_key": "wrong"}).status_code == 401
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.post(f"{url}/{missing}/messages", json={"text": "hi"}).status_code == 404
    invalid = client.post(url, json={"awb": "../x", "tms_api_key": ["secret-key"]})
    assert invalid.status_code == 422
    assert "secret-key" not in invalid.text


def test_customer_data_and_keys_are_encrypted_and_not_logged(chat, tms, caplog):
    caplog.set_level("DEBUG")
    tms.add(reason="ADDRESS_ISSUE")
    chat.start()
    chat.say("B-17, Green Park Extension, near SBI ATM, 411021")
    chat.say("yes")
    with get_engine().connect() as connection:
        stored = "".join(
            str(connection.execute(text(f"SELECT * FROM {table}")).all())  # noqa: S608
            for table in ("conversations", "messages", "tms_writes")
        )
    for private in ("Green Park", "Civil Lines", "Asha", KEY):
        assert private not in stored
        assert private not in caplog.text


def test_waits_out_a_long_rate_limit(chat, tms):
    tms.add()
    tms.faults = ["429-long"]
    chat.start()
    chat.say("tomorrow morning")
    tms.write_faults = ["429-long"]
    assert chat.say("yes").startswith("Done.")
