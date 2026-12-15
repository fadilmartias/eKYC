"""InsightFace adapters: detector + embedder (`buffalo_l`) and the liveness checker."""

from __future__ import annotations

import logging
import warnings
from pathlib import Path

import numpy as np
import onnxruntime as ort
from insightface.addons.catalog import ensure_addon
from insightface.addons.liveness import Liveness
from insightface.app import FaceAnalysis
from insightface.app.common import Face

from app.application.ports import Image
from app.domain.models import BBox, DetectedFace, LivenessResult, LivenessStatus, Pose, Vector

logger = logging.getLogger(__name__)

# insightface 2.1 face_align calls skimage's deprecated `estimate` on every embedding; upstream's to fix.
warnings.filterwarnings("ignore", message="`estimate` is deprecated", category=FutureWarning)

_MODULES = ["detection", "landmark_3d_68", "recognition"]  # 3d landmarks give head pose; others skipped for speed


def providers_for(device: str) -> list[str]:
    """Execution providers for `device`. Fails fast if CUDA is requested but unavailable."""
    if device == "cpu":
        return ["CPUExecutionProvider"]
    if "CUDAExecutionProvider" not in ort.get_available_providers():
        raise RuntimeError(
            "device=cuda but CUDAExecutionProvider is unavailable: install onnxruntime-gpu (and not onnxruntime)"
        )
    return ["CUDAExecutionProvider", "CPUExecutionProvider"]


class InsightFaceEngine:
    """Implements `FaceDetector` and `FaceEmbedder`. Detection and embedding are separate calls
    so the pipeline can reject a bad frame without paying for recognition."""

    def __init__(self, model_name: str, model_root: Path, device: str, det_size: int, det_thresh: float) -> None:
        app = FaceAnalysis(
            name=model_name, root=str(model_root), allowed_modules=_MODULES, providers=providers_for(device)
        )
        app.prepare(ctx_id=0 if device == "cuda" else -1, det_thresh=det_thresh, det_size=(det_size, det_size))
        self._detector = app.det_model
        self._pose_model = app.models.get("landmark_3d_68")
        self._recognizer = app.models["recognition"]
        logger.info("model loaded", extra={"model": model_name, "device": device, "det_size": det_size})

    def detect(self, image: Image) -> list[DetectedFace]:
        bboxes, kpss = self._detector.detect(image, max_num=0, metric="default")
        faces: list[DetectedFace] = []
        for i in range(bboxes.shape[0]):
            if kpss is None:
                continue  # without 5-point landmarks neither liveness nor alignment can run
            raw = Face(bbox=bboxes[i, 0:4], kps=kpss[i], det_score=float(bboxes[i, 4]))
            pose = None
            if self._pose_model is not None:
                self._pose_model.get(image, raw)
                pitch, yaw, roll = (float(v) for v in raw.pose)
                pose = Pose(pitch, yaw, roll)
            x1, y1, x2, y2 = (float(v) for v in raw.bbox)
            faces.append(
                DetectedFace(BBox(x1, y1, x2, y2), float(raw.det_score), np.asarray(raw.kps, dtype=np.float32), pose)
            )
        return faces

    def embed(self, image: Image, face: DetectedFace) -> Vector:
        raw = Face(kps=face.landmarks)
        return np.asarray(self._recognizer.get(image, raw), dtype=np.float32)


class InsightFaceLivenessChecker:
    """Passive liveness from InsightFace's official `liveness.onnx` (80x80 aligned crop).

    The model returns a live probability. Two thresholds turn it into three states, so a
    borderline score is INCONCLUSIVE instead of a coin flip. Calibrate with
    `scripts/calibrate_liveness.py` on your own cameras.
    """

    def __init__(self, model_root: Path, device: str, real_threshold: float, spoof_threshold: float) -> None:
        model_file = ensure_addon("liveness", root=str(model_root))
        self._model = Liveness(model_file, providers=providers_for(device), threshold=real_threshold)
        self._model.prepare(0 if device == "cuda" else -1)
        self._real = real_threshold
        self._spoof = spoof_threshold

    def check(self, image: Image, face: DetectedFace) -> LivenessResult:
        out = self._model.predict(image, face.landmarks)
        score = out.get("live_score")
        if out["status"] != "ok" or score is None:
            return LivenessResult(LivenessStatus.INCONCLUSIVE, None, str(out.get("reason", out["status"])))
        if score >= self._real:
            return LivenessResult(LivenessStatus.REAL, score)
        if score < self._spoof:
            return LivenessResult(LivenessStatus.SPOOF, score)
        return LivenessResult(LivenessStatus.INCONCLUSIVE, score)
