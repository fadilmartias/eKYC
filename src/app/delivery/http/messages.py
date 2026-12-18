"""Localized, user-safe texts. Clients branch on `error.type`, never on these strings."""

from __future__ import annotations

from typing import Literal

from pydantic.alias_generators import to_camel

Locale = Literal["en", "id"]

ERROR_MESSAGES: dict[str, dict[Locale, str]] = {
    "USER_NOT_LOGGED_IN": {"en": "Authentication required.", "id": "Autentikasi diperlukan."},
    "IDENTITY_NOT_FOUND": {"en": "Identity not found.", "id": "Identitas tidak ditemukan."},
    "IDENTITY_ALREADY_EXISTS": {"en": "Identity already exists.", "id": "Identitas sudah terdaftar."},
    "ENROLLMENT_REJECTED": {
        "en": "No submitted photo passed the quality and liveness checks.",
        "id": "Tidak ada foto yang lolos pemeriksaan kualitas dan liveness.",
    },
    "INVALID_IMAGE": {"en": "The file is not a supported image.", "id": "Berkas bukan gambar yang didukung."},
    "INVALID_REQUEST": {"en": "The request is not valid.", "id": "Permintaan tidak valid."},
    "UNRECOGNIZED_DOCUMENT": {
        "en": "The image is not a readable KTP or SIM.",
        "id": "Gambar bukan KTP atau SIM yang dapat dibaca.",
    },
    "EXTRACTION_FAILED": {
        "en": "The CV could not be extracted. Try again later.",
        "id": "CV tidak dapat diekstrak. Coba lagi nanti.",
    },
    "PAYLOAD_TOO_LARGE": {"en": "The upload is too large.", "id": "Ukuran unggahan terlalu besar."},
    "VALIDATION_ERROR": {"en": "Some inputs are not valid.", "id": "Beberapa input tidak valid."},
    "NOT_FOUND": {"en": "Resource not found.", "id": "Sumber daya tidak ditemukan."},
    "METHOD_NOT_ALLOWED": {"en": "Method not allowed.", "id": "Metode tidak diizinkan."},
    "NOT_READY": {"en": "Service is not ready.", "id": "Layanan belum siap."},
    "INTERNAL_ERROR": {"en": "Something went wrong.", "id": "Terjadi kesalahan."},
}

VALIDATION_MESSAGES: dict[str, dict[Locale, str]] = {
    "missing": {"en": "This field is required.", "id": "Kolom ini wajib diisi."},
    "string_pattern_mismatch": {"en": "Format is not valid.", "id": "Format tidak valid."},
    "string_too_long": {"en": "Value is too long.", "id": "Nilai terlalu panjang."},
    "string_too_short": {"en": "Value is too short.", "id": "Nilai terlalu pendek."},
}
_DEFAULT_VALIDATION: dict[Locale, str] = {"en": "Value is not valid.", "id": "Nilai tidak valid."}


def pick_locale(accept_language: str | None) -> Locale:
    """First listed language wins; anything but Indonesian falls back to English."""
    first = (accept_language or "").split(",")[0].strip().lower()
    return "id" if first.startswith("id") else "en"


def error_message(error_type: str, locale: Locale) -> str:
    return ERROR_MESSAGES.get(error_type, ERROR_MESSAGES["INTERNAL_ERROR"])[locale]


def validation_details(errors: list[dict[str, object]], locale: Locale) -> dict[str, list[str]]:
    """Field name (camelCase) -> localized messages, built from pydantic error `type` and `loc` only."""
    details: dict[str, list[str]] = {}
    for err in errors:
        loc = err.get("loc", ())
        field = to_camel(str(loc[-1])) if isinstance(loc, tuple | list) and loc else "request"
        text = VALIDATION_MESSAGES.get(str(err.get("type")), _DEFAULT_VALIDATION)[locale]
        details.setdefault(field, []).append(text)
    return details
