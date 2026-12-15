from datetime import date

import pytest

from app.domain.documents import parse_nik

TODAY = date(2026, 12, 15)


def test_male_nik() -> None:
    nik = parse_nik("3201011505900001", today=TODAY)  # synthetic
    assert nik is not None
    assert (nik.sex, nik.birth_date, nik.province_code) == ("M", date(1990, 5, 15), 32)


def test_female_day_offset() -> None:
    nik = parse_nik("3201015505900001", today=TODAY)
    assert nik is not None
    assert (nik.sex, nik.birth_date) == ("F", date(1990, 5, 15))


def test_ocr_confusions_repaired_and_spaces_ignored() -> None:
    nik = parse_nik("32O1 0115 O590 000I", today=TODAY)
    assert nik is not None and nik.value == "3201011505900001"


def test_two_digit_year_never_in_future() -> None:
    nik = parse_nik("3201011505990001", today=TODAY)
    assert nik is not None and nik.birth_date.year == 1999


@pytest.mark.parametrize(
    "raw",
    ["320101150590000", "32010115059000012", "9901011505900001", "3201013102900001", "3201011505900000", ""],
)
def test_invalid_niks(raw: str) -> None:
    assert parse_nik(raw, today=TODAY) is None
