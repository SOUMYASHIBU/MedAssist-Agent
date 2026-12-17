import logging
import uuid
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import ConfigurationError, MedAssistError
from app.core.logging import case_id_var, configure_logging, request_id_var
from app.core.observability import LoggingTracer
from app.core.security import RateLimiter
from app.database.base import Base
from app.database.session import build_engine, build_session_factory
from app.dependencies import AppResources
from app.governance.middleware import BodySizeLimitMiddleware
from app.governance.startup import validate_settings
from app.llm.factory import build_llm_provider
from app.retrieval.embeddings import build_embedder

logger = logging.getLogger("medassist.api")


def _error(status: int, code: str, message: str, details=None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, "details": details, "request_id": request_id_var.get()}})


def create_app(settings: Optional[Settings] = None, resources: Optional[AppResources] = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    findings = validate_settings(settings)  # fail closed on unsafe configuration; warnings are logged
    for finding in findings:
        if finding.severity == "warning":
            logger.warning("config: %s - %s", finding.code, finding.message)
    errors = [f for f in findings if f.severity == "error"]
    if errors:
        raise ConfigurationError("Unsafe configuration: " + "; ".join(f"[{f.code}] {f.message}" for f in errors))
    if resources is None:
        engine = build_engine(settings.database_url)
        drug, imaging = AppResources.default_integrations()
        resources = AppResources(settings=settings, engine=engine, session_factory=build_session_factory(engine), llm=build_llm_provider(settings),
                                 embedder=build_embedder(settings), tracer=LoggingTracer(), drug=drug, imaging=imaging,
                                 rate_limiter=RateLimiter(settings.rate_limit_per_minute),
                                 run_rate_limiter=RateLimiter(settings.run_rate_limit_per_minute) if settings.run_rate_limit_per_minute > 0 else None)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.auto_create_tables:
            Base.metadata.create_all(resources.engine)  # dev/test only; production uses Alembic
        yield

    docs = settings.docs_enabled  # off outside dev environments unless ENABLE_API_DOCS=true
    app = FastAPI(title="MedAssist - Clinical Decision Support (PROTOTYPE)", version="0.1.0", lifespan=lifespan,
                  description="Synthetic-data prototype. Decision support only; clinician is the final decision-maker.",
                  docs_url="/docs" if docs else None, redoc_url="/redoc" if docs else None, openapi_url="/openapi.json" if docs else None)
    app.state.resources = resources
    app.state.denial_throttle = RateLimiter(30)  # caps DB audit rows for denied attempts per client per minute
    app.include_router(api_router)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_body_bytes)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        request_id_var.set(rid)
        case_id_var.set("-")
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        # Hardening headers: API responses can contain PHI, so they must not be cached or framed or sniffed.
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        if not settings.is_dev_env:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")  # only meaningful behind TLS
        return response

    @app.exception_handler(MedAssistError)
    async def _domain(request: Request, exc: MedAssistError):
        if exc.status_code >= 500:
            logger.error("domain error: %s", exc.code)
        return _error(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        details = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return _error(422, "invalid_request", "Request validation failed", details)

    @app.exception_handler(SQLAlchemyError)
    async def _db(request: Request, exc: SQLAlchemyError):
        logger.exception("database error")
        return _error(503, "database_failure", "Database operation failed")

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        logger.exception("unhandled error")
        return _error(500, "internal_error", "Unexpected server error")

    return app


def app_factory() -> FastAPI:
    """uvicorn entrypoint: `uvicorn app.main:app_factory --factory`"""
    return create_app()
