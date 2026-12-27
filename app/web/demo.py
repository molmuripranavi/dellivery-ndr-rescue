"""The public live demo page.

It runs the same agent as the evaluation API, on made-up deliveries in a sandbox tenant of its own.
Demo chats are left out of the dashboard, and limits keep visitors from slowing the real service.
"""

import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.eval import TmsFactory
from app.conversation import engine
from app.db.locks import one_at_a_time
from app.db.models import Conversation, Message, TmsWrite
from app.db.session import get_session
from app.tms import feed
from app.tms.client import TmsClient, TmsError
from app.web.ops import same_site
from app.web.pages import ACTIONS, LANGUAGES, REASONS, pages

router = APIRouter(prefix="/demo", include_in_schema=False, dependencies=[Depends(same_site)])
Database = Annotated[Session, Depends(get_session)]

STARTS_PER_MINUTE = 6  # each uses about 3 of the sandbox's 30 requests a minute
STARTS_PER_DAY = 300
MESSAGES_PER_CHAT = 40

# Replies a visitor can send with one press: new slot, pay online, return, yes, stop.
SUGGESTIONS = {
    "en": [
        "Please come tomorrow evening",
        "Can I pay by UPI?",
        "I don't want it anymore",
        "Yes",
        "STOP",
    ],
    "hi": ["कल शाम को भेज दीजिए", "क्या मैं यूपीआई से दे सकता हूँ?", "मुझे नहीं चाहिए", "हाँ", "STOP"],
    "hinglish": [
        "Kal shaam ko bhej do",
        "UPI se pay kar sakta hoon?",
        "Mujhe nahi chahiye",
        "Haan",
        "STOP",
    ],
    "ta": ["நாளை மாலை வாருங்கள்", "யுபிஐ மூலம் செலுத்தலாமா?", "எனக்கு வேண்டாம்", "ஆம்", "STOP"],
}
ADDRESS_SUGGESTION = "Flat 22, MG Road, near City Mall, "  # then a PIN code the TMS serves


SCENARIOS = [
    ("CUSTOMER_NOT_REACHABLE", "I was not home", "Ask for another day or time"),
    ("ADDRESS_ISSUE", "The address was wrong", "Send the correct address"),
    ("COD_NOT_READY", "I had no cash ready", "Switch to online payment"),
    ("CUSTOMER_REFUSED", "I refused the parcel", "Send it back, or change your mind"),
    ("FUTURE_DELIVERY_REQUESTED", "I asked for another day", "Choose the new slot"),
]


def _show(request: Request, part: str, **context) -> HTMLResponse:
    return pages.TemplateResponse(request, part, context)


def _timeline(tms: TmsClient, awb: str) -> dict | None:
    try:
        return tms.get_shipment(awb)
    except TmsError:
        return None


def _progress(conversation: Conversation, writes: list[TmsWrite]) -> list[tuple[str, str, str]]:
    """The five steps as they really stand: title, detail, and done, now, next or bad."""
    proposal = conversation.context.get("proposal")
    last = writes[-1] if writes else None
    change = proposal["action"] if proposal else last.action if last else None
    chosen = (
        "Customer chooses an action",
        ACTIONS[change] if change else "",
        "done" if change else "now",
    )
    if proposal:
        confirmed, saved = ("Waiting for a yes", "now"), ("", "next")
    elif last is None:
        confirmed, saved = ("", "next"), ("", "next")
    else:
        confirmed = ("Not needed for STOP" if change == "opt-out" else "", "done")
        saved = {
            "CONFIRMED": ("Confirmed by the TMS", "done"),
            "REJECTED": ("The TMS refused this change", "bad"),
        }.get(last.status, ("Not confirmed by the TMS yet", "now"))
    reason = REASONS.get(conversation.context["reason_code"], "")
    return [
        ("NDR detected", reason, "done"),
        ("AI contacts customer", LANGUAGES.get(conversation.language, ""), "done"),
        chosen,
        ("AI confirms the action", *confirmed),
        ("TMS gets updated", *saved),
    ]


