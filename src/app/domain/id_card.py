"""KTP and SIM text -> typed fields. Takes OCR lines with their boxes; no OCR, no framework imports.

Label text is matched loosely (OCR garbles small bilingual labels) and values are found by position:
KTP prints `label : value` on one row, SIM prints the value in the column under its label. The NIK is
verified structurally and cross-checked against the printed birth date and sex.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from app.domain.documents import parse_nik
from app.domain.errors import UnrecognizedDocument

type CardKind = Literal["KTP", "SIM"]


@dataclass(frozen=True, slots=True)
class TextLine:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    confidence: float = 1.0

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass(frozen=True, slots=True)
class CardResult:
    kind: CardKind
    license_class: str | None = None  # SIM only: A, C, B1, ...
    nik: str | None = None  # structurally valid 16 digits (the SIM number is the NIK)
    name: str | None = None
    place_of_birth: str | None = None
    birth_date: date | None = None
    sex: Literal["M", "F"] | None = None
    blood_type: str | None = None
    address: str | None = None  # SIM: street, district, city joined
    rt_rw: str | None = None
    village: str | None = None
    district: str | None = None
    religion: str | None = None
    marital_status: str | None = None
    occupation: str | None = None
    nationality: str | None = None
    issuer: str | None = None
    valid_until: date | None = None
    lifetime: bool = False  # KTP "SEUMUR HIDUP"
    warnings: tuple[str, ...] = field(default=())


# (field key, regex on the label's letters only, lowercased). Order matters: `jenis` before `kel`.
_LABELS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (key, re.compile(pattern))
    for key, pattern in (
        ("name", r"^nama"),
        ("birth", r"^tempat|lahir"),
        ("sex", r"^jenis|sex$"),
        ("blood", r"^gol|blood"),
        ("address", r"alamat|address"),
        ("rt_rw", r"^rtrw"),
        ("village", r"^keldesa"),
        ("district", r"^kecamatan"),
        ("religion", r"^agama"),
        ("marital_status", r"^status"),
        ("occupation", r"^pekerjaan|occupation"),
        ("nationality", r"^kewarga"),
        ("validity", r"^berlaku"),
        ("issuer", r"^diter|issued"),
    )
)
_DATE = re.compile(r"(\d{2})[-/.](\d{2})[-/.](\d{4})")
_BIRTH = re.compile(rf"^(.*?)[,\s]*{_DATE.pattern}$")
_CLASS = re.compile(r"^(A|B1|B2|B|C1|C2|C|D1|D)$")
_BLOOD = re.compile(r"^(AB|A|B|O)[+-]?$")

# Closed vocabularies: the KTP font is so tight that OCR often drops the spaces ("BELUMKAWIN").
_KNOWN = (
    "ISLAM",
    "KRISTEN",
    "KATOLIK",
    "HINDU",
    "BUDDHA",
    "KONGHUCU",
    "BELUM KAWIN",
    "KAWIN",
    "CERAI HIDUP",
    "CERAI MATI",
    "WNI",
    "WNA",
    "BELUM/TIDAK BEKERJA",
    "PELAJAR/MAHASISWA",
    "PEGAWAI NEGERI SIPIL",
    "KARYAWAN SWASTA",
    "WIRASWASTA",
    "MENGURUS RUMAH TANGGA",
)


def _letters(text: str) -> str:
    return re.sub(r"[^A-Za-z]", "", text)


_CANON = {_letters(v): v for v in _KNOWN}


def _label_key(line: TextLine) -> str | None:
    """Labels are mixed case, values are upper case: that alone keeps a name like 'NAMA' from being a label."""
    head = line.text.split(":")[0]
    letters = _letters(head).lower()
    if not any(c.islower() for c in head) and letters != "rtrw":  # "RT/RW" is the one upper-case label
        return None
    return next((key for key, pattern in _LABELS if pattern.search(letters)), None)


def _clean(value: str) -> str:
    return value.strip(" :.\t")


def _canon(value: str | None) -> str | None:
    return value if value is None else _CANON.get(_letters(value), value)


def _date(text: str) -> date | None:
    m = _DATE.search(text)
    if not m:
        return None
    try:
        return date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        return None


def _find_nik(lines: list[TextLine]) -> tuple[str | None, TextLine | None]:
    for line in sorted(lines, key=lambda ln: (ln.cy, ln.x0)):
        compact = re.sub(r"[^0-9A-Za-z]", "", line.text)
        if compact.upper().startswith("NIK"):
            compact = compact[3:]
        if sum(c.isdigit() for c in compact) >= 10 and (nik := parse_nik(compact)):
            return nik.value, line
    return None, None


def _kind(lines: list[TextLine]) -> CardKind:
    squashed = _letters(" ".join(ln.text for ln in lines)).upper()
    if "MENGEMUDI" in squashed or "DRIVINGLICENSE" in squashed:
        return "SIM"
    if "PROVINSI" in squashed or "KEWARGANEGARAAN" in squashed or any(_letters(ln.text) == "NIK" for ln in lines):
        return "KTP"
    raise UnrecognizedDocument("neither KTP nor SIM markers found")


def _values_ktp(label: TextLine, lines: list[TextLine]) -> list[str]:
    """Text after the colon on the label line, else the nearest non-label line to its right on the same row."""
    _, colon, tail = label.text.partition(":")
    if colon and _clean(tail):
        return [_clean(tail)]
    row = [
        ln
        for ln in lines
        if ln is not label
        and ln.x0 >= label.x1 - 10
        and abs(ln.cy - label.cy) < 0.4 * (label.y1 - label.y0)
        and _label_key(ln) is None
    ]
    row.sort(key=lambda ln: ln.x0)
    return [_clean(row[0].text)] if row else []


def _values_sim(label: TextLine, lines: list[TextLine], column_tol: float) -> list[str]:
    """Lines under the label, in the same column, up to the next label."""
    out: list[str] = []
    for ln in sorted(lines, key=lambda ln: ln.cy):
        if ln.cy <= label.cy or abs(ln.x0 - label.x0) > column_tol:
            continue
        if _label_key(ln):
            break
        out.append(_clean(ln.text))
    return out


def _sex(text: str | None) -> Literal["M", "F"] | None:
    letters = _letters(text or "").upper()
    if letters in ("LAKILAKI", "PRIA"):
        return "M"
    return "F" if letters in ("PEREMPUAN", "WANITA") else None


def parse_card(lines: list[TextLine]) -> CardResult:
    """Raises `UnrecognizedDocument` when the lines show neither a KTP nor a SIM."""
    kind = _kind(lines)
    nik, nik_line = _find_nik(lines)
    page_w = max((ln.x1 for ln in lines), default=0.0)

    license_class = None
    if kind == "SIM" and nik_line:
        # The class letter sits above the number; a blood-type letter sits below it.
        license_class = next(
            (ln.text.strip().upper() for ln in lines if ln.y0 < nik_line.y0 and _CLASS.match(ln.text.strip().upper())),
            None,
        )

    raw: dict[str, list[str]] = {}
    for label in lines:
        key = _label_key(label)
        if key and key not in raw:
            raw[key] = _values_ktp(label, lines) if kind == "KTP" else _values_sim(label, lines, 0.04 * page_w)

    def one(key: str) -> str | None:
        return next((v for v in raw.get(key, []) if v), None)

    place, birth_date = None, None
    if birth := one("birth"):
        m = _BIRTH.match(birth)
        place = _clean(m[1] if m else birth) or None
        birth_date = _date(birth) if m else None

    blood = (one("blood") or "").upper().replace("0", "O").replace(" ", "")
    validity = one("validity") or ""
    valid_until = _date(validity)
    if kind == "SIM":  # a lone date printed apart from any label
        valid_until = next((_date(ln.text) for ln in lines if _DATE.fullmatch(ln.text.strip())), None)
    sex = _sex(one("sex"))

    warnings: list[str] = []
    parsed = parse_nik(nik) if nik else None
    if parsed is None:
        warnings.append("nik_not_found")
    else:
        if birth_date and parsed.birth_date != birth_date:
            warnings.append("nik_birth_date_mismatch")
        if sex and parsed.sex != sex:
            warnings.append("nik_sex_mismatch")
    if one("name") is None:
        warnings.append("name_not_found")

    return CardResult(
        kind=kind,
        license_class=license_class,
        nik=nik,
        name=one("name"),
        place_of_birth=place,
        birth_date=birth_date,
        sex=sex,
        blood_type=blood if _BLOOD.match(blood) else None,
        address=", ".join(v for v in raw.get("address", []) if v) or None,
        rt_rw=one("rt_rw"),
        village=one("village"),
        district=one("district"),
        religion=_canon(one("religion")),
        marital_status=_canon(one("marital_status")),
        occupation=_canon(one("occupation")),
        nationality=_canon(one("nationality")),
        issuer=one("issuer"),
        valid_until=valid_until,
        lifetime="SEUMURHIDUP" in _letters(validity).upper(),
        warnings=tuple(warnings),
    )
