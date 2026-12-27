"""Background work: the NDR list, first messages, the one reminder, and unfinished TMS changes.

Runs as a thread inside the web app, which avoids paying for a second service. A database lock
ensures only one copy is active, however many servers there are.
"""

import logging
import threading
import time
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.conversation import engine, schedule
from app.db.locks import one_at_a_time, only_one_worker
from app.db.models import (
    Conversation,
    ConversationState,
    MessageSender,
    NdrEvent,
    OptOut,
    Shipment,
    TmsWrite,
    WriteStatus,
)
from app.db.session import get_engine
from app.tms import feed
from app.tms.client import TmsError

logger = logging.getLogger(__name__)

WAITING = engine.WAITING_STATES
_WITH_DESK = [ConversationState.NEEDS_REVIEW, ConversationState.HUMAN_TAKEOVER]
_UNFINISHED = [WriteStatus.PENDING, WriteStatus.UNKNOWN]
_TICK_SECONDS = 15
_NEW_NDRS_EVERY = 60
_FULL_SYNC_EVERY = 30 * 60
_MAX_WRITE_ATTEMPTS = 50


def may_contact_now() -> bool:
    settings = get_settings()
    return settings.contact_from_hour <= schedule.india_now().hour < settings.contact_until_hour


def retry_unfinished_writes() -> int:
    with Session(get_engine()) as session:
        waiting = session.execute(
            select(Conversation.id, Shipment.awb)
            .join(Shipment, Conversation.shipment_id == Shipment.id)
            .where(
                exists().where(
                    TmsWrite.conversation_id == Conversation.id,
                    TmsWrite.status.in_(_UNFINISHED),
                    TmsWrite.updated_at < func.now() - timedelta(seconds=30),
                    TmsWrite.attempts < _MAX_WRITE_ATTEMPTS,
                )
            )
            .limit(10)
        ).all()
    for conversation_id, awb in waiting:
        with one_at_a_time(awb), Session(get_engine()) as session:
            conversation = session.get(Conversation, conversation_id)
            with feed.connect(conversation.tms_api_key) as tms:
                engine.retry_writes(session, tms, conversation)
    return len(waiting)


def follow_up_silent_customers() -> int:
    """One reminder, then the desk takes it. Never a second reminder."""
    delay = timedelta(minutes=get_settings().reminder_after_minutes)

    def is_due():
        return (
            Conversation.state.in_(WAITING),
            Conversation.source != "demo",  # visitors leave; nobody is there to remind
            Conversation.last_sender == MessageSender.AGENT,
            Conversation.last_message_at < func.now() - delay,
        )

    query = (
        select(Conversation.id, Shipment.awb)
        .join(Shipment, Conversation.shipment_id == Shipment.id)
        .where(*is_due())
        .limit(50)
    )
    if not may_contact_now():
        query = query.where(Conversation.reminded_at.is_not(None))
    with Session(get_engine()) as session:
        due = session.execute(query).all()
    for conversation_id, awb in due:
        with one_at_a_time(awb), Session(get_engine()) as session:
            # Check again under the lock: the customer may have just replied.
            conversation = session.scalar(
                select(Conversation).where(Conversation.id == conversation_id, *is_due())
            )
            if conversation is None:
                continue
            if conversation.reminded_at:
                engine.give_to_desk(conversation, "NO_REPLY")
                session.commit()
            else:
                with feed.connect(conversation.tms_api_key) as tms:
                    engine.remind(session, tms, conversation)
    return len(due)


def rescue_unanswered_messages() -> int:
    """A customer whose message failed, for example during a TMS outage, must reach a person."""
    with Session(get_engine()) as session:
        result = session.execute(
            update(Conversation)
            .where(
                Conversation.state.in_(WAITING),
                Conversation.last_sender == MessageSender.CUSTOMER,
                Conversation.last_message_at < func.now() - timedelta(minutes=5),
            )
            .values(state=ConversationState.NEEDS_REVIEW, attention="NOT_ANSWERED")
        )
        session.commit()
        return result.rowcount


