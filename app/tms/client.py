"""Client for the Dellivery TMS sandbox.

The TMS is slow, fails at random and allows 30 requests a minute per key. Every request is retried
on 429, 5xx and network errors until a deadline. Retrying a write is safe only because each write
carries an Idempotency-Key.

Observed on 23 December 2026, not in the TMS docs: if a key is reused with a *different* body, the
TMS answers 200 with the original result. So keys are never shared between changes, and callers
check that the response shows the change they asked for (see writeback.py).
"""

import logging
import random
import time
from collections.abc import Iterator
from datetime import datetime
from typing import Any, Self

import httpx2

logger = logging.getLogger(__name__)


class TmsError(Exception):
    """Base class. Messages never contain the API key or customer data."""


class TmsUnauthorized(TmsError):
    """The API key is missing or wrong."""


class TmsNotFound(TmsError):
    """No such shipment."""


class TmsRejected(TmsError):
    """The TMS refused the request, for example a date out of range. Nothing changed."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class TmsUnavailable(TmsError):
    """No usable answer before the deadline. A write may or may not have been applied."""


_RATE_LIMIT_DEADLINE_SECONDS = 75.0


class TmsClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        deadline_seconds: float = 40,
        transport: httpx2.BaseTransport | None = None,
        sleep=time.sleep,
        clock=time.monotonic,
    ):
        self._http = httpx2.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
            timeout=httpx2.Timeout(15, connect=5),
            transport=transport,
        )
        self._deadline_seconds = deadline_seconds
        self._sleep = sleep
        self._clock = clock

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self._http.close()

    # Reads

    def get_ndr(self, awb: str) -> dict[str, Any]:
        rows = self._request("GET", "/v1/ndr", params={"awb": awb})["data"]
        if not rows:
            raise TmsNotFound("NDR")
        # A parcel that fails again gets a new NDR. The latest failure is the one to solve.
        return max(rows, key=lambda ndr: datetime.fromisoformat(ndr["attempted_at"]))

    def get_shipment(self, awb: str) -> dict[str, Any]:
        return self._request("GET", f"/v1/shipments/{awb}")

    def is_serviceable(self, pincode: str) -> bool:
        result = self._request("GET", f"/v1/pincodes/{pincode}")
        return bool(result["valid"] and result["serviceable"])

    def iter_ndrs(self, status: str = "open", per_page: int = 50) -> Iterator[dict[str, Any]]:
        page: int | None = 1
        while page is not None:
            result = self.ndr_page(status, page, per_page)
            yield from result["data"]
            page = result["next_page"]

    def ndr_page(self, status: str, page: int, per_page: int = 50) -> dict[str, Any]:
        params = {"status": status, "page": page, "per_page": per_page}
        return self._request("GET", "/v1/ndr", params=params)

    # Sandbox only

    def create_tenant(self) -> str:
        return self._request("POST", "/v1/sandbox/tenants", json={"name": "ndr-rescue"})["api_key"]

    def create_test_ndr(self, reason_code: str, language: str) -> dict[str, Any]:
        body = {"reason_code": reason_code, "language": language, "customer_name": "Test Customer"}
        return self._request("POST", "/v1/sandbox/ndr", json=body)

    # Writes

    def write(
        self, awb: str, action: str, payload: dict[str, Any], idempotency_key: str
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/v1/shipments/{awb}/{action}",
            json=payload,
            headers={"Idempotency-Key": idempotency_key},
        )

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        started = self._clock()
        attempt = 0
        while True:
            attempt += 1
            retry_after = None
            try:
                response = self._http.request(method, path, **kwargs)
                status = response.status_code
                if status < 400:
                    body = response.json()
                    if isinstance(body, dict):
                        return body
                    raise ValueError("unexpected response")
                if status == 401:
                    raise TmsUnauthorized("invalid API key")
                if status == 404:
                    raise TmsNotFound("not found")
                if status != 429 and status < 500:
                    raise TmsRejected(_error_code(response))
                problem = str(status)
                retry_after = _seconds(response.headers.get("Retry-After"))
            except (httpx2.TransportError, ValueError) as error:
                # Includes a lost or garbled reply: the TMS may still have applied a write.
                problem = type(error).__name__

            # Wait longer each time, with jitter so parallel requests do not retry in step.
            backoff = min(0.3 * 2 ** (attempt - 1), 4) * random.uniform(0.75, 1.25)  # noqa: S311
            delay = max(backoff, retry_after or 0)
            # The rate limit resets within a minute, so waiting is better than failing.
            limit = self._deadline_seconds
            if problem == "429":
                limit = max(limit, _RATE_LIMIT_DEADLINE_SECONDS)
            if self._clock() + delay >= started + limit:
                logger.error("TMS request gave up", extra={"error_type": problem})
                raise TmsUnavailable(problem)
            logger.warning("TMS request will be retried", extra={"error_type": problem})
            self._sleep(delay)


def _error_code(response: httpx2.Response) -> str:
    try:
        return str(response.json()["error"]["code"])[:64]
    except (ValueError, KeyError, TypeError):
        return f"HTTP_{response.status_code}"


def _seconds(value: str | None) -> float | None:
    try:
        return max(0.0, float(value)) if value else None
    except ValueError:
        return None
