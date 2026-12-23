"""Replays the official sample conversations and scores the results.

    uv run python -m evals.replay data/sample_conversations.jsonl

It runs offline against the fake TMS in tests/, so it is fast and repeatable. It needs the test
database. scripts/live_check.py checks the real sandbox.
"""

import json
import sys
import uuid
from collections import Counter

from tests.conftest import MONDAY_10AM, Chat, TestClient, command, create_app, schedule
from tests.fake_tms import FakeTms

_CITY_PIN = {
    "Mumbai": "400013", "Pune": "411001", "Delhi": "110033", "Lucknow": "226001", "Hyderabad": "500001",
    "Bengaluru": "560001", "Chennai": "600001", "Coimbatore": "641001", "Patna": "800001", "Jaipur": "302001",
}  # fmt: skip


def problem(row: dict, tms: FakeTms, awb: str, replies: list[str]) -> str | None:
    """Compare the TMS with the gold outcome. Returns what is wrong, or None."""
    gold, shipment, events = row["gold"], tms.shipments[awb], tms.events(awb)
    action = gold["action"]
    expected_events = {
        "reattempt": ["REATTEMPT_SCHEDULED"], "address_update": ["ADDRESS_UPDATED"],
        "prepaid": ["PAYMENT_LINK_SENT"], "rto": ["RTO_CONFIRMED"], "opt_out": ["CUSTOMER_OPTED_OUT"],
    }.get(action, [])  # fmt: skip
    if events != expected_events:
        return f"events {events}"
    if action == "reattempt":
        booking = shipment["next_attempt"]
        offset = (schedule.date.fromisoformat(booking["date"]) - tms.today).days
        if (offset, booking["slot"]) != (gold["day_offset"], gold["slot"]):
            return f"booked {offset} days ahead, {booking['slot']}"
    if action == "address_update":
        for field in ("line1", "landmark", "pincode"):
            if shipment["address"].get(field) != gold[field]:
                return f"{field}: {shipment['address'].get(field)!r}"
    if not all(replies):
        return "an empty reply"
    return None


def main(path: str) -> int:
    from alembic.config import Config

    command.upgrade(Config("alembic.ini"), "head")
    schedule.india_now = lambda: MONDAY_10AM
    client = TestClient(create_app())
    total, right = Counter(), Counter()
    run = uuid.uuid4().hex[:8]  # new shipments each time, so earlier runs cannot affect the score
    with open(path, encoding="utf-8") as file:
        rows = [json.loads(line) for line in file]
    unscored = [row for row in rows if row["gold"]["action"] == "no_reply"]
    print(
        f"{len(unscored)} no-reply samples not scored here: tests/integration/test_worker.py covers the reminder"
    )
    for row in rows:
        if row in unscored:
            continue
        tms = FakeTms(MONDAY_10AM.date())
        awb = f"EVAL-{run}-{row['conversation_id']}"
        language = row["language"]
        tms.add(awb, row["reason_code"], "hi" if language == "hinglish" else language, row["city"],
                pincode=_CITY_PIN[row["city"]])  # fmt: skip
        chat = Chat(client, tms)
        chat.start(awb)
        replies = [chat.say(turn) for turn in row["customer_turns"]]
        wrong = problem(row, tms, awb, replies)
        for group in ("ALL", language, row["gold"]["action"]):
            total[group] += 1
            right[group] += wrong is None
        if wrong:
            print(row["conversation_id"], language, row["gold"]["action"], "->", wrong)
    for group in total:
        print(f"{group:16} {right[group]:3}/{total[group]}")
    return 0 if right["ALL"] == total["ALL"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
