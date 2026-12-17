"""Free-form business card: OCR lines -> name, title, company, contacts, address. No OCR, no framework imports.

Layouts vary, so this is heuristics, not a fixed template. Emails, phones and websites are matched by pattern
(reliable). Address is the block of lines with street/area keywords. Name is the largest-type line that looks like
a person's name. What nothing claims is returned in `other` instead of being dropped or guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.domain.id_card import TextLine

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<![\w@])\+?\d[\d\s().-]{6,}\d(?![\w@])")
_SITE = re.compile(
    r"(?i)(?:https?://|www\.)[^\s,;]+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|id|co\.id|net|org|io|co|app|dev)\b(?:/[^\s,;]*)?"
)
_FAX = re.compile(r"(?i)^\s*(?:fax|f)\b\s*[:.]")
_ADDRESS = re.compile(
    r"(?i)(?<![A-Za-z])(?:jl|ji|jln|jalan|no|rt|rw|kec|kel|kab|kota|kabupaten|ruko|gedung|lantai|lt|blok|"
    r"komplek|kompleks|street|st|road|rd|floor|avenue|ave|suite|building|tower|plaza)(?![A-Za-z])"
)
_POSTAL = re.compile(r"(?<!\d)\d{5}(?!\d)")
_COMPANY = re.compile(r"^(?:PT|CV|UD|PD|Yayasan)\b|(?i:\b(?:tbk|inc|ltd|llc|corp|corporation|gmbh|pte|sdn|bhd)\b)")
_TITLES = frozenset(
    "ceo cto cfo coo cmo cio chief director direktur manager manajer founder co-founder cofounder owner head "
    "president vice executive officer komisaris supervisor lead senior junior kepala sales marketing engineer "
    "consultant specialist analyst coordinator koordinator associate partner principal staff".split()
)
_NAME_TOKEN = re.compile(r"^[A-Za-z][A-Za-z.'-]*$")


@dataclass(frozen=True, slots=True)
class BusinessCard:
    name: str | None = None
    title: str | None = None
    company: str | None = None
    brand: str | None = None  # text above the name that is not a name (usually the logo wording)
    phones: tuple[str, ...] = ()
    emails: tuple[str, ...] = ()
    websites: tuple[str, ...] = ()
    address: str | None = None
    other: tuple[str, ...] = ()  # lines nothing claimed, in reading order
    warnings: tuple[str, ...] = ()


def normalize_phone(raw: str) -> str | None:
    """+62... form, or None when the digit count cannot be a phone number.

    ponytail: a number without a country code is taken as Indonesian. Add a default-country setting if needed.
    """
    digits = re.sub(r"\D", "", raw)
    if not 8 <= len(digits) <= 15:
        return None
    if raw.strip().startswith("+") or digits.startswith("62"):
        return "+" + digits
    return "+62" + digits[1:] if digits.startswith("0") else "+" + digits


def _clean_line(text: str) -> str:
    text = re.sub(r"\s*@\s*", "@", text)
    return re.sub(r"\bJI(?=[.\s])", "Jl", text).strip()


def _is_title(text: str) -> bool:
    words = re.findall(r"[A-Za-z][A-Za-z-]*", text.lower())
    return 0 < len(words) <= 6 and any(w in _TITLES for w in words)


def _is_name(text: str) -> bool:
    tokens = text.split()
    return 2 <= len(tokens) <= 4 and all(_NAME_TOKEN.match(t) for t in tokens)


def parse_business_card(lines: list[TextLine]) -> BusinessCard:
    ordered = sorted(lines, key=lambda ln: (ln.cy, ln.x0))
    texts = [_clean_line(ln.text) for ln in ordered]

    emails: list[str] = []
    phones: list[str] = []
    sites: list[str] = []
    contact: set[int] = set()  # lines whose whole content is contact data
    for i, text in enumerate(texts):
        found_email = _EMAIL.findall(text)
        rest = _EMAIL.sub(" ", text)
        found_site = _SITE.findall(rest)
        rest = _SITE.sub(" ", rest)
        found_phone = [] if _FAX.match(text) else [n for m in _PHONE.findall(rest) if (n := normalize_phone(m))]
        if found_email or found_site or found_phone or _FAX.match(text):
            contact.add(i)
        emails += found_email
        sites += found_site
        phones += found_phone

    address_at = [i for i, t in enumerate(texts) if i not in contact and _ADDRESS.search(t)]
    address_range: range = range(0)
    if address_at:
        lo, hi = address_at[0], address_at[-1]
        if hi + 1 < len(texts) and hi + 1 not in contact and _POSTAL.search(texts[hi + 1]):
            hi += 1  # the last line often holds only "City 12345" or the postal code
        address_range = range(lo, hi + 1)
    claimed = contact | set(address_range)

    company = next((texts[i] for i in range(len(texts)) if i not in claimed and _COMPANY.search(texts[i])), None)
    title_ix = [i for i in range(len(texts)) if i not in claimed and texts[i] != company and _is_title(texts[i])]
    claimed |= set(title_ix) | {i for i, t in enumerate(texts) if t == company}

    local = emails[0].split("@")[0].lower() if emails else ""

    def score(i: int) -> float:
        height = ordered[i].y1 - ordered[i].y0
        return height * (1.5 if any(len(t) > 2 and t.lower().strip(".") in local for t in texts[i].split()) else 1.0)

    name_ix = max(
        (i for i in range(len(texts)) if i not in claimed and _is_name(texts[i])),
        key=lambda i: (score(i), -i),
        default=None,
    )
    if name_ix is not None:
        claimed.add(name_ix)

    leftover = [i for i in range(len(texts)) if i not in claimed]
    brand_ix = next((i for i in leftover if name_ix is not None and i < name_ix), None)
    other = tuple(texts[i] for i in leftover if i != brand_ix)

    warnings = tuple(
        w
        for w, missing in (
            ("name_not_found", name_ix is None),
            ("phone_not_found", not phones),
            ("email_not_found", not emails),
        )
        if missing
    )
    return BusinessCard(
        name=texts[name_ix] if name_ix is not None else None,
        title=" ".join(texts[i] for i in title_ix) or None,
        company=company,
        brand=texts[brand_ix] if brand_ix is not None else None,
        phones=tuple(dict.fromkeys(phones)),
        emails=tuple(dict.fromkeys(emails)),
        websites=tuple(dict.fromkeys(sites)),
        address=" ".join(texts[i] for i in address_range) or None,
        other=other,
        warnings=warnings,
    )
