from __future__ import annotations

from app.domain.id_card import TextLine
from tests.card_lines import NIK, business_card_lines, sim_lines
from tests.conftest import AUTH, MakeClient, make_services


def _upload(png: bytes) -> dict[str, tuple[str, bytes, str]]:
    return {"file": ("card.png", png, "image/png")}


async def test_read_card_returns_camelcase_fields(make_client: MakeClient, png: bytes) -> None:
    services, _ = make_services(card_lines=sim_lines("C"))
    async with make_client(services) as client:
        resp = await client.post("/v1/documents/read", files=_upload(png), headers=AUTH)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert (data["kind"], data["licenseClass"], data["nik"]) == ("SIM", "C", NIK)
    assert (data["placeOfBirth"], data["birthDate"], data["validUntil"]) == ("JAKARTA", "1990-03-15", "2029-12-27")
    assert data["warnings"] == []


async def test_non_card_image_is_422_unrecognized_document(make_client: MakeClient, png: bytes) -> None:
    services, _ = make_services(card_lines=[TextLine("Invoice 42", 0, 0, 100, 20)])
    async with make_client(services) as client:
        resp = await client.post("/v1/documents/read", files=_upload(png), headers=AUTH)
    assert resp.status_code == 422
    assert resp.json()["error"]["type"] == "UNRECOGNIZED_DOCUMENT"


async def test_business_card_returns_camelcase_fields(make_client: MakeClient, png: bytes) -> None:
    services, _ = make_services(card_lines=business_card_lines())
    async with make_client(services) as client:
        resp = await client.post("/v1/documents/business-card", files=_upload(png), headers=AUTH)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert (data["name"], data["title"], data["company"]) == (
        "Rina Wijaya",
        "Marketing Manager",
        "PT Contoh Maju Abadi",
    )
    assert data["phones"] == ["+6281255500199"] and data["emails"] == ["rina@contoh-maju.co.id"]
    assert data["warnings"] == []


async def test_business_card_without_text_is_200_with_warnings(make_client: MakeClient, png: bytes) -> None:
    services, _ = make_services(card_lines=[])
    async with make_client(services) as client:
        resp = await client.post("/v1/documents/business-card", files=_upload(png), headers=AUTH)
    assert resp.status_code == 200 and resp.json()["data"]["warnings"] == [
        "name_not_found",
        "phone_not_found",
        "email_not_found",
    ]


async def test_read_card_requires_api_key(make_client: MakeClient, png: bytes) -> None:
    async with make_client() as client:
        resp = await client.post("/v1/documents/read", files=_upload(png))
    assert resp.status_code == 401
