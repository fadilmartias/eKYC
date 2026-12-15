"""Core value objects and enums. No framework imports."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

Vector = NDArray[np.float32]


@dataclass(frozen=True, slots=True)
class BBox:
    """Axis-aligned box in pixel coordinates."""

    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def area(self) -> float:
        return self.width * self.height

    def iou(self, other: BBox) -> float:
        """Intersection over union, 0.0 when the boxes do not overlap."""
        iw = min(self.x2, other.x2) - max(self.x1, other.x1)
        ih = min(self.y2, other.y2) - max(self.y1, other.y1)
        if iw <= 0 or ih <= 0:
            return 0.0
        inter = iw * ih
        return inter / (self.area + other.area - inter)


@dataclass(frozen=True, slots=True)
class Pose:
    """Head pose in degrees."""

    pitch: float
    yaw: float
    roll: float


@dataclass(frozen=True, slots=True, eq=False)
class DetectedFace:
    """One detector hit. `landmarks` is the 5-point set (eyes, nose, mouth corners)."""

    bbox: BBox
    det_score: float
    landmarks: NDArray[np.float32]
    pose: Pose | None = None


class QualityReason(StrEnum):
    LOW_DETECTION_SCORE = "LOW_DETECTION_SCORE"
    FACE_TOO_SMALL = "FACE_TOO_SMALL"
    TOO_BLURRY = "TOO_BLURRY"
    POSE_TOO_EXTREME = "POSE_TOO_EXTREME"


@dataclass(frozen=True, slots=True)
class QualityReport:
    """Result of the quality gate. `blur_score` is None when the gate stopped before measuring it."""

    reasons: tuple[QualityReason, ...]
    face_size_px: float
    blur_score: float | None
    pose: Pose | None

    @property
    def passed(self) -> bool:
        return not self.reasons


class LivenessStatus(StrEnum):
    REAL = "REAL"
    SPOOF = "SPOOF"
    INCONCLUSIVE = "INCONCLUSIVE"
    SKIPPED = "SKIPPED"


@dataclass(frozen=True, slots=True)
class LivenessResult:
    """Liveness verdict, kept apart from the face similarity score."""

    status: LivenessStatus
    score: float | None = None
    reason: str | None = None


class Outcome(StrEnum):
    MATCH = "MATCH"
    NO_MATCH = "NO_MATCH"
    AMBIGUOUS = "AMBIGUOUS"
    NO_FACE = "NO_FACE"
    LOW_QUALITY = "LOW_QUALITY"
    SPOOF = "SPOOF"
    LIVENESS_INCONCLUSIVE = "LIVENESS_INCONCLUSIVE"


@dataclass(frozen=True, slots=True)
class Decision:
    """Outcome of comparing a probe to one identity or a gallery.

    `candidate_id` is the best candidate even when the outcome is not MATCH.
    `runner_up` is the second-best similarity (identify only).
    """

    outcome: Outcome
    similarity: float | None
    candidate_id: str | None = None
    runner_up: float | None = None


@dataclass(frozen=True, slots=True)
class MatchPolicy:
    """Calibration knobs for the match decision.

    Scores within `uncertain_band` of `threshold` are AMBIGUOUS. In identify,
    a winner closer than `ambiguity_margin` to a runner-up that also clears
    the threshold is AMBIGUOUS.
    """

    threshold: float
    uncertain_band: float = 0.02
    ambiguity_margin: float = 0.05


@dataclass(frozen=True, slots=True)
class Identity:
    """Stored identity: one mean, L2-normalized embedding."""

    identity_id: str
    embedding: Vector
    shots: int
