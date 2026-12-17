"""Runs the real OCR on the user's own card photos in `data/` (gitignored; skipped when absent).

Asserts structure and cross-card agreement instead of hard-coding personal values.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from app.domain.business_card import parse_business_card
from app.domain.id_card import CardResult, parse_card
from app.infrastructure.rapidocr_reader import RapidOcrReader

pytestmark = pytest.mark.integration
DATA = Path(__file__).parents[2] / "data"
CARDS = {"ktp": ("KTP", None), "sim-a": ("SIM", "A"), "sim-c": ("SIM", "C")}


@pytest.fixture(scope="module")
def results() -> dict[str, CardResult]:
    reader = RapidOcrReader()
    out = {}
    for stem in CARDS:
        path = DATA / f"{stem}.jpeg"
        if not path.exists():
            pytest.skip(f"{path} not present")
        image = cv2.imread(str(path))
        assert image is not None
        out[stem] = parse_card(reader.read(np.asarray(image, dtype=np.uint8)))
    return out


@pytest.mark.parametrize("stem", list(CARDS))
def test_card_kind_class_and_clean_checks(results: dict[str, CardResult], stem: str) -> None:
    kind, license_class = CARDS[stem]
    r = results[stem]
    assert (r.kind, r.license_class) == (kind, license_class)
    assert r.nik is not None and r.name and r.birth_date and r.sex
    assert r.warnings == ()  # NIK agrees with the printed birth date and sex


def test_business_card_photo_has_the_basics() -> None:
    path = DATA / "kartu-nama.jpeg"
    if not path.exists():
        pytest.skip(f"{path} not present")
    image = cv2.imread(str(path))
    assert image is not None
    card = parse_business_card(RapidOcrReader().read(np.asarray(image, dtype=np.uint8)))
    assert card.name and card.emails and card.phones and card.company and card.address
    assert card.warnings == ()
    assert card.emails[0].split("@")[0].lower() in card.name.lower()  # no personal values hard-coded


def test_the_three_cards_agree_on_the_holder(results: dict[str, CardResult]) -> None:
    assert len({r.nik for r in results.values()}) == 1
    assert len({r.birth_date for r in results.values()}) == 1
    assert len({r.place_of_birth for r in results.values()}) == 1
    # KTP OCR may drop spaces, so compare letters only.
    assert len({"".join(c for c in (r.name or "") if c.isalpha()) for r in results.values()}) == 1
