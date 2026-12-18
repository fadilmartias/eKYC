from __future__ import annotations

from app.domain.cv import Cv, Education, Experience
from app.domain.id_card import TextLine
from tests.card_lines import NIK, business_card_lines, sim_lines
from tests.conftest import AUTH, MakeClient, make_services, make_settings
from tests.fakes import FakeCvExtractor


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


_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Contents 4 0 R"
    b"/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
    b"4 0 obj<</Length 44>>stream\nBT /F1 12 Tf 20 100 Td (Jane Doe Go) Tj ET\nendstream\nendobj\n"
    b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"
    b"trailer<</Root 1 0 R/Size 6>>\nstartxref\n0\n%%EOF"
)
_CV = Cv(
    full_name="Jane Doe",
    phone="0812-3456-789",
    social_media={"GitHub": "https://github.com/lala"},
    experience=(Experience(company="Tech Co", start_date="2021-01", end_date="2024-01", currently_working=True),),
    education=(Education(institution="UoE", gpa=4.0, honor="Cum Laude"),),
)


async def test_cv_pdf_goes_to_the_extractor_and_comes_back_camelcase(make_client: MakeClient) -> None:
    extractor = FakeCvExtractor(_CV)
    services, _ = make_services(cv_extractor=extractor)
    async with make_client(services) as client:
        resp = await client.post("/v1/documents/cv", files={"file": ("cv.pdf", _PDF, "application/pdf")}, headers=AUTH)
    assert resp.status_code == 200
    assert extractor.seen == ["Jane Doe Go"]
    data = resp.json()["data"]
    assert (data["fullName"], data["phone"], data["socialMedia"]) == ("Jane Doe", "628123456789", {"github": "lala"})
    assert data["skills"] == {"hardSkills": [], "softSkills": []}
    exp = data["experience"][0]
    assert (exp["startDate"], exp["endDate"], exp["currentlyWorking"]) == ("2021-01", "", True)  # current: no end
    edu = data["education"][0]
    assert (edu["gpa"], edu["honor"], edu["startDate"]) == (4.0, "Cum Laude", "")


async def test_cv_photo_is_read_with_ocr_first(make_client: MakeClient, png: bytes) -> None:
    extractor = FakeCvExtractor(_CV)
    lines = [TextLine("Go developer", 10, 60, 90, 80), TextLine("Jane Doe", 10, 10, 90, 30)]
    services, _ = make_services(card_lines=lines, cv_extractor=extractor)
    async with make_client(services) as client:
        resp = await client.post("/v1/documents/cv", files=_upload(png), headers=AUTH)
    assert resp.status_code == 200 and extractor.seen == ["Jane Doe\nGo developer"]  # reading order, not OCR order


async def test_cv_without_text_is_422(make_client: MakeClient, png: bytes) -> None:
    services, _ = make_services(card_lines=[], cv_extractor=FakeCvExtractor(_CV))
    async with make_client(services) as client:
        resp = await client.post("/v1/documents/cv", files=_upload(png), headers=AUTH)
    assert resp.status_code == 422 and resp.json()["error"]["type"] == "INVALID_REQUEST"


async def test_cv_not_a_pdf_or_image_is_422(make_client: MakeClient) -> None:
    services, _ = make_services(cv_extractor=FakeCvExtractor(_CV))
    async with make_client(services) as client:
        resp = await client.post("/v1/documents/cv", files={"file": ("cv.txt", b"hello", "text/plain")}, headers=AUTH)
    assert resp.status_code == 422 and resp.json()["error"]["type"] == "INVALID_IMAGE"


async def test_cv_too_large_is_413(make_client: MakeClient) -> None:
    services, _ = make_services(cv_extractor=FakeCvExtractor(_CV))
    async with make_client(services, make_settings(max_cv_bytes=1024)) as client:
        resp = await client.post(
            "/v1/documents/cv", files={"file": ("cv.pdf", b"%PDF-" + b"0" * 2048, "application/pdf")}, headers=AUTH
        )
    assert resp.status_code == 413


async def test_cv_without_llm_key_is_503(make_client: MakeClient, png: bytes) -> None:
    services, _ = make_services(card_lines=[TextLine("Jane Doe", 0, 0, 90, 20)])  # no extractor configured
    async with make_client(services) as client:
        resp = await client.post("/v1/documents/cv", files=_upload(png), headers=AUTH)
    assert resp.status_code == 503 and resp.json()["error"]["type"] == "NOT_READY"


async def test_read_card_requires_api_key(make_client: MakeClient, png: bytes) -> None:
    async with make_client() as client:
        resp = await client.post("/v1/documents/read", files=_upload(png))
    assert resp.status_code == 401
