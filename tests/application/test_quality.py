import cv2
import numpy as np
import pytest

from app.application.quality import QualityConfig, QualityGate
from app.domain.models import BBox, DetectedFace, Pose, QualityReason

CONFIG = QualityConfig(min_det_score=0.6, min_face_px=80, min_blur=60.0, max_yaw=35, max_pitch=30, max_roll=35)
FRONTAL = Pose(0, 0, 0)
LANDMARKS = np.zeros((5, 2), dtype=np.float32)


def _image(sharp: bool) -> np.ndarray:
    rng = np.random.default_rng(0)
    img = rng.integers(0, 256, size=(400, 400, 3), dtype=np.uint8)
    return img if sharp else cv2.GaussianBlur(img, (0, 0), sigmaX=8)


def _face(size: float = 200, score: float = 0.9, pose: Pose | None = FRONTAL) -> DetectedFace:
    return DetectedFace(BBox(50, 50, 50 + size, 50 + size), score, LANDMARKS, pose)


def test_sharp_frontal_large_face_passes() -> None:
    report = QualityGate(CONFIG).evaluate(_image(sharp=True), _face())
    assert report.passed and report.reasons == ()
    assert report.blur_score is not None and report.blur_score > CONFIG.min_blur
    assert report.face_size_px == pytest.approx(200)


def test_blurry_face_is_rejected_with_blur_reason() -> None:
    report = QualityGate(CONFIG).evaluate(_image(sharp=False), _face())
    assert report.reasons == (QualityReason.TOO_BLURRY,)
    assert report.blur_score is not None and report.blur_score < CONFIG.min_blur


def test_small_face_is_rejected_and_blur_is_not_computed() -> None:
    report = QualityGate(CONFIG).evaluate(_image(sharp=True), _face(size=40))
    assert QualityReason.FACE_TOO_SMALL in report.reasons
    assert report.blur_score is None


def test_low_detection_score_is_rejected() -> None:
    report = QualityGate(CONFIG).evaluate(_image(sharp=True), _face(score=0.3))
    assert QualityReason.LOW_DETECTION_SCORE in report.reasons


@pytest.mark.parametrize("pose", [Pose(0, 50, 0), Pose(40, 0, 0), Pose(0, 0, -50)])
def test_extreme_pose_is_rejected(pose: Pose) -> None:
    report = QualityGate(CONFIG).evaluate(_image(sharp=True), _face(pose=pose))
    assert QualityReason.POSE_TOO_EXTREME in report.reasons


def test_missing_pose_skips_the_pose_check() -> None:
    assert QualityGate(CONFIG).evaluate(_image(sharp=True), _face(pose=None)).passed


def test_multiple_reasons_are_all_reported() -> None:
    report = QualityGate(CONFIG).evaluate(_image(sharp=True), _face(size=40, score=0.3, pose=Pose(0, 80, 0)))
    assert set(report.reasons) == {
        QualityReason.FACE_TOO_SMALL,
        QualityReason.LOW_DETECTION_SCORE,
        QualityReason.POSE_TOO_EXTREME,
    }


def test_box_partly_outside_image_is_clipped_not_crashing() -> None:
    face = DetectedFace(BBox(-30, -30, 250, 250), 0.9, LANDMARKS, Pose(0, 0, 0))
    assert QualityGate(CONFIG).evaluate(_image(sharp=True), face).passed
