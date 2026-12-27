"""Works out what a customer means, in English, Hindi, Hinglish and Tamil.

Plain rules, running on our own server, because Legal does not allow addresses or phone numbers
to reach third-party AI services. Nothing here acts on the result: every change is read back to
the customer and needs a "yes" first (see engine.py).
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from app.conversation.address import AddressDetails, parse_address
from app.safety.text import compile_normalised, normalise


class Intent(StrEnum):
    REATTEMPT = "REATTEMPT"
    ADDRESS = "ADDRESS"
    PREPAID = "PREPAID"
    RTO = "RTO"
    YES = "YES"
    NO = "NO"
    ASKED_FOR_MONEY = "ASKED_FOR_MONEY"
    ABUSE = "ABUSE"
    HUMAN = "HUMAN"
    THANKS = "THANKS"
    MAYBE_STOP = "MAYBE_STOP"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Understanding:
    intent: Intent
    language: str | None = None  # None: cannot tell, keep the current one
    day: date | None = None
    slot: str | None = None
    address: AddressDetails | None = None
    asked_for_money: bool = False


def _words(*latin: str) -> str:
    return r"\b(?:" + "|".join(latin) + r")\b"


# --- Language -------------------------------------------------------------------------------

_HINGLISH = compile_normalised(
    _words(
        "hai", "hain", "nahi", "nahin", "nhi", "haan", "han", "kal", "parso", "parson", "aaj",
        "subah", "shaam", "dopahar", "dopeher", "bhej", "bhejo", "karo", "kro", "kar", "mera",
        "meri", "mujhe", "tha", "thi", "ghar", "galat", "sahi", "theek", "thik", "chahiye", "aa",
        "jao", "kya", "kyun", "kyu", "tum", "aap", "paas", "wapas", "toh", "lunga", "paisa",
        "paise", "abhi", "baad", "mein", "maine", "accha", "acha", "batao", "ji", "bhai", "raat",
    )
)  # fmt: skip
_TANGLISH = compile_normalised(
    _words("naalai", "nalaiku", "naalaiku", "venum", "vendam", "illa", "illai", "anuppunga",
           "vaanga", "aama", "kaalai", "maalai", "mathiyam", "enna", "seri")
)  # fmt: skip
_ENGLISH = compile_normalised(
    _words("the", "is", "it", "i", "my", "please", "you", "tomorrow", "yes", "want", "wrong",
           "deliver", "delivery", "address", "can", "was", "not", "this", "evening", "morning")
)  # fmt: skip


def detect_language(message: str) -> str | None:
    text = normalise(message)
    if re.search(r"[\u0b80-\u0bff]", text) or _TANGLISH.search(text):
        return "ta"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    if _HINGLISH.search(text):
        return "hinglish"
    return "en" if _ENGLISH.search(text) else None


# --- Dates and slots ------------------------------------------------------------------------

_PAST = compile_normalised(_words("tha", "thi", "the", "gaya", "was") + "|था|थी|थे|गया")
_YESTERDAY = compile_normalised(_words("yesterday") + "|நேற்று")
_KAL = compile_normalised(_words("kal") + r"|(?:^|\s)कल(?:\s|$)")
_DAYS = [  # most specific first: "day after tomorrow" contains "tomorrow"
    (3, compile_normalised(_words("in (?:3|three) days", "(?:3|teen) din", "narson") + "|3 दिन|तीन दिन|3 நாள்")),
    (2, compile_normalised(
        _words("day after", "day after tomorrow", "overmorrow", "parso", "parson", "in (?:2|two) days", "do din", "2 din")
        + "|परसों|दो दिन|2 दिन|நாளை மறுநாள்|நாளைக்கு மறுநாள்|நாளை மறு நாள்|மறுநாள்|naalai marunaal")),
    (1, compile_normalised(
        _words("tomorrow", "tmrw", "tmr", "tomorow", "tommorow", "tommorrow", "kal", "naalai", "nalaiku", "naalaiku", "nalai")
        + r"|(?:^|\s)कल(?:\s|$)|நாளை")),
    (0, compile_normalised(_words("today", "tonight", "aaj", "innaiku", "indru") + r"|(?:^|\s)आज(?:\s|$)|இன்று|இன்னைக்கு")),
]  # fmt: skip
_WEEKDAYS = [
    compile_normalised(_words(*latin) + "|" + other)
    for latin, other in [
        (("monday", "mon", "somvar", "somwar"), "सोमवार|திங்கள்|திங்கட்கிழமை"),
        (("tuesday", "tue", "tues", "mangalvar", "mangalwar"), "मंगलवार|செவ்வாய்"),
        (("wednesday", "wed", "budhvar", "budhwar"), "बुधवार|புதன்"),
        (("thursday", "thu", "thurs", "guruvar", "guruwar", "veervar"), "गुरुवार|गुरूवार|வியாழன்|வியாழக்கிழமை"),
        (("friday", "fri", "shukravar", "shukrawar"), "शुक्रवार|வெள்ளி"),
        (("saturday", "sat", "shanivar", "shaniwar"), "शनिवार|சனி"),
        (("sunday", "sun", "ravivar", "raviwar", "itwar", "itvaar"), "रविवार|इतवार|ஞாயிறு|ஞாயிற்று"),
    ]
]  # fmt: skip
_MONTHS = [
    "jan|जनवरी|ஜனவரி", "feb|फरवरी|பிப்ரவரி", "mar|मार्च|மார்ச்", "apr|अप्रैल|ஏப்ரல்", "may|मई|மே",
    "jun|जून|ஜூன்", "jul|जुलाई|ஜூலை", "aug|अगस्त|ஆகஸ்ட்", "sep|सितंबर|செப்டம்பர்",
    "oct|अक्टूबर|அக்டோபர்", "nov|नवंबर|நவம்பர்", "dec|दिसंबर|டிசம்பர்",
]  # fmt: skip
_SLOTS = [
    ("morning", compile_normalised(_words("morning", "mrng", "subah", "subha", "savere", "kaalai", "forenoon") + "|सुबह|सवेरे|காலை")),
    ("afternoon", compile_normalised(_words("afternoon", "noon", "dopahar", "dopeher", "dopaher", "dophar", "mathiyam", "lunch") + "|दोपहर|மதியம்|பிற்பகல்|மத்தியானம்")),
    ("evening", compile_normalised(_words("evening", "eve", "tonight", "night", "shaam", "sham", "shyam", "raat", "maalai") + "|शाम|रात|மாலை|இரவு|சாயங்காலம்")),
]  # fmt: skip
_CLOCK = re.compile(
    r"\b(\d{1,2})(?:[:.]\d{2})?\s*(am|pm|a\.m|p\.m|baje|o'?clock|बजे|மணி)", re.IGNORECASE
)


_RULED_OUT = compile_normalised(
    _words(
        "not", "dont", "cant", "cannot", "wont", "nahi", "nahin", "nhi", "busy", "away", "out of"
    )
    + "|नहीं|नही|இல்லை|முடியாது|வேண்டாம்"
)


def find_day(message: str, today: date) -> date | None:
    text = normalise(message)
    if explicit := _explicit_date(message, text, today):
        return explicit
    # "kal" and "कल" mean both tomorrow and yesterday, so skip clauses in the past tense.
    clauses = [normalise(part) for part in re.split(r"[,.!?;।\n]", message)]
    usable = [
        clause
        for clause in clauses
        if not _YESTERDAY.search(clause)
        and not (_KAL.search(clause) and _PAST.search(clause) and not find_slot(clause))
    ]
    # "I am not home tomorrow, come Friday": prefer the day that is not ruled out.
    positive = " ".join(clause for clause in usable if not _RULED_OUT.search(clause))
    return _relative_day(positive, today) or _relative_day(" ".join(usable), today)


def _relative_day(future: str, today: date) -> date | None:
    for offset, pattern in _DAYS:
        if pattern.search(future):
            return today + timedelta(days=offset)
    for weekday, pattern in enumerate(_WEEKDAYS):
        if pattern.search(future):
            return today + timedelta(days=(weekday - today.weekday()) % 7)
    return None


def _explicit_date(message: str, text: str, today: date) -> date | None:
    if match := re.search(r"\b(20\d\d)-(\d{1,2})-(\d{1,2})\b", message):
        year, month, day = map(int, match.groups())
        return _safe_date(year, month, day)
    if match := re.search(r"(?<!\d)(\d{1,2})[/-](\d{1,2})(?:[/-](?:20)?\d\d)?(?!\d)", message):
        return _next_date(int(match[2]), int(match[1]), today)
    for number, names in enumerate(_MONTHS, start=1):
        names = normalise(names.replace("|", " ")).replace(" ", "|")
        pattern = rf"(?:\b(\d{{1,2}})(?: ?(?:st|nd|rd|th))? (?:of )?(?:{names})|\b(?:{names})[a-z]* (\d{{1,2}})\b)"
        if match := re.search(pattern, text):
            return _next_date(number, int(match[1] or match[2]), today)
    if match := re.search(r"\b(\d{1,2}) ?(?:st|nd|rd|th|tarikh|taarikh|तारीख|தேதி)", text):
        day = int(match[1])
        month = today.month if day >= today.day else today.month % 12 + 1
        return _next_date(month, day, today)
    return None


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _next_date(month: int, day: int, today: date) -> date | None:
    found = _safe_date(today.year, month, day)
    if found and found < today:
        return _safe_date(today.year + 1, month, day)
    return found


def find_slot(message: str) -> str | None:
    text = normalise(message)
    for slot, pattern in _SLOTS:
        if pattern.search(text):
            return slot
    if match := _CLOCK.search(message):
        hour, unit = int(match[1]), match[2].lower()
        if unit.startswith("p") and hour < 12:
            hour += 12
        elif not unit.startswith("a") and hour < 8:  # "5 baje" for a delivery means 5 pm
            hour += 12
        if 6 <= hour < 12:
            return "morning"
        if 12 <= hour < 16:
            return "afternoon"
        if 16 <= hour < 24:
            return "evening"
    return None


# --- Intents --------------------------------------------------------------------------------

_MONEY = compile_normalised(
    _words("discounts?", "refunds?", "cash ?back", "coupons?", "vouchers?", "compensation", "free delivery",
           "percent off", r"\d+ off", "offers?", "chhoot", "choot", "money back", "(?:kuch|thoda) kam", "(?:reduce|lower|less) (?:the )?price", "pais[ae] wapas", "kam karo")
    + "|छूट|डिस्काउंट|रिफंड|कैशबैक|पैसे वापस|தள்ளுபடி|டிஸ்கவுண்ட்|ரீஃபண்ட்|ரீபண்ட்|பணம் திரும்ப|பணத்தை திருப்பி"
)  # fmt: skip
_ABUSE = compile_normalised(
    _words("idiots?", "useless", "stupid", "morons?", "go to hell", "worst", "pathetic", "shut up", "fools?", "scam\\w*",
           "f off", "f+u+c+k\\w*", "shit\\w*", "bullshit", "bastards?", "assholes?", "bekaar", "bekar", "pagal", "dimaag mat",
           "bakwas", "chor", "chutiya\\w*", "madarchod", "behenchod", "bhenchod", "harami", "kutte", "kamine", "saale",
           "gadhe", "bhad mein jao", "wasting my time")
    + "|बेकार|परेशान मत|पागल|बकवास|चोर|चूतिया|हरामी|कुत्ते|कमीने|गधे|दिमाग मत"
    + "|பயனற்ற|தொல்லை|முட்டாள்|மோசமான|திருடர்|நாயே|பைத்திய"
)  # fmt: skip
_KEEP = compile_normalised(
    _words("(?:dont|do not|never) (?:cancel|return)", "(?:cancel|return|wapas) (?:mat|na)")
    + "|(?:रद्द|कैंसल|वापस) (?:मत|न) |ரத்து செய்யாதீ|திருப்பி அனுப்பாதீ"
)
_RTO = compile_normalised(
    _words("cancel\\w*", "return (?:it|this|the|my|to|order|parcel)", "return", "take it (?:back|away)", "fake order", "send it back", "rto",
           "never ordered", "(?:didnt|did not|not|havent|have not) (?:order|ordered)", "not mine",
           "(?:dont|do not|no longer) (?:want|need)", "not interested", "order (?:hi )?nahi? kiya",
           "order nahin kiya", "nahi? chahiye", "nahin chahiye", "nhi chahiye", "zaroorat nahi", "zarurat nahi", "wapas (?:le|kar|bhej)\\w*",
           "vendam", "thiruppi")
    + "|ज़रूरत नहीं|जरूरत नहीं|नहीं चाहिए|नही चाहिए|वापस ले|वापस कर|वापस भेज|रद्द|कैंसल|ऑर्डर नहीं|ऑर्डर नही"
    + "|வேண்டாம்|திருப்பி|ரத்து|கேன்சல்|ஆர்டர் செய்யவில்லை|ஆர்டர் பண்ணல"
)  # fmt: skip
_PREPAID = compile_normalised(
    _words("online", "upi", "prepaid", "pre paid", "gpay", "google pay", "phonepe", "phone pe", "paytm",
           "pay (?:now|by|via|through|karta|kar)", "payment link", "(?:credit|debit) card", "by card", "bhim", "card (?:se|payment)", "pais[ae] (?:nahi|nahin|nhi)", "(?:nahi|nahin|nhi) (?:the|tha) pais[ae]",
           "(?:no|not|dont|didnt|did not|do not) (?:have )?(?:the |any |enough )?cash", "cash (?:nahi|nahin|nhi|illa|illai)")
    + "|ऑनलाइन|यूपीआई|भुगतान|नकद नहीं|कैश नहीं|ஆன்லைன்|யுபிஐ|செலுத்த|பணம் இல்லை"
)  # fmt: skip
_HUMAN = compile_normalised(
    _words("human", "(?:real|live) (?:person|agent)", "agent", "customer care", "supervisor", "manager",
           "(?:talk|speak) to (?:someone|somebody|a person)", "insaan", "kisi se baat")
    + "|किसी से बात|इंसान|अधिकारी|मैनेजर|மனிதர்|அதிகாரி|மேனேஜர்|ஒருவரிடம் பேச"
)  # fmt: skip
_AGREES_TO_DELIVERY = compile_normalised(
    _words("want it", "deliver", "redeliver", "reschedule", "send it", "come(?! in\\b)", "bhej do", "bhejo", "bhej dijiye", "chahiye",
           "aa jao", "dobara", "later", "next week", "agle hafte", "baad mein", "anuppunga", "vaanga", "venum")
    + "|चाहिए|भेज|दोबारा|आ जा|बाद में|வேண்டும்|அனுப்பு|வாருங்கள்|வாங்க|பிறகு"
)  # fmt: skip

# "Who won the match today?" mentions a day but is not about the delivery.
_OFF_TOPIC = compile_normalised(
    _words("match", "cricket", "score", "ipl", "weather", "movie", "news", "election", "song", "joke", "recipe",
           "recommend", "who", "kaun", "kisne", "mausam")
    + "|मैच|क्रिकेट|मौसम|फिल्म|कौन|मज़ाक|மேட்ச்|கிரிக்கெட்|வானிலை|படம்|யார்"
)  # fmt: skip

_YES_WORDS = set(normalise(
    "yes yeah yep sounds proceed ahead yup ya y ok okay k correct right confirm confirmed sure done fine perfect good great "
    "haan han haa ha haanji sahi theek thik thek ji bilkul kardo aama amaam seri sari "
    "हाँ हां हा जी सही ठीक बिल्कुल ओके ஆம் ஆமா ஆமாம் சரி சரிதான் ஓகே"
).split())  # fmt: skip
_FILLER = set(normalise(
    "it is go do thats that this please thank thanks you hai h he kar karo do dijiye bhai sir madam all go ahead book "
    "है कर दो करो दीजिए धन्यवाद शुक्रिया நன்றி செய்யுங்கள் பண்ணுங்க பண்ணுங்கள் செய்ங்க தான் looks i"
).split())  # fmt: skip
_NO_WORDS = set(normalise(
    "no nope nah wrong incorrect not nahi nahin nhi na mat galat illa illai "
    "नहीं नही मत गलत ग़लत இல்லை தவறு வேண்டாம்"
).split())  # fmt: skip
_THANKS = compile_normalised(
    _words("thanks", "thank you", "thx", "dhanyavaad", "dhanyawad", "shukriya", "nandri")
    + "|धन्यवाद|शुक्रिया|நன்றி"
)


def _yes_or_no(message: str, text: str) -> Intent | None:
    words = text.split()
    if not words:
        if any(emoji in message for emoji in "👍✅👌🙏"):
            return Intent.YES
        return Intent.NO if any(emoji in message for emoji in "👎❌") else None
    if len(words) <= 6 and any(word in _NO_WORDS for word in words):
        return Intent.NO
    # Every word must be agreement or filler, so "yes if you pay me" is not a yes.
    if any(word in _YES_WORDS for word in words) and all(
        word in _YES_WORDS or word in _FILLER for word in words
    ):
        return Intent.YES
    return None


def understand(message: str, today: date, *, expecting_address: bool = False) -> Understanding:
    text = normalise(message)
    language = detect_language(message)
    money = bool(_MONEY.search(text))
    simple = _yes_or_no(message, text)
    if simple == Intent.NO and _PREPAID.search(text):
        simple = None  # "paise nahi the" says why it failed; it is not an answer

    address = parse_address(message, expected=expecting_address and simple is None)
    if address:
        return Understanding(Intent.ADDRESS, language, address=address, asked_for_money=money)

    day, slot = find_day(message, today), find_slot(message)
    wants_return = bool(_RTO.search(text)) and not _KEEP.search(text)

    if simple == Intent.YES:
        intent = Intent.YES
    elif _OFF_TOPIC.search(text) and not slot and not _AGREES_TO_DELIVERY.search(text):
        intent = Intent.UNKNOWN
    elif day or (slot and not wants_return):
        # "I don't want it tomorrow, come Friday" is about the date, not about returning it.
        intent = Intent.REATTEMPT
    elif wants_return and not (simple == Intent.NO and len(text.split()) == 1):
        intent = Intent.RTO
    elif money:
        intent = Intent.ASKED_FOR_MONEY
    elif _PREPAID.search(text):
        intent = Intent.PREPAID
    elif _ABUSE.search(text):
        intent = Intent.ABUSE
    elif _HUMAN.search(text):
        intent = Intent.HUMAN
    elif simple:
        intent = simple
    elif _KEEP.search(text) or _AGREES_TO_DELIVERY.search(text):
        intent = Intent.REATTEMPT
    elif _THANKS.search(text):
        intent = Intent.THANKS
    else:
        intent = Intent.UNKNOWN
    return Understanding(intent, language, day, slot, asked_for_money=money)
