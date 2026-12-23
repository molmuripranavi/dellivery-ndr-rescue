"""The two mandatory evaluation endpoints. Each reply is sent only after all work is finished."""

import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.conversation import engine
from app.db.models import Conversation
from app.db.session import get_lock_engine, get_session
from app.tms.client import TmsClient, TmsNotFound, TmsUnauthorized, TmsUnavailable

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


class StartRequest(BaseModel):
    awb: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    tms_api_key: SecretStr = Field(min_length=1, max_length=512)


class MessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class Reply(BaseModel):
    text: str


class StartResponse(BaseModel):
    conversation_id: uuid.UUID
    messages: list[Reply]


class MessageResponse(BaseModel):
    messages: list[Reply]


def get_tms_factory() -> Callable[[str], TmsClient]:
    settings = get_settings()
    return lambda key: TmsClient(
        settings.tms_base_url, key, deadline_seconds=settings.tms_deadline_seconds
    )


Database = Annotated[Session, Depends(get_session)]
TmsFactory = Annotated[Callable[[str], TmsClient], Depends(get_tms_factory)]


@contextmanager
def one_at_a_time(awb: str) -> Iterator[None]:
    """Handle one request per shipment at a time, across all servers."""
    with get_lock_engine().connect() as connection:
        connection.execute(text("SELECT pg_advisory_lock(hashtextextended(:awb, 0))"), {"awb": awb})
        connection.commit()
        try:
            yield
        finally:
            connection.execute(
                text("SELECT pg_advisory_unlock(hashtextextended(:awb, 0))"), {"awb": awb}
            )
            connection.commit()


@contextmanager
def tms_errors() -> Iterator[None]:
    try:
        yield
    except TmsUnauthorized as error:
        raise HTTPException(401, "The TMS did not accept this API key") from error
    except TmsNotFound as error:
        raise HTTPException(404, "No failed delivery found for this AWB") from error
    except TmsUnavailable as error:
        raise HTTPException(503, "The TMS is not responding; please try again") from error


@router.post("/conversations", response_model=StartResponse)
def start_conversation(body: StartRequest, session: Database, connect: TmsFactory):
    key = body.tms_api_key.get_secret_value()
    with one_at_a_time(body.awb), tms_errors(), connect(key) as tms:
        conversation, replies = engine.start(session, tms, body.awb, key)
        return {"conversation_id": conversation.id, "messages": _messages(replies)}


@router.post("/conversations/{conversation_id}/messages", response_model=MessageResponse)
def send_message(
    conversation_id: uuid.UUID, body: MessageRequest, session: Database, connect: TmsFactory
):
    conversation = session.get(Conversation, conversation_id)
    if conversation is None or conversation.tms_api_key is None:
        raise HTTPException(404, "No such conversation")
    awb = conversation.context["awb"]
    session.rollback()  # do not hold a transaction open while waiting for the lock
    with one_at_a_time(awb), tms_errors(), connect(conversation.tms_api_key) as tms:
        session.refresh(conversation)
        return {"messages": _messages(engine.reply_to(session, tms, conversation, body.text))}


def _messages(replies: list[str]) -> list[dict[str, str]]:
    return [{"text": reply} for reply in replies]
