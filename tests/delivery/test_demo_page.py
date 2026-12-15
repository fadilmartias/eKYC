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
    assert "/demo" not in spec["paths"]
