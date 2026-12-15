"""Face quality gate, run before liveness and embedding."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from app.domain.models import DetectedFace, QualityReason, QualityReport

# Blur is measured on a fixed-size crop so the score does not depend on face size.
_BLUR_CROP_PX = 112


@dataclass(frozen=True, slots=True)
class QualityConfig:
    min_det_score: float = 0.6
    min_face_px: int = 80
    min_blur: float = 60.0
    max_yaw: float = 35.0
    max_pitch: float = 30.0
    max_roll: float = 35.0


class QualityGate:
    """Cheap checks first (score, size, pose); blur only if those pass, since it needs a crop."""

    def __init__(self, config: QualityConfig) -> None:
        self._config = config

    def evaluate(self, image: NDArray[np.uint8], face: DetectedFace) -> QualityReport:
        cfg = self._config
        size = min(face.bbox.width, face.bbox.height)
        reasons: list[QualityReason] = []
        if face.det_score < cfg.min_det_score:
            reasons.append(QualityReason.LOW_DETECTION_SCORE)
        if size < cfg.min_face_px:
            reasons.append(QualityReason.FACE_TOO_SMALL)
        pose = face.pose
        if pose is not None and (
            abs(pose.yaw) > cfg.max_yaw or abs(pose.pitch) > cfg.max_pitch or abs(pose.roll) > cfg.max_roll
        ):
            reasons.append(QualityReason.POSE_TOO_EXTREME)

        blur: float | None = None
        if not reasons:
            blur = self._blur_score(image, face)
            if blur < cfg.min_blur:
                reasons.append(QualityReason.TOO_BLURRY)
        return QualityReport(tuple(reasons), size, blur, pose)

    @staticmethod
    def _blur_score(image: NDArray[np.uint8], face: DetectedFace) -> float:
        """Variance of the Laplacian over the face crop (higher is sharper)."""
        h, w = image.shape[:2]
        x1, y1 = max(0, int(face.bbox.x1)), max(0, int(face.bbox.y1))
        x2, y2 = min(w, int(face.bbox.x2)), min(h, int(face.bbox.y2))
        crop = image[y1:y2, x1:x2]
        if crop.size == 0:
            return 0.0
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
        gray = cv2.resize(gray, (_BLUR_CROP_PX, _BLUR_CROP_PX), interpolation=cv2.INTER_AREA)
        return float(cv2.Laplacian(gray, cv2.CV_64F).var())
