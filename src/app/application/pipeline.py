"""Detection -> quality gate -> liveness -> embedding, stopping at the first failing stage."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.application.ports import FaceDetector, FaceEmbedder, Image, LivenessChecker
from app.application.quality import QualityGate
from app.application.timing import StageTimer
from app.domain.models import (
    DetectedFace,
    LivenessResult,
    LivenessStatus,
    Outcome,
    QualityReport,
    Vector,
)


@dataclass(frozen=True, slots=True)
class Assessment:
    """Detection + quality for one frame (the cheap part, reusable by `probe`)."""

    face_count: int
    face: DetectedFace | None
    quality: QualityReport | None
    timings_ms: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True, slots=True, eq=False)
class ProbeResult:
    """Everything learned about one frame. `rejection` is None when an embedding was produced."""

    rejection: Outcome | None
    face_count: int
    face: DetectedFace | None
    quality: QualityReport | None
    liveness: LivenessResult | None
    embedding: Vector | None
    timings_ms: dict[str, float]

    @property
    def ok(self) -> bool:
        return self.rejection is None


class FacePipeline:
    """Liveness is optional; when absent the verdict is reported as SKIPPED, never silently REAL."""

    def __init__(
        self,
        detector: FaceDetector,
        embedder: FaceEmbedder,
        liveness: LivenessChecker | None,
        gate: QualityGate,
    ) -> None:
        self._detector = detector
        self._embedder = embedder
        self._liveness = liveness
        self._gate = gate

    def assess(self, image: Image) -> Assessment:
        timer = StageTimer()
        with timer.stage("detection_quality"):
            faces = self._detector.detect(image)
            if not faces:
                return Assessment(0, None, None, timer.ms)
            face = max(faces, key=lambda f: f.bbox.area)
            quality = self._gate.evaluate(image, face)
        return Assessment(len(faces), face, quality, timer.ms)

    def probe(self, image: Image, assessment: Assessment | None = None) -> ProbeResult:
        a = assessment if assessment is not None else self.assess(image)
        timer = StageTimer(a.timings_ms)

        def reject(outcome: Outcome, liveness: LivenessResult | None = None) -> ProbeResult:
            return ProbeResult(outcome, a.face_count, a.face, a.quality, liveness, None, timer.ms)

        if a.face is None or a.quality is None:
            return reject(Outcome.NO_FACE)
        if not a.quality.passed:
            return reject(Outcome.LOW_QUALITY)

        if self._liveness is None:
            live = LivenessResult(LivenessStatus.SKIPPED)
        else:
            with timer.stage("liveness"):
                live = self._liveness.check(image, a.face)
        if live.status is LivenessStatus.SPOOF:
            return reject(Outcome.SPOOF, live)
        if live.status is LivenessStatus.INCONCLUSIVE:
            return reject(Outcome.LIVENESS_INCONCLUSIVE, live)

        with timer.stage("embedding"):
            embedding = self._embedder.embed(image, a.face)
        return ProbeResult(None, a.face_count, a.face, a.quality, live, embedding, timer.ms)
