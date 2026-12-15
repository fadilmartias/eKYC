"""The committed spec is the contract: a diff here is a contract change that needs review."""

import json
from pathlib import Path
from typing import Any

from app.delivery.http.openapi_export import build_spec

EXPORT = Path(__file__).parents[2] / "openapi" / "internal.json"
METHODS = {"get", "post", "put", "patch", "delete"}


def _routes(spec: dict[str, Any]) -> set[tuple[str, str]]:
    return {(m.upper(), p) for p, item in spec["paths"].items() for m in item if m in METHODS}


def test_route_table_matches_committed_export() -> None:
    committed = json.loads(EXPORT.read_text(encoding="utf-8"))
    assert _routes(build_spec()) == _routes(committed)


def test_full_spec_matches_committed_export() -> None:
    assert build_spec() == json.loads(EXPORT.read_text(encoding="utf-8")), (
        "OpenAPI changed. Regenerate with `uv run python -m app.delivery.http.openapi_export` "
        "and get approval if the change is breaking."
    )
