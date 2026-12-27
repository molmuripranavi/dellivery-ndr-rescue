"""How customers actually write. These phrases are not from the official samples."""

from datetime import date

import pytest

from app.conversation.address import AddressDetails, parse_address
from app.conversation.understand import Intent, detect_language, understand

MONDAY = date(2026, 12, 21)


@pytest.mark.parametrize(
    ("message", "days_ahead", "slot"),
    [
        ("kal main ghar pe nahi tha, aaj shaam bhej do", 0, "evening"),
        ("I'll be home on Wednesday after 6pm", 2, "evening"),
        ("could you guys try again tmrw?", 1, None),
        ("24th morning pls", 3, "morning"),
        ("not tomorrow, day after", 2, None),
        ("२४ दिसंबर सुबह", 3, "morning"),
        ("டிசம்பர் 23 மாலை", 2, "evening"),
        ("kal 5 baje", 1, "evening"),
        ("next week", None, None),
        ("don't cancel, I want it", None, None),
        ("I don't want it tomorrow, come Wednesday", 2, None),
        ("tomorrow I am not home, wednesday morning works", 2, "morning"),
        ("कल मैं घर पर नहीं हूँ, परसों आइए", 2, None),
    ],
)
def test_delivery_requests(message, days_ahead, slot):
    found = understand(message, MONDAY)
    assert found.intent == "REATTEMPT"
    assert (found.day - MONDAY).days == days_ahead if found.day else days_ahead is None
    assert found.slot == slot


@pytest.mark.parametrize(
    ("intent", "messages"),
    [
        ("YES", ["ok do it", "go ahead", "haan kar do", "yes that's right", "sounds good", "👍",
                 "हाँ कर दीजिए", "சரி பண்ணுங்க"]),
        ("NO", ["no that's wrong", "nahi galat hai", "वो गलत है", "இல்லை", "not correct", "👎"]),
        ("PREPAID", ["I don't have change, can I use gpay", "paise nahi the us time",
                     "card se payment ho jayega?", "GPay பண்ணலாமா"]),
        ("RTO", ["mujhe ye order nahi chahiye", "order cancel kar do bhai", "मुझे नहीं चाहिए",
                 "this is a fake order, take it away", "ஆர்டர் கேன்சல் பண்ணுங்க"]),
        ("ASKED_FOR_MONEY", ["will I get my money back?", "kuch kam kar do price"]),
        ("ABUSE", ["f*** off", "tum chor ho saale"]),
        ("HUMAN", ["I want to talk to a human", "AGENT"]),
        ("UNKNOWN", ["where is my parcel?", "who is this?", "yes but only if you pay me"]),
    ],
)  # fmt: skip
def test_intents(intent, messages):
    results = {message: understand(message, MONDAY).intent for message in messages}
    assert results == dict.fromkeys(messages, intent)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("my house number is 22/A, MG Road, opposite City Mall, 560001",
         AddressDetails("22/A, MG Road", "opposite City Mall", "560001")),
        ("mera ghar mandir ke paas hai", AddressDetails(None, "mandir", None)),
        ("मेरा घर 45, गांधी नगर, मंदिर के पास, ३०२००१", AddressDetails("45, गांधी नगर", "मंदिर", "302001")),
        ("12, Temple St.\nnear Post Office\n600 028", AddressDetails("12, Temple St", "Post Office", "600028")),
        ("you went to the wrong address", AddressDetails()),
        ("Flat 4, Rose Villa, near park, 411021, my number is 9876543210",
         AddressDetails("Flat 4, Rose Villa", "park", "411021")),
    ],
)  # fmt: skip
def test_addresses(message, expected):
    found = parse_address(message)
    assert (found.line1, found.landmark, found.pincode) == (
        expected.line1, expected.landmark, expected.pincode,
    )  # fmt: skip


def test_a_phone_number_is_not_an_address():
    assert parse_address("call me on 9876543210") is None


@pytest.mark.parametrize(
    ("message", "language"),
    [("I am not home", "en"), ("kal bhejo", "hinglish"), ("कल भेजो", "hi"), ("நாளை", "ta"),
     ("naalai kaalai vaanga", "ta"), ("411021", None)],
)  # fmt: skip
def test_language(message, language):
    assert detect_language(message) == language


@pytest.mark.parametrize(("message", "intent"), [
    ("अब इसकी ज़रूरत नहीं रही", Intent.RTO), ("ab zaroorat nahi hai", Intent.RTO),
    ("does the phone case come in blue", Intent.UNKNOWN), ("come in the evening", Intent.REATTEMPT),
])  # fmt: skip
def test_misread_messages(message, intent):
    assert understand(message, date(2026, 12, 21)).intent == intent
