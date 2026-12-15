from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from app.domain.models import LivenessStatus
from tests.conftest import AUTH, MakeClient, make_services, make_settings
from tests.fakes import InMemoryRepo, make_face

UUID7 = re.compile(r"^req_[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
ISO_UTC = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|\+00:00)$")


def _files(png: bytes, n: int = 1, name: str = "files") -> list[tuple[str, tuple[str, bytes, str]]]:
    return [(name, (f"s{i}.png", png, "image/png")) for i in range(n)]


def _assert_meta(body: dict[str, Any]) -> None:
    assert UUID7.match(body["meta"]["requestId"])
    assert ISO_UTC.match(body["meta"]["timestamp"])


def _assert_safe_headers(resp: httpx.Response) -> None:
    assert resp.headers["x-robots-tag"] == "noindex, nofollow"
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-request-id"].startswith("req_")


async def test_health_success_envelope_and_headers(make_client: MakeClient) -> None:
    async with make_client() as c:
        r = await c.get("/healthz")
    assert r.status_code == 200 and r.json()["data"] == {"status": "ok"}
    _assert_meta(r.json())
    _assert_safe_headers(r)
    assert r.json()["meta"]["requestId"] == r.headers["x-request-id"]


async def test_unknown_route_is_404_envelope_with_headers(make_client: MakeClient) -> None:
    async with make_client() as c:
        r = await c.get("/nope")
    assert r.status_code == 404
    assert r.json()["error"]["type"] == "NOT_FOUND" and r.json()["error"]["code"] == 404002
    _assert_meta(r.json())
    _assert_safe_headers(r)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/v1/identities"),
        ("GET", "/v1/identities/alice"),
        ("DELETE", "/v1/identities/alice"),
        ("POST", "/v1/identities/alice/verify"),
        ("POST", "/v1/identify"),
    ],
)
@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong-key-wrong-key-wrong"}])
async def test_protected_routes_reject_guest_and_wrong_key(
    make_client: MakeClient, method: str, path: str, headers: dict[str, str]
) -> None:
    async with make_client() as c:
        r = await c.request(method, path, headers=headers)
    assert r.status_code == 401
    assert r.json()["error"] == {
        "code": 401001,
        "type": "USER_NOT_LOGGED_IN",
        "message": "Authentication required.",
    }
    _assert_meta(r.json())
    _assert_safe_headers(r)


async def test_error_message_is_localized_but_type_is_stable(make_client: MakeClient) -> None:
    async with make_client() as c:
        r = await c.get("/v1/identities/alice", headers={"Accept-Language": "id-ID,id;q=0.9"})
    assert r.json()["error"]["type"] == "USER_NOT_LOGGED_IN"
    assert r.json()["error"]["message"] == "Autentikasi diperlukan."


async def test_enroll_multi_shot_returns_201_camelcase_envelope(make_client: MakeClient, png: bytes) -> None:
    services, repo = make_services(vectors=[[1.0, 0.0], [0.0, 1.0]])
    async with make_client(services) as c:
        r = await c.post("/v1/identities", headers=AUTH, data={"identityId": "alice"}, files=_files(png, 2))
    assert r.status_code == 201
    data = r.json()["data"]
    assert data["identityId"] == "alice" and data["acceptedShots"] == 2 and data["rejectedShots"] == []
    assert set(data["timingsMs"]) >= {"detection_quality", "liveness", "embedding"}
    assert repo.items["alice"].shots == 2
    _assert_meta(r.json())
    _assert_safe_headers(r)


async def test_enroll_duplicate_is_409(make_client: MakeClient, png: bytes) -> None:
    repo = InMemoryRepo()
    repo.seed("alice", [1, 0])
    async with make_client(make_services(repo=repo)[0]) as c:
        r = await c.post("/v1/identities", headers=AUTH, data={"identityId": "alice"}, files=_files(png))
    assert r.status_code == 409
    assert (r.json()["error"]["type"], r.json()["error"]["code"]) == ("IDENTITY_ALREADY_EXISTS", 409001)


async def test_enroll_when_no_shot_passes_is_422_enrollment_rejected(make_client: MakeClient, png: bytes) -> None:
    async with make_client(make_services(script=[[]])[0]) as c:
        r = await c.post("/v1/identities", headers=AUTH, data={"identityId": "alice"}, files=_files(png))
    assert r.status_code == 422 and r.json()["error"]["type"] == "ENROLLMENT_REJECTED"


@pytest.mark.parametrize("bad_id", ["has space", "a/b", "x" * 65, "<script>"])
async def test_enroll_rejects_malformed_identity_id_with_field_details(
    make_client: MakeClient, png: bytes, bad_id: str
) -> None:
    async with make_client() as c:
        r = await c.post("/v1/identities", headers=AUTH, data={"identityId": bad_id}, files=_files(png))
    assert r.status_code == 422
    err = r.json()["error"]
    assert (err["type"], err["code"]) == ("VALIDATION_ERROR", 422001)
    assert "identityId" in err["details"] and isinstance(err["details"]["identityId"], list)
    _assert_meta(r.json())
    _assert_safe_headers(r)


