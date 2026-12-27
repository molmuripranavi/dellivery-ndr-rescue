"""Shared page setup and wording."""

from datetime import date, datetime

from fastapi.templating import Jinja2Templates

from app.conversation.schedule import INDIA
from app.web import WEB_FOLDER
from app.web.assets import static

REASONS = {
    "CUSTOMER_NOT_REACHABLE": "Not reachable",
    "ADDRESS_ISSUE": "Address issue",
    "COD_NOT_READY": "Cash not ready",
    "CUSTOMER_REFUSED": "Refused",
    "FUTURE_DELIVERY_REQUESTED": "Asked for later",
}
LANGUAGES = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish", "ta": "Tamil"}
ATTENTION = {
    "NOT_ANSWERED": "Customer wrote, but the agent could not answer",
    "NO_REPLY": "No reply after one reminder",
    "CHANGE_REQUEST": "Wants to change a booking",
    "ABUSE": "Upset customer",
    "ASKED_FOR_HUMAN": "Asked for a person",
    "WRITE_UNCONFIRMED": "TMS has not confirmed a change",
    "WRITE_REFUSED": "TMS refused a change",
}
ACTIONS = {
    "reattempt": "Delivery slot",
    "address": "Address",
    "payment-mode": "Online payment",
    "rto": "Return",
    "opt-out": "Opt-out",
}


def status_of(conversation) -> tuple[str, str, str]:
    """Icon, label and colour name for a conversation. Colour is never the only signal."""
    if conversation is None:
        return "○", "Not contacted", "neutral"
    match conversation.state:
        case "NEEDS_REVIEW":
            return "!", "Needs attention", "serious"
        case "HUMAN_TAKEOVER":
            return "☺", "With a person", "info"
        case "OPTED_OUT":
            return "⊘", "Opted out", "neutral"
    match conversation.outcome:
        case "RESCUED":
            return "✓", "Rescued", "good"
        case "RETURNED":
            return "↩", "Returned", "neutral"
    if conversation.state == "RESOLVED":
        return "✓", "Closed", "neutral"
    if conversation.last_sender == "CUSTOMER":
        return "…", "Processing", "info"
    return "…", "Waiting for customer", "info"


def india_time(value: datetime | None) -> str:
    return value.astimezone(INDIA).strftime("%d %b, %H:%M") if value else ""


def clock(value: datetime) -> str:
    return value.astimezone(INDIA).strftime("%H:%M")


def tms_time(value: str) -> str:
    return india_time(datetime.fromisoformat(value))


def day(value: date) -> str:
    return f"{value.day} {value:%b %Y}"


def percent(value: float | None) -> str:
    """One decimal at most: 33.3%, 50%. Without data there is no percentage to show."""
    return "Unavailable" if value is None else f"{value:.1f}".removesuffix(".0") + "%"


def duration(minutes: float | None) -> str:
    if minutes is None:
        return "Unavailable"
    if minutes < 1:
        return "<1 min"
    return f"{minutes:.0f} min" if minutes < 120 else f"{minutes / 60:.1f} h"


pages = Jinja2Templates(directory=WEB_FOLDER / "templates")
pages.env.filters["india_time"] = india_time
pages.env.filters["clock"] = clock
pages.env.filters |= {"day": day, "percent": percent, "duration": duration}
pages.env.filters["tms_time"] = tms_time
pages.env.globals.update(
    static=static,
    REASONS=REASONS,
    LANGUAGES=LANGUAGES,
    ATTENTION=ATTENTION,
    ACTIONS=ACTIONS,
    status_of=status_of,
)
# Icons, the logo and chat bubbles, available in every page.
pages.env.globals["ui"] = pages.env.get_template("_ui.html").module
