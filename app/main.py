"""Application entry point. Run with: uv run uvicorn app.main:app --reload"""

import logging
import threading
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.api import eval as eval_api
from app.api import health
from app.config import get_settings
from app.conversation import ai
from app.db.crypto import keyed_hash
from app.logging import configure_logging, request_id_var
from app.web import WEB_FOLDER, chat, ops, welcome
from app.worker import Worker

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        worker = Worker() if settings.run_worker else None
        if worker:
            worker.start()
        if settings.anthropic_api_key:
            threading.Thread(target=ai.warm_up, daemon=True).start()
        yield
        if worker:
            await run_in_threadpool(worker.stop)

    app = FastAPI(title="Dellivery NDR Rescue", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        SessionMiddleware,
        secret_key=keyed_hash("session", "dashboard"),
        session_cookie="desk",
        max_age=12 * 60 * 60,
        same_site="strict",
        https_only=settings.app_env == "production",
    )
    app.mount("/static", StaticFiles(directory=WEB_FOLDER / "static"), name="static")
    app.include_router(welcome.router)
    app.include_router(health.router)
    app.include_router(eval_api.router)
    app.include_router(ops.router)
    app.include_router(chat.router)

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
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "same-origin"
            if not request.url.path.startswith(("/docs", "/redoc")):
                response.headers["Content-Security-Policy"] = (
                    "default-src 'self'; frame-ancestors 'none'; "
                    "base-uri 'none'; form-action 'self'"
                )
            if request.url.path.startswith(("/ops", "/chat", "/api")):
                response.headers["Cache-Control"] = "no-store"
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