def contact_new_customers() -> int:
    if not may_contact_now():
        return 0
    window = timedelta(minutes=get_settings().outreach_window_minutes)
    with Session(get_engine()) as session:
        awbs = session.scalars(
            select(Shipment.awb)
            .join(NdrEvent, NdrEvent.shipment_id == Shipment.id)
            .where(
                NdrEvent.source == "feed",
                NdrEvent.status == "open",
                NdrEvent.attempted_at > func.now() - window,
                ~exists().where(Conversation.ndr_id == NdrEvent.ndr_id),
                # If a person already has this shipment, or a change is uncertain, leave it to them.
                ~exists().where(
                    Conversation.shipment_id == Shipment.id, Conversation.state.in_(_WITH_DESK)
                ),
                ~exists().where(
                    TmsWrite.shipment_id == Shipment.id, TmsWrite.status.in_(_UNFINISHED)
                ),
                ~exists().where(OptOut.phone_hash == NdrEvent.phone_hash),
            )
            .order_by(NdrEvent.attempted_at)
            .limit(5)
        ).all()
    started = 0
    for awb in awbs:
        started += start_conversation(awb, "auto")
    return started


def can_start(session: Session, shipment_id) -> bool:
    """Is the latest failure open, with no conversation about it yet?"""
    event = feed.latest_ndr(session, shipment_id)
    if event is None or event.status != "open":
        return False
    query = select(Conversation.id).where(
        Conversation.shipment_id == shipment_id,
        or_(Conversation.ndr_id == event.ndr_id, Conversation.state == "OPTED_OUT"),
    )
    return session.scalar(query.limit(1)) is None


def start_conversation(awb: str, source: str) -> bool:
    """Contact a customer about the latest failure. False if already done or STOP applies."""
    with one_at_a_time(awb), Session(get_engine()) as session:
        shipment_id = session.scalar(select(Shipment.id).where(Shipment.awb == awb))
        if not can_start(session, shipment_id):
            return False
        key = feed.own_key(session)
        with feed.connect(key) as tms:
            try:
                engine.start(session, tms, awb, key, source=source)
            except engine.ContactNotAllowed:
                session.commit()
                return False
    return True


class Worker:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="worker", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=10)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                with only_one_worker() as active:
                    if active:
                        self._work()
            except Exception:
                logger.exception("Background worker will restart")
            self._stop.wait(_TICK_SECONDS)

    def _work(self) -> None:
        # The first full sync takes about two minutes, so it has its own thread: reminders and
        # retries must not wait for it.
        syncing = threading.Thread(target=self._sync_loop, name="ndr-sync", daemon=True)
        syncing.start()
        while not self._stop.is_set():
            for job in (
                retry_unfinished_writes,
                contact_new_customers,
                follow_up_silent_customers,
                rescue_unanswered_messages,
            ):
                self._safely(job)
            self._stop.wait(_TICK_SECONDS)
        syncing.join(timeout=5)

    def _sync_loop(self) -> None:
        total, next_full_sync = 0, 0.0
        while not self._stop.is_set():

            def sync() -> None:
                nonlocal total, next_full_sync
                with Session(get_engine()) as session, feed.connect(feed.own_key(session)) as tms:
                    if time.monotonic() >= next_full_sync:
                        total = feed.sync_all(session, tms, sleep=self._stop.wait)
                        next_full_sync = time.monotonic() + _FULL_SYNC_EVERY
                    else:
                        total = feed.sync_new(session, tms, total)

            self._safely(sync)
            self._stop.wait(_NEW_NDRS_EVERY)

    @staticmethod
    def _safely(job: Callable[[], object]) -> None:
        """One failing job must not stop the others."""
        try:
            job()
        except TmsError as error:
            logger.warning("Background job will retry", extra={"error_type": type(error).__name__})
        except Exception:
            logger.exception("Background job failed")
