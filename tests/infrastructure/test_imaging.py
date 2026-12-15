import io

import cv2
import numpy as np
import pytest
from PIL import Image

from app.domain.errors import InvalidImage, PayloadTooLarge
from app.infrastructure.imaging import decode_image

LIMITS = {"max_bytes": 2_000_000, "max_pixels": 1_000_000}


def _encode(fmt: str, size: tuple[int, int] = (64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(np.full((size[1], size[0], 3), 128, dtype=np.uint8)).save(buf, format=fmt)
    return buf.getvalue()


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_decodes_allowed_formats_to_bgr_uint8(fmt: str) -> None:
    img = decode_image(_encode(fmt), **LIMITS)
    assert img.dtype == np.uint8 and img.shape == (48, 64, 3)


def test_channel_order_is_bgr() -> None:
    buf = io.BytesIO()
    Image.fromarray(np.tile(np.array([255, 0, 0], dtype=np.uint8), (8, 8, 1))).save(buf, format="PNG")  # pure red
    img = decode_image(buf.getvalue(), **LIMITS)
    assert tuple(img[0, 0]) == (0, 0, 255)


def test_svg_is_rejected_whatever_the_bytes_claim() -> None:
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>'
    with pytest.raises(InvalidImage):
        decode_image(svg, **LIMITS)


def test_garbage_bytes_are_rejected() -> None:
    with pytest.raises(InvalidImage):
        decode_image(b"not an image at all", **LIMITS)


def test_empty_payload_is_rejected() -> None:
    with pytest.raises(InvalidImage):
        decode_image(b"", **LIMITS)


def test_disallowed_but_real_format_is_rejected() -> None:
    with pytest.raises(InvalidImage):
        decode_image(_encode("GIF"), **LIMITS)


def test_oversize_payload_is_rejected_before_decoding() -> None:
    with pytest.raises(PayloadTooLarge):
        decode_image(_encode("PNG"), max_bytes=10, max_pixels=1_000_000)


def test_too_many_pixels_is_rejected() -> None:
    with pytest.raises(InvalidImage):
        decode_image(_encode("PNG", (200, 200)), max_bytes=2_000_000, max_pixels=10_000)


def test_grayscale_png_is_returned_as_three_channels() -> None:
    ok, enc = cv2.imencode(".png", np.full((20, 20), 90, dtype=np.uint8))
    assert ok and decode_image(enc.tobytes(), **LIMITS).shape == (20, 20, 3)
