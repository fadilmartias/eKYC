import numpy as np
import pytest

from app.application.pipeline import FacePipeline
from app.application.quality import QualityConfig, QualityGate
from app.application.services import EnrollmentService, RecognitionService
from app.domain.embedding import mean_normalized
from app.domain.errors import EnrollmentRejected, IdentityAlreadyExists, IdentityNotFound
from app.domain.models import DetectedFace, LivenessStatus, MatchPolicy, Outcome
from tests.fakes import FakeDetector, FakeEmbedder, FakeLiveness, InMemoryRepo, make_face, sharp_image

POLICY = MatchPolicy(threshold=0.4, uncertain_band=0.02, ambiguity_margin=0.05)


def _pipe(
    script: list[list[DetectedFace]], vectors: list[list[float]], status: LivenessStatus = LivenessStatus.REAL
) -> tuple[FacePipeline, FakeDetector, FakeEmbedder]:
    det, emb = FakeDetector(script), FakeEmbedder(vectors)
    return FacePipeline(det, emb, FakeLiveness(status), QualityGate(QualityConfig())), det, emb


def test_enroll_stores_mean_of_normalized_shots() -> None:
    vecs = [[1.0, 0.0, 0.0], [0.0, 3.0, 0.0], [0.0, 0.0, 2.0]]
    pipe, _, _ = _pipe([[make_face()]], vecs)
    repo = InMemoryRepo()
    result = EnrollmentService(pipe, repo).enroll("alice", [sharp_image(i) for i in range(3)])
    stored = repo.items["alice"]
    assert result.accepted_shots == 3 and result.rejected_shots == ()
    assert stored.shots == 3
    assert np.allclose(stored.embedding, mean_normalized([np.array(v) for v in vecs]))
    assert np.linalg.norm(stored.embedding) == pytest.approx(1.0, abs=1e-6)


def test_enroll_skips_bad_shots_and_reports_why() -> None:
    pipe, _, _ = _pipe([[make_face()], [], [make_face()]], [[1.0, 0.0]])
    repo = InMemoryRepo()
    result = EnrollmentService(pipe, repo).enroll("bob", [sharp_image(i) for i in range(3)])
    assert result.accepted_shots == 2
    assert [(r.index, r.outcome) for r in result.rejected_shots] == [(1, Outcome.NO_FACE)]


def test_enroll_with_no_usable_shot_raises_and_stores_nothing() -> None:
    pipe, _, _ = _pipe([[]], [[1.0, 0.0]])
    repo = InMemoryRepo()
    with pytest.raises(EnrollmentRejected):
        EnrollmentService(pipe, repo).enroll("carol", [sharp_image()])
    assert repo.items == {}


def test_enroll_existing_identity_conflicts_before_any_inference() -> None:
    pipe, det, _ = _pipe([[make_face()]], [[1.0, 0.0]])
    repo = InMemoryRepo()
    repo.seed("dave", [1, 0])
    with pytest.raises(IdentityAlreadyExists):
        EnrollmentService(pipe, repo).enroll("dave", [sharp_image()])
    assert det.calls == 0


def test_enroll_rejects_spoofed_shots() -> None:
    pipe, _, _ = _pipe([[make_face()]], [[1.0, 0.0]], LivenessStatus.SPOOF)
    with pytest.raises(EnrollmentRejected):
        EnrollmentService(pipe, InMemoryRepo()).enroll("eve", [sharp_image()])


def test_verify_match_reports_similarity_liveness_and_search_timing() -> None:
    pipe, _, _ = _pipe([[make_face()]], [[1.0, 0.1]])
    repo = InMemoryRepo()
    repo.seed("alice", [1.0, 0.1])
    r = RecognitionService(pipe, repo, POLICY).verify("alice", sharp_image())
    assert r.outcome is Outcome.MATCH
    assert r.similarity == pytest.approx(1.0, abs=1e-5)
    assert r.liveness is not None and r.liveness.status is LivenessStatus.REAL
    assert set(r.timings_ms) == {"detection_quality", "liveness", "embedding", "search"}


def test_verify_different_person_is_no_match() -> None:
    pipe, _, _ = _pipe([[make_face()]], [[0.0, 1.0]])
    repo = InMemoryRepo()
    repo.seed("alice", [1.0, 0.0])
    assert RecognitionService(pipe, repo, POLICY).verify("alice", sharp_image()).outcome is Outcome.NO_MATCH


def test_verify_unknown_identity_fails_before_inference() -> None:
    pipe, det, _ = _pipe([[make_face()]], [[1.0, 0.0]])
    with pytest.raises(IdentityNotFound):
        RecognitionService(pipe, InMemoryRepo(), POLICY).verify("ghost", sharp_image())
    assert det.calls == 0


def test_verify_spoof_never_matches_even_with_identical_face() -> None:
    pipe, _, emb = _pipe([[make_face()]], [[1.0, 0.0]], LivenessStatus.SPOOF)
    repo = InMemoryRepo()
    repo.seed("alice", [1.0, 0.0])
    r = RecognitionService(pipe, repo, POLICY).verify("alice", sharp_image())
    assert r.outcome is Outcome.SPOOF and r.similarity is None
    assert emb.calls == 0


def test_verify_no_face_outcome() -> None:
    pipe, _, _ = _pipe([[]], [[1.0, 0.0]])
    repo = InMemoryRepo()
    repo.seed("alice", [1.0, 0.0])
    r = RecognitionService(pipe, repo, POLICY).verify("alice", sharp_image())
    assert r.outcome is Outcome.NO_FACE and r.similarity is None


def test_identify_returns_best_identity() -> None:
    pipe, _, _ = _pipe([[make_face()]], [[0.0, 1.0]])
    repo = InMemoryRepo()
    repo.seed("alice", [1.0, 0.0])
    repo.seed("bob", [0.0, 1.0])
    r = RecognitionService(pipe, repo, POLICY).identify(sharp_image())
    assert (r.outcome, r.candidate_id) == (Outcome.MATCH, "bob")


def test_identify_on_empty_gallery_is_no_match() -> None:
    pipe, _, _ = _pipe([[make_face()]], [[0.0, 1.0]])
    r = RecognitionService(pipe, InMemoryRepo(), POLICY).identify(sharp_image())
    assert r.outcome is Outcome.NO_MATCH and r.candidate_id is None


def test_identify_near_duplicate_identities_are_ambiguous() -> None:
    pipe, _, _ = _pipe([[make_face()]], [[1.0, 0.0]])
    repo = InMemoryRepo()
    repo.seed("a", [1.0, 0.01])
    repo.seed("b", [1.0, 0.02])
    assert RecognitionService(pipe, repo, POLICY).identify(sharp_image()).outcome is Outcome.AMBIGUOUS


def test_identity_service_lists_ids_sorted_whatever_the_store_order() -> None:
    from app.application.services import IdentityService

    repo = InMemoryRepo()
    repo.seed("bob", [0, 1])
    repo.seed("alice", [1, 0])
    assert IdentityService(repo).list_ids() == ["alice", "bob"]
    assert IdentityService(InMemoryRepo()).list_ids() == []


def test_identity_service_get_and_delete() -> None:
    from app.application.services import IdentityService

    repo = InMemoryRepo()
    repo.seed("alice", [1, 0], shots=3)
    svc = IdentityService(repo)
    assert svc.get("alice").shots == 3
    svc.delete("alice")
    with pytest.raises(IdentityNotFound):
        svc.get("alice")
    with pytest.raises(IdentityNotFound):
        svc.delete("alice")
