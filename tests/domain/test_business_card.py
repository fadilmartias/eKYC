import pytest

from app.domain.business_card import normalize_phone, parse_business_card
from app.domain.id_card import TextLine
from tests.card_lines import business_card_lines


def _lines(*rows: tuple[str, float, float]) -> list[TextLine]:
    """(text, y, height) rows at x=100, each as wide as its text."""
    return [TextLine(t, 100, y, 100 + 12 * len(t), y + h) for t, y, h in rows]


def test_portrait_card_all_fields() -> None:
    c = parse_business_card(business_card_lines())
    assert (c.name, c.title, c.company) == ("Rina Wijaya", "Marketing Manager", "PT Contoh Maju Abadi")
    assert c.phones == ("+6281255500199",) and c.emails == ("rina@contoh-maju.co.id",)  # the spaced @ is repaired
    assert c.address == (
        "Ruko Mawar No 3, Jl. Merdeka Raya No.9, RT.01, Cibubur, Kec. Ciracas, Kota Jakarta Timur, DKI Jakarta 13720"
    )
    assert c.brand == "AGRICULTURE" and c.other == () and c.warnings == ()


def test_english_card_with_two_phones_website_and_fax() -> None:
    c = parse_business_card(
        _lines(
            ("ACME Robotics Ltd", 10, 30),
            ("John Smith", 60, 40),
            ("Chief Executive Officer", 110, 20),
            ("Tel: 021 5550 1234", 150, 20),
            ("Mobile: 0812-5550-0199", 180, 20),
            ("Fax: 021 5550 9999", 210, 20),
            ("john.smith@acme.com", 240, 20),
            ("www.acme.com", 270, 20),
            ("12 Sudirman Street, Floor 8", 300, 20),
            ("Jakarta 10220", 330, 20),
        )
    )
    assert (c.name, c.title, c.company) == ("John Smith", "Chief Executive Officer", "ACME Robotics Ltd")
    assert c.phones == ("+622155501234", "+6281255500199")  # the fax number is not a phone
    assert c.emails == ("john.smith@acme.com",) and c.websites == ("www.acme.com",)
    assert c.address == "12 Sudirman Street, Floor 8 Jakarta 10220"


def test_name_follows_the_email_when_type_sizes_tie() -> None:
    c = parse_business_card(_lines(("Global Partners", 10, 30), ("Dewi Lestari", 60, 30), ("dewi@global.id", 100, 20)))
    assert c.name == "Dewi Lestari"  # "Global Partners" has the same height, only the email points at Dewi


def test_unclaimed_lines_are_kept_not_guessed() -> None:
    c = parse_business_card(_lines(("Budi Santoso", 10, 40), ("budi@x.id", 60, 20), ("Since 1998", 100, 20)))
    assert c.other == ("Since 1998",) and c.company is None


def test_missing_contacts_are_warned() -> None:
    c = parse_business_card(_lines(("Sekadar Teks", 10, 20)))
    assert set(c.warnings) == {"phone_not_found", "email_not_found"} and c.name == "Sekadar Teks"
    assert parse_business_card([]).warnings == ("name_not_found", "phone_not_found", "email_not_found")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+62 812 1270 3311", "+6281212703311"),
        ("0812-1270-3311", "+6281212703311"),
        ("(021) 5550 1234", "+622155501234"),
        ("62 812 1270 3311", "+6281212703311"),
        ("+1 (415) 555-0100", "+14155550100"),
        ("12-15", None),
    ],
)
def test_normalize_phone(raw: str, expected: str | None) -> None:
    assert normalize_phone(raw) == expected
