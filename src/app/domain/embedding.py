"""Embedding math: L2 normalization, multi-shot averaging, cosine similarity."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from app.domain.models import Vector

_EPS = 1e-12


def l2_normalize(vector: NDArray[np.floating]) -> Vector:
    """Return `vector / ||vector||` as float32. Zero or non-finite input is a model error."""
    v = np.asarray(vector, dtype=np.float64)
    norm = float(np.linalg.norm(v))
    if not np.isfinite(norm) or norm < _EPS:
        raise ValueError("cannot normalize a zero or non-finite embedding")
    return (v / norm).astype(np.float32)


def mean_normalized(embeddings: Sequence[NDArray[np.floating]]) -> Vector:
    """Average of L2-normalized embeddings, re-normalized.

    Each shot is normalized first so magnitude does not weigh the mean.
    """
    if not embeddings:
        raise ValueError("need at least one embedding")
    return l2_normalize(np.mean([l2_normalize(e) for e in embeddings], axis=0))


def cosine_similarity(a: NDArray[np.floating], b: NDArray[np.floating]) -> float:
    """Dot product of the normalized vectors."""
    return float(np.dot(l2_normalize(a), l2_normalize(b)))


def similarities(gallery: NDArray[np.floating], probe: NDArray[np.floating]) -> NDArray[np.float32]:
    """Cosine similarity of `probe` against each row of an already-normalized `gallery`."""
    if gallery.shape[0] == 0:
        return np.empty((0,), dtype=np.float32)
    return (gallery.astype(np.float32, copy=False) @ l2_normalize(probe)).astype(np.float32)
