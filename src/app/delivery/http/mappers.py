"""Application results -> wire schemas."""

from __future__ import annotations

from dataclasses import asdict

from app.application.services import EnrollResult, RecognitionResult
from app.delivery.http.schemas import (
    BusinessCardData,
    CardData,
    CvData,
    EnrollData,
    LivenessData,
    PoseData,
    QualityData,
    RecognitionData,
    ShotRejectionData,
)
from app.domain.business_card import BusinessCard
from app.domain.cv import Cv
from app.domain.id_card import CardResult
from app.domain.models import Outcome


def _round(timings: dict[str, float]) -> dict[str, float]:
    return {k: round(v, 2) for k, v in timings.items()}


def recognition_data(r: RecognitionResult) -> RecognitionData:
    q = r.quality
    matched = r.outcome is Outcome.MATCH
    return RecognitionData(
        outcome=r.outcome,
        accepted=matched,
        similarity=r.similarity,
        # the closest identity of a rejected probe is not disclosed to the caller
        candidate_id=r.candidate_id if matched else None,
        runner_up=r.runner_up,
        face_count=r.face_count,
        quality=QualityData(
            passed=q.passed,
            reasons=[str(x) for x in q.reasons],
            face_size_px=q.face_size_px,
            blur_score=q.blur_score,
            pose=PoseData(pitch=q.pose.pitch, yaw=q.pose.yaw, roll=q.pose.roll) if q.pose else None,
        )
        if q
        else None,
        liveness=LivenessData(status=r.liveness.status, score=r.liveness.score, reason=r.liveness.reason)
        if r.liveness
        else None,
        timings_ms=_round(r.timings_ms),
    )


def card_data(r: CardResult) -> CardData:
    return CardData(**asdict(r))


def business_card_data(r: BusinessCard) -> BusinessCardData:
    return BusinessCardData(**asdict(r))


def cv_data(r: Cv) -> CvData:
    d = asdict(r)
    for item in (*d["experience"], *d["education"]):
        current = item.get("currently_working", False)
        item["start_date"] = item["start_date"] or ""
        item["end_date"] = "" if current else item["end_date"] or ""
    return CvData(**d)


def enroll_data(r: EnrollResult) -> EnrollData:
    return EnrollData(
        identity_id=r.identity_id,
        accepted_shots=r.accepted_shots,
        rejected_shots=[
            ShotRejectionData(index=s.index, outcome=s.outcome, reasons=[str(x) for x in s.reasons])
            for s in r.rejected_shots
        ],
        timings_ms=_round(r.timings_ms),
    )
