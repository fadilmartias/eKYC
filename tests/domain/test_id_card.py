from datetime import date

import pytest

from app.domain.errors import UnrecognizedDocument
from app.domain.id_card import TextLine, parse_card
from tests.card_lines import NIK, ktp_lines, sim_lines


def test_ktp_fields() -> None:
    r = parse_card(ktp_lines())
    assert (r.kind, r.nik, r.sex, r.blood_type) == ("KTP", NIK, "M", "O")
    assert (r.place_of_birth, r.birth_date) == ("JAKARTA", date(1990, 3, 15))
    assert (r.address, r.rt_rw, r.village, r.district) == ("JL. MERDEKA NO. 1", "001/002", "GAMBIR", "GAMBIR")
    assert (r.religion, r.nationality) == ("ISLAM", "WNI")
    assert r.marital_status == "BELUM KAWIN"  # space restored from the closed vocabulary
    assert r.occupation == "PELAJAR/MAHASISWA"
    assert r.lifetime and r.valid_until is None  # the 2020 issue date must not become an expiry
    assert r.warnings == ()


@pytest.mark.parametrize("cls", ["A", "C", "B1"])
def test_sim_fields_and_class(cls: str) -> None:
    r = parse_card(sim_lines(cls))
    assert (r.kind, r.license_class, r.nik) == ("SIM", cls, NIK)
    assert (r.name, r.sex, r.birth_date) == ("BUDI SANTOSO", "M", date(1990, 3, 15))
    assert r.blood_type == "B"  # not mistaken for the licence class
    assert r.address == "JL. MERDEKA NO. 1, GAMBIR, JAKARTA PUSAT"
    assert (r.occupation, r.issuer, r.valid_until) == ("PELAJAR/MAHASISWA", "POLRES JAKARTA PUSAT", date(2029, 12, 27))
    assert r.warnings == ()


def test_ocr_digit_slip_in_nik_is_repaired() -> None:
    assert parse_card(sim_lines(nik="3I71O11503900002")).nik == NIK


def test_printed_birth_date_that_disagrees_with_nik_is_warned() -> None:
    r = parse_card(ktp_lines(birth="JAKARTA, 16-03-1990"))
    assert r.warnings == ("nik_birth_date_mismatch",)


def test_missing_nik_is_warned_not_guessed() -> None:
    r = parse_card(sim_lines(nik="12345"))
    assert r.nik is None and "nik_not_found" in r.warnings


def test_unknown_document_is_rejected() -> None:
    with pytest.raises(UnrecognizedDocument):
        parse_card([TextLine("Invoice 42", 0, 0, 100, 20)])
