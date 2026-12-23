"""STOP detection. Runs before the AI, so an opt-out never depends on a model."""

from enum import StrEnum

from app.safety.text import compile_normalised, normalise


class OptOutSignal(StrEnum):
    NONE = "NONE"
    OPT_OUT = "OPT_OUT"
    # "Stop the delivery" could mean "cancel my order" or "leave me alone": ask, do not assume.
    AMBIGUOUS = "AMBIGUOUS"


# The whole message must be one of these, apart from polite words.
_KEYWORDS = {
    "stop", "stop it", "stop all", "unsubscribe", "opt out", "optout",
    "band karo", "band kro", "bandh karo", "band kar do", "band kijiye",
    "स्टॉप", "बंद करो", "बन्द करो", "बंद करें", "बंद कर दो", "बंद कीजिए",
    "niruthu", "niruthunga", "ஸ்டாப்", "நிறுத்து", "நிறுத்துங்க", "நிறுத்துங்கள்",
}  # fmt: skip

_POLITE = {"please", "pls", "plz", "kindly", "bhai", "ji", "sir", "madam", "कृपया", "प्लीज", "जी",
           "தயவுசெய்து", "ப்ளீஸ்"}  # fmt: skip

# These may appear anywhere: they are clearly about being contacted.
_PHRASES = compile_normalised(
    "|".join(
        [
            r"\bstop (?:messaging|texting|contacting|calling|spamming|sending)\b",
            r"\bstop (?:these |the |all |your )*(?:messages?|msgs?|texts?|calls?)\b",
            r"\b(?:dont|do not|never) (?:message|msg|text|contact|call|disturb) (?:me|us)\b",
            r"\bunsubscribe\b",
            r"\b(?:messages?|msgs?|calls?) (?:mat|na|band) (?:karo|kro|karna|kar do|bhejo|bhejna)\b",
            r"(?:मैसेज|मेसेज|संदेश|कॉल) (?:मत|ना|न|बंद|बन्द) (?:करो|करना|करें|कर दो|भेजो|भेजना|भेजें)",
            r"\b(?:message|msg) (?:anuppa|panna)(?:dhinga|dheenga|theenga|dhe|the|vendam)\b",
            r"(?:மெசேஜ்?|செய்தி|மெசேஜை) (?:அனுப்பாதீங்க|அனுப்பாதீர்கள்|அனுப்ப வேண்டாம்|பண்ணாதீங்க)",
        ]
    )
)

_STOP_DELIVERY = compile_normalised(
    "|".join(
        [
            r"\bstop (?:the |my |this )?(?:delivery|order|parcel|package|shipment)\b",
            r"\b(?:delivery|order|parcel) (?:band|bandh|stop) (?:karo|kro|kar do|kijiye|pannunga)\b",
            r"(?:डिलीवरी|ऑर्डर|पार्सल) (?:बंद|बन्द) (?:करो|करें|कर दो|कीजिए)",
            r"(?:டெலிவரி|டெலிவரியை|ஆர்டர்|ஆர்டரை) (?:நிறுத்து|ஸ்டாப்)",
        ]
    )
)


def detect_opt_out(message: str) -> OptOutSignal:
    text = normalise(message)
    if _PHRASES.search(text):
        return OptOutSignal.OPT_OUT
    if " ".join(word for word in text.split() if word not in _POLITE) in _KEYWORDS:
        return OptOutSignal.OPT_OUT
    if _STOP_DELIVERY.search(text):
        return OptOutSignal.AMBIGUOUS
    return OptOutSignal.NONE
