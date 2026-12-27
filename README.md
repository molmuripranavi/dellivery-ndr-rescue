# Dellivery NDR Rescue

AI-powered multilingual delivery NDR rescue agent for the India AI Open Round 2 challenge.

**Status:** both evaluation APIs work end to end against the real TMS sandbox in English, Hindi,
Hinglish and Tamil. The [dashboard](docs/DASHBOARD.md), one-time reminder and human takeover are built.
WhatsApp and SMS are **not connected**.

**How it uses AI:** our own rules read each message first. If they cannot understand it, an AI model
(Claude) suggests the meaning. It never writes to the customer or changes the TMS, messages with address
details are not sent to it, and names and numbers are removed. It is optional: without an
`ANTHROPIC_API_KEY`, the app uses the rules only.

**Judges:** the free hosting sleeps when idle, so please read the short [note for judges](docs/JUDGES.md)
before testing.

To put it online, follow [docs/DEPLOY.md](docs/DEPLOY.md).
See [docs/PLAN.md](docs/PLAN.md) and [docs/TMS_CONTRACT.md](docs/TMS_CONTRACT.md).

## Run it

You need [Docker](https://docs.docker.com/get-docker/).

```bash
docker compose up --build
```

This starts PostgreSQL, creates the tables and starts the app. Then open:

- <http://localhost:8000/health/ready>: should show `{"status":"ok"}`
- <http://localhost:8000/docs>: interactive API documentation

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
