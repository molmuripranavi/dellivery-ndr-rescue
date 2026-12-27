# Dellivery NDR Rescue

An agent that saves failed deliveries. It chats with the customer in English, Hindi, Hinglish or Tamil,
agrees a fix, and writes it back to the transport system (TMS). Built for India AI Open, Round 2.

**Live:** <https://dellivery-ndr-rescue-1aj4.onrender.com>. Free hosting sleeps when idle, so the first
visit can take about a minute. **Judges:** please read the short [note for judges](docs/JUDGES.md) first.

| Document | What it covers |
|---|---|
| [Discovery note](docs/discovery.md) | Users, today's process, metrics, scope, risks |
| [Architecture](ARCHITECTURE.md) | Diagram, data model, failures, trade-offs |
| [Dashboard guide](docs/DASHBOARD.md) | How the desk uses it and what the numbers mean |
| [TMS contract](docs/TMS_CONTRACT.md) | What the sandbox really does |
| [Deployment](docs/DEPLOY.md) | Free hosting on Render and Neon |

## Test logins

| Where | Login |
|---|---|
| [Live demo](https://dellivery-ndr-rescue-1aj4.onrender.com/demo) | None needed |
| [Ops console](https://dellivery-ndr-rescue-1aj4.onrender.com/ops/login) | Any name, with the password `judge-ndr-rescue-2026` |
| Evaluation API | Your own TMS sandbox key |

The judge login is public on purpose. It can use the whole console, including takeover, but cannot
reveal phone numbers. The site holds only made-up sandbox deliveries.

## Feature status

| Requirement | Status |
|---|---|
| M1 Discovery note | Done |
| M2 TMS integration: retries, backoff, rate limit, pagination, safe repeats | Done |
| M3 Conversation agent: five reasons, four languages, read-back, one reminder | Done, using rules; **no AI model** |
| M4 Write-back and shipment timeline | Done |
| M5 Ops console: filters, conversations, takeover, metrics | Done |
| M6 Safety: private data, no promises, STOP | Done |
| G1 Score on the sample conversations | Done: 279 of 279 scored samples correct, offline. The other 21 have no customer reply |
| G1 Cost per rescue | Done: ₹0 for messages, because the web chat is free. Hosting is not included |
| G2 Settings for each brand | Not built |
| Bonus: PIN code serviceability check | Done |
| Bonus: replies in Hindi and Tamil script | Done |
| Bonus: voice call | Not built |
| Real WhatsApp or SMS | Not connected. Customers use a web chat page |

The rules were improved using those same samples, so expect a lower score on wording they have never
seen. Every change is read back before it is made, so a misunderstanding should not reach the TMS.

## Run it

You need [Docker](https://docs.docker.com/get-docker/).

```bash
docker compose up --build
```

This starts PostgreSQL, creates the tables and starts the app. Then open:

- <http://localhost:8000/health/ready>: should show `{"status":"ok"}`
- <http://localhost:8000/docs>: interactive API documentation

The settings are explained in [`.env.example`](.env.example). `EVAL_API_ENABLED` switches the two
`/api/eval` endpoints on or off. They are on by default.

## Develop

You also need [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs
Python and the libraries.

```bash
docker compose up -d db
```
```bash
cp .env.example .env
```
```bash
uv run alembic upgrade head
```
```bash
uv run uvicorn app.main:app --reload
```

Run the tests. They erase and recreate a separate database named `ndr_test`:

```bash
uv run pytest
```

After changing `app/db/models.py`, generate a migration and read it before applying it:

```bash
uv run alembic revision --autogenerate -m "describe the change"
```

Score the official sample conversations offline (put the pilot pack's files in `data/`, which is
not committed):

```bash
uv run python -m evals.replay data/sample_conversations.jsonl
```

Check a running server against the real TMS sandbox, using a throwaway tenant:

```bash
uv run python scripts/live_check.py http://localhost:8000
```

## Where things are

| Path | Purpose |
|---|---|
| `app/main.py` | Starts the app, logs requests, handles crashes |
| `app/config.py` | Settings from environment variables |
| `app/logging.py` | Logs that leave out customer data |
| `app/api/` | Web endpoints |
| `app/conversation/` | Understands messages, decides, and replies |
| `app/tms/` | TMS client and safe write-back |
| `app/safety/` | STOP detection and promise checks |
| `app/db/` | Tables and database connection |
| `migrations/` | Versioned database changes |
| `tests/` | Automated tests |

## AI usage log

This project was built with a lot of help from an AI assistant, Claude Code.

| Work | Claude Code | Project owner |
|---|---|---|
| Goals and scope | Suggested plans | Set the goals and constraints, such as zero hosting cost |
| Code, tests, page design | Wrote them | Chose what to build, reported problems and approved each merge |
| Client brief and TMS docs | Read them and tested the sandbox's real behaviour | Supplied them |
| Deployment | Wrote the configuration and guide | Set up Render and Neon, and added the secrets |
| Documents | Wrote the drafts | Approved them |

The running app does not use an AI model.
