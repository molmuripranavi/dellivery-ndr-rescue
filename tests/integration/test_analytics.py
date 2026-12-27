"""Every number on the Analytics page, checked against records whose totals are worked out by hand."""

import re
from datetime import date, datetime, timedelta

import pytest

from app.conversation.schedule import INDIA
from app.db.models import Conversation, NdrEvent, Shipment
from app.web.analytics import Period, analytics, read_period
from app.web.pages import duration, percent

NOON = datetime(2026, 12, 21, 12, tzinfo=INDIA)


@pytest.fixture
def add(session):
    """Save one failed delivery, and a conversation about it if a state is given."""
    numbers = iter(range(1000))

    def save(
        reason="ADDRESS_ISSUE", at=NOON, state=None, outcome=None, minutes=None, language="en",
        source="feed", shipment=None, event=None, sent=True, started=NOON,
    ):  # fmt: skip
        number = next(numbers)
        if event is None:
            if shipment is None:
                shipment = Shipment(awb=f"A{number}")
                session.add(shipment)
                session.flush()
            event = NdrEvent(
                ndr_id=f"N{number}", shipment_id=shipment.id, source=source, status="open",
                brand="Wakefit", reason_code=reason, remark="", attempted_at=at, details={},
                phone_hash="same for every test delivery",
            )  # fmt: skip
            session.add(event)
        if state:
            session.add(
                Conversation(
                    shipment_id=event.shipment_id, ndr_id=event.ndr_id, state=state,
                    outcome=outcome, language=language, created_at=started,
                    source="demo" if source == "demo" else "auto",
                    last_message_at=started if sent else None,
                    resolved_at=None if minutes is None else started + timedelta(minutes=minutes),
                )
            )  # fmt: skip
        session.flush()
        return event

    return save


def counts(rows) -> dict:
    return {row.label: (row.count, row.rescued) for row in rows if row.count}


def test_empty_database_shows_zero_and_unavailable(session):
    data = analytics(session, Period())
    for name in ("shipments", "failures", "contacted", "resolved", "rescued", "timed"):
        assert data[name] == 0, name
    assert data["rescue_rate"] is None
    assert data["average_minutes"] is None
    assert [row.count for row in data["reasons"]] == [0] * 5
    assert [row.count for row in data["languages"]] == [0] * 4
    assert all(row.share is None and row.bar == 0 for row in data["reasons"])


def test_every_calculation(session, add):
    add("ADDRESS_ISSUE", state="RESOLVED", outcome="RESCUED", minutes=10)
    add("ADDRESS_ISSUE", state="RESOLVED", outcome="RESCUED", minutes=20, language="ta")
    add("ADDRESS_ISSUE", state="RESOLVED", outcome="RETURNED", minutes=60)
    add("COD_NOT_READY", state="OPTED_OUT", outcome="OPTED_OUT", minutes=30, language="hi")
    add("COD_NOT_READY", state="RESOLVED")  # closed by staff: finished, but with no time
    add("CUSTOMER_REFUSED", state="AWAITING_DETAILS", language="hinglish")
    add("CUSTOMER_REFUSED", state="NEEDS_REVIEW")
    add("CUSTOMER_REFUSED")  # nobody contacted

    data = analytics(session, Period())
    assert (data["shipments"], data["failures"]) == (8, 8)
    assert data["contacted"] == 7
    assert data["resolved"] == 5
    assert data["rescued"] == 2
    assert data["rescue_rate"] == pytest.approx(200 / 7)
    assert data["timed"] == 4
    assert data["average_minutes"] == pytest.approx((10 + 20 + 60 + 30) / 4)
    assert counts(data["reasons"]) == {
        "Address issue": (3, 2), "Cash not ready": (2, 0), "Refused": (3, 0),
    }  # fmt: skip
    assert counts(data["languages"]) == {
        "English": (4, 1), "Tamil": (1, 1), "Hindi": (1, 0), "Hinglish": (1, 0),
    }  # fmt: skip
    assert sum(row.count for row in data["reasons"]) == data["failures"]
    assert sum(row.count for row in data["languages"]) == data["contacted"]
    for rows in (data["reasons"], data["languages"]):
        assert sum(row.share for row in rows) == pytest.approx(100)
        assert sum(row.rescued for row in rows) == data["rescued"]
        assert [row.count for row in rows] == sorted((row.count for row in rows), reverse=True)
    cash = next(row for row in data["reasons"] if row.label == "Cash not ready")
    assert cash.share == pytest.approx(25)
    assert cash.bar == pytest.approx(200 / 3), "compared with the longest bar"


def test_only_the_latest_conversation_about_a_failure_counts(session, add):
    event = add(state="RESOLVED", outcome="RESCUED", minutes=5)
    add(event=event, state="AWAITING_DETAILS", language="ta", started=NOON + timedelta(hours=1))
    data = analytics(session, Period())
    assert (data["contacted"], data["rescued"], data["resolved"]) == (1, 0, 0)
    assert counts(data["languages"]) == {"Tamil": (1, 0)}


