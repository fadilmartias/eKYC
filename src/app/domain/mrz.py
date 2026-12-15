"""ICAO 9303 TD3 machine-readable zone (passport) parser. No OCR, no framework imports.

Accuracy comes from the check digits: every numeric field is verified, and the
OCR-typical O/0, I/1, B/8, S/5, Z/2 confusions are repaired per field type before
verifying. A wrong shape raises `InvalidMrz`; a failed check digit is reported in
`MrzResult.checks` so the caller can decide (never silently trusted).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.domain.errors import InvalidMrz

_LINE_LEN = 44
_WEIGHTS = (7, 3, 1)
_TO_DIGIT = str.maketrans("OQDILBSZG", "000118526")
_TO_ALPHA = str.maketrans("01825", "OIBZS")


def check_digit(field: str) -> int:
    """ICAO 9303 check digit: weights 7,3,1; digits as-is, A-Z = 10-35, `<` = 0."""
    total = 0
    for i, ch in enumerate(field):
        if ch.isdigit():
            value = int(ch)
        elif "A" <= ch <= "Z":
            value = ord(ch) - ord("A") + 10
        elif ch == "<":
            value = 0
        else:
            raise InvalidMrz(f"illegal MRZ character {ch!r}")
        total += value * _WEIGHTS[i % 3]
    return total % 10


@dataclass(frozen=True, slots=True)
class MrzResult:
    document_type: str
    issuer: str
    surname: str
    given_names: str
    document_number: str
    nationality: str
    birth_date: date | None
    sex: str | None  # "M", "F", or None when unspecified
    expiry_date: date | None
    personal_number: str
    checks: dict[str, bool]  # document_number, birth_date, expiry_date, personal_number, composite

    @property
    def valid(self) -> bool:
        return all(self.checks.values())


def _clean(line: str) -> str:
    return "".join(line.upper().replace("«", "<").split())


def _numeric(s: str) -> str:
    return s.translate(_TO_DIGIT)


def _alpha(s: str) -> str:
    return s.translate(_TO_ALPHA)


def _parse_date(yymmdd: str, *, birth: bool, today: date) -> date | None:
    if len(yymmdd) != 6 or not yymmdd.isdigit():
        return None
    yy, mm, dd = int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:])
    # A birth date cannot be in the future; an expiry date is read as 20yy (passports last <=10y).
    year = (1900 if yy > today.year % 100 else 2000) + yy if birth else 2000 + yy
    try:
        return date(year, mm, dd)
    except ValueError:
        return None


def _split_names(field: str) -> tuple[str, str]:
    primary, _, secondary = field.strip("<").partition("<<")
    return primary.replace("<", " ").strip(), secondary.replace("<", " ").strip()


def parse_td3(lines: tuple[str, str], *, today: date | None = None) -> MrzResult:
    """Parse the two 44-character lines of a passport MRZ."""
    today = today or date.today()
    line1, line2 = _clean(lines[0]), _clean(lines[1])
    # OCR miscounts runs of `<`. Normalize only where the run is pure filler: the tail of line 1 and the
    # empty personal-number block of line 2. The composite check digit still guards the result.
    line1 = line1.rstrip("<").ljust(_LINE_LEN, "<")
    if len(line2) != _LINE_LEN and len(line2) >= 30 and set(line2[28:-2]) <= {"<"}:
        line2 = line2[:28] + "<" * 14 + line2[-2:]
    if len(line1) != _LINE_LEN or len(line2) != _LINE_LEN:
        raise InvalidMrz(f"TD3 lines must be {_LINE_LEN} characters, got {len(line1)} and {len(line2)}")
    if line1[0] != "P":
        raise InvalidMrz("not a passport MRZ (line 1 must start with P)")

    number, number_cd = line2[0:9], _numeric(line2[9])
    nationality = _alpha(line2[10:13])
    birth, birth_cd = _numeric(line2[13:19]), _numeric(line2[19])
    sex = {"M": "M", "F": "F"}.get(line2[20])
    expiry, expiry_cd = _numeric(line2[21:27]), _numeric(line2[27])
    personal, personal_cd = line2[28:42], _numeric(line2[42])
    composite_cd = _numeric(line2[43])

    def ok(field: str, digit: str) -> bool:
        return digit.isdigit() and check_digit(field) == int(digit)

    composite = line2[0:10] + line2[13:20] + line2[21:43]
    # Re-assemble with the repaired digits so a single OCR slip does not fail the composite.
    repaired = number + number_cd + birth + birth_cd + expiry + expiry_cd + personal + personal_cd
    checks = {
        "document_number": ok(number, number_cd),
        "birth_date": ok(birth, birth_cd),
        "expiry_date": ok(expiry, expiry_cd),
        "personal_number": ok(personal, personal_cd) or (set(personal) == {"<"} and personal_cd in ("0", "<")),
        "composite": ok(repaired, composite_cd) or ok(composite, composite_cd),
    }
    surname, given = _split_names(line1[5:])
    return MrzResult(
        document_type=line1[0:2].strip("<"),
        issuer=_alpha(line1[2:5]),
        surname=surname,
        given_names=given,
        document_number=number.strip("<"),
        nationality=nationality,
        birth_date=_parse_date(birth, birth=True, today=today),
        sex=sex,
        expiry_date=_parse_date(expiry, birth=False, today=today),
        personal_number=personal.strip("<"),
        checks=checks,
    )
