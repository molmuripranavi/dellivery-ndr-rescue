"""Application entry point. Run with: uv run uvicorn app.main:app --reload"""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api import eval as eval_api
from app.api import health
from app.config import get_settings
from app.logging import configure_logging, request_id_var

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="Dellivery NDR Rescue", version="0.1.0")
    app.include_router(health.router)
    app.include_router(eval_api.router)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        """Explain what is wrong without echoing the input, which may hold an API key."""
        details = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in error.errors()]
        return JSONResponse({"detail": details}, status_code=422)

    @app.middleware("http")
    async def log_request(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Give each request an ID, log its outcome, and hide the details of crashes."""
        request_id = str(uuid.uuid4())
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        try:
            try:
                response = await call_next(request)
            except Exception:
                logger.exception("Unhandled error")
                response = JSONResponse(
                    {"detail": "Internal server error", "request_id": request_id}, status_code=500
                )
            response.headers["X-Request-ID"] = request_id
            # Log the route pattern, not the URL, which can contain customer data.
            route = request.scope.get("route")
            logger.info(
                "Request handled",
                extra={
                    "method": request.method,
                    "route": getattr(route, "path", "unmatched"),
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
            return response
        finally:
            request_id_var.reset(token)

    return app


app = create_app()
