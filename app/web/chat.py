"""The customer's chat page. The link contains the conversation's unguessable ID."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.eval import TmsFactory, tms_errors
from app.conversation import engine
from app.db.locks import one_at_a_time
from app.db.models import Conversation, Message
from app.db.session import get_session
from app.web.pages import pages

router = APIRouter(prefix="/chat", include_in_schema=False)
Database = Annotated[Session, Depends(get_session)]


def _load(session: Session, conversation_id: uuid.UUID) -> Conversation:
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(404, "This chat link is not valid")
    if conversation.source == "eval":
        return conversation
    # If the parcel fails again, the link the customer already has opens the new conversation.
    query = select(Conversation).where(
        Conversation.shipment_id == conversation.shipment_id, Conversation.source != "eval"
    )
    return session.scalars(query.order_by(Conversation.created_at.desc()).limit(1)).one()


def _context(session: Session, conversation: Conversation) -> dict:
    query = select(Message).where(Message.conversation_id == conversation.id).order_by(Message.id)
    return {"conversation": conversation, "messages": session.scalars(query).all()}


@router.get("/{conversation_id}")
def page(request: Request, conversation_id: uuid.UUID, session: Database) -> HTMLResponse:
    conversation = _load(session, conversation_id)
    part = "_chat.html" if request.headers.get("hx-request") else "chat.html"
    return pages.TemplateResponse(request, part, _context(session, conversation))


@router.post("/{conversation_id}")
def send(
    request: Request, conversation_id: uuid.UUID, session: Database, connect: TmsFactory,
    text: Annotated[str, Form(max_length=2000)],
) -> HTMLResponse:  # fmt: skip
    conversation = _load(session, conversation_id)
    awb = conversation.context["awb"]
    session.rollback()
    if text.strip():
        with one_at_a_time(awb), tms_errors(), connect(conversation.tms_api_key) as tms:
            session.refresh(conversation)
            engine.reply_to(session, tms, conversation, text.strip())
    return pages.TemplateResponse(
        request, "_chat.html", _context(session, conversation) | {"sent": True}
    )
