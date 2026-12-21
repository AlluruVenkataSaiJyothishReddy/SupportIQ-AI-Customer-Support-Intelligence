import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.ai.index import KnowledgeIndex
from app.ai.llm import ChatModel, build_model
from app.api import (
    admin,
    ai,
    approvals,
    audit,
    auth,
    dashboard,
    knowledge,
    operations,
    reports,
    security,
    tickets,
)
from app.core.config import Settings, get_settings
from app.core.db import build_engine, build_session_factory
from app.core.errors import AppError
from app.core.ratelimit import RateLimiter
from app.integrations.base import OperationsAdapter
from app.integrations.registry import build_adapter
from app.security.gate import SecurityGate, build_gate
from app.services.assistant import AI
from app.services.audit import request_id_var
from app.services.knowledge import fail_interrupted

logger = logging.getLogger(__name__)

SIGN_UPS_PER_MINUTE = 5  # from one address


def create_app(
    settings: Settings | None = None,
    adapter: OperationsAdapter | None = None,
    gate: SecurityGate | None = None,
    model: ChatModel | None = None,
    index: KnowledgeIndex | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    adapter = adapter or build_adapter(settings)
    engine = build_engine(settings.database_url.get_secret_value())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            with app.state.session_factory() as db:
                fail_interrupted(db)
        except SQLAlchemyError:  # /health reports a missing database
            logger.exception("Could not check for interrupted uploads")
        yield
        engine.dispose()

    app = FastAPI(title="SupportIQ API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.adapter = adapter
    app.state.gate = gate = gate or build_gate(settings)
    app.state.ai = AI(
        model or build_model(settings), index or KnowledgeIndex(settings.chroma_dir), gate
    )
    app.state.sign_up_limiter = RateLimiter(SIGN_UPS_PER_MINUTE, what="sign-ups")
    app.state.ai_limiter = RateLimiter(settings.ai_requests_per_minute)
    app.state.session_factory = build_session_factory(engine)

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        # Always generated here: a caller-supplied value could forge links in the audit log.
        rid = uuid.uuid4().hex
        token = request_id_var.set(rid)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = rid
        return response

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(
            {"error": {"code": exc.code, "message": exc.message}}, exc.status_code, headers
        )

    @app.get("/health", tags=["system"])
    def health() -> JSONResponse:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            database = "ok"
        except SQLAlchemyError:
            logger.exception("Database health check failed")
            database = "unavailable"
        ok = database == "ok"
        return JSONResponse(
            {
                "status": "ok" if ok else "unavailable",
                "database": database,
                "operations_mode": adapter.mode.value,
                # "configured" means a key is set, not that the provider is answering.
                "ai_security": "configured" if gate.classifier_configured else "not_configured",
            },
            200 if ok else 503,
        )

    for module in (
        auth,
        tickets,
        ai,
        knowledge,
        approvals,
        operations,
        dashboard,
        reports,
        security,
        audit,
        admin,
    ):
        app.include_router(module.router)
    return app
