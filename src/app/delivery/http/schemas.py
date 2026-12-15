"""Wire models. camelCase on the wire, snake_case in Python, set once here."""

from __future__ import annotations

from datetime import datetime
from typing import TypeVar

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

T = TypeVar("T")


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Meta(ApiModel):
    request_id: str
    timestamp: datetime


class Envelope[T](ApiModel):
    data: T
    message: str | None = None
    meta: Meta


class ErrorBody(ApiModel):
    code: int
    type: str
    message: str
    details: dict[str, list[str]] | None = None


class ErrorEnvelope(ApiModel):
    error: ErrorBody
    meta: Meta


class PoseData(ApiModel):
    pitch: float
    yaw: float
    roll: float


class QualityData(ApiModel):
    passed: bool
    reasons: list[str]
    face_size_px: float
    blur_score: float | None
    pose: PoseData | None


class LivenessData(ApiModel):
    """Kept apart from `similarity` on purpose: log, debug and calibrate each score on its own."""

    status: str
    score: float | None
    reason: str | None


class RecognitionData(ApiModel):
    outcome: str
    accepted: bool
    similarity: float | None
    candidate_id: str | None
    runner_up: float | None
    face_count: int
    quality: QualityData | None
    liveness: LivenessData | None
    timings_ms: dict[str, float]


class ShotRejectionData(ApiModel):
    index: int
    outcome: str
    reasons: list[str]


class EnrollData(ApiModel):
    identity_id: str
    accepted_shots: int
    rejected_shots: list[ShotRejectionData]
    timings_ms: dict[str, float]


class IdentityData(ApiModel):
    identity_id: str
    shots: int


class IdentityListData(ApiModel):
    identity_ids: list[str]
