# Architecture

Dellivery NDR Rescue reads failed deliveries (NDRs) from the TMS, talks to the customer, and writes the
agreed fix back. It is one Python web app and one PostgreSQL database.

## Diagram

```mermaid
flowchart LR
    TMS[(TMS sandbox)]
    subgraph App["One FastAPI app"]
        Worker["Background worker<br/>poll, first message,<br/>reminder, unfinished writes"]
        Eval["/api/eval"]
        Chat["/chat and /demo"]
        Desk["/ops console"]
        Engine["Conversation engine<br/>understand, decide, reply"]
        Write["Write-back<br/>save first, then send"]
        Client["TMS client<br/>retries, limits, pages"]
    end
    DB[(PostgreSQL)]
    Tests[Automated tests] --> Eval
    Customer --> Chat
    Staff[NDR desk] --> Desk
    Eval --> Engine
    Chat --> Engine
    Desk --> Engine
    Worker --> Engine
    Worker --> Client
    Engine --> Write
    Engine --> Client
    Write --> Client
    Client <--> TMS
    Engine <--> DB
    Write <--> DB
    Worker <--> DB
    Desk <--> DB
```

| Part | Code |
|---|---|
| Evaluation API | `app/api/eval.py` |
| Conversation engine | `app/conversation/engine.py` decides; `understand.py` reads messages; `templates.py` holds every reply in four languages |
| TMS | `app/tms/client.py`, `writeback.py`, `feed.py` |
| Background worker | `app/worker.py`, a thread inside the web app |
| Safety | `app/safety/`, `app/logging.py`, `app/db/crypto.py` |
| Ops console, chat, demo | `app/web/`: pages made on the server, with HTMX for live updates |

## What happens to one customer message

1. Take a database lock for that shipment, so two messages cannot act at once.
2. Check for STOP first. Then check whether a person has taken over.
3. Rules turn the text into an intent and details: day, slot, address, yes or no.
4. Code decides the next step. A change is read back and needs a clear **yes**. STOP needs no yes.
5. Save the change to our database, then send it to the TMS with its own `Idempotency-Key`.
6. Compare the TMS's reply with the change. Only a match is reported as done.
7. Return the reply. The evaluation API answers only after all of this.

## Data model

```mermaid
erDiagram
    shipments ||--o{ ndr_events : "failed as"
    shipments ||--o{ conversations : has
    conversations ||--o{ messages : contains
    conversations ||--o{ tms_writes : requests
```

| Table | Holds | Important rule |
|---|---|---|
| `shipments` | One row per AWB | AWB is unique |
| `ndr_events` | Each failed delivery: brand, reason, time, customer details 🔒 | A parcel can fail more than once |
| `conversations` | State, language, answers so far 🔒, TMS key 🔒, outcome, reminder time | State must be one of ten allowed values |
| `messages` | Text 🔒 and who sent it | Always sorted in the order saved |
| `tms_writes` | Every change requested, its key, status and attempts | **At most one live booking per failed delivery** |
| `opt_outs` | People who said STOP | A keyed hash of the phone number, not the number |
| `audit_log` | What staff did, including showing a phone number | |
| `stored_secrets` | The app's own sandbox key 🔒 | |

🔒 = encrypted. Changes to the tables are versioned in `migrations/`.

**Conversation states:** `OPEN`, `DIAGNOSING`, `AWAITING_DETAILS`, `AWAITING_CONFIRMATION`, `WRITING`,
then `RESOLVED`, `OPTED_OUT`, `NEEDS_REVIEW` (the desk should look) or `HUMAN_TAKEOVER`.
`EXPIRED` is reserved and not used yet.

## When things fail

| Failure | What happens |
|---|---|
| TMS returns 500, or the connection drops | Retry with growing, slightly random waits, for up to 40 seconds |
| Limit of 30 requests a minute (429) | Wait as long as `Retry-After` says, up to 75 seconds in total |
| **The TMS saved a change but its reply was lost** | Retry with the same key; the TMS returns the first result instead of booking again |
| Still no clear answer | Marked `UNKNOWN`. The customer is not told it is done. The worker retries later with the same key |
| The TMS refuses a change | Not retried. The agent explains or asks again |
| The app stops halfway | The change was saved first, so the worker finishes it |
| The same "yes" arrives several times | The lock and the database rule allow one booking |

## Safety

- **No outside AI model.** Customer messages are understood by rules on our own server, so there is no
  prompt for personal data to leak into.
- **Logs** never include message text, phones, addresses or keys. A filter also removes anything that
  looks like a phone number, email or key.
- **No promises.** Replies are fixed templates, checked by tests. Desk messages about refunds, discounts
  or free delivery are blocked.
- **STOP** is checked before everything else, and blocks the agent and the desk.
- **Sign-in.** The console needs a password. The public judge login cannot reveal phone numbers.

## Trade-offs

| Choice | Why | What we give up |
|---|---|---|
| Rules, not an AI model | Predictable, free, private, and testable against every sample | Unusual wording is understood less well; the agent then asks again or passes it to the desk |
| Fixed replies | No false promises in any language | Less natural conversation |
| Always ask for a yes | A misunderstanding cannot change a delivery | One more message for the customer |
| Reply after the TMS answers | The customer and the tests see the true result | Slow replies when the TMS is slow or limited |
| PostgreSQL for locks and pending work | No extra service such as Redis to run or pay for | Less suited to very high volume |
| Worker inside the web app | One free service | It stops while the app sleeps |
| Polling, not the webhook | The TMS team says the webhook drops events | News can arrive about a minute late |
| Pages made on the server | Little JavaScript and no build step | Fewer rich interactions |
| Free hosting | No cost | Sleeps after 15 minutes without visitors |

## What would change for a real rollout

An always-on server, WhatsApp through an approved provider, separate staff accounts, courier results to
measure real deliveries, settings for each brand, and an AI model only for messages the rules cannot
understand, with personal details removed first.
