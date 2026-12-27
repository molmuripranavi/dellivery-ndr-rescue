"""Numbers for the Analytics page. Every one is counted from the database when the page opens.

A period selects failed deliveries by the day they failed, in India time. Conversations and results
belong to the failure they are about, so all numbers on the page describe the same deliveries.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import Session

from app.conversation import schedule
from app.db.models import NdrEvent
from app.web.pages import LANGUAGES, REASONS
from app.web.queries import latest_conversation

PERIODS = {"all": "All time", "today": "Today", "7": "Last 7 days", "30": "Last 30 days"}


@dataclass(frozen=True)
class Period:
    name: str = "all"  # a key of PERIODS, or "custom"
    first: date | None = None
    last: date | None = None  # included
    problem: str | None = None


def read_period(period: str = "all", start: str = "", end: str = "") -> Period:
    if start or end:
        try:
            first = date.fromisoformat(start) if start else None
            last = date.fromisoformat(end) if end else None
        except ValueError:
            return Period(problem="Those dates could not be read, so all time is shown.")
        if any(day and not 2000 <= day.year <= 2100 for day in (first, last)):
            return Period(problem="Those dates are out of range, so all time is shown.")
        if first and last and first > last:
            return Period(problem="The first date is after the last one, so all time is shown.")
        return Period("custom", first, last)
    today = schedule.india_now().date()
    if period == "today":
        return Period("today", today, today)
    if period in ("7", "30"):
        return Period(period, today - timedelta(days=int(period) - 1), today)
    return Period()


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, schedule.INDIA)


@dataclass(frozen=True)
class Row:
    label: str
    count: int
    rescued: int
    share: float | None  # of all rows, in percent
    bar: float  # length compared with the longest bar, in percent


def _rows(labels: dict[str, str], found: dict[str, tuple[int, int]], other: str) -> list[Row]:
    """One row for each known label, even at zero, and one for anything unexpected."""
    counts = {label: found.get(code, (0, 0)) for code, label in labels.items()}
    unexpected = [found[code] for code in found if code not in labels]
    if unexpected:
        counts[other] = tuple(sum(values) for values in zip(*unexpected, strict=True))
    total = sum(count for count, _ in counts.values())
    longest = max(count for count, _ in counts.values())
    rows = [
        Row(
            label,
            count,
            rescued,
            share=100 * count / total if total else None,
            bar=100 * count / longest if longest else 0,
        )
        for label, (count, rescued) in counts.items()
    ]
    return sorted(rows, key=lambda row: -row.count)


def analytics(session: Session, period: Period) -> dict:
    latest = latest_conversation()
    chosen = [NdrEvent.source != "demo"]
    if period.first:
        chosen.append(NdrEvent.attempted_at >= _midnight(period.first))
    if period.last:
        chosen.append(NdrEvent.attempted_at < _midnight(period.last + timedelta(days=1)))

    def per_failure(*columns):
        return (
            select(*columns)
            .select_from(NdrEvent)
            .outerjoin(latest, latest.ndr_id == NdrEvent.ndr_id)
            .where(*chosen)
        )

    rescued = func.count(case((latest.outcome == "RESCUED", 1)))
    finished = latest.outcome.is_not(None) | (latest.state == "RESOLVED")
    minutes = func.extract("epoch", latest.resolved_at - latest.created_at) / 60
    row = session.execute(
        per_failure(
            func.count(distinct(NdrEvent.shipment_id)).label("shipments"),
            func.count(NdrEvent.ndr_id).label("failures"),
            # A customer who said STOP earlier gets a conversation record but no message.
            func.count(latest.last_message_at).label("contacted"),
            func.count(case((finished, 1))).label("resolved"),
            rescued.label("rescued"),
            func.avg(minutes).label("average_minutes"),
            func.count(latest.resolved_at).label("timed"),
        )
    ).one()
    reasons = session.execute(
        per_failure(NdrEvent.reason_code, func.count(), rescued).group_by(NdrEvent.reason_code)
    )
    languages = session.execute(
        per_failure(latest.language, func.count(), rescued)
        .where(latest.last_message_at.is_not(None))
        .group_by(latest.language)
    )
    return {
        "shipments": row.shipments,
        "failures": row.failures,
        "contacted": row.contacted,
        "resolved": row.resolved,
        "rescued": row.rescued,
        "rescue_rate": 100 * row.rescued / row.contacted if row.contacted else None,
        "average_minutes": None if row.average_minutes is None else float(row.average_minutes),
        "timed": row.timed,
        "reasons": _rows(REASONS, {code: (n, r) for code, n, r in reasons}, "Other reason"),
        "languages": _rows(LANGUAGES, {code: (n, r) for code, n, r in languages}, "Other language"),
    }
