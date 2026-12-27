"""The operations dashboard."""

import hmac
import logging
import time
from collections import deque
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.conversation import engine, schedule
from app.conversation.templates import LANGUAGES
from app.db.locks import one_at_a_time
from app.db.models import (
    AuditEntry,
    Conversation,
    ConversationState,
    Message,
    MessageSender,
    Shipment,
    TmsWrite,
)
from app.db.session import get_session
from app.safety.output_guard import Violation, find_violations
from app.tms import feed
from app.tms.client import TmsError
from app.web.analytics import PERIODS, Period, analytics, read_period
from app.web.pages import REASONS, pages
from app.web.queries import PAGE_SIZE, VIEWS, Filters, list_ndrs, metrics
from app.worker import can_start, start_conversation

router = APIRouter(prefix="/ops", include_in_schema=False)
logger = logging.getLogger(__name__)
Database = Annotated[Session, Depends(get_session)]

_failed_logins: deque[float] = deque(maxlen=10)


def same_site(request: Request) -> None:
    """Refuse form posts sent from other websites."""
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and urlsplit(origin).netloc != request.url.netloc:
        raise HTTPException(403, "Request came from another site")


def signed_in(request: Request) -> str:
    same_site(request)
    name = request.session.get("name")
    if not name:
        # HTMX swaps page parts, so tell it to move the whole page to the login form.
        if request.headers.get("hx-request"):
            raise HTTPException(401, headers={"HX-Redirect": "/ops/login"})
        raise HTTPException(303, headers={"Location": "/ops/login"})
    return name


Person = Annotated[str, Depends(signed_in)]


def _matches(password: str, expected: SecretStr | None) -> bool:
    return expected is not None and hmac.compare_digest(
        password.encode(), expected.get_secret_value().encode()
    )


@router.get("/login")
def login_form(request: Request) -> HTMLResponse:
    closed = get_settings().ops_password is None
    return pages.TemplateResponse(request, "login.html", {"closed": closed})


@router.post("/login", dependencies=[Depends(same_site)])
def login(request: Request, name: Annotated[str, Form()], password: Annotated[str, Form()]):
    settings = get_settings()
    expected = settings.ops_password
    now = time.monotonic()
    if len(_failed_logins) == _failed_logins.maxlen and now - _failed_logins[0] < 300:
        error, status = "Too many attempts. Please wait five minutes.", 429
    elif not (name := name.strip()[:40]):
        error, status = "Please enter your name.", 400
    elif _matches(password, expected):
        request.session.update(name=name, judge=False)
        return RedirectResponse("/ops", 303)
    elif expected and _matches(password, settings.judge_password):
        request.session.update(name=f"{name} (judge)", judge=True)
        return RedirectResponse("/ops", 303)
    else:
        _failed_logins.append(now)
        error, status = "That password is not correct.", 401
    context = {"error": error, "closed": expected is None}
    return pages.TemplateResponse(request, "login.html", context, status_code=status)


@router.post("/logout", dependencies=[Depends(same_site)])
def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse("/ops/login", 303)


def read_filters(
    view: str = "all", reason: str = "", language: str = "", q: str = "", page: int = 1
) -> Filters:
    return Filters(
        view=view if view in VIEWS else "all",
        reason=reason if reason in REASONS else "",
        language=language if language in LANGUAGES else "",
        q=q[:64],
        page=min(max(page, 1), 10_000),
    )


