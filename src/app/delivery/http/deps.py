"""Dependency aliases, auth, and the per-app service container."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, Security, UploadFile
from fastapi.security import APIKeyHeader

from app.application.services import DocumentService, EnrollmentService, IdentityService, RecognitionService
from app.delivery.http.middleware import constant_time_equal
from app.domain.errors import NotReady, UserNotLoggedIn
from app.infrastructure.config import Settings


@dataclass(slots=True)
class Services:
    """Application services wired in `app.main`. Tests build this with fakes."""

    enrollment: EnrollmentService
    recognition: RecognitionService
    identities: IdentityService
    documents: DocumentService
    is_ready: Callable[[], bool]
    close: Callable[[], None] = lambda: None


class InferenceRunner:
    """Runs blocking inference in worker threads, at most `limit` at once, so the event loop stays free."""

    def __init__(self, limit: int) -> None:
        self._gate = asyncio.Semaphore(limit)

    async def run[**P, R](self, fn: Callable[P, R], *args: P.args, **kwargs: P.kwargs) -> R:
        async with self._gate:
            return await asyncio.to_thread(fn, *args, **kwargs)


@dataclass(frozen=True, slots=True)
class Principal:
    subject: str


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_services(request: Request) -> Services:
    services: Services | None = getattr(request.app.state, "services", None)
    if services is None:
        raise NotReady("models are still loading")
    return services


def get_runner(request: Request) -> InferenceRunner:
    runner: InferenceRunner | None = getattr(request.app.state, "runner", None)
    if runner is None:
        raise NotReady("runner not started")
    return runner


_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
SettingsDep = Annotated[Settings, Depends(get_settings)]


async def get_current_principal(
    provided: Annotated[str | None, Security(_api_key_header)], settings: SettingsDep
) -> Principal:
    """Verifies the key. `APIKeyHeader` only extracts it. Constant-time compare."""
    expected = settings.api_key.get_secret_value()
    if provided is None or not constant_time_equal(provided, expected):
        raise UserNotLoggedIn("missing or invalid API key")
    return Principal("api-key")


CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]
ServicesDep = Annotated[Services, Depends(get_services)]
RunnerDep = Annotated[InferenceRunner, Depends(get_runner)]


async def read_upload(file: UploadFile, limit: int) -> bytes:
    """Reads at most limit+1 bytes: enough for the decoder to detect an oversize file without buffering more."""
    return await file.read(limit + 1)
