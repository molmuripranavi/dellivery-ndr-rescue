"""Alembic setup. The database address comes from app settings, never from alembic.ini."""

from alembic import context

from app.db.models import Base
from app.db.session import get_engine

if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported; run against a database.")

with get_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