async def test_enroll_without_files_is_422_naming_the_field(make_client: MakeClient) -> None:
    async with make_client() as c:
        r = await c.post("/v1/identities", headers=AUTH, data={"identityId": "alice"})
    assert r.status_code == 422 and "files" in r.json()["error"]["details"]


async def test_enroll_too_many_files_is_422_invalid_request(make_client: MakeClient, png: bytes) -> None:
    async with make_client(settings=make_settings(max_shots=2)) as c:
        r = await c.post("/v1/identities", headers=AUTH, data={"identityId": "alice"}, files=_files(png, 3))
    assert r.status_code == 422 and r.json()["error"]["type"] == "INVALID_REQUEST"


@pytest.mark.parametrize(
    "payload",
    [
        b'<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>',
        b"definitely not an image",
        b"GIF89a\x01\x00\x01\x00\x00\x00\x00;",
    ],
)
async def test_upload_is_validated_by_content_not_by_declared_type(make_client: MakeClient, payload: bytes) -> None:
    async with make_client() as c:
        r = await c.post(
            "/v1/identities/alice/verify", headers=AUTH, files=[("file", ("face.png", payload, "image/png"))]
        )
    assert r.status_code == 422 and r.json()["error"]["type"] == "INVALID_IMAGE"


async def test_single_file_over_image_limit_is_413(make_client: MakeClient, png: bytes) -> None:
    repo = InMemoryRepo()
    repo.seed("alice", [1, 0])
    async with make_client(make_services(repo=repo)[0], make_settings(max_image_bytes=100_000)) as c:
        r = await c.post(
            "/v1/identities/alice/verify", headers=AUTH, files=[("file", ("big.png", png[:0] + png, "image/png"))]
        )
    assert r.status_code == 413
    assert (r.json()["error"]["type"], r.json()["error"]["code"]) == ("PAYLOAD_TOO_LARGE", 413001)
    _assert_meta(r.json())
    _assert_safe_headers(r)


async def test_body_over_total_limit_is_413_from_middleware(make_client: MakeClient) -> None:
    settings = make_settings(max_image_bytes=1024, max_shots=1)  # body cap = 1 KiB + 64 KiB
    blob = b"\x00" * 200_000
    async with make_client(settings=settings) as c:
        r = await c.post("/v1/identify", headers=AUTH, files=[("file", ("x.png", blob, "image/png"))])
    assert r.status_code == 413 and r.json()["error"]["type"] == "PAYLOAD_TOO_LARGE"
    _assert_safe_headers(r)


async def test_streamed_body_without_content_length_is_still_limited(make_client: MakeClient) -> None:
    head = b'--b\r\nContent-Disposition: form-data; name="file"; filename="x.png"\r\nContent-Type: image/png\r\n\r\n'

    async def chunks() -> AsyncIterator[bytes]:  # no Content-Length: the declared-size shortcut cannot help
        yield head
        for _ in range(40):
            yield b"x" * 5_000

    headers = {**AUTH, "Content-Type": "multipart/form-data; boundary=b"}
    async with make_client(settings=make_settings(max_image_bytes=1024, max_shots=1)) as c:
        r = await c.post("/v1/identify", headers=headers, content=chunks())
    assert r.status_code == 413 and r.json()["error"]["type"] == "PAYLOAD_TOO_LARGE"


async def test_verify_match_exposes_separate_liveness_and_similarity(make_client: MakeClient, png: bytes) -> None:
    repo = InMemoryRepo()
    repo.seed("alice", [1, 0])
    async with make_client(make_services(repo=repo)[0]) as c:
        r = await c.post("/v1/identities/alice/verify", headers=AUTH, files=_files(png, name="file"))
    assert r.status_code == 200
    d = r.json()["data"]
    assert (d["outcome"], d["accepted"], d["candidateId"]) == ("MATCH", True, "alice")
    assert d["similarity"] == pytest.approx(1.0, abs=1e-5)
    assert d["liveness"]["status"] == "REAL" and d["liveness"]["score"] is not None
    assert d["quality"]["passed"] is True
    assert set(d["timingsMs"]) == {"detection_quality", "liveness", "embedding", "search"}


async def test_verify_spoof_is_200_with_outcome_spoof_and_no_similarity(make_client: MakeClient, png: bytes) -> None:
    repo = InMemoryRepo()
    repo.seed("alice", [1, 0])
    async with make_client(make_services(status=LivenessStatus.SPOOF, repo=repo)[0]) as c:
        r = await c.post("/v1/identities/alice/verify", headers=AUTH, files=_files(png, name="file"))
    d = r.json()["data"]
    assert r.status_code == 200 and (d["outcome"], d["accepted"], d["similarity"]) == ("SPOOF", False, None)
    assert d["liveness"]["status"] == "SPOOF"


