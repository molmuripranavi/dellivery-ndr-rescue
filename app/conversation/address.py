"""Picks the house/street, landmark and PIN code out of a customer's message."""

import re
import unicodedata
from dataclasses import dataclass

from app.safety.text import compile_normalised, normalise


@dataclass(frozen=True)
class AddressDetails:
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None  # may be invalid, e.g. 5 digits: the engine checks it


_PIN_WORD = r"(?:pin\s*-?\s*code|pin|postal\s*code|zip(?:\s*code)?|पिन\s*कोड|पिनकोड|पिन|பின்\s*கோடு|பின்கோடு|பின்)"
_PIN = re.compile(
    rf"{_PIN_WORD}\s*(?:is|hai|number|no\.?|:|-|है)?\s*(?P<named>\d{{3}}\s\d{{3}}|\d{{4,8}})(?!\d)"
    r"|(?<![\d+])(?P<six>[1-9]\d{5}|[1-9]\d{2}\s\d{3})(?!\d)",
    re.IGNORECASE,
)
_LONE_NUMBER = re.compile(r"(?<![\d+-])(\d{5}|\d{7})(?!\d)")
_PHONE = re.compile(
    r"(?i:(?:my\s+)?(?:mobile|phone|contact|number|call me on)\s*(?:number|no\.?)?\s*(?:is|hai|:)?\s*)?(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"
)

_ADDRESS_WORDS = compile_normalised(
    r"\b(?:address|addr|pata|house|flat|plot|door|street|road|lane|nagar|colony|sector|floor|apartments?"
    r"|landmark|near|opposite|behind|next to|ke paas|ke pass|ke samne|ke peeche|pin ?code|ghar ka number|makan)\b"
    r"|पता|मकान|फ्लैट|गली|नगर|के पास|के सामने|पिन|முகவரி|வீட்டு|தெரு|அருகில்|பக்கத்தில்|எதிரில்|பின்கோடு"
)
_ORDINARY_CLAUSE = compile_normalised(
    r"\b(?:wrong|incorrect|missing|galat|incomplete|sorry|change|update|full address|new address|correct address"
    r"|my address|address is|naya address|sahi address|mera address|mera pata)\b"
    r"|गलत|ग़लत|मेरा पता|नया पता|सही पता|पता है|माफ़|தவறு|மன்னிக்க|என் முகவரி|சரியான முகவரி"
)
_LEAD_IN = re.compile(
    r"^\s*(?:(?:it|my address|the address|address|full address|new address|correct address|naya address|sahi address"
    r"|mera address|mera pata|pata)\s*(?:is|hai|:|-)?|it'?s|पता|मेरा पता|सही पता|नया पता|முகவரி|என் முகவரி)\s*[:\-]?\s+",
    re.IGNORECASE,
)
# "My house number is 22/A" -> "22/A". Only words that introduce an address are removed.
_INTRODUCTION = re.compile(
    r"^\s*(?:hi|hello|haan|yes|no|ok|please|actually|sorry)?\s*(?:my\s+(?:house|flat|door)\s*(?:number|no\.?)?\s*(?:is|:)"
    r"|i\s+(?:live|stay)\s+(?:at|in)|i\s*a?'?m\s+at|mera\s+(?:ghar|makan)|मेरा\s+(?:घर|मकान))\s+(?=\S)",
    re.IGNORECASE,
)
_LANDMARK_BEFORE = re.compile(
    r"^\s*(?:and\s+)?(?:land\s*mark\s*(?:is|hai|:|-)?|near(?:\s+by)?(?:\s+to)?|close to|next to|लैंडमार्क|लैंडमार्क है|லேண்ட்மார்க்)"
    r"\s*[:\-]?\s+(?P<place>.+)$",
    re.IGNORECASE,
)
_LANDMARK_KEPT = re.compile(r"^\s*(?P<place>(?:opposite|opp\.?|behind)\s+.+)$", re.IGNORECASE)
_LANDMARK_AFTER = re.compile(
    r"^\s*(?P<place>.+?)\s+(?:ke\s+(?:paas|pass|pas)|के\s+पास|அருகில்|பக்கத்தில்|அருகே)(?:\s+(?:hai|है))?\s*$",
    re.IGNORECASE,
)
_NO_LANDMARK = compile_normalised(
    r"\bno landmark\b|\blandmark (?:nahi|nahin|nhi|illa)\b|लैंडमार्क नहीं|லேண்ட்மார்க் இல்லை"
)


def parse_address(message: str, *, expected: bool = False) -> AddressDetails | None:
    """Return the address details found, or None if this is not about an address.

    expected: we have just asked for the address, so accept text without tell-tale words.
    """
    text = unicodedata.normalize("NFC", _ascii_digits(message))
    text = _PHONE.sub(" ", text)
    clean = normalise(text)
    mentions_address = bool(_ADDRESS_WORDS.search(clean))

    pincode = None
    match = _PIN.search(text) or (
        _LONE_NUMBER.search(text) if expected or mentions_address else None
    )
    if match:
        pincode = re.sub(r"\D", "", next(group for group in match.groups() if group))
        text = text[: match.start()] + "," + text[match.end() :]
    if not (mentions_address or pincode or expected):
        return None

    landmark = None
    street = []
    for clause in _clauses(text):
        clause = _INTRODUCTION.sub("", clause)
        if _NO_LANDMARK.search(normalise(clause)):
            landmark = "-"
        elif found := (
            _LANDMARK_BEFORE.match(clause)
            or _LANDMARK_KEPT.match(clause)
            or _LANDMARK_AFTER.match(clause)
        ):
            landmark = landmark or _tidy(found["place"])
        elif not _is_ordinary(clause) and (part := _tidy(_LEAD_IN.sub("", clause))):
            street.append(part)

    line1 = ", ".join(street)
    if not _looks_like_street(line1):
        if expected and not landmark and not pincode and not mentions_address:
            return None
        line1 = ""
    if not (line1 or landmark or pincode or mentions_address):
        return None
    return AddressDetails(line1[:200] or None, landmark and landmark[:100], pincode)


def _clauses(text: str) -> list[str]:
    # A full stop ends a clause only before a space, so "St.Mary Road" stays whole.
    return [
        part
        for part in re.split(r"[,;\n।]|\.(?:\s|$)|\band\b(?=\s+(?:near|landmark))", text)
        if part.strip()
    ]


def _is_ordinary(clause: str) -> bool:
    """A clause such as "the address is wrong" that is not itself part of an address."""
    return bool(_ORDINARY_CLAUSE.search(normalise(clause))) and not re.search(r"\d", clause)


def _looks_like_street(line: str) -> bool:
    return bool(re.search(r"\d", line)) and len(re.findall(r"[^\W\d_]", line)) >= 4


def _tidy(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" .,:;-–")


def _ascii_digits(text: str) -> str:
    return "".join(
        str(unicodedata.digit(char)) if unicodedata.category(char) == "Nd" else char
        for char in text
    )
