import cv2
import numpy as np

from app.application.pipeline import Assessment, FacePipeline
from app.application.quality import QualityConfig, QualityGate
from app.application.realtime import RealtimeConfig, RealtimeRecognizer, RealtimeState
from app.application.services import RecognitionResult
from app.domain.models import DetectedFace, Outcome
from tests.fakes import FakeDetector, FakeEmbedder, FakeLiveness, make_face, sharp_image


def _result(tag: float = 0.0) -> RecognitionResult:
    return RecognitionResult(Outcome.MATCH, tag, "alice", None, None, None, 1, {})


class Recorder:
    def __init__(self) -> None:
        self.frames: list[np.ndarray] = []

    def __call__(self, image: np.ndarray, assessment: Assessment) -> RecognitionResult:
        self.frames.append(image)
        return _result(float(len(self.frames)))


def _rt(
    script: list[list[DetectedFace]], config: RealtimeConfig, recorder: Recorder | None = None
) -> tuple[RealtimeRecognizer, FakeDetector, Recorder]:
    det = FakeDetector(script)
    pipe = FacePipeline(det, FakeEmbedder([[1.0, 0.0]]), FakeLiveness(), QualityGate(QualityConfig()))
    rec = recorder or Recorder()
    return RealtimeRecognizer(pipe, rec, config), det, rec


def test_frame_skipping_runs_detector_only_every_nth_frame() -> None:
    rt, det, _ = _rt([[make_face()]], RealtimeConfig(process_every_n=3, best_of=100))
    updates = [rt.feed(sharp_image(i)) for i in range(7)]
    assert det.calls == 3  # frames 0, 3, 6
    assert [u.detected for u in updates] == [True, False, False, True, False, False, True]
    assert updates[1].bbox == updates[0].bbox  # skipped frames reuse the tracked box


def test_decides_once_on_the_sharpest_of_best_of_frames() -> None:
    blurry = np.asarray(
        cv2.GaussianBlur(sharp_image(1), (0, 0), 1.2), dtype=np.uint8
    )  # still passes the gate, but lower blur score
    sharp = sharp_image(2)
    frames = [blurry, sharp, blurry]
    rt, _, rec = _rt([[make_face()]], RealtimeConfig(process_every_n=1, best_of=3, hold_processed_frames=100))
    ups = [rt.feed(f) for f in frames]
    assert [u.state for u in ups] == [RealtimeState.COLLECTING, RealtimeState.COLLECTING, RealtimeState.DECIDED]
    assert len(rec.frames) == 1 and rec.frames[0] is not blurry
    assert np.array_equal(rec.frames[0], sharp)
    assert ups[2].result is not None and ups[2].result.outcome is Outcome.MATCH


def test_result_is_held_for_the_same_track_then_refreshed_after_expiry() -> None:
    cfg = RealtimeConfig(process_every_n=1, best_of=1, hold_processed_frames=3)
    rt, _, rec = _rt([[make_face()]], cfg)
    for i in range(3):
        rt.feed(sharp_image(i))
    assert len(rec.frames) == 1  # decided on frame 0, held for frames 1 and 2
    rt.feed(sharp_image(3))
    assert len(rec.frames) == 2  # hold expired, decided again


def test_losing_the_face_resets_the_track_and_result() -> None:
    cfg = RealtimeConfig(process_every_n=1, best_of=1, hold_processed_frames=100)
    rt, _, rec = _rt([[make_face()], [], [make_face()]], cfg)
    assert rt.feed(sharp_image(0)).state is RealtimeState.DECIDED
    gone = rt.feed(sharp_image(1))
    assert gone.state is RealtimeState.NO_FACE and gone.result is None and gone.bbox is None
    assert rt.feed(sharp_image(2)).state is RealtimeState.DECIDED
    assert len(rec.frames) == 2


def test_a_different_person_at_another_position_starts_a_new_track() -> None:
    cfg = RealtimeConfig(process_every_n=1, best_of=1, hold_processed_frames=100, track_iou=0.3)
    rt, _, rec = _rt([[make_face(x=0)], [make_face(x=300)]], cfg)
    rt.feed(sharp_image(0))
    rt.feed(sharp_image(1))
    assert len(rec.frames) == 2


def test_poor_quality_frames_never_reach_recognition() -> None:
    cfg = RealtimeConfig(process_every_n=1, best_of=1)
    rt, _, rec = _rt([[make_face(size=30)]], cfg)
    u = rt.feed(sharp_image())
    assert rec.frames == [] and u.state is RealtimeState.COLLECTING
    assert u.quality is not None and not u.quality.passed
