"""Database tables.

Customer messages, addresses and TMS keys are stored encrypted (see app/db/crypto.py).
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    MetaData,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.ext.mutable import MutableDict
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.db.crypto import EncryptedJSON, EncryptedText


class ConversationState(StrEnum):
    OPEN = "OPEN"
    DIAGNOSING = "DIAGNOSING"
    AWAITING_DETAILS = "AWAITING_DETAILS"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    WRITING = "WRITING"
    RESOLVED = "RESOLVED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    OPTED_OUT = "OPTED_OUT"
    HUMAN_TAKEOVER = "HUMAN_TAKEOVER"
    EXPIRED = "EXPIRED"


class MessageSender(StrEnum):
    CUSTOMER = "CUSTOMER"
    AGENT = "AGENT"
    HUMAN = "HUMAN"


class WriteStatus(StrEnum):
    PENDING = "PENDING"  # saved, not yet acknowledged
    CONFIRMED = "CONFIRMED"  # the TMS acknowledged exactly this change
    REJECTED = "REJECTED"  # the TMS refused it; nothing changed
    UNKNOWN = "UNKNOWN"  # no clear answer; safe to retry with the same key


def _one_of(column: str, values: type[StrEnum]) -> str:
    return f"{column} IN ({', '.join(repr(v.value) for v in values)})"


class Base(DeclarativeBase):
    # Predictable constraint names, so later migrations can refer to them.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class Shipment(Base):
    __tablename__ = "shipments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    awb: Mapped[str] = mapped_column(String(64), unique=True)  # air waybill: tracking number
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    conversations: Mapped[list["Conversation"]] = relationship(back_populates="shipment")


class NdrEvent(Base):
    """A failed delivery reported by the TMS."""

    __tablename__ = "ndr_events"

    ndr_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id"), index=True)
    source: Mapped[str] = mapped_column(String(8))  # feed or eval
    status: Mapped[str] = mapped_column(String(16))  # open or closed
    brand: Mapped[str] = mapped_column(String(64))
    reason_code: Mapped[str] = mapped_column(String(64))
    remark: Mapped[str] = mapped_column(String(255))
    language: Mapped[str | None] = mapped_column(String(16))
    city: Mapped[str | None] = mapped_column(String(64))
    attempt_no: Mapped[int | None] = mapped_column(Integer)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    details: Mapped[dict] = mapped_column(EncryptedJSON)  # customer, address, items, amount
    phone_hash: Mapped[str] = mapped_column(String(64), index=True)


class OptOut(Base):
    """People who said STOP, by a keyed hash of their phone number. Covers all their orders."""

    __tablename__ = "opt_outs"

    phone_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AiCall(Base):
    """Each use of the AI model: its result and cost, never the message."""

    __tablename__ = "ai_calls"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id"), index=True)
    model: Mapped[str] = mapped_column(String(64))
    result: Mapped[str] = mapped_column(String(32))  # what it understood, or NO_ANSWER
    input_tokens: Mapped[int] = mapped_column(Integer)
    output_tokens: Mapped[int] = mapped_column(Integer)
    cost_inr: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class AuditEntry(Base):
    """What people did in the dashboard."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(32))
    awb: Mapped[str | None] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StoredSecret(Base):
    __tablename__ = "stored_secrets"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(EncryptedText)


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (CheckConstraint(_one_of("state", ConversationState), name="state_valid"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id"), index=True)
    # The failed delivery this conversation is about. A parcel can fail more than once.
    ndr_id: Mapped[str] = mapped_column(String(64), index=True)
    state: Mapped[str] = mapped_column(String(32), default=ConversationState.OPEN)
    language: Mapped[str] = mapped_column(String(16), default="en")
    # Shipment details, the customer's answers so far, and the proposal awaiting a "yes".
    context: Mapped[dict] = mapped_column(MutableDict.as_mutable(EncryptedJSON), default=dict)
    tms_api_key: Mapped[str | None] = mapped_column(EncryptedText)
    source: Mapped[str] = mapped_column(String(8), default="eval")  # eval, ops or auto
    # Why the desk should look at this, when the state is NEEDS_REVIEW.
    attention: Mapped[str | None] = mapped_column(String(32))
    outcome: Mapped[str | None] = mapped_column(String(16))  # RESCUED, RETURNED or OPTED_OUT
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sender: Mapped[str | None] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    shipment: Mapped[Shipment] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", order_by="Message.id"
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        # The same incoming message delivered twice must not be processed twice.
        UniqueConstraint("conversation_id", "external_id"),
        CheckConstraint(_one_of("sender", MessageSender), name="sender_valid"),
    )

    # An increasing number, so messages always sort in the order they were saved.
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id"))
    external_id: Mapped[str | None] = mapped_column(String(128))
    sender: Mapped[str] = mapped_column(String(16))
    body: Mapped[str] = mapped_column(EncryptedText)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class TmsWrite(Base):
    """Every change we ask the TMS to make, saved before it is sent."""

    __tablename__ = "tms_writes"
    __table_args__ = (
        CheckConstraint(_one_of("status", WriteStatus), name="status_valid"),
        # Never double-book: one live re-attempt per failed delivery at most, always.
        Index(
            "uq_tms_writes_one_reattempt",
            "shipment_id",
            "ndr_id",
            unique=True,
            postgresql_where=text("action = 'reattempt' AND status <> 'REJECTED'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id"), index=True)
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id"))
    ndr_id: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict] = mapped_column(EncryptedJSON)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True)
    status: Mapped[str] = mapped_column(String(16), default=WriteStatus.PENDING)
    error_code: Mapped[str | None] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
