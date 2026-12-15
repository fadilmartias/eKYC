from typing import Any

from app.main import create_app
from tests.conftest import make_services, make_settings

PUBLIC = {("get", "/healthz"), ("get", "/readyz")}
METHODS = {"get", "post", "put", "patch", "delete"}


def _operations() -> list[tuple[str, str, dict[str, Any]]]:
    spec = create_app(make_settings(), make_services()[0]).openapi()
    return [(m, p, op) for p, item in spec["paths"].items() for m, op in item.items() if m in METHODS]


def test_every_non_public_operation_declares_the_api_key_scheme() -> None:
    for method, path, op in _operations():
        if (method, path) not in PUBLIC:
            assert {"APIKeyHeader": []} in op.get("security", []), f"{method.upper()} {path} has no auth"


def test_public_operations_are_exactly_the_probes() -> None:
    assert {(m, p) for m, p, op in _operations() if not op.get("security")} == PUBLIC


def test_operation_ids_are_unique_and_stable() -> None:
    ids = [op["operationId"] for _, _, op in _operations()]
    assert len(ids) == len(set(ids))
    assert "identities_enroll_identity" in ids and "recognition_identify" in ids
