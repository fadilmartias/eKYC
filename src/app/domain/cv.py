"""CV fields as the extractor returns them, plus the deterministic clean-up applied to the model's output.

The model reads the CV; this module only fixes what code can fix reliably: phone format and social handles.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from app.domain.business_card import normalize_phone

SOCIAL_PLATFORMS = ("github", "instagram", "facebook", "x", "tiktok", "linkedin")
_PLATFORM_ALIASES = {"twitter": "x", "fb": "facebook", "ig": "instagram"}


@dataclass(frozen=True, slots=True)
class Skills:
    hard_skills: tuple[str, ...] = ()
    soft_skills: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Experience:
    company: str | None = None
    title: str | None = None
    start_date: str | None = None  # YYYY-MM, or YYYY when the CV gives no month
    end_date: str | None = None  # empty while currently working
    currently_working: bool = False
    description: str | None = None


@dataclass(frozen=True, slots=True)
class Education:
    institution: str | None = None
    major: str | None = None  # field of study
    degree: str | None = None  # B.Eng, S1, M.Sc, SMA, ...
    gpa: float | None = None
    gpa_scale: float | None = None  # 4.0 when the CV prints "3.85/4.00"
    honor: str | None = None  # Cum Laude, ...
    start_date: str | None = None
    end_date: str | None = None


@dataclass(frozen=True, slots=True)
class Cv:
    full_name: str | None = None
    title: str | None = None  # the headline under the name
    email: str | None = None
    phone: str | None = None  # digits with country code, no "+": 628123456789
    location: str | None = None
    summary: str | None = None
    social_media: dict[str, str] = field(default_factory=dict)  # platform -> username
    websites: tuple[str, ...] = ()
    skills: Skills = Skills()
    experience: tuple[Experience, ...] = ()
    education: tuple[Education, ...] = ()
    languages: tuple[str, ...] = ()
    certifications: tuple[str, ...] = ()


def _handle(raw: str) -> str:
    """`https://github.com/lala/` or `@lala` -> `lala`."""
    return raw.strip().rstrip("/").rsplit("/", 1)[-1].lstrip("@")


def clean_cv(cv: Cv) -> Cv:
    phone = normalize_phone(cv.phone) if cv.phone else None
    social: dict[str, str] = {}
    for platform, value in cv.social_media.items():
        key = platform.strip().lower()
        key = _PLATFORM_ALIASES.get(key, key)
        handle = _handle(value)
        if key in SOCIAL_PLATFORMS and re.fullmatch(r"[\w.-]+", handle):
            social.setdefault(key, handle)
    return replace(cv, phone=phone.removeprefix("+") if phone else None, social_media=social)
