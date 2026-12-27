"""Database queries behind the dashboard. Chats from the public demo are left out."""

from dataclasses import dataclass

from sqlalchemy import Select, case, distinct, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, aliased

from app.config import get_settings
from app.db.models import Conversation, Message, NdrEvent, Shipment

PAGE_SIZE = 25
ACTIVE = ["OPEN", "DIAGNOSING", "AWAITING_DETAILS", "AWAITING_CONFIRMATION", "WRITING"]

VIEWS = {
    "all": "All",
    "attention": "Needs attention",
    "active": "In conversation",
    "rescued": "Rescued",
    "returned": "Returned",
    "opted_out": "Opted out",
    "new": "Not contacted",
}


@dataclass(frozen=True)
class Filters:
    view: str = "all"
    reason: str = ""
    language: str = ""
    q: str = ""
    page: int = 1


def latest_conversation():
    newest = (
        select(Conversation)
        .where(Conversation.source != "demo")
        .ext(distinct_on(Conversation.ndr_id))
        .order_by(Conversation.ndr_id, Conversation.created_at.desc())
        .subquery()
    )
    return aliased(Conversation, newest)


def list_ndrs(session: Session, filters: Filters) -> tuple[list, int]:
    latest = latest_conversation()
    query: Select = (
        select(NdrEvent, Shipment.awb, latest)
        .join(Shipment, NdrEvent.shipment_id == Shipment.id)
        .outerjoin(latest, latest.ndr_id == NdrEvent.ndr_id)
        .where(NdrEvent.source != "demo")
    )
    match filters.view:
        case "attention":
            query = query.where(latest.state.in_(["NEEDS_REVIEW", "HUMAN_TAKEOVER"]))
        case "active":
            query = query.where(latest.state.in_(ACTIVE))
        case "rescued" | "returned" | "opted_out":
            query = query.where(latest.outcome == filters.view.upper())
        case "new":
            query = query.where(latest.id.is_(None), NdrEvent.status == "open")
    if filters.reason:
        query = query.where(NdrEvent.reason_code == filters.reason)
    if filters.language:
        query = query.where(func.coalesce(latest.language, NdrEvent.language) == filters.language)
    if filters.q:
        text = filters.q.strip()
        query = query.where(
            or_(
                Shipment.awb.icontains(text, autoescape=True),
                NdrEvent.brand.icontains(text, autoescape=True),
                NdrEvent.city.icontains(text, autoescape=True),
            )
        )
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    # Conversations with recent activity first, then the newest failed deliveries.
    query = query.order_by(latest.last_message_at.desc().nulls_last(), NdrEvent.attempted_at.desc())
    rows = session.execute(query.limit(PAGE_SIZE).offset((filters.page - 1) * PAGE_SIZE)).all()
    return list(rows), total


def metrics(session: Session) -> dict:
    """Counts failed deliveries by their latest conversation, so retests do not inflate them."""
    latest = latest_conversation()

    def count(*conditions):
        return func.count(case((or_(*conditions), 1)))

    minutes = func.extract("epoch", latest.resolved_at - latest.created_at) / 60
    replied = select(distinct(Message.conversation_id)).where(Message.sender == "CUSTOMER")
    row = session.execute(
        select(
            # A customer who said STOP earlier gets a conversation record but no message.
            func.count(latest.last_message_at).label("contacted"),
            count(latest.id.in_(replied)).label("replied"),
            count(latest.outcome.is_not(None), latest.state == "RESOLVED").label("resolved"),
            count(latest.outcome == "RESCUED").label("rescued"),
            count(latest.outcome == "RETURNED").label("returned"),
            count(latest.state.in_(["NEEDS_REVIEW", "HUMAN_TAKEOVER"])).label("attention"),
            func.percentile_cont(0.5).within_group(minutes).label("median_minutes"),
        )
    ).one()
    total = session.scalar(
        select(func.count(distinct(NdrEvent.shipment_id))).where(NdrEvent.source != "demo")
    )
    pending = session.scalar(
        select(func.count())
        .select_from(NdrEvent)
        .outerjoin(latest, latest.ndr_id == NdrEvent.ndr_id)
        .where(
            NdrEvent.status == "open",
            NdrEvent.source != "demo",
            latest.outcome.is_(None),
            func.coalesce(latest.state, "NEW") != "RESOLVED",
        )
    )
    open_ndrs = session.scalar(
        select(func.count())
        .select_from(NdrEvent)
        .where(NdrEvent.status == "open", NdrEvent.source != "demo")
    )
    sent = session.scalar(
        select(func.count())
        .select_from(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Message.sender == "AGENT", Conversation.source != "demo")
    )

    def percent(part: int) -> str:
        return f"{100 * part / row.contacted:.0f}%" if row.contacted else "–"

    return {
        "total": total,
        "pending": pending,
        "resolved": row.resolved,
        "open": open_ndrs,
        "contacted": row.contacted,
        "reply_rate": percent(row.replied),
        "rescued": row.rescued,
        "rescue_rate": percent(row.rescued),
        "returned": row.returned,
        "attention": row.attention,
        "median_minutes": None if row.median_minutes is None else float(row.median_minutes),
        "messages_per_rescue": f"{sent / row.rescued:.1f}" if row.rescued else "–",
        "cost_per_rescue": (
            f"₹{sent * get_settings().message_cost_inr / row.rescued:.2f}" if row.rescued else "–"
        ),
    }
