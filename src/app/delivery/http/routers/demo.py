"""Browser test page. Dev tool only: `create_app` mounts it outside production."""

from __future__ import annotations

import secrets
from functools import cache
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

demo_router = APIRouter(include_in_schema=False)

_PAGE = Path(__file__).resolve().parents[2] / "web" / "demo.html"


@cache
def _template() -> str:
    return _PAGE.read_text(encoding="utf-8")


def _csp(nonce: str) -> str:
    # The page only talks to its own origin and runs one nonce-tagged script and style block.
    return (
        f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; "
        "img-src blob: data:; media-src blob:; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    )


@demo_router.get("/demo", response_class=HTMLResponse)
async def demo_page() -> HTMLResponse:
    """Serve the page with a fresh CSP nonce. The API key is typed by the user, never embedded."""
    nonce = secrets.token_urlsafe(16)
    return HTMLResponse(
        _template().replace("__NONCE__", nonce),
        headers={"Content-Security-Policy": _csp(nonce), "Permissions-Policy": "camera=(self)"},
    )
