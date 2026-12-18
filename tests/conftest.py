"""Shared fixtures. FACE_API_KEY must exist before `app.main` is imported (it builds `app` at import)."""

from __future__ import annotations

import os

os.environ.setdefault("FACE_API_KEY", "test-suite-api-key-0123456789")

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

import cv2
import httpx
import pytest

from app.application.pipeline import FacePipeline
from app.application.quality import QualityConfig, QualityGate
from app.application.services import DocumentService, EnrollmentService, IdentityService, RecognitionService
from app.delivery.http.deps import Services
from app.domain.id_card import TextLine
from app.domain.models import DetectedFace, LivenessStatus, MatchPolicy
from app.infrastructure.config import Settings
from app.main import create_app
from tests.card_lines import ktp_lines
from tests.fakes import (
    FakeCvExtractor,
    FakeDetector,
    FakeEmbedder,
    FakeLiveness,
    FakeTextReader,
    InMemoryRepo,
    make_face,
    sharp_image,
)

type MakeClient = Callable[..., AbstractAsyncContextManager[httpx.AsyncClient]]

API_KEY = "test-suite-api-key-0123456789"
AUTH = {"X-API-Key": API_KEY}
POLICY = MatchPolicy(threshold=0.4, uncertain_band=0.02, ambiguity_margin=0.05)


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {"api_key": API_KEY, "allowed_hosts": ["test"], "max_shots": 3}
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def make_services(
    status: LivenessStatus = LivenessStatus.REAL,
    vectors: list[list[float]] | None = None,
    script: list[list[DetectedFace]] | None = None,
    repo: InMemoryRepo | None = None,
    ready: bool = True,
    card_lines: list[TextLine] | None = None,
    cv_extractor: FakeCvExtractor | None = None,
) -> tuple[Services, InMemoryRepo]:
    repo = repo or InMemoryRepo()
    pipe = FacePipeline(
        FakeDetector(script or [[make_face()]]),
        FakeEmbedder(vectors or [[1.0, 0.0]]),
        FakeLiveness(status),
        QualityGate(QualityConfig()),
    )
    services = Services(
        EnrollmentService(pipe, repo),
        RecognitionService(pipe, repo, POLICY),
        IdentityService(repo),
        DocumentService(FakeTextReader(card_lines if card_lines is not None else ktp_lines()), cv_extractor),
        is_ready=lambda: ready,
    )
    return services, repo


@pytest.fixture(scope="session")
def png() -> bytes:
    ok, buf = cv2.imencode(".png", sharp_image())
    assert ok
    return buf.tobytes()


@pytest.fixture
def make_client() -> MakeClient:
    @asynccontextmanager
    async def factory(
        services: Services | None = None, settings: Settings | None = None, *, run_lifespan: bool = True
    ) -> AsyncIterator[httpx.AsyncClient]:
        app = create_app(settings or make_settings(), services if services is not None else make_services()[0])
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            if run_lifespan:
                async with app.router.lifespan_context(app):
                    yield client
            else:
                yield client

    return factory
