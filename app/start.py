"""Production start: update the database, then serve.

Both happen in one process because a free host needs over 10 seconds just to start Python twice.
If the update fails, the app does not start.
"""

import os

import uvicorn
from alembic import command
from alembic.config import Config


def main() -> None:
    command.upgrade(Config("alembic.ini"), "head")
    port = int(os.environ.get("PORT", "8000"))  # hosting platforms choose the port
    uvicorn.run("app.main:app", host="0.0.0.0", port=port)  # noqa: S104


if __name__ == "__main__":
    main()
