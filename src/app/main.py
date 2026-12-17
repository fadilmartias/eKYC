"""Composition root: the only module that wires concrete adapters."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from fastapi.routing import APIRoute
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.delivery.http.deps import InferenceRunner, Services, get_current_principal
from app.delivery.http.error_handlers import register_error_handlers
from app.delivery.http.middleware import BodyLimitMiddleware, RequestContextMiddleware
from app.delivery.http.routers import documents, identities, recognition
from app.delivery.http.routers.demo import demo_router
from app.delivery.http.routers.health import public_router
from app.infrastructure.config import Settings
from app.infrastructure.logging import configure_logging
from app.wiring import build_services


def generate_operation_id(route: APIRoute) -> str:
    return f"{route.tags[0]}_{route.name}" if route.tags else route.name


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    """App factory. Tests pass their own `settings` and `services` (fakes); the models load in the lifespan."""
    settings = settings or Settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.runner = InferenceRunner(settings.max_concurrent_inference)
        app.state.services = services or await asyncio.to_thread(build_services, settings)
        try:
            yield
        finally:
            app.state.services.close()

    production = settings.environment == "production"
    app = FastAPI(
        title="Face Recognition API",
        version="0.1.0",
        lifespan=lifespan,
        debug=False,
        docs_url=None if production else "/docs",
        redoc_url=None,
        openapi_url=None if production else "/openapi.json",
        generate_unique_id_function=generate_operation_id,
    )
    app.state.settings = settings  # also available before lifespan (route tests, openapi export)

    protected = APIRouter(prefix="/v1", dependencies=[Depends(get_current_principal)])  # deny by default
    protected.include_router(identities.router)
    protected.include_router(recognition.router)
    protected.include_router(documents.router)
    app.include_router(protected)
    app.include_router(public_router)  # explicit public routes
    if not production:
        app.include_router(demo_router)  # test page, not part of the API contract

    register_error_handlers(app)
    # Last added is outermost: request context wraps everything, so every error response gets the headers.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_body_bytes)
    app.add_middleware(RequestContextMiddleware)
    return app


app = create_app()