@router.get("")
def home(
    request: Request,
    person: Person,
    session: Database,
    filters: Annotated[Filters, Depends(read_filters)],
) -> HTMLResponse:
    rows, total = list_ndrs(session, filters)
    context = {
        "person": person,
        "rows": rows,
        "total": total,
        "last_page": max(1, -(-total // PAGE_SIZE)),
        "filters": filters,
        "views": VIEWS,
        "metrics": metrics(session),
    }
    live_part = request.headers.get("hx-target") == "live"
    return pages.TemplateResponse(request, "_live.html" if live_part else "home.html", context)


@router.get("/analytics")
def analytics_page(
    request: Request,
    person: Person,
    session: Database,
    period: Annotated[Period, Depends(read_period)],
) -> HTMLResponse:
    context = {
        "person": person,
        "period": period,
        "periods": PERIODS,
        "data": analytics(session, period),
        "now": schedule.india_now(),
    }
    return pages.TemplateResponse(request, "analytics.html", context)


@router.post("/test-ndr")
def create_test_ndr(
    person: Person,
    session: Database,
    reason: Annotated[str, Form()],
    language: Annotated[str, Form()],
) -> RedirectResponse:
    if reason not in REASONS or language not in LANGUAGES:
        raise HTTPException(400, "Unknown reason or language")
    try:
        with feed.connect(feed.own_key(session)) as tms:
            ndr = tms.create_test_ndr(reason, language)
    except TmsError as error:
        raise HTTPException(503, "The TMS is not responding; please try again") from error
    feed.store_ndr(session, ndr, "feed")
    _audit(session, person, "CREATED_TEST_NDR", ndr["awb"])
    session.commit()
    return _back_to(ndr["awb"])


@router.get("/shipments/{awb}")
def shipment_page(request: Request, awb: str, person: Person, session: Database) -> HTMLResponse:
    context = _shipment_context(session, awb)
    entries = session.scalars(
        select(AuditEntry).where(AuditEntry.awb == awb).order_by(AuditEntry.id.desc()).limit(20)
    ).all()
    context |= {"person": person, "audit": entries, "error": request.session.pop("error", None)}
    context["judge"] = request.session.get("judge", False)
    return pages.TemplateResponse(request, "shipment.html", context)


@router.get("/shipments/{awb}/thread")
def thread(
    request: Request, awb: str, _: Person, session: Database, state: str = ""
) -> HTMLResponse:
    context = _shipment_context(session, awb)
    conversation = context["conversation"]
    # The buttons depend on the state, so reload the whole page when it changes.
    changed = state != (conversation.state if conversation else "")
    headers = {"HX-Refresh": "true"} if changed else None
    return pages.TemplateResponse(request, "_thread.html", context, headers=headers)


@router.get("/shipments/{awb}/timeline")
def timeline(request: Request, awb: str, _: Person, session: Database) -> HTMLResponse:
    """What the TMS itself says right now."""
    conversation = _latest(session, awb)
    key = conversation.tms_api_key if conversation else feed.own_key(session)
    try:
        with feed.connect(key) as tms:
            context = {"shipment": tms.get_shipment(awb)}
    except TmsError:
        context = {"shipment": None}
    return pages.TemplateResponse(request, "_timeline.html", context)


@router.post("/shipments/{awb}/phone")
def show_phone(request: Request, awb: str, person: Person, session: Database) -> HTMLResponse:
    if request.session.get("judge"):
        raise HTTPException(403, "The judge login cannot reveal phone numbers")
    event = _shipment_context(session, awb)["event"]
    _audit(session, person, "VIEWED_PHONE", awb)
    session.commit()
    return HTMLResponse(
        event.details["phone"] if event and event.details["phone"].isdigit() else "–"
    )


@router.post("/shipments/{awb}/start")
def start(request: Request, awb: str, person: Person, session: Database) -> RedirectResponse:
    _find(session, awb)
    session.rollback()
    try:
        started = start_conversation(awb, "ops")
    except TmsError:
        request.session["error"] = "The TMS is not responding. Please try again in a minute."
    else:
        if started:
            _audit(session, person, "STARTED", awb)
            session.commit()
        else:
            request.session["error"] = (
                "Not started: this failed delivery already has a conversation or is closed, "
                "or the customer has said STOP."
            )
    return _back_to(awb)


@router.post("/shipments/{awb}/take-over")
def take_over(awb: str, person: Person, session: Database) -> RedirectResponse:
    with one_at_a_time(awb):
        conversation = _open_conversation(session, awb)
        engine.take_over(conversation)
        _audit(session, person, "TOOK_OVER", awb)
        session.commit()
    return _back_to(awb)


@router.post("/shipments/{awb}/give-back")
def give_back(awb: str, person: Person, session: Database) -> RedirectResponse:
    with one_at_a_time(awb):
        conversation = _open_conversation(session, awb)
        engine.give_back(conversation)
        _audit(session, person, "GAVE_BACK", awb)
        session.commit()
    return _back_to(awb)


@router.post("/shipments/{awb}/close")
def close(awb: str, person: Person, session: Database) -> RedirectResponse:
    with one_at_a_time(awb):
        conversation = _open_conversation(session, awb)
        conversation.state = ConversationState.RESOLVED
        conversation.attention = None
        _audit(session, person, "CLOSED", awb)
        session.commit()
    return _back_to(awb)


@router.post("/shipments/{awb}/message")
def send_message(
    request: Request, awb: str, person: Person, session: Database, text: Annotated[str, Form()]
) -> RedirectResponse:
    text = text.strip()[:2000]
    if text and Violation.MONEY in find_violations(text):
        request.session["error"] = (
            "Not sent. Messages may not mention refunds, discounts or free delivery."
        )
        return _back_to(awb)
    with one_at_a_time(awb):
        conversation = _open_conversation(session, awb)
        if conversation.state != ConversationState.HUMAN_TAKEOVER:
            request.session["error"] = "Not sent. Take over the conversation first."
        elif text:
            engine.add_message(session, conversation, MessageSender.HUMAN, text)
            _audit(session, person, "SENT_MESSAGE", awb)
            session.commit()
    return _back_to(awb)


def _find(session: Session, awb: str) -> Shipment:
    shipment = session.scalar(select(Shipment).where(Shipment.awb == awb))
    if shipment is None:
        raise HTTPException(404, "No such shipment")
    return shipment


def _latest(session: Session, awb: str) -> Conversation | None:
    query = select(Conversation).where(Conversation.shipment_id == _find(session, awb).id)
    return session.scalar(query.order_by(Conversation.created_at.desc()).limit(1))


def _open_conversation(session: Session, awb: str) -> Conversation:
    conversation = _latest(session, awb)
    if conversation is None:
        raise HTTPException(409, "There is no conversation yet")
    if conversation.state == ConversationState.OPTED_OUT:
        raise HTTPException(409, "This customer has said STOP and must not be messaged")
    return conversation


def _shipment_context(session: Session, awb: str) -> dict:
    shipment = _find(session, awb)
    conversations = session.scalars(
        select(Conversation)
        .where(Conversation.shipment_id == shipment.id)
        .order_by(Conversation.created_at)
    ).all()
    messages: dict = {conversation.id: [] for conversation in conversations}
    for message in session.scalars(
        select(Message).where(Message.conversation_id.in_(messages)).order_by(Message.id)
    ):
        messages[message.conversation_id].append(message)
    writes = session.scalars(
        select(TmsWrite).where(TmsWrite.shipment_id == shipment.id).order_by(TmsWrite.created_at)
    ).all()
    return {
        "awb": awb,
        "event": feed.latest_ndr(session, shipment.id),
        "conversations": conversations,
        "conversation": conversations[-1] if conversations else None,
        "can_start": can_start(session, shipment.id),
        "messages": messages,
        "writes": writes,
    }


def _audit(session: Session, actor: str, action: str, awb: str) -> None:
    session.add(AuditEntry(actor=actor, action=action, awb=awb))


def _back_to(awb: str) -> RedirectResponse:
    return RedirectResponse(f"/ops/shipments/{awb}", 303)
