"""The one place that builds success and error envelopes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TypeVar

from fastapi.responses import JSONResponse

from app.delivery.http.messages import Locale, error_message
from app.delivery.http.schemas import Envelope, ErrorBody, ErrorEnvelope, Meta
from app.infrastructure.logging import request_id_var

T = TypeVar("T")


def make_meta() -> Meta:
    return Meta(request_id=request_id_var.get() or "req_unknown", timestamp=datetime.now(UTC))


def ok[T](data: T, message: str | None = None) -> Envelope[T]:
    return Envelope[T](data=data, message=message, meta=make_meta())


def error_response(
    code: int,
    error_type: str,
    locale: Locale,
    details: dict[str, list[str]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """`code` is HTTP status + 3-digit sequence, so the status is `code // 1000`."""
    body = ErrorEnvelope(
        error=ErrorBody(code=code, type=error_type, message=error_message(error_type, locale), details=details),
        meta=make_meta(),
    )
    return JSONResponse(body.model_dump(mode="json", by_alias=True, exclude_none=True), code // 1000, headers)
