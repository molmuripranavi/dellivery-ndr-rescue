"""Keeps a local copy of the TMS's list of failed deliveries."""

import logging
import time
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.crypto import keyed_hash
from app.db.models import NdrEvent, Shipment, StoredSecret
from app.tms.client import TmsClient

logger = logging.getLogger(__name__)

# At most about 20 of the 30 requests a minute, leaving room for customers.
_PAUSE_BETWEEN_PAGES = 3.0


def connect(api_key: str) -> TmsClient:
    settings = get_settings()
    return TmsClient(settings.tms_base_url, api_key, deadline_seconds=settings.tms_deadline_seconds)


def own_key(session: Session) -> str:
    """The key for our own NDR list, creating a sandbox tenant the first time if needed."""
    if configured := get_settings().tms_api_key:
        return configured.get_secret_value()
    return sandbox_key(session, "tms_api_key", connect)


def sandbox_key(session: Session, name: str, connect: Callable[[str], TmsClient]) -> str:
    """The key of a sandbox tenant we created earlier under this name, or of a new one."""
    if stored := session.get(StoredSecret, name):
        return stored.value
    with connect("") as tms:
        key = tms.create_tenant()
    session.execute(insert(StoredSecret).values(name=name, value=key).on_conflict_do_nothing())
    session.commit()
    return session.get(StoredSecret, name, populate_existing=True).value


def store_ndr(session: Session, ndr: dict, source: str) -> NdrEvent:
    session.execute(insert(Shipment).values(awb=ndr["awb"]).on_conflict_do_nothing())
    shipment_id = session.scalar(select(Shipment.id).where(Shipment.awb == ndr["awb"]))
    customer, address = ndr["customer"], ndr["address"]
    values = {
        "status": ndr.get("status", "open"),
        "brand": ndr["brand"][:64],
        "reason_code": ndr["reason_code"][:64],
        "remark": (ndr.get("courier_remark") or "")[:255],
        "language": customer.get("preferred_language"),
        "city": address.get("city"),
        "attempt_no": ndr.get("attempt_no"),
        "attempted_at": datetime.fromisoformat(ndr["attempted_at"]),
        "details": {
            "name": customer["name"],
            "phone": customer.get("phone") or "",
            "address": address,
            "items": ndr.get("items") or [],
            "amount": ndr.get("cod_amount"),
        },
        "phone_hash": keyed_hash("phone", (customer.get("phone") or ndr["awb"])[-10:]),
    }
    statement = insert(NdrEvent).values(
        ndr_id=ndr["ndr_id"], shipment_id=shipment_id, source=source, **values
    )
    session.execute(statement.on_conflict_do_update(index_elements=["ndr_id"], set_=values))
    return session.get(NdrEvent, ndr["ndr_id"], populate_existing=True)


def latest_ndr(session: Session, shipment_id) -> NdrEvent | None:
    query = select(NdrEvent).where(NdrEvent.shipment_id == shipment_id)
    return session.scalar(query.order_by(NdrEvent.attempted_at.desc()).limit(1))


def sync_all(session: Session, tms: TmsClient, sleep=time.sleep) -> int:
    """Read the whole open list. NDRs that are no longer in it are marked closed."""
    seen: set[str] = set()
    page: int | None = 1
    while page is not None:
        result = tms.ndr_page("open", page)
        for ndr in result["data"]:
            store_ndr(session, ndr, "feed")
            seen.add(ndr["ndr_id"])
        session.commit()
        page = result["next_page"]
        if page is not None:
            sleep(_PAUSE_BETWEEN_PAGES)
    # If an NDR closes while we read, later ones move up a page and could be missed. A count that
    # does not match means the pages moved, so leave closing to the next full pass.
    if len(seen) >= result["total"]:
        session.execute(
            update(NdrEvent)
            .where(
                NdrEvent.source == "feed", NdrEvent.status == "open", NdrEvent.ndr_id.not_in(seen)
            )
            .values(status="closed")
        )
        session.commit()
    logger.info("Full NDR sync finished: %d open", len(seen))
    return result["total"]


def sync_new(session: Session, tms: TmsClient, last_total: int, per_page: int = 50) -> int:
    """Read only the end of the list, where the TMS adds new NDRs. Returns the new total."""
    page = max(1, -(-last_total // per_page))
    while True:
        result = tms.ndr_page("open", page, per_page)
        for ndr in result["data"]:
            store_ndr(session, ndr, "feed")
        session.commit()
        last_page = max(1, -(-result["total"] // per_page))
        if page >= last_page:
            if page == last_page or last_page == page - 1:
                return result["total"]
            page = last_page  # the list shrank a lot; read its new end
        else:
            page += 1
