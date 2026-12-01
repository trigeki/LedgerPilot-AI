from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.deps import require_token
from app.api.routes import router
from app.config import get_settings
from app.db import SessionLocal, init_db
from app.services.chart_of_accounts import seed_accounts

log = logging.getLogger("ledgerpilot")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_accounts(db)
        db.commit()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="LedgerPilot AI",
        version=__version__,
        description="AI-assisted bookkeeping with deterministic financial calculations and human review.",
        lifespan=lifespan,
        docs_url="/api/docs" if settings.app_env != "production" else None,
        openapi_url="/api/openapi.json" if settings.app_env != "production" else None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def upload_size_guard(request: Request, call_next):
        # Reject oversized uploads from the Content-Length header *before* Starlette buffers the
        # multipart body to disk. The handler still enforces the exact per-file limit.
        if request.method == "POST" and request.url.path == "/api/uploads":
            length = request.headers.get("content-length")
            if length is None:
                return JSONResponse({"detail": "Content-Length header required"}, status_code=411)
            if not length.isdigit() or int(length) > (settings.max_upload_mb + 1) * 1024 * 1024:
                return JSONResponse({"detail": f"file exceeds {settings.max_upload_mb} MB limit"}, status_code=413)
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/docs"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(Exception)
    async def unhandled(_request: Request, exc: Exception):  # pragma: no cover - safety net
        log.exception("unhandled error: %s", type(exc).__name__)
        return JSONResponse({"detail": "internal server error"}, status_code=500)

    @app.api_route("/api/health", methods=["GET", "HEAD"])
    def health():
        return {"status": "ok", "version": __version__, "ai_provider": settings.ai_provider}

    app.include_router(router, prefix="/api", dependencies=[Depends(require_token)])
    return app


app = create_app()