def _chat(session: Session, conversation: Conversation) -> dict:
    query = select(Message).where(Message.conversation_id == conversation.id).order_by(Message.id)
    suggestions = SUGGESTIONS.get(conversation.language, SUGGESTIONS["en"])
    if conversation.context.get("collecting") in ("address", "line1"):
        pincode = conversation.context["address"]["pincode"]
        suggestions = [ADDRESS_SUGGESTION + pincode, *suggestions[-2:]]
    writes = session.scalars(
        select(TmsWrite)
        .where(TmsWrite.conversation_id == conversation.id)
        .order_by(TmsWrite.created_at)
    ).all()
    proposal = conversation.context.get("proposal")
    return {
        "progress": _progress(conversation, writes),
        "pending": f"The change ({ACTIONS[proposal['action']].lower()})" if proposal else None,
        "conversation": conversation,
        "messages": session.scalars(query).all(),
        "suggestions": suggestions,
        "ended": conversation.state == "OPTED_OUT",
    }


def _too_busy(session: Session) -> bool:
    def since(period: timedelta):
        return func.count().filter(Conversation.created_at > func.now() - period)

    minute, day = session.execute(
        select(since(timedelta(minutes=1)), since(timedelta(days=1))).where(
            Conversation.source == "demo"
        )
    ).one()
    return minute >= STARTS_PER_MINUTE or day >= STARTS_PER_DAY


@router.get("")
def page(request: Request) -> HTMLResponse:
    return _show(request, "demo.html", scenarios=SCENARIOS)


@router.post("")
def start(
    request: Request, session: Database, connect: TmsFactory,
    reason: Annotated[str, Form()], language: Annotated[str, Form()],
) -> HTMLResponse:  # fmt: skip
    if reason not in REASONS or language not in LANGUAGES:
        raise HTTPException(400, "Unknown reason or language")
    if _too_busy(session):
        message = "Many people are trying the demo right now. Please try again in a minute."
        return _show(request, "_demo_start.html", problem=message)
    try:
        key = feed.sandbox_key(session, "demo_tms_api_key", connect)
        with connect(key) as tms:
            awb = tms.create_test_ndr(reason, language)["awb"]
            conversation, _ = engine.start(session, tms, awb, key, source="demo")
            shipment = _timeline(tms, awb)
    except TmsError:
        session.rollback()
        message = "The courier's test system is not responding. Please try again in a minute."
        return _show(request, "_demo_start.html", problem=message)
    return _show(request, "_demo_chat.html", shipment=shipment, **_chat(session, conversation))


@router.post("/{conversation_id}")
def send(
    request: Request, conversation_id: uuid.UUID, session: Database, connect: TmsFactory,
    text: Annotated[str, Form(max_length=500)],
) -> HTMLResponse:  # fmt: skip
    conversation = session.get(Conversation, conversation_id)
    if conversation is None or conversation.source != "demo":
        raise HTTPException(404, "No such demo chat")

    def count(what, *conditions) -> int:
        query = select(func.count()).select_from(what)
        return session.scalar(query.where(what.conversation_id == conversation_id, *conditions))

    if count(Message, Message.sender == "CUSTOMER") >= MESSAGES_PER_CHAT:
        problem = "This demo chat has reached its limit. Please start a new one."
        return _show(request, "_demo_chat.html", problem=problem, **_chat(session, conversation))

    awb, problem, extra = conversation.context["awb"], None, {}
    session.rollback()
    if text.strip():
        try:
            with one_at_a_time(awb), connect(conversation.tms_api_key) as tms:
                session.refresh(conversation)
                before = count(TmsWrite)
                engine.reply_to(session, tms, conversation, text.strip())
                if count(TmsWrite) != before:  # only then can the courier's record have changed
                    extra["shipment"] = _timeline(tms, awb)
        except TmsError:
            session.rollback()
            problem = "The courier's test system is not responding. Please send that again."
    return _show(
        request, "_demo_chat.html", problem=problem, sent=True, **extra,
        **_chat(session, conversation),
    )  # fmt: skip
