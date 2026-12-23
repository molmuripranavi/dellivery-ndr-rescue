"""Sends changes to the TMS exactly once, and never claims success without proof."""

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Conversation, TmsWrite, WriteStatus
from app.tms.client import TmsClient, TmsError, TmsRejected, TmsUnavailable

logger = logging.getLogger(__name__)


def prepare(session: Session, conversation: Conversation, action: str, payload: dict) -> TmsWrite:
    """Save the intended change before sending, so a crash cannot lose or duplicate it."""
    # The key belongs to this one change: every retry reuses it and no other change can.
    write_id = uuid.uuid4()
    write = TmsWrite(
        id=write_id,
        conversation_id=conversation.id,
        shipment_id=conversation.shipment_id,
        ndr_id=conversation.ndr_id,
        action=action,
        payload=payload,
        idempotency_key=f"ndr-{write_id}",
    )
    session.add(write)
    session.commit()
    return write


def send(session: Session, tms: TmsClient, awb: str, write: TmsWrite) -> dict[str, Any] | None:
    """Send a saved change and record the result. Returns the TMS reply if it was confirmed."""
    write.attempts += 1
    result = None
    try:
        result = tms.write(awb, write.action, write.payload, write.idempotency_key)
        if shows_change(result, write.action, write.payload):
            write.status, write.error_code = WriteStatus.CONFIRMED, None
        else:
            write.status, write.error_code = WriteStatus.UNKNOWN, "RESPONSE_MISMATCH"
            result = None
    except TmsRejected as error:
        write.status, write.error_code = WriteStatus.REJECTED, error.code
    except TmsUnavailable as error:
        write.status, write.error_code = WriteStatus.UNKNOWN, str(error)[:64]
    except TmsError as error:
        write.status, write.error_code = WriteStatus.REJECTED, type(error).__name__
    session.commit()
    logger.info("TMS write finished: %s %s", write.action, write.status)
    return result


def unfinished(session: Session, conversation: Conversation) -> list[TmsWrite]:
    """Changes whose result we never learned, oldest first."""
    query = (
        select(TmsWrite)
        .where(
            TmsWrite.conversation_id == conversation.id,
            TmsWrite.status.in_([WriteStatus.PENDING, WriteStatus.UNKNOWN]),
        )
        .order_by(TmsWrite.created_at)
    )
    return list(session.scalars(query))


def booking_in_doubt(session: Session, conversation: Conversation) -> bool:
    """Is another conversation's booking for this shipment still unconfirmed?"""
    query = select(TmsWrite.id).where(
        TmsWrite.shipment_id == conversation.shipment_id,
        TmsWrite.conversation_id != conversation.id,
        TmsWrite.action == "reattempt",
        TmsWrite.status.in_([WriteStatus.PENDING, WriteStatus.UNKNOWN]),
    )
    return session.scalar(query.limit(1)) is not None


def shows_change(shipment: dict[str, Any], action: str, payload: dict[str, Any]) -> bool:
    """Does this shipment, as the TMS describes it, include the change?"""
    if action == "reattempt":
        booked = shipment.get("next_attempt") or {}
        return all(booked.get(field) == payload[field] for field in ("date", "slot"))
    if action == "address":
        saved = shipment.get("address") or {}
        return all(saved.get(field) == value for field, value in payload.items())
    if action == "payment-mode":
        return str(shipment.get("payment_mode", "")).startswith("PREPAID")
    if action == "rto":
        return str(shipment.get("status", "")).startswith("RTO")
    if action == "opt-out":
        return shipment.get("opted_out") is True
    raise ValueError(f"Unknown action: {action}")
