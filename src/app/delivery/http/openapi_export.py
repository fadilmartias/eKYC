"""Writes `openapi/internal.json`. Run: `uv run python -m app.delivery.http.openapi_export`."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

os.environ.setdefault("FACE_API_KEY", "openapi-export-placeholder-key")  # the spec does not depend on it

from app.main import create_app

OUTPUT = Path("openapi/internal.json")


def build_spec() -> dict[str, Any]:
    spec: dict[str, Any] = create_app().openapi()
    return spec


def render(spec: dict[str, Any]) -> str:
    return json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(render(build_spec()), encoding="utf-8")
