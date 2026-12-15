"""Public probes (no auth, no model access)."""

from __future__ import annotations

from fastapi import APIRouter

from app.delivery.http.deps import RunnerDep, ServicesDep
from app.delivery.http.responses import ok
from app.delivery.http.schemas import ApiModel, Envelope
from app.domain.errors import NotReady

public_router = APIRouter(tags=["health"])


class HealthData(ApiModel):
    status: str


@public_router.get("/healthz", status_code=200)
async def liveness() -> Envelope[HealthData]:
    """Cheap, depends on nothing."""
    return ok(HealthData(status="ok"))


@public_router.get("/readyz", status_code=200)
async def readiness(services: ServicesDep, runner: RunnerDep) -> Envelope[HealthData]:
    """Models loaded and the store answers."""
    if not await runner.run(services.is_ready):
        raise NotReady("store unavailable")
    return ok(HealthData(status="ready"))
