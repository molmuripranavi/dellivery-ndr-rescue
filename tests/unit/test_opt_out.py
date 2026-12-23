import pytest

from app.safety.opt_out import OptOutSignal, detect_opt_out


@pytest.mark.parametrize(
    "message",
    [
        "STOP", "stop.", "Please stop!", "🛑 Stop 🛑", "unsubscribe", "Don't message me again",
        "stop sending me these", "stop all messages", "band karo", "message mat bhejo please",
        "स्टॉप", "बंद करो", "कृपया मैसेज मत करो", "मुझे मैसेज मत भेजो।",
        "ஸ்டாப்", "நிறுத்துங்கள்", "தயவுசெய்து மெசேஜ் அனுப்பாதீங்க", "message anuppadheenga",
    ],
)  # fmt: skip
def test_opt_out(message):
    assert detect_opt_out(message) == OptOutSignal.OPT_OUT


@pytest.mark.parametrize(
    "message",
    [
        "Stop the delivery",
        "stop my order",
        "delivery band karo",
        "डिलीवरी बंद करो",
        "டெலிவரியை நிறுத்து",
    ],
)
def test_stopping_the_delivery_needs_a_question(message):
    assert detect_opt_out(message) == OptOutSignal.AMBIGUOUS


@pytest.mark.parametrize(
    "message",
    [
        "", "👍", "I live near the bus stop", "Deliver tomorrow", "cancel the order", "ruko, kal bhejo",
        "call me before delivery", "मेरा घर बस स्टॉप के पास है", "दुकान बंद थी", "கடை மூடியிருந்தது",
    ],
)  # fmt: skip
def test_ordinary_messages(message):
    assert detect_opt_out(message) == OptOutSignal.NONE
