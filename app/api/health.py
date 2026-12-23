"""Health checks used by the hosting platform."""

import logging

from fastapi import APIRouter, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import get_engine

router = APIRouter(prefix="/health", tags=["health"])
logger = logging.getLogger(__name__)


@router.head("/live", include_in_schema=False)  # many monitoring sites send HEAD requests
@router.get("/live")
def live() -> dict[str, str]:
    """The process is running."""
    return {"status": "ok"}


@router.get("/ready")
def ready(response: Response) -> dict[str, str]:
    """The process can serve requests: the database answers and has been migrated."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    except SQLAlchemyError as error:
        logger.warning("Readiness check failed", extra={"error_type": type(error).__name__})
        response.status_code = 503
        return {"status": "unavailable"}
    return {"status": "ok"}
