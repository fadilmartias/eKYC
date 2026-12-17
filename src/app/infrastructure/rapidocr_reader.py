"""Pretrained PP-OCR (via RapidOCR, ONNX) behind the `TextReader` port. The models ship inside the wheel."""

from __future__ import annotations

import threading
from typing import Any

from rapidocr import RapidOCR

from app.application.ports import Image
from app.domain.id_card import TextLine


class RapidOcrReader:
    def __init__(self) -> None:
        self._engine = RapidOCR()
        # ponytail: one lock serializes OCR calls; use one engine per worker if throughput matters.
        self._lock = threading.Lock()

    def read(self, image: Image) -> list[TextLine]:
        with self._lock:
            result: Any = self._engine(image)  # the stub's return union covers det/cls/rec-only modes
        if result.boxes is None or result.txts is None or result.scores is None:
            return []
        lines = []
        for box, text, score in zip(result.boxes, result.txts, result.scores, strict=True):
            xs, ys = [float(p[0]) for p in box], [float(p[1]) for p in box]
            lines.append(TextLine(text, min(xs), min(ys), max(xs), max(ys), float(score)))
        return lines
