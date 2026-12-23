# Dellivery NDR Rescue

AI-powered multilingual delivery NDR rescue agent for the India AI Open Round 2 challenge.

**Status: milestone 1 of 8.** The application skeleton, database and health checks exist. TMS
integration, conversations, evaluation APIs and the dashboard are **not built yet**.
See [docs/PLAN.md](docs/PLAN.md).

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

## Where things are

| Path | Purpose |
|---|---|
| `app/main.py` | Starts the app, logs requests, handles crashes |
| `app/config.py` | Settings from environment variables |
| `app/logging.py` | Logs that leave out customer data |
| `app/api/` | Web endpoints |
| `app/db/` | Tables and database connection |
| `migrations/` | Versioned database changes |
| `tests/` | Automated tests |
