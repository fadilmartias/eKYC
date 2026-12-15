"""Pure match decisions from similarity scores."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from app.domain.models import Decision, MatchPolicy, Outcome

_TOL = 1e-9  # grey-zone edges are inclusive; absorb float noise like 0.40 - 0.02


def _classify(score: float, policy: MatchPolicy) -> Outcome:
    if score > policy.threshold + policy.uncertain_band + _TOL:
        return Outcome.MATCH
    if score < policy.threshold - policy.uncertain_band - _TOL:
        return Outcome.NO_MATCH
    return Outcome.AMBIGUOUS


def decide_verify(similarity: float, policy: MatchPolicy, candidate_id: str | None = None) -> Decision:
    """1:1 decision. Scores within `uncertain_band` of the threshold are AMBIGUOUS."""
    return Decision(_classify(similarity, policy), similarity, candidate_id)


def decide_identify(ids: Sequence[str], scores: NDArray[np.floating], policy: MatchPolicy) -> Decision:
    """1:N decision over a gallery. An empty gallery is NO_MATCH with no candidate."""
    if len(ids) != len(scores):
        raise ValueError("ids and scores must have the same length")
    if len(ids) == 0:
        return Decision(Outcome.NO_MATCH, None)
    order = np.argsort(scores)[::-1]
    best = float(scores[order[0]])
    runner_up = float(scores[order[1]]) if len(order) > 1 else None
    outcome = _classify(best, policy)
    if (
        outcome is Outcome.MATCH
        and runner_up is not None
        and runner_up >= policy.threshold
        and best - runner_up < policy.ambiguity_margin
    ):
        outcome = Outcome.AMBIGUOUS
    return Decision(outcome, best, ids[int(order[0])], runner_up)
