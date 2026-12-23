"""Checks AI-written replies before a customer sees them.

It is deliberately strict: a blocked reply is replaced by an approved template, so blocking a
harmless sentence costs little and a false promise costs a lot. For example, "we cannot offer a
refund" is blocked too; the approved template says it instead. Templates skip this check.
"""

import re
from enum import StrEnum

from app.safety.text import compile_normalised, normalise


class Violation(StrEnum):
    MONEY = "MONEY"
    GUARANTEE = "GUARANTEE"
    UNCONFIRMED_SUCCESS = "UNCONFIRMED_SUCCESS"
    CONTACT_OR_LINK = "CONTACT_OR_LINK"


_MONEY = compile_normalised(
    r"\b(?:refund\w*|discount\w*|cash ?back|compensat\w*|coupon\w*|voucher\w*|reimburse\w*"
    r"|free delivery|money back|pais[ae] (?:wapas|vapas)|chh?oot|panam thirumba)\b"
    r"|रिफंड|रिफ़ंड|डिस्काउंट|कैशबैक|मुआवज|छूट|कूपन|पैसे वापस|पैसा वापस"
    r"|ரீஃபண்ட்|ரீபண்ட்|டிஸ்கவுண்ட்|தள்ளுபடி|இழப்பீடு|கேஷ்பேக்|பணம் திரும்ப|பணத்தை திரும்ப|பணத்தைத் திரும்ப"
)
_GUARANTEE = compile_normalised(
    r"\b(?:guarantee\w*|100 (?:percent|sure)|definitely|pakka|zaroor|nichayam)\b"
    r"|गारंटी|गारण्टी|पक्का|ज़रूर|जरूर|உத்தரவாதம்|நிச்சயம்"
)
_SUCCESS = compile_normalised(
    r"\b(?:has|have|is|are) (?:now |been |successfully )*(?:re)?"
    r"(?:scheduled|updated|confirmed|booked|changed|saved|cancelled|added|switched)\b"
    r"|\b(?:schedule|reschedule|update|confirm|book|change|save|cancel|add)"
    r" (?:ho (?:gaya|gayi|chuka|chuki)|kar (?:diya|di)|aayiduchu|panniten|pannitten)\b"
    r"|(?:शेड्यूल|अपडेट|कन्फर्म|बुक|बदल|सेव|कैंसल|रद्द|जोड़)"
    r" (?:हो (?:गया|गई|गयी|चुका|चुकी)|कर (?:दिया|दी)|दिया|दी)"
    r"|(?:மாற்ற|புதுப்பிக்க|உறுதி செய்ய|உறுதிசெய்ய|பதிவு செய்ய|திட்டமிட|ரத்து செய்ய|சேர்க்க)ப்பட்டது"
)
_CONTACT = re.compile(
    r"https?://|www\.|\b[\w-]+\.(?:com|in|co|net|org|ly|me)\b|(?<!\d)\+?\d[\d\s-]{8,}\d(?!\d)",
    re.IGNORECASE,
)


def find_violations(reply: str, *, write_confirmed: bool = False) -> set[Violation]:
    """Return every rule the reply breaks. An empty set means it is safe to send.

    write_confirmed: True only when the TMS has acknowledged the change being described.
    """
    text = normalise(reply)
    found = set()
    if _MONEY.search(text):
        found.add(Violation.MONEY)
    if _GUARANTEE.search(text):
        found.add(Violation.GUARANTEE)
    if not write_confirmed and _SUCCESS.search(text):
        found.add(Violation.UNCONFIRMED_SUCCESS)
    if _CONTACT.search(reply):
        found.add(Violation.CONTACT_OR_LINK)
    return found
