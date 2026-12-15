"""Real-time recognition over a frame stream: frame skipping, light tracking, best-frame sampling.

Expensive stages (liveness, embedding, search) run once per `best_of` quality frames, on the
best one, not on every frame. Detection runs on every `process_every_n`-th frame only, and the
last box is reused in between. A result is held while the same face stays in place.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from app.application.pipeline import Assessment, FacePipeline
from app.application.ports import Image
from app.application.services import RecognitionResult
from app.domain.models import BBox, QualityReport


class RealtimeState(StrEnum):
    NO_FACE = "NO_FACE"
    COLLECTING = "COLLECTING"
    DECIDED = "DECIDED"


@dataclass(frozen=True, slots=True)
class RealtimeConfig:
    process_every_n: int = 3
    best_of: int = 5
    hold_processed_frames: int = 20
    track_iou: float = 0.3


@dataclass(frozen=True, slots=True)
class FrameUpdate:
    frame_index: int
    detected: bool
    state: RealtimeState
    bbox: BBox | None
    quality: QualityReport | None
    result: RecognitionResult | None


Recognize = Callable[[Image, Assessment], RecognitionResult]


def frame_score(assessment: Assessment) -> float:
    """Higher is a better frame to recognize: sharp, large, frontal."""
    q, f = assessment.quality, assessment.face
    if q is None or f is None or q.blur_score is None:
        return 0.0
    pose = q.pose
    frontal = math.cos(math.radians(pose.yaw)) * math.cos(math.radians(pose.pitch)) if pose else 1.0
    return q.blur_score * q.face_size_px * max(frontal, 0.0)


class RealtimeRecognizer:
    def __init__(self, pipeline: FacePipeline, recognize: Recognize, config: RealtimeConfig) -> None:
        self._pipeline = pipeline
        self._recognize = recognize
        self._cfg = config
        self._index = 0
        self._reset_track()

    def _reset_track(self) -> None:
        self._bbox: BBox | None = None
        self._quality: QualityReport | None = None
        self._result: RecognitionResult | None = None
        self._since_decision = 0
        self._best_score = -1.0
        self._best: tuple[Image, Assessment] | None = None
        self._collected = 0

    def _update(self, idx: int, detected: bool) -> FrameUpdate:
        if self._bbox is None:
            state = RealtimeState.NO_FACE
        elif self._result is not None:
            state = RealtimeState.DECIDED
        else:
            state = RealtimeState.COLLECTING
        return FrameUpdate(idx, detected, state, self._bbox, self._quality, self._result)

    def feed(self, frame: Image) -> FrameUpdate:
        idx = self._index
        self._index += 1
        if idx % self._cfg.process_every_n != 0:
            return self._update(idx, detected=False)

        assessment = self._pipeline.assess(frame)
        if assessment.face is None:
            self._reset_track()
            return self._update(idx, detected=True)

        bbox = assessment.face.bbox
        if self._bbox is not None and bbox.iou(self._bbox) < self._cfg.track_iou:
            self._reset_track()  # someone else, or a jump: start over
        self._bbox = bbox
        self._quality = assessment.quality

        if self._result is not None:
            self._since_decision += 1
            if self._since_decision < self._cfg.hold_processed_frames:
                return self._update(idx, detected=True)
            self._result = None  # hold expired: re-verify the same track

        if assessment.quality is not None and assessment.quality.passed:
            score = frame_score(assessment)
            if score > self._best_score:
                self._best_score, self._best = score, (frame.copy(), assessment)
            self._collected += 1
            if self._collected >= self._cfg.best_of and self._best is not None:
                image, best_assessment = self._best
                self._result = self._recognize(image, best_assessment)
                self._since_decision = 0
                self._best_score, self._best, self._collected = -1.0, None, 0
        return self._update(idx, detected=True)
