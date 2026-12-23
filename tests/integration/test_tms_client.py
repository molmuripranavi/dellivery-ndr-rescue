from datetime import date

import pytest

from app.tms.client import TmsClient, TmsNotFound, TmsRejected, TmsUnauthorized, TmsUnavailable
from tests.fake_tms import KEY, FakeTms

BOOKING = {"date": "2026-12-22", "slot": "morning"}


@pytest.fixture
def tms():
    return FakeTms(date(2026, 12, 21))


@pytest.fixture
def waits():
    return []


@pytest.fixture
def connect(tms, waits):
    def build(key=KEY):
        return TmsClient(
            "https://tms.test", key, transport=tms.transport, sleep=waits.append,
            clock=lambda: sum(waits),
        )  # fmt: skip

    return build


def test_retries_server_errors_and_lost_replies(tms, connect, waits):
    tms.add()
    tms.faults = ["500", "lost", "500"]
    assert connect().get_shipment("DLV1")["awb"] == "DLV1"
    assert len(waits) == 3


def test_waits_as_long_as_the_tms_asks(tms, connect, waits):
    tms.add()
    tms.faults = ["429"]
    connect().get_shipment("DLV1")
    assert waits == [7.0]


def test_gives_up_at_the_deadline(tms, connect, waits):
    tms.faults = ["500"] * 100
    with pytest.raises(TmsUnavailable):
        connect().get_shipment("DLV1")
    assert sum(waits) <= 40


def test_reads_every_page(tms, connect):
    for number in range(5):
        tms.add(f"DLV{number}")
    assert len(list(connect().iter_ndrs(per_page=2))) == 5
    assert len(tms.requests) == 3


def test_errors_that_must_not_be_retried(tms, connect, waits):
    tms.add()
    with pytest.raises(TmsUnauthorized):
        connect("wrong").get_shipment("DLV1")
    with pytest.raises(TmsNotFound):
        connect().get_shipment("NOPE")
    with pytest.raises(TmsRejected, match="BAD_DATE"):
        connect().write("DLV1", "reattempt", {"date": "2027-01-30", "slot": "morning"}, "k")
    assert waits == []


def test_lost_reply_does_not_duplicate_a_write(tms, connect):
    tms.add()
    tms.write_faults = ["lost", "500", "lost"]
    connect().write("DLV1", "reattempt", BOOKING, "k")
    assert tms.events() == ["REATTEMPT_SCHEDULED"]
