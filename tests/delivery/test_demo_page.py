import re

from tests.conftest import API_KEY, MakeClient, make_settings


async def test_demo_page_is_served_with_a_per_request_csp_nonce(make_client: MakeClient) -> None:
    async with make_client() as c:
        first, second = await c.get("/demo"), await c.get("/demo")
    assert first.status_code == 200 and first.headers["content-type"].startswith("text/html")
    nonce = re.search(r"'nonce-([^']+)'", first.headers["content-security-policy"])
    assert nonce is not None
    assert f'nonce="{nonce.group(1)}"' in first.text and "__NONCE__" not in first.text
    assert nonce.group(1) not in second.headers["content-security-policy"]
    assert "script-src 'nonce-" in first.headers["content-security-policy"]
    assert "'unsafe-inline'" not in first.headers["content-security-policy"]
    assert first.headers["cache-control"] == "no-store"


async def test_demo_page_never_embeds_the_api_key(make_client: MakeClient) -> None:
    async with make_client() as c:
        assert API_KEY not in (await c.get("/demo")).text


async def test_demo_page_is_absent_in_production(make_client: MakeClient) -> None:
    async with make_client(settings=make_settings(environment="production")) as c:
        assert (await c.get("/demo")).status_code == 404


async def test_demo_page_is_not_part_of_the_api_contract(make_client: MakeClient) -> None:
    async with make_client() as c:
        spec = (await c.get("/openapi.json")).json()
    assert not [p for p in spec["paths"] if p.startswith("/demo")]


async def test_ocr_demo_page_is_served_with_nonce_and_without_the_key(make_client: MakeClient) -> None:
    async with make_client() as c:
        page = await c.get("/demo/ocr")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    nonce = re.search(r"'nonce-([^']+)'", page.headers["content-security-policy"])
    assert nonce is not None and f'nonce="{nonce.group(1)}"' in page.text and "__NONCE__" not in page.text
    assert API_KEY not in page.text and "X-API-Key" not in page.text


async def test_ocr_demo_reads_a_card_without_an_api_key(make_client: MakeClient, png: bytes) -> None:
    async with make_client() as c:
        resp = await c.post("/demo/api/documents/read", files={"file": ("card.png", png, "image/png")})
    assert resp.status_code == 200 and resp.json()["data"]["kind"] == "KTP"


async def test_ocr_demo_reads_a_business_card_without_an_api_key(make_client: MakeClient, png: bytes) -> None:
    async with make_client() as c:
        resp = await c.post("/demo/api/documents/business-card", files={"file": ("card.png", png, "image/png")})
    assert resp.status_code == 200 and "emails" in resp.json()["data"]


async def test_cv_demo_page_is_served_with_nonce_and_without_the_key(make_client: MakeClient) -> None:
    async with make_client() as c:
        page = await c.get("/demo/cv")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    nonce = re.search(r"'nonce-([^']+)'", page.headers["content-security-policy"])
    assert nonce is not None and f'nonce="{nonce.group(1)}"' in page.text and "__NONCE__" not in page.text
    assert API_KEY not in page.text and "X-API-Key" not in page.text and "/demo/api/documents/cv" in page.text


async def test_cv_demo_api_needs_no_key_and_is_absent_in_production(make_client: MakeClient, png: bytes) -> None:
    files = {"file": ("cv.png", png, "image/png")}
    async with make_client() as c:
        unconfigured = await c.post("/demo/api/documents/cv", files=files)  # no extractor in the fake services
    assert unconfigured.status_code == 503 and unconfigured.json()["error"]["type"] == "NOT_READY"
    async with make_client(settings=make_settings(environment="production")) as c:
        assert (await c.get("/demo/cv")).status_code == 404
        assert (await c.post("/demo/api/documents/cv", files=files)).status_code == 404


async def test_face_demo_enroll_list_verify_identify_delete_without_an_api_key(
    make_client: MakeClient, png: bytes
) -> None:
    shot = {"files": ("a.png", png, "image/png")}
    async with make_client() as c:
        enrolled = await c.post("/demo/api/identities", data={"identityId": "alice"}, files=[("files", shot["files"])])
        listed = await c.get("/demo/api/identities")
        verified = await c.post("/demo/api/identities/alice/verify", files={"file": ("a.png", png, "image/png")})
        identified = await c.post("/demo/api/identify", files={"file": ("a.png", png, "image/png")})
        deleted = await c.delete("/demo/api/identities/alice")
    assert enrolled.status_code == 201 and listed.json()["data"]["identityIds"] == ["alice"]
    assert verified.status_code == 200 and identified.status_code == 200 and deleted.status_code == 204


async def test_the_v1_api_still_requires_the_key(make_client: MakeClient) -> None:
    async with make_client() as c:
        assert (await c.get("/v1/identities")).status_code == 401


async def test_demo_api_is_absent_in_production(make_client: MakeClient, png: bytes) -> None:
    async with make_client(settings=make_settings(environment="production")) as c:
        assert (await c.get("/demo/ocr")).status_code == 404
        assert (await c.get("/demo/api/identities")).status_code == 404
        resp = await c.post("/demo/api/documents/read", files={"file": ("card.png", png, "image/png")})
    assert resp.status_code == 404
