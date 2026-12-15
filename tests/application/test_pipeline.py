import numpy as np

from app.application.pipeline import FacePipeline
from app.application.quality import QualityConfig, QualityGate
from app.domain.models import LivenessStatus, Outcome
from tests.fakes import FakeDetector, FakeEmbedder, FakeLiveness, make_face, sharp_image

GATE = QualityGate(QualityConfig())


def _pipeline(
    detector: FakeDetector, liveness: FakeLiveness | None = None, embedder: FakeEmbedder | None = None
) -> tuple[FacePipeline, FakeEmbedder]:
    embedder = embedder or FakeEmbedder([[1.0, 0.0]])
    return FacePipeline(detector, embedder, liveness, GATE), embedder


def test_no_face_is_rejected_before_any_other_stage() -> None:
    live = FakeLiveness()
    pipe, emb = _pipeline(FakeDetector([[]]), live)
    r = pipe.probe(sharp_image())
    assert r.rejection is Outcome.NO_FACE and not r.ok
    assert (live.calls, emb.calls) == (0, 0)


def test_low_quality_face_skips_liveness_and_embedding() -> None:
    live = FakeLiveness()
    pipe, emb = _pipeline(FakeDetector([[make_face(size=30)]]), live)
    r = pipe.probe(sharp_image())
    assert r.rejection is Outcome.LOW_QUALITY
    assert r.quality is not None and not r.quality.passed
    assert (live.calls, emb.calls) == (0, 0)


def test_spoof_blocks_embedding() -> None:
    pipe, emb = _pipeline(FakeDetector([[make_face()]]), FakeLiveness(LivenessStatus.SPOOF, 0.05))
    r = pipe.probe(sharp_image())
    assert r.rejection is Outcome.SPOOF
    assert r.liveness is not None and r.liveness.status is LivenessStatus.SPOOF
    assert emb.calls == 0 and r.embedding is None


def test_inconclusive_liveness_blocks_embedding() -> None:
    pipe, emb = _pipeline(FakeDetector([[make_face()]]), FakeLiveness(LivenessStatus.INCONCLUSIVE))
    assert pipe.probe(sharp_image()).rejection is Outcome.LIVENESS_INCONCLUSIVE
    assert emb.calls == 0


def test_live_good_face_yields_embedding_and_stage_timings() -> None:
    pipe, _ = _pipeline(FakeDetector([[make_face()]]), FakeLiveness())
    r = pipe.probe(sharp_image())
    assert r.ok and r.rejection is None
    assert r.embedding is not None and np.allclose(r.embedding, [1.0, 0.0])
    assert set(r.timings_ms) == {"detection_quality", "liveness", "embedding"}
    assert all(v >= 0 for v in r.timings_ms.values())


def test_largest_face_is_chosen_and_count_reported() -> None:
    small, big = make_face(size=100, x=0), make_face(size=250, x=300)
    pipe, _ = _pipeline(FakeDetector([[small, big]]), FakeLiveness())
    r = pipe.probe(sharp_image(shape=(500, 700)))
    assert r.face is big and r.face_count == 2


def test_liveness_disabled_reports_skipped_and_still_embeds() -> None:
    pipe, emb = _pipeline(FakeDetector([[make_face()]]), liveness=None)
    r = pipe.probe(sharp_image())
    assert r.ok and r.liveness is not None and r.liveness.status is LivenessStatus.SKIPPED
    assert emb.calls == 1


def test_probe_reuses_a_given_assessment_without_detecting_again() -> None:
    det = FakeDetector([[make_face()]])
    pipe, _ = _pipeline(det, FakeLiveness())
    img = sharp_image()
    assessment = pipe.assess(img)
    r = pipe.probe(img, assessment)
    assert r.ok and det.calls == 1
    assert "detection_quality" in r.timings_ms
