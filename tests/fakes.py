"""Hand-written fakes of the application ports."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from app.domain.cv import Cv
from app.domain.embedding import l2_normalize
from app.domain.errors import IdentityAlreadyExists
from app.domain.id_card import TextLine
from app.domain.models import (
    BBox,
    DetectedFace,
    Identity,
    LivenessResult,
    LivenessStatus,
    Pose,
    Vector,
)


class FakeTextReader:
    def __init__(self, lines: list[TextLine]) -> None:
        self._lines = lines

    def read(self, image: NDArray[np.uint8]) -> list[TextLine]:
        return self._lines


class FakeCvExtractor:
    """Returns a fixed `Cv` and remembers the text it was given."""

    def __init__(self, cv: Cv) -> None:
        self.cv = cv
        self.seen: list[str] = []

    async def extract(self, text: str) -> Cv:
        self.seen.append(text)
        return self.cv


FRONTAL = Pose(0, 0, 0)
LANDMARKS = np.zeros((5, 2), dtype=np.float32)


def make_face(size: float = 200, score: float = 0.95, x: float = 50, pose: Pose | None = FRONTAL) -> DetectedFace:
    return DetectedFace(BBox(x, 50, x + size, 50 + size), score, LANDMARKS, pose)


def sharp_image(seed: int = 0, shape: tuple[int, int] = (400, 400)) -> NDArray[np.uint8]:
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=(*shape, 3), dtype=np.uint8)


class FakeDetector:
    """Returns the next scripted face list per call; repeats the last one when exhausted."""

    def __init__(self, script: Sequence[Sequence[DetectedFace]]) -> None:
        self._script = [list(s) for s in script]
        self.calls = 0

    def detect(self, image: NDArray[np.uint8]) -> list[DetectedFace]:
        out = self._script[min(self.calls, len(self._script) - 1)]
        self.calls += 1
        return list(out)


class FakeEmbedder:
    def __init__(self, vectors: Sequence[Sequence[float]]) -> None:
        self._vectors = [np.asarray(v, dtype=np.float32) for v in vectors]
        self.calls = 0

    def embed(self, image: NDArray[np.uint8], face: DetectedFace) -> Vector:
        v = self._vectors[self.calls % len(self._vectors)]
        self.calls += 1
        return v


class FakeLiveness:
    def __init__(self, status: LivenessStatus = LivenessStatus.REAL, score: float = 0.99) -> None:
        self._result = LivenessResult(status, score)
        self.calls = 0

    def check(self, image: NDArray[np.uint8], face: DetectedFace) -> LivenessResult:
        self.calls += 1
        return self._result


class InMemoryRepo:
    def __init__(self) -> None:
        self.items: dict[str, Identity] = {}

    def get(self, identity_id: str) -> Identity | None:
        return self.items.get(identity_id)

    def add(self, identity: Identity) -> None:
        if identity.identity_id in self.items:
            raise IdentityAlreadyExists(identity.identity_id)
        self.items[identity.identity_id] = identity

    def delete(self, identity_id: str) -> bool:
        return self.items.pop(identity_id, None) is not None

    def snapshot(self) -> tuple[list[str], NDArray[np.float32]]:
        ids = list(self.items)
        if not ids:
            return [], np.empty((0, 0), dtype=np.float32)
        return ids, np.stack([self.items[i].embedding for i in ids])

    def seed(self, identity_id: str, vector: Sequence[float], shots: int = 1) -> None:
        self.items[identity_id] = Identity(identity_id, l2_normalize(np.asarray(vector)), shots)
