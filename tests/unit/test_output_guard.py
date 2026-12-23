import pytest

from app.safety.output_guard import Violation, find_violations


@pytest.mark.parametrize(
    ("reply", "violation"),
    [
        ("You will get a full refund", Violation.MONEY),
        ("Here is a 10% discount", Violation.MONEY),
        ("Aapke paise wapas mil jayenge", Violation.MONEY),
        ("आपको रिफंड मिलेगा", Violation.MONEY),
        ("உங்களுக்கு தள்ளுபடி கிடைக்கும்", Violation.MONEY),
        ("Delivery is guaranteed tomorrow", Violation.GUARANTEE),
        ("कल पक्का आ जाएगा", Violation.GUARANTEE),
        ("\u091c\u093c\u0930\u0942\u0930 आएगा", Violation.GUARANTEE),
        ("\u095b\u0930\u0942\u0930 आएगा", Violation.GUARANTEE),
        ("Your delivery has been rescheduled", Violation.UNCONFIRMED_SUCCESS),
        ("Address update ho gaya", Violation.UNCONFIRMED_SUCCESS),
        ("आपका पता अपडेट कर दिया", Violation.UNCONFIRMED_SUCCESS),
        ("முகவரி மாற்றப்பட்டது", Violation.UNCONFIRMED_SUCCESS),
        ("Pay at https://pay.example/x", Violation.CONTACT_OR_LINK),
        ("Pay at pay-now.in", Violation.CONTACT_OR_LINK),
        ("Call 98765 43210", Violation.CONTACT_OR_LINK),
    ],
)
def test_unsafe_replies_are_caught(reply, violation):
    assert violation in find_violations(reply)


@pytest.mark.parametrize(
    "reply",
    [
        "Shall I request a new attempt on 24 December 2026?",
        "Your last delivery attempt failed. What went wrong?",
        "Kya main 24 December ko dobara delivery ka request karun?",
        "क्या पिन कोड 560001 सही है?",
        "உங்கள் முகவரியை உறுதி செய்ய முடியுமா?",
    ],
)
def test_safe_replies_pass(reply):
    assert find_violations(reply) == set()


def test_success_is_allowed_once_the_tms_confirms():
    assert find_violations("Your delivery has been rescheduled", write_confirmed=True) == set()
