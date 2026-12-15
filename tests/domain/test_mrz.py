from datetime import date

import pytest

from app.domain.errors import InvalidMrz
from app.domain.mrz import check_digit, parse_td3

TODAY = date(2026, 12, 15)
# ICAO 9303 part 4 specimen.
L1 = "P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<"
L2 = "L898902C36UTO7408122F1204159ZE184226B<<<<<10"


def test_check_digit_specimen() -> None:
    assert check_digit("L898902C3") == 6
    assert check_digit("740812") == 2
    assert check_digit("120415") == 9


def test_parse_specimen() -> None:
    r = parse_td3((L1, L2), today=TODAY)
    assert r.valid
    assert (r.surname, r.given_names) == ("ERIKSSON", "ANNA MARIA")
    assert (r.document_number, r.nationality, r.issuer, r.sex) == ("L898902C3", "UTO", "UTO", "F")
    assert r.birth_date == date(1974, 8, 12)
    assert r.expiry_date == date(2012, 4, 15)


def test_ocr_confusions_in_numeric_fields_are_repaired() -> None:
    noisy = L2[:13] + "7408I2" + L2[19:21] + "I2O4I59" + L2[28:]  # I for 1, O for 0 in dates
    assert parse_td3((L1, noisy), today=TODAY).valid


def test_wrong_check_digit_is_reported_not_trusted() -> None:
    bad = L2[:9] + "7" + L2[10:]
    r = parse_td3((L1, bad), today=TODAY)
    assert not r.valid
    assert r.checks["document_number"] is False


def test_trailing_fillers_dropped_by_ocr_are_restored() -> None:
    assert parse_td3((L1.rstrip("<"), L2), today=TODAY).surname == "ERIKSSON"


@pytest.mark.parametrize("l2", [L2[:-1], L2 + "<"])
def test_wrong_length_rejected(l2: str) -> None:
    with pytest.raises(InvalidMrz):
        parse_td3((L1, l2), today=TODAY)


def _idn_line2(number: str = "X000000<<") -> str:
    """Passport line 2 with an empty personal number and correct check digits (synthetic)."""
    birth, expiry = "450817", "260126"
    head = f"{number}{check_digit(number)}IDN{birth}{check_digit(birth)}M{expiry}{check_digit(expiry)}"
    personal = "<" * 14
    composite = head[:10] + head[13:20] + head[21:] + personal + "0"
    return head + personal + "0" + str(check_digit(composite))


@pytest.mark.parametrize("fillers", [11, 13, 14, 15, 17])
def test_miscounted_filler_run_in_empty_personal_number_is_normalized(fillers: int) -> None:
    good = _idn_line2()
    assert parse_td3((L1, good), today=TODAY).valid
    skewed = good[:28] + "<" * fillers + good[-2:]
    r = parse_td3((L1, skewed), today=TODAY)
    assert r.valid and r.document_number == "X000000"


def test_filler_normalization_never_touches_a_filled_personal_number() -> None:
    with pytest.raises(InvalidMrz):
        parse_td3((L1, L2[:35] + "<" + L2[35:]), today=TODAY)


def test_not_a_passport_rejected() -> None:
    with pytest.raises(InvalidMrz):
        parse_td3(("I" + L1[1:], L2), today=TODAY)
