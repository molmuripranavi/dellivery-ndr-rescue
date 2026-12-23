"""A stand-in for the TMS sandbox, copying behaviour observed on the real one.

Used only by tests and offline scoring. The app itself never uses it.
"""

import json
from datetime import date, timedelta

import httpx2

KEY = "tms_test_key"


class FakeTms:
    def __init__(self, today: date):
        self.today = today
        self.shipments: dict[str, dict] = {}
        self.ndrs: dict[str, dict] = {}
        self.earlier_ndrs: list[dict] = []
        self.seen_keys: dict[str, dict] = {}
        self.requests: list[tuple[str, str]] = []
        # Queue of faults for coming requests: "500", "429" or "lost" (applied, but no reply).
        self.faults: list[str] = []
        self.write_faults: list[str] = []

    @property
    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self._handle)

    def add(
        self, awb="DLV1", reason="CUSTOMER_NOT_REACHABLE", language="en", city="Mumbai", **extra
    ):
        address = {
            "line1": "108, Civil Lines",
            "city": city,
            "pincode": extra.pop("pincode", "400013"),
        }
        self.ndrs[awb] = {
            "ndr_id": f"N-{awb}", "awb": awb, "brand": "Plum", "reason_code": reason,
            "courier_remark": extra.pop("remark", ""), "payment_mode": "COD", "cod_amount": 399,
            "customer": {"name": "Asha Rao", "phone": "9876543210", "preferred_language": language},
            "address": address, "status": "open",
            "attempted_at": f"{self.today.isoformat()}T04:00:00.000Z",
        }  # fmt: skip
        self.shipments[awb] = {
            "awb": awb, "brand": "Plum", "status": "NDR", "payment_mode": "COD", "cod_amount": 399,
            "address": address, "next_attempt": None, "opted_out": False, "timeline": [], **extra,
        }  # fmt: skip
        return awb

    def fail_again(self, awb="DLV1", at=None, keep_slot=False) -> None:
        """The courier fails once more. The real sandbox cannot do this, so the shape is assumed:
        a new open NDR, with the old slot either cleared or still showing."""
        self.earlier_ndrs.append(self.ndrs[awb] | {"status": "closed"})
        count = len(self.earlier_ndrs) + 1
        at = at or f"{self.today + timedelta(days=1)}T12:00:00.000Z"
        self.ndrs[awb] = self.ndrs[awb] | {
            "ndr_id": f"N-{awb}-{count}", "status": "open", "attempted_at": at
        }  # fmt: skip
        self.shipments[awb]["status"] = "NDR"
        if not keep_slot:
            self.shipments[awb]["next_attempt"] = None

    def events(self, awb="DLV1") -> list[str]:
        return [entry["event"] for entry in self.shipments[awb]["timeline"]]

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if request.headers.get("Authorization", "x").endswith(" "):
            raise httpx2.LocalProtocolError("Illegal header value", request=request)
        self.requests.append((request.method, path))
        is_write = request.method == "POST"
        faults = self.write_faults if is_write and self.write_faults else self.faults
        fault = faults.pop(0) if faults else None
        if fault in ("429", "429-long"):
            seconds = "58" if fault == "429-long" else "7"
            return httpx2.Response(
                429, headers={"Retry-After": seconds}, json={"error": {"code": "RATE"}}
            )
        if fault == "500":
            return httpx2.Response(500, json={"error": {"code": "INTERNAL"}})
        response = self._answer(request, path, is_write)
        if fault == "lost":
            raise httpx2.ReadTimeout("reply lost", request=request)
        return response

    def _answer(self, request, path, is_write) -> httpx2.Response:
        def error(status, code):
            return httpx2.Response(status, json={"error": {"code": code, "message": code}})

        if path == "/v1/sandbox/tenants":
            return httpx2.Response(201, json={"api_key": KEY})
        if request.headers.get("Authorization") != f"Bearer {KEY}":
            return error(401, "UNAUTHORIZED")
        if path == "/v1/sandbox/ndr":
            body = json.loads(request.content)
            awb = self.add(f"DLVS{len(self.ndrs)}", body["reason_code"], body["language"])
            return httpx2.Response(201, json=self.ndrs[awb])
        parts = path.strip("/").split("/")
        if parts[1] == "ndr":
            params = request.url.params
            if awb := params.get("awb"):
                rows = [row for row in self.earlier_ndrs if row["awb"] == awb]  # oldest first
                rows += [self.ndrs[awb]] if awb in self.ndrs else []
                return httpx2.Response(
                    200, json={"data": rows, "total": len(rows), "next_page": None}
                )
            page, size = int(params["page"]), int(params["per_page"])
            rows = [
                {k: v for k, v in row.items() if k != "status"}
                for row in self.ndrs.values()
                if row["status"] == params["status"]
            ]
            more = page * size < len(rows)
            chunk = rows[(page - 1) * size : page * size]
            return httpx2.Response(
                200,
                json={"data": chunk, "total": len(rows), "next_page": page + 1 if more else None},
            )
        if parts[1] == "pincodes":
            valid = len(parts[2]) == 6
            serviceable = valid and not parts[2].startswith("9")
            return httpx2.Response(
                200, json={"pincode": parts[2], "valid": valid, "serviceable": serviceable}
            )
        shipment = self.shipments.get(parts[2])
        if shipment is None:
            return error(404, "NOT_FOUND")
        if not is_write:
            return httpx2.Response(200, json=shipment)

        key = request.headers.get("Idempotency-Key")
        if key in self.seen_keys:  # even if the body is different, as on the real TMS
            return httpx2.Response(200, json=self.seen_keys[key])
        body, action = json.loads(request.content), parts[3]
        if action == "reattempt":
            day = date.fromisoformat(body["date"])
            if not self.today <= day <= self.today + timedelta(days=3) or day.weekday() == 6:
                return error(422, "BAD_DATE")
            shipment["next_attempt"] = {"date": body["date"], "slot": body["slot"]}
            shipment["status"] = event = "REATTEMPT_SCHEDULED"
            self.ndrs[shipment["awb"]]["status"] = "closed"
        elif action == "address":
            shipment["address"], event = body, "ADDRESS_UPDATED"
        elif action == "payment-mode":
            shipment["payment_mode"], event = "PREPAID_PENDING", "PAYMENT_LINK_SENT"
            shipment["payment_link"] = f"https://pay.dellivery.example/{shipment['awb']}"
        elif action == "rto":
            shipment["status"] = event = "RTO_CONFIRMED"
            self.ndrs[shipment["awb"]]["status"] = "closed"
        else:
            shipment["opted_out"], event = True, "CUSTOMER_OPTED_OUT"
        shipment["timeline"].append({"event": event})
        result = {k: v for k, v in shipment.items() if k != "timeline"}
        if key:
            self.seen_keys[key] = json.loads(json.dumps(result))
        return httpx2.Response(200, json=result)
