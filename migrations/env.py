"""Alembic setup. The database address comes from app settings, never from alembic.ini."""

from alembic import context
from sqlalchemy import text

from app.db.models import Base
from app.db.session import get_engine

if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported; run against a database.")

with get_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        # If two copies of the app start together, the second waits and then finds nothing to do.
        connection.execute(text("SELECT pg_advisory_xact_lock(7203519)"))
        context.run_migrations()
