"""Domain, validation, and HTTP errors -> the error envelope."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.delivery.http.messages import Locale, pick_locale, validation_details
from app.delivery.http.responses import error_response
from app.domain.errors import DomainError

logger = logging.getLogger(__name__)


def _locale(request: Request) -> Locale:
    return pick_locale(request.headers.get("accept-language"))


async def _domain_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)  # noqa: S101  (handler is registered for this type only)
    logger.info(
        "domain error", extra={"error_type": exc.type, "error_code": exc.code}
    )  # expected failure, not an incident
    headers = {"WWW-Authenticate": "ApiKey"} if exc.code == 401001 else None
    return error_response(exc.code, exc.type, _locale(request), headers=headers)


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    details = validation_details([dict(e) for e in exc.errors()], _locale(request))
    return error_response(422001, "VALIDATION_ERROR", _locale(request), details)


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    known = {
        404: (404002, "NOT_FOUND"),
        405: (405001, "METHOD_NOT_ALLOWED"),
    }
    code, kind = known.get(exc.status_code, (exc.status_code * 1000, "INTERNAL_ERROR"))
    return error_response(code, kind, _locale(request))


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
