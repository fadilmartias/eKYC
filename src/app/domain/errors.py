"""Domain errors. `code` is HTTP status followed by a 3-digit sequence."""

from __future__ import annotations


class DomainError(Exception):
    type: str = "DOMAIN_ERROR"
    code: int = 500000

    def __init__(self, detail: str = "") -> None:
        super().__init__(detail or self.type)
        self.detail = detail


class UserNotLoggedIn(DomainError):
    type = "USER_NOT_LOGGED_IN"
    code = 401001


class IdentityNotFound(DomainError):
    type = "IDENTITY_NOT_FOUND"
    code = 404001


class IdentityAlreadyExists(DomainError):
    type = "IDENTITY_ALREADY_EXISTS"
    code = 409001


class EnrollmentRejected(DomainError):
    """No submitted photo passed quality and liveness checks."""

    type = "ENROLLMENT_REJECTED"
    code = 422002


class InvalidImage(DomainError):
    type = "INVALID_IMAGE"
    code = 422003


class InvalidRequest(DomainError):
    type = "INVALID_REQUEST"
    code = 422004


class InvalidMrz(DomainError):
    """The machine-readable zone has the wrong shape; nothing trustworthy can be read from it."""

    type = "INVALID_MRZ"
    code = 422005


class UnrecognizedDocument(DomainError):
    """The OCR text shows neither a KTP nor a SIM."""

    type = "UNRECOGNIZED_DOCUMENT"
    code = 422006


class ExtractionFailed(DomainError):
    """The language model service failed or answered with something that is not the expected JSON."""

    type = "EXTRACTION_FAILED"
    code = 502001


class PayloadTooLarge(DomainError):
    type = "PAYLOAD_TOO_LARGE"
    code = 413001


class NotReady(DomainError):
    type = "NOT_READY"
    code = 503001


class InvalidEmbedding(ValueError):
    """Programming/model error (zero or non-finite vector), not a business failure."""
