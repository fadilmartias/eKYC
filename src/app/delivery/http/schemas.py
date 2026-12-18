"""Wire models. camelCase on the wire, snake_case in Python, set once here."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, TypeVar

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


class BusinessCardData(ApiModel):
    """Free-form card. Layouts vary, so fields are best effort; `other` keeps lines nothing claimed."""

    name: str | None
    title: str | None
    company: str | None
    brand: str | None
    phones: list[str]
    emails: list[str]
    websites: list[str]
    address: str | None
    other: list[str]
    warnings: list[str]


class SkillsData(ApiModel):
    hard_skills: list[str]
    soft_skills: list[str]


class ExperienceData(ApiModel):
    company: str | None
    title: str | None
    start_date: str  # YYYY-MM, YYYY, or "" when unknown
    end_date: str  # "" while currently working or unknown
    currently_working: bool
    description: str | None


class EducationData(ApiModel):
    institution: str | None
    major: str | None
    degree: str | None
    gpa: float | None
    gpa_scale: float | None
    honor: str | None
    start_date: str
    end_date: str


class CvData(ApiModel):
    """Read by a language model, so every field is best effort: unknown means null, "" or an empty list."""

    full_name: str | None
    title: str | None
    email: str | None
    phone: str | None  # digits with country code, no "+"
    location: str | None
    summary: str | None
    social_media: dict[str, str]  # platform (github, instagram, facebook, x, tiktok, linkedin) -> username
    websites: list[str]
    skills: SkillsData
    experience: list[ExperienceData]
    education: list[EducationData]
    languages: list[str]
    certifications: list[str]


class CardData(ApiModel):
    """Fields read from a KTP or SIM. `warnings` lists failed cross-checks (e.g. `nik_birth_date_mismatch`)."""

    kind: Literal["KTP", "SIM"]
    license_class: str | None
    nik: str | None
    name: str | None
    place_of_birth: str | None
    birth_date: date | None
    sex: Literal["M", "F"] | None
    blood_type: str | None
    address: str | None
    rt_rw: str | None
    village: str | None
    district: str | None
    religion: str | None
    marital_status: str | None
    occupation: str | None
    nationality: str | None
    issuer: str | None
    valid_until: date | None
    lifetime: bool
    warnings: list[str]