async def test_verify_low_quality_reports_reasons(make_client: MakeClient, png: bytes) -> None:
    repo = InMemoryRepo()
    repo.seed("alice", [1, 0])
    async with make_client(make_services(script=[[make_face(size=30)]], repo=repo)[0]) as c:
        r = await c.post("/v1/identities/alice/verify", headers=AUTH, files=_files(png, name="file"))
    d = r.json()["data"]
    assert d["outcome"] == "LOW_QUALITY" and d["quality"]["reasons"] == ["FACE_TOO_SMALL"]


async def test_verify_unknown_identity_is_404(make_client: MakeClient, png: bytes) -> None:
    async with make_client() as c:
        r = await c.post("/v1/identities/ghost/verify", headers=AUTH, files=_files(png, name="file"))
    assert r.status_code == 404 and (r.json()["error"]["type"], r.json()["error"]["code"]) == (
        "IDENTITY_NOT_FOUND",
        404001,
    )


async def test_identify_hides_the_closest_identity_when_not_a_match(make_client: MakeClient, png: bytes) -> None:
    repo = InMemoryRepo()
    repo.seed("alice", [0.0, 1.0])
    async with make_client(make_services(vectors=[[1.0, 0.0]], repo=repo)[0]) as c:
        r = await c.post("/v1/identify", headers=AUTH, files=_files(png, name="file"))
    d = r.json()["data"]
    assert d["outcome"] == "NO_MATCH" and d["candidateId"] is None and d["accepted"] is False


async def test_identify_match_returns_identity(make_client: MakeClient, png: bytes) -> None:
    repo = InMemoryRepo()
    repo.seed("alice", [1.0, 0.0])
    repo.seed("bob", [0.0, 1.0])
    async with make_client(make_services(vectors=[[0.0, 1.0]], repo=repo)[0]) as c:
        r = await c.post("/v1/identify", headers=AUTH, files=_files(png, name="file"))
    assert r.json()["data"]["candidateId"] == "bob"


async def test_list_identities_is_sorted_and_requires_auth(make_client: MakeClient) -> None:
    repo = InMemoryRepo()
    repo.seed("bob", [0, 1])
    repo.seed("alice", [1, 0])
    async with make_client(make_services(repo=repo)[0]) as c:
        listed = await c.get("/v1/identities", headers=AUTH)
        guest = await c.get("/v1/identities")
    assert listed.status_code == 200 and listed.json()["data"] == {"identityIds": ["alice", "bob"]}
    _assert_meta(listed.json())
    assert guest.status_code == 401


async def test_get_and_delete_identity(make_client: MakeClient) -> None:
    repo = InMemoryRepo()
    repo.seed("alice", [1, 0], shots=3)
    async with make_client(make_services(repo=repo)[0]) as c:
        got = await c.get("/v1/identities/alice", headers=AUTH)
        deleted = await c.delete("/v1/identities/alice", headers=AUTH)
        again = await c.delete("/v1/identities/alice", headers=AUTH)
    assert got.json()["data"] == {"identityId": "alice", "shots": 3}
    assert deleted.status_code == 204 and deleted.content == b""
    _assert_safe_headers(deleted)
    assert again.status_code == 404


async def test_unexpected_error_is_a_safe_500_envelope(make_client: MakeClient, png: bytes) -> None:
    services, _ = make_services()

    def boom(*_: object, **__: object) -> None:
        raise RuntimeError("secret internal detail /srv/models/x.onnx")

    services.identities.get = boom  # type: ignore[assignment,method-assign]
    async with make_client(services) as c:
        r = await c.get("/v1/identities/alice", headers=AUTH)
    assert r.status_code == 500
    assert (r.json()["error"]["type"], r.json()["error"]["code"]) == ("INTERNAL_ERROR", 500000)
    assert "secret" not in r.text and "onnx" not in r.text
    _assert_meta(r.json())
    _assert_safe_headers(r)


async def test_readyz_ok_when_store_answers(make_client: MakeClient) -> None:
    async with make_client() as c:
        r = await c.get("/readyz")
    assert r.status_code == 200 and r.json()["data"]["status"] == "ready"


async def test_readyz_503_when_store_is_down(make_client: MakeClient) -> None:
    async with make_client(make_services(ready=False)[0]) as c:
        r = await c.get("/readyz")
    assert r.status_code == 503 and r.json()["error"]["type"] == "NOT_READY"


async def test_readyz_503_before_models_are_loaded(make_client: MakeClient) -> None:
    import httpx

    from app.main import create_app  # no services injected, lifespan not run

    app = create_app(make_settings())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/readyz")
    assert r.status_code == 503


async def test_untrusted_host_is_rejected(make_client: MakeClient) -> None:
    async with make_client() as c:
        r = await c.get("/healthz", headers={"Host": "evil.example"})
    assert r.status_code == 400
    _assert_safe_headers(r)


async def test_docs_are_disabled_in_production(make_client: MakeClient) -> None:
    async with make_client(settings=make_settings(environment="production")) as c:
        docs, spec = await c.get("/docs"), await c.get("/openapi.json")
    assert docs.status_code == 404 and spec.status_code == 404
