"""Typed settings. The only place that reads the environment."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.application.quality import QualityConfig
from app.application.realtime import RealtimeConfig
from app.domain.models import MatchPolicy


class Settings(BaseSettings):
    """Every value can be set as `FACE_<NAME>` in the environment or `.env`."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="FACE_", extra="ignore")

    environment: Literal["dev", "production"] = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    api_key: SecretStr = Field(min_length=16)
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]

    # Model
    model_name: str = "buffalo_l"
    model_root: Path = Path("~/.insightface")
    device: Literal["cpu", "cuda"] = "cpu"
    det_size: int = Field(default=640, ge=160, le=1280, multiple_of=32)
    det_thresh: float = Field(default=0.5, gt=0, lt=1)

    # Quality gate
    min_det_score: float = Field(default=0.6, ge=0, le=1)
    min_face_px: int = Field(default=80, ge=16)
    min_blur: float = Field(default=60.0, ge=0)
    max_yaw: float = Field(default=35.0, gt=0, le=90)
    max_pitch: float = Field(default=30.0, gt=0, le=90)
    max_roll: float = Field(default=35.0, gt=0, le=90)

    # Liveness: score >= real is REAL, score < spoof is SPOOF, in between is INCONCLUSIVE
    liveness_enabled: bool = True
    liveness_real_threshold: float = Field(default=0.8, ge=0, le=1)
    liveness_spoof_threshold: float = Field(default=0.5, ge=0, le=1)

    # Matching (cosine similarity on L2-normalized embeddings)
    match_threshold: float = Field(default=0.40, ge=-1, le=1)
    uncertain_band: float = Field(default=0.02, ge=0, le=0.5)
    ambiguity_margin: float = Field(default=0.05, ge=0, le=0.5)

    # Realtime
    rt_process_every_n: int = Field(default=3, ge=1)
    rt_best_of: int = Field(default=5, ge=1)
    rt_hold_frames: int = Field(default=20, ge=1)
    rt_track_iou: float = Field(default=0.3, ge=0, le=1)

    # CV extraction: any OpenAI-compatible /chat/completions endpoint. Off until llm_api_key is set.
    llm_base_url: str = "https://router.dilztopup.com/v1"
    llm_api_key: SecretStr | None = None
    llm_model: str = "gpt-4o-mini"

    # Storage and limits
    db_path: Path = Path("data/embeddings.sqlite3")
    max_image_bytes: int = Field(default=2 * 1024 * 1024, ge=1024)
    max_image_pixels: int = Field(default=25_000_000, ge=1024)
    max_cv_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    max_shots: int = Field(default=10, ge=1, le=50)
    max_concurrent_inference: int = Field(default=2, ge=1)

    @model_validator(mode="after")
    def _liveness_bands(self) -> Self:
        if self.liveness_spoof_threshold > self.liveness_real_threshold:
            raise ValueError("liveness_spoof_threshold must be <= liveness_real_threshold")
        return self

    @property
    def max_body_bytes(self) -> int:
        """Request cap: every shot at the image limit, plus multipart overhead."""
        return self.max_shots * self.max_image_bytes + 64 * 1024

    @property
    def match_policy(self) -> MatchPolicy:
        return MatchPolicy(self.match_threshold, self.uncertain_band, self.ambiguity_margin)

    @property
    def quality_config(self) -> QualityConfig:
        return QualityConfig(
            self.min_det_score, self.min_face_px, self.min_blur, self.max_yaw, self.max_pitch, self.max_roll
        )

    @property
    def realtime_config(self) -> RealtimeConfig:
        return RealtimeConfig(self.rt_process_every_n, self.rt_best_of, self.rt_hold_frames, self.rt_track_iou)
