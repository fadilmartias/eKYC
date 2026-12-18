"""Ports consumed by the application layer. Infrastructure implements them."""

from __future__ import annotations

from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from app.domain.cv import Cv
from app.domain.id_card import TextLine
from app.domain.models import DetectedFace, Identity, LivenessResult, Vector

Image = NDArray[np.uint8]  # BGR, HxWx3


class FaceDetector(Protocol):
    def detect(self, image: Image) -> list[DetectedFace]:
        """All faces in the image, with landmarks and pose when the model provides them."""
        ...


class FaceEmbedder(Protocol):
    def embed(self, image: Image, face: DetectedFace) -> Vector:
        """Raw (not necessarily normalized) embedding of one detected face."""
        ...


class LivenessChecker(Protocol):
    """Swap implementations (model, rules) here without touching matching code."""

    def check(self, image: Image, face: DetectedFace) -> LivenessResult: ...


class TextReader(Protocol):
    def read(self, image: Image) -> list[TextLine]:
        """Every text line found in the image, with its box."""
        ...


class CvExtractor(Protocol):
    async def extract(self, text: str) -> Cv:
        """Structured fields from the plain text of a CV. Raises `ExtractionFailed`."""
        ...


class EmbeddingRepository(Protocol):
    """Identity store. A pgvector adapter implements the same four methods."""

    def get(self, identity_id: str) -> Identity | None: ...

    def add(self, identity: Identity) -> None:
        """Raises `IdentityAlreadyExists` atomically on duplicate id."""
        ...

    def delete(self, identity_id: str) -> bool: ...

    def snapshot(self) -> tuple[list[str], NDArray[np.float32]]:
        """Ids and the matching matrix of L2-normalized embeddings (rows align with ids)."""
        ...
