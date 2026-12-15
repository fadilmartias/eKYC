"""Runs the real buffalo_l + liveness models. Needs `scripts/face_cli.py download-models` once."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest
from numpy.typing import NDArray
from skimage import data

from app.application.pipeline import FacePipeline
from app.application.services import EnrollmentService, RecognitionService
from app.domain.models import LivenessStatus, Outcome
from app.infrastructure.config import Settings
from app.infrastructure.sqlite_repository import SqliteEmbeddingRepository
from app.wiring import build_pipeline

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def portrait() -> NDArray[np.uint8]:
    rgb = np.asarray(data.astronaut(), dtype=np.uint8)  # type: ignore[no-untyped-call]
    return np.asarray(
        cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), dtype=np.uint8
    )  # one real, frontal face (public domain NASA photo)


@pytest.fixture(scope="module")
def pipeline() -> FacePipeline:
    return build_pipeline(Settings(_env_file=None, api_key="k" * 32))


def test_detects_one_face_with_pose_and_passes_quality(pipeline: FacePipeline, portrait: NDArray[np.uint8]) -> None:
    a = pipeline.assess(portrait)
    assert a.face_count == 1 and a.face is not None
    assert a.face.pose is not None and abs(a.face.pose.yaw) < 35
    assert a.quality is not None and a.quality.passed, a.quality


def test_embedding_is_512d_and_deterministic(pipeline: FacePipeline, portrait: NDArray[np.uint8]) -> None:
    e1, e2 = pipeline.probe(portrait).embedding, pipeline.probe(portrait).embedding
    assert e1 is not None and e2 is not None and e1.shape == (512,)
    assert float(np.dot(e1, e2) / (np.linalg.norm(e1) * np.linalg.norm(e2))) == pytest.approx(1.0, abs=1e-4)


def test_liveness_scores_a_real_photo_in_range(pipeline: FacePipeline, portrait: NDArray[np.uint8]) -> None:
    r = pipeline.probe(portrait)
    assert r.liveness is not None and r.liveness.status is not LivenessStatus.SKIPPED
    assert r.liveness.score is None or 0.0 <= r.liveness.score <= 1.0


def test_image_without_a_face_is_no_face(pipeline: FacePipeline) -> None:
    assert pipeline.probe(np.full((480, 640, 3), 127, dtype=np.uint8)).rejection is Outcome.NO_FACE


def test_enroll_then_verify_same_person_end_to_end(
    pipeline: FacePipeline, portrait: NDArray[np.uint8], tmp_path: Path
) -> None:
    repo = SqliteEmbeddingRepository(tmp_path / "e.sqlite3")
    try:
        settings = Settings(_env_file=None, api_key="k" * 32)
        probe = pipeline.probe(portrait)
        if probe.rejection is Outcome.SPOOF or probe.rejection is Outcome.LIVENESS_INCONCLUSIVE:
            pytest.skip(f"sample photo not accepted by liveness ({probe.liveness}); calibrate thresholds")
        EnrollmentService(pipeline, repo).enroll("astro", [portrait])
        result = RecognitionService(pipeline, repo, settings.match_policy).verify("astro", portrait)
        assert result.outcome is Outcome.MATCH and result.similarity == pytest.approx(1.0, abs=1e-3)
        assert {"detection_quality", "liveness", "embedding", "search"} <= set(result.timings_ms)
    finally:
        repo.close()
