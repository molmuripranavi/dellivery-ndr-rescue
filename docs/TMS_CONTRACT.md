# TMS sandbox contract

Sources: the sandbox's own docs page, the pilot pack v1.1, and calls made on 23 December 2026 to a
throwaway tenant. **Observed** marks behaviour seen in those calls but not documented.

Base URL: `https://d2fx6o52qv8n2b.cloudfront.net`. Auth: `Authorization: Bearer <key>`.
Limit: 30 requests a minute per key (429 with `Retry-After`). Random 5xx: retry.

| Call | Body | Notes |
|---|---|---|
| `POST /v1/sandbox/tenants` | `{name}` | No auth. Returns `tenant_id`, `api_key`, `ndr_events` (2,000 copies) |
| `POST /v1/sandbox/ndr` | `{reason_code, language, customer_name}` | Creates a test NDR. **Observed:** always the same phone number |
| `GET /v1/ndr` | `status`, `page`, `per_page`, `awb` | `{data, page, per_page, total, next_page}`; `next_page` is null at the end |
| `GET /v1/shipments/{awb}` | | `status`, `payment_mode`, `address`, `next_attempt`, `opted_out`, `timeline` |
| `GET /v1/pincodes/{pincode}` | | `{pincode, valid, serviceable}` |
| `POST /v1/shipments/{awb}/reattempt` | `{date, slot, note}` | Today to 3 days ahead (IST), no Sundays. `BAD_DATE`, `BAD_SLOT` |
| `POST /v1/shipments/{awb}/address` | `{line1, landmark, city, pincode}` | `BAD_PINCODE`, `NOT_SERVICEABLE` |
| `POST /v1/shipments/{awb}/payment-mode` | `{mode: "prepaid"}` | Returns `payment_link`; mode becomes `PREPAID_PENDING` |
| `POST /v1/shipments/{awb}/rto` | `{reason}` | Status becomes `RTO_CONFIRMED` |
| `POST /v1/shipments/{awb}/opt-out` | `{}` | `opted_out` becomes true |
| `POST /v1/webhooks` | `{url}` | `ndr.created`; the TMS team says it drops events, so poll too |

Errors look like `{"error": {"code", "message"}}`: 401 `UNAUTHORIZED`, 404 `NOT_FOUND`, 422 for rule breaks.
There is no call for free-text timeline notes: the TMS adds an entry for each write.

**Observed, and important**

- Reusing an `Idempotency-Key` with a different body returns 200 with the *original* result. We use
  one key per confirmed change and check that the response shows that change.
- A second re-attempt with a new key replaces the first without an error. Preventing a double
  booking is our job: we check first, and a database rule allows one live re-attempt per failed delivery.
- Booking a re-attempt closes that NDR. **Assumed, not observed:** a parcel that fails again gets a new
  open NDR with a new `ndr_id`. The sandbox has no way to make the same parcel fail twice.
- Address and prepaid changes leave the NDR open, so we then ask for a delivery slot.
