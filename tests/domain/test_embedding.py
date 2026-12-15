import numpy as np
import pytest

from app.domain.embedding import cosine_similarity, l2_normalize, mean_normalized, similarities


def test_l2_normalize_returns_unit_vector_float32() -> None:
    v = l2_normalize(np.array([3.0, 4.0]))
    assert v.dtype == np.float32
    assert np.linalg.norm(v) == pytest.approx(1.0, abs=1e-6)
    assert v[0] == pytest.approx(0.6)


@pytest.mark.parametrize("bad", [np.zeros(4), np.array([1.0, np.nan]), np.array([np.inf, 1.0])])
def test_l2_normalize_rejects_zero_or_non_finite(bad: np.ndarray) -> None:
    with pytest.raises(ValueError):
        l2_normalize(bad)


def test_mean_normalized_is_unit_norm_and_averages_directions() -> None:
    a, b = np.array([1.0, 0.0]), np.array([0.0, 5.0])  # magnitudes must not weigh the mean
    m = mean_normalized([a, b])
    assert np.linalg.norm(m) == pytest.approx(1.0, abs=1e-6)
    assert m[0] == pytest.approx(m[1])


def test_mean_normalized_single_shot_equals_normalized_vector() -> None:
    v = np.array([2.0, 0.0, 0.0])
    assert np.allclose(mean_normalized([v]), [1.0, 0.0, 0.0])


def test_mean_normalized_rejects_empty_and_opposite_vectors() -> None:
    with pytest.raises(ValueError):
        mean_normalized([])
    with pytest.raises(ValueError):  # mean is the zero vector
        mean_normalized([np.array([1.0, 0.0]), np.array([-1.0, 0.0])])


def test_cosine_similarity_is_dot_of_normalized_vectors() -> None:
    assert cosine_similarity(np.array([1.0, 0.0]), np.array([10.0, 0.0])) == pytest.approx(1.0)
    assert cosine_similarity(np.array([1.0, 0.0]), np.array([0.0, 2.0])) == pytest.approx(0.0)
    assert cosine_similarity(np.array([1.0, 0.0]), np.array([-3.0, 0.0])) == pytest.approx(-1.0)


def test_similarities_scores_every_gallery_row() -> None:
    gallery = np.array([[1.0, 0.0], [0.0, 1.0], [0.6, 0.8]], dtype=np.float32)
    scores = similarities(gallery, np.array([1.0, 0.0]))
    assert scores.shape == (3,)
    assert scores == pytest.approx([1.0, 0.0, 0.6])


def test_similarities_empty_gallery_gives_empty_scores() -> None:
    assert similarities(np.empty((0, 2), dtype=np.float32), np.array([1.0, 0.0])).shape == (0,)
