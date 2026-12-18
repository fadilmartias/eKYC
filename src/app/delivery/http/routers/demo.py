"""Browser test pages. Dev tools only: `create_app` mounts them outside production."""

from __future__ import annotations

import secrets
from functools import cache
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.delivery.http.routers import documents, identities, recognition

demo_router = APIRouter(include_in_schema=False)

_WEB = Path(__file__).resolve().parents[2] / "web"


@cache
def _template(name: str) -> str:
    return (_WEB / name).read_text(encoding="utf-8")


def _csp(nonce: str) -> str:
    # The page only talks to its own origin and runs one nonce-tagged script and style block.
    return (
        f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; "
        "img-src blob: data:; media-src blob:; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    )


def _page(name: str) -> HTMLResponse:
    nonce = secrets.token_urlsafe(16)
    return HTMLResponse(
        _template(name).replace("__NONCE__", nonce),
        headers={"Content-Security-Policy": _csp(nonce), "Permissions-Policy": "camera=(self)"},
    )


@demo_router.get("/demo", response_class=HTMLResponse)
async def demo_page() -> HTMLResponse:
    """Face test page. It needs no key: it calls `/demo/api/...`, so no secret reaches the browser."""
    return _page("demo.html")


@demo_router.get("/demo/ocr", response_class=HTMLResponse)
async def ocr_demo_page() -> HTMLResponse:
    """KTP/SIM test page. It needs no key: it posts to `/demo/api/documents/read`."""
    return _page("ocr.html")


@demo_router.get("/demo/cv", response_class=HTMLResponse)
async def cv_demo_page() -> HTMLResponse:
    """CV extraction test page. It needs no key: it posts to `/demo/api/documents/cv`."""
    return _page("cv.html")


# The same routers as `/v1`, minus the API-key dependency, so the pages need no secret in the browser.
# Only exists outside production (`create_app` mounts `demo_router` there only).
demo_router.include_router(identities.router, prefix="/demo/api")
demo_router.include_router(recognition.router, prefix="/demo/api")
demo_router.include_router(documents.router, prefix="/demo/api")
