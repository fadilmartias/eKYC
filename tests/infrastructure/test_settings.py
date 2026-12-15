import pytest
from pydantic import ValidationError

from app.infrastructure.config import Settings

KEY = "k" * 32


def _make(**kw: object) -> Settings:
    return Settings(_env_file=None, api_key=KEY, **kw)  # type: ignore[arg-type]


def test_defaults_are_sane() -> None:
    s = _make()
    assert (s.model_name, s.device, s.det_size) == ("buffalo_l", "cpu", 640)
    assert s.max_image_bytes == 2 * 1024 * 1024
    assert s.match_threshold == pytest.approx(0.4)


def test_env_vars_override_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FACE_MATCH_THRESHOLD", "0.55")
    monkeypatch.setenv("FACE_DET_SIZE", "320")
    monkeypatch.setenv("FACE_DEVICE", "cuda")
    s = _make()
    assert (s.match_threshold, s.det_size, s.device) == (0.55, 320, "cuda")


def test_api_key_is_required_and_long_enough(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FACE_API_KEY")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_key="short")


def test_api_key_never_appears_in_repr() -> None:
    assert KEY not in repr(_make())


@pytest.mark.parametrize("kw", [{"det_size": 100}, {"det_size": 650}, {"match_threshold": 1.5}, {"device": "tpu"}])
def test_invalid_values_fail_fast(kw: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _make(**kw)


def test_spoof_threshold_cannot_exceed_real_threshold() -> None:
    with pytest.raises(ValidationError):
        _make(liveness_real_threshold=0.5, liveness_spoof_threshold=0.7)


def test_policy_and_quality_views_carry_the_configured_values() -> None:
    s = _make(match_threshold=0.5, uncertain_band=0.01, ambiguity_margin=0.1, min_face_px=120)
    assert (s.match_policy.threshold, s.match_policy.uncertain_band, s.match_policy.ambiguity_margin) == (
        0.5,
        0.01,
        0.1,
    )
    assert s.quality_config.min_face_px == 120