def test_a_parcel_that_fails_twice_is_one_shipment_and_two_failures(session, add):
    first = add("ADDRESS_ISSUE")
    parcel = session.get(Shipment, first.shipment_id)
    add("CUSTOMER_REFUSED", shipment=parcel, at=NOON + timedelta(days=1))
    data = analytics(session, Period())
    assert (data["shipments"], data["failures"]) == (1, 2)


def test_left_out_demo_chats_and_customers_never_messaged(session, add):
    add(source="demo", state="RESOLVED", outcome="RESCUED", minutes=1)
    add(state="OPTED_OUT", sent=False)
    data = analytics(session, Period())
    assert (data["failures"], data["contacted"], data["rescued"]) == (1, 0, 0)
    assert data["rescue_rate"] is None


def test_unexpected_codes_are_shown_not_lost(session, add):
    add("WEATHER", state="OPEN", language="fr")
    add("STRIKE")
    data = analytics(session, Period())
    assert counts(data["reasons"]) == {"Other reason": (2, 0)}
    assert counts(data["languages"]) == {"Other language": (1, 0)}


def test_days_begin_at_midnight_in_india(session, add):
    midnight = datetime(2026, 12, 21, tzinfo=INDIA)
    add("ADDRESS_ISSUE", at=midnight - timedelta(seconds=1))
    add("COD_NOT_READY", at=midnight)
    add("CUSTOMER_REFUSED", at=midnight + timedelta(days=1, seconds=-1))
    add("FUTURE_DELIVERY_REQUESTED", at=midnight + timedelta(days=1))
    day = date(2026, 12, 21)

    def found(first, last):
        return set(counts(analytics(session, Period("custom", first, last))["reasons"]))

    assert found(day, day) == {"Cash not ready", "Refused"}
    assert found(day, None) == {"Cash not ready", "Refused", "Asked for later"}
    assert found(None, day) == {"Address issue", "Cash not ready", "Refused"}


def test_periods(clock):
    today = date(2026, 12, 21)
    assert read_period() == Period()
    assert read_period("today") == Period("today", today, today)
    assert read_period("7") == Period("7", date(2026, 12, 15), today)
    assert read_period("30") == Period("30", date(2026, 11, 22), today)
    assert read_period("nonsense") == Period()
    assert read_period("7", "2026-12-01", "") == Period("custom", date(2026, 12, 1))
    for start, end in [("soon", ""), ("9999-12-31", ""), ("2026-12-02", "2026-12-01")]:
        chosen = read_period("all", start, end)
        assert chosen.problem and chosen.first is None, (start, end)


def test_how_numbers_are_written():
    assert [percent(v) for v in (None, 0, 100 / 3, 50, 100)] == [
        "Unavailable", "0%", "33.3%", "50%", "100%",
    ]  # fmt: skip
    assert [duration(v) for v in (None, 0.4, 45, 150)] == [
        "Unavailable",
        "<1 min",
        "45 min",
        "2.5 h",
    ]


def tile(page: str, name: str) -> str:
    return re.search(rf"<dt>{name}</dt><dd>(.*?)</dd>", page).group(1)


def test_page_needs_sign_in(client, chat):
    assert client.get("/ops/analytics").url.path == "/ops/login"


def test_page_agrees_with_the_dashboard_after_real_conversations(desk, chat, tms):
    tms.add("DLVA")
    tms.add("DLVB", reason="CUSTOMER_REFUSED")
    tms.add("DLVC", language="ta")
    chat.start("DLVA")
    chat.say("tomorrow morning")
    chat.say("yes")
    chat.start("DLVB")
    chat.say("I want a human")
    chat.start("DLVC")
    page, dashboard = desk.get("/ops/analytics").text, desk.get("/ops").text
    for name, same, value in [
        ("Total NDR shipments", "Total NDR shipments", "3"),
        ("Customers contacted", "Contacted", "3"),
        ("Resolved conversations", "Resolved", "1"),
        ("Rescued deliveries", "Rescued", "1"),
    ]:
        assert tile(page, name) == tile(dashboard, same) == value
    assert tile(page, "Rescue percentage") == "33.3%"
    assert tile(page, "Average time to resolution") == "&lt;1 min" or "<1 min" in page
    assert "Sandbox data" in page
    assert not re.search(r" style=|<style|<script>", page), "blocked by the security policy"
    assert 'href="/ops/analytics"' in dashboard


def test_page_without_data_and_with_bad_dates(desk):
    page = desk.get("/ops/analytics?start=2001-01-01&end=2001-01-02").text
    assert tile(page, "Total NDR shipments") == "0"
    assert tile(page, "Rescue percentage") == "Unavailable"
    assert tile(page, "Average time to resolution") == "Unavailable"
    assert "No failed deliveries are recorded for this period" in page
    assert "<rect" not in page, "no bar is drawn for zero"
    bad = desk.get("/ops/analytics?start=2026-12-31&end=2026-12-01")
    assert bad.status_code == 200 and 'role="alert"' in bad.text
