"""Upload-safe image decoding: real content check, format allowlist, size and pixel caps."""

from __future__ import annotations

import io

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image, UnidentifiedImageError

from app.domain.errors import InvalidImage, PayloadTooLarge

ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})  # no SVG, no GIF


def decode_image(data: bytes, *, max_bytes: int, max_pixels: int) -> NDArray[np.uint8]:
    """Decode bytes to a BGR uint8 array. The header is read first, so a bomb is refused before decoding."""
    if len(data) > max_bytes:
        raise PayloadTooLarge(f"image larger than {max_bytes} bytes")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt, (width, height) = probe.format, probe.size
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as err:
        raise InvalidImage("not a decodable image") from err
    if fmt not in ALLOWED_FORMATS:
        raise InvalidImage(f"unsupported image format: {fmt}")
    if width * height > max_pixels:
        raise InvalidImage(f"image has more than {max_pixels} pixels")
    decoded = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if decoded is None:
        raise InvalidImage("image could not be decoded")
    return np.asarray(decoded, dtype=np.uint8)
