import numpy as np
import pytest

from app.domain.matching import decide_identify, decide_verify
from app.domain.models import MatchPolicy, Outcome

POLICY = MatchPolicy(threshold=0.40, uncertain_band=0.02, ambiguity_margin=0.05)


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (0.90, Outcome.MATCH),
        (0.43, Outcome.MATCH),
        (0.42, Outcome.AMBIGUOUS),  # inside the grey zone around the threshold
        (0.40, Outcome.AMBIGUOUS),
        (0.38, Outcome.AMBIGUOUS),
        (0.37, Outcome.NO_MATCH),
        (-0.2, Outcome.NO_MATCH),
    ],
)
def test_verify_outcome_by_score(score: float, expected: Outcome) -> None:
    decision = decide_verify(score, POLICY, candidate_id="alice")
    assert decision.outcome is expected
    assert decision.similarity == pytest.approx(score)
    assert decision.candidate_id == "alice"


def test_identify_picks_best_above_threshold() -> None:
    d = decide_identify(["a", "b", "c"], np.array([0.1, 0.8, 0.2]), POLICY)
    assert (d.outcome, d.candidate_id) == (Outcome.MATCH, "b")
    assert d.similarity == pytest.approx(0.8)
    assert d.runner_up == pytest.approx(0.2)


def test_identify_empty_gallery_is_no_match_without_candidate() -> None:
    d = decide_identify([], np.array([]), POLICY)
    assert d.outcome is Outcome.NO_MATCH
    assert d.candidate_id is None and d.similarity is None


def test_identify_below_threshold_reports_candidate_but_no_match() -> None:
    d = decide_identify(["a", "b"], np.array([0.2, 0.1]), POLICY)
    assert d.outcome is Outcome.NO_MATCH
    assert d.candidate_id == "a"


def test_identify_is_ambiguous_when_runner_up_is_too_close() -> None:
    d = decide_identify(["a", "b"], np.array([0.62, 0.60]), POLICY)
    assert d.outcome is Outcome.AMBIGUOUS


def test_identify_runner_up_below_threshold_does_not_make_it_ambiguous() -> None:
    d = decide_identify(["a", "b"], np.array([0.45, 0.38]), POLICY)
    assert d.outcome is Outcome.MATCH


def test_identify_best_in_grey_zone_is_ambiguous() -> None:
    d = decide_identify(["a"], np.array([0.41]), POLICY)
    assert d.outcome is Outcome.AMBIGUOUS


def test_identify_length_mismatch_is_rejected() -> None:
    with pytest.raises(ValueError):
        decide_identify(["a"], np.array([0.1, 0.2]), POLICY)
