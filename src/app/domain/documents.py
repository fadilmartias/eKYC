"""Indonesian identity-document value objects. No OCR, no framework imports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

# Province codes (first two NIK digits). Reference data: update when new provinces are created.
PROVINCE_CODES = frozenset(
    {11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 31, 32, 33, 34, 35, 36, 51, 52, 53, 61, 62, 63, 64, 65}
    | {71, 72, 73, 74, 75, 76, 81, 82, 91, 92, 93, 94, 95, 96}
)

_OCR_TO_DIGIT = str.maketrans("OQDILBSZG", "000118526")


@dataclass(frozen=True, slots=True)
class Nik:
    """A structurally valid NIK (16 digits: province, regency, district, ddmmyy [+40 days if female], serial)."""

    value: str
    birth_date: date
    sex: str  # "M" | "F"

    @property
    def province_code(self) -> int:
        return int(self.value[:2])


def parse_nik(raw: str, *, today: date | None = None) -> Nik | None:
    """Structural validation. Returns None when `raw` cannot be a NIK; OCR digit confusions are repaired first.

    A NIK carries no check digit, so this proves plausibility, not authenticity.
    """
    today = today or date.today()
    digits = "".join(raw.upper().split()).translate(_OCR_TO_DIGIT)
    if len(digits) != 16 or not digits.isdigit():
        return None
    if int(digits[:2]) not in PROVINCE_CODES or digits[2:6] == "0000" or digits[12:] == "0000":
        return None
    day, month, yy = int(digits[6:8]), int(digits[8:10]), int(digits[10:12])
    sex = "M"
    if day > 40:
        day, sex = day - 40, "F"
    year = (1900 if yy > today.year % 100 else 2000) + yy
    try:
        birth = date(year, month, day)
    except ValueError:
        return None
    return Nik(digits, birth, sex)
