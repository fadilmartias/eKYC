"""Use cases: enroll, verify (1:1), identify (1:N)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.application.pipeline import Assessment, FacePipeline, ProbeResult
from app.application.ports import CvExtractor, EmbeddingRepository, Image, TextReader
from app.application.timing import StageTimer
from app.domain.business_card import BusinessCard, parse_business_card
from app.domain.cv import Cv, clean_cv
from app.domain.embedding import cosine_similarity, mean_normalized, similarities
from app.domain.errors import EnrollmentRejected, IdentityAlreadyExists, IdentityNotFound, NotReady
from app.domain.id_card import CardResult, parse_card
from app.domain.matching import decide_identify, decide_verify
from app.domain.models import (
    Identity,
    LivenessResult,
    MatchPolicy,
    Outcome,
    QualityReason,
    QualityReport,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ShotRejection:
    index: int
    outcome: Outcome
    reasons: tuple[QualityReason, ...] = ()


@dataclass(frozen=True, slots=True)
class EnrollResult:
    identity_id: str
    accepted_shots: int
    rejected_shots: tuple[ShotRejection, ...]
    timings_ms: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class RecognitionResult:
    """Liveness and similarity are separate fields so each can be logged and calibrated alone."""

    outcome: Outcome
    similarity: float | None
    candidate_id: str | None
    runner_up: float | None
    quality: QualityReport | None
    liveness: LivenessResult | None
    face_count: int
    timings_ms: dict[str, float]


class DocumentService:
    """Reads a KTP or SIM photo into typed fields."""

    def __init__(self, reader: TextReader, cv_extractor: CvExtractor | None = None) -> None:
        self._reader = reader
        self._cv_extractor = cv_extractor

    def read_card(self, image: Image) -> CardResult:
        return parse_card(self._reader.read(image))

    def read_business_card(self, image: Image) -> BusinessCard:
        return parse_business_card(self._reader.read(image))

    def image_text(self, image: Image) -> str:
        """OCR text of a photographed CV in reading order."""
        lines = sorted(self._reader.read(image), key=lambda ln: (ln.cy, ln.x0))
        return "\n".join(ln.text for ln in lines)

    async def read_cv(self, text: str) -> Cv:
        if self._cv_extractor is None:
            raise NotReady("CV extraction is not configured (set FACE_LLM_API_KEY)")
        return clean_cv(await self._cv_extractor.extract(text))


class EnrollmentService:
    def __init__(self, pipeline: FacePipeline, repo: EmbeddingRepository) -> None:
        self._pipeline = pipeline
        self._repo = repo

    def enroll(self, identity_id: str, images: Sequence[Image]) -> EnrollResult:
        if self._repo.get(identity_id) is not None:  # cheap check first; `add` re-checks atomically
            raise IdentityAlreadyExists(identity_id)
        embeddings = []
        rejected: list[ShotRejection] = []
        totals: dict[str, float] = {}
        for index, image in enumerate(images):
            probe = self._pipeline.probe(image)
            for stage, ms in probe.timings_ms.items():
                totals[stage] = totals.get(stage, 0.0) + ms
            if probe.embedding is None:
                reasons = probe.quality.reasons if probe.quality else ()
                assert probe.rejection is not None  # noqa: S101  (invariant: no embedding => rejection)
                rejected.append(ShotRejection(index, probe.rejection, reasons))
            else:
                embeddings.append(probe.embedding)
        if not embeddings:
            summary = ", ".join(f"#{r.index}:{r.outcome}" for r in rejected)
            raise EnrollmentRejected(summary)
        self._repo.add(Identity(identity_id, mean_normalized(embeddings), len(embeddings)))
        logger.info(
            "enrolled",
            extra={
                "identity_id": identity_id,
                "accepted": len(embeddings),
                "rejected": len(rejected),
                "timings_ms": totals,
            },
        )
        return EnrollResult(identity_id, len(embeddings), tuple(rejected), totals)


class RecognitionService:
    def __init__(self, pipeline: FacePipeline, repo: EmbeddingRepository, policy: MatchPolicy) -> None:
        self._pipeline = pipeline
        self._repo = repo
        self._policy = policy

    def verify(self, identity_id: str, image: Image, assessment: Assessment | None = None) -> RecognitionResult:
        identity = self._repo.get(identity_id)
        if identity is None:
            raise IdentityNotFound(identity_id)
        probe = self._pipeline.probe(image, assessment)
        if probe.embedding is None:
            return self._rejected(probe)
        timer = StageTimer(probe.timings_ms)
        with timer.stage("search"):
            decision = decide_verify(cosine_similarity(identity.embedding, probe.embedding), self._policy, identity_id)
        return self._result(decision.outcome, decision.similarity, decision.candidate_id, None, probe, timer)

    def identify(self, image: Image, assessment: Assessment | None = None) -> RecognitionResult:
        probe = self._pipeline.probe(image, assessment)
        if probe.embedding is None:
            return self._rejected(probe)
        timer = StageTimer(probe.timings_ms)
        with timer.stage("search"):
            ids, gallery = self._repo.snapshot()
            decision = decide_identify(ids, similarities(gallery, probe.embedding), self._policy)
        return self._result(
            decision.outcome, decision.similarity, decision.candidate_id, decision.runner_up, probe, timer
        )

    @staticmethod
    def _rejected(probe: ProbeResult) -> RecognitionResult:
        assert probe.rejection is not None  # noqa: S101  (invariant: no embedding => rejection)
        return RecognitionResult(
            probe.rejection, None, None, None, probe.quality, probe.liveness, probe.face_count, probe.timings_ms
        )

    @staticmethod
    def _result(
        outcome: Outcome,
        similarity: float | None,
        candidate_id: str | None,
        runner_up: float | None,
        probe: ProbeResult,
        timer: StageTimer,
    ) -> RecognitionResult:
        logger.info(
            "recognition",
            extra={
                "outcome": str(outcome),
                "similarity": similarity,
                "liveness": str(probe.liveness.status) if probe.liveness else None,
                "liveness_score": probe.liveness.score if probe.liveness else None,
                "timings_ms": timer.ms,
            },
        )
        return RecognitionResult(
            outcome, similarity, candidate_id, runner_up, probe.quality, probe.liveness, probe.face_count, timer.ms
        )


class IdentityService:
    """Read and delete stored identities."""

    def __init__(self, repo: EmbeddingRepository) -> None:
        self._repo = repo

    def get(self, identity_id: str) -> Identity:
        identity = self._repo.get(identity_id)
        if identity is None:
            raise IdentityNotFound(identity_id)
        return identity

    def list_ids(self) -> list[str]:
        # ponytail: reuses the cached gallery snapshot; add a paged repo method when ids outgrow RAM
        return sorted(self._repo.snapshot()[0])

    def delete(self, identity_id: str) -> None:
        if not self._repo.delete(identity_id):
            raise IdentityNotFound(identity_id)
