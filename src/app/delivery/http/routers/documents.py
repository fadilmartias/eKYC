"""Read a KTP, SIM or business card photo into fields (OCR). Big phone photos need a higher FACE_MAX_IMAGE_BYTES."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, UploadFile

from app.application.ports import Image
from app.delivery.http.deps import RunnerDep, ServicesDep, SettingsDep, read_upload
from app.delivery.http.mappers import business_card_data, card_data, cv_data
from app.delivery.http.responses import ok
from app.delivery.http.schemas import BusinessCardData, CardData, CvData, Envelope
from app.domain.errors import InvalidRequest, PayloadTooLarge
from app.infrastructure.imaging import decode_image
from app.infrastructure.pdf_text import pdf_text

router = APIRouter(prefix="/documents", tags=["documents"])
CardPhoto = Annotated[UploadFile, File(description="One photo (JPEG, PNG or WebP).")]
CvFile = Annotated[UploadFile, File(description="A PDF with a text layer, or one photo (JPEG, PNG or WebP).")]
MAX_CV_CHARS = 60_000  # about 15k tokens; a real CV is a tenth of that


@router.post("/read", status_code=200)
async def read_card(
    file: CardPhoto, services: ServicesDep, runner: RunnerDep, settings: SettingsDep
) -> Envelope[CardData]:
    """A KTP or a SIM (any class). Other images answer 422 `UNRECOGNIZED_DOCUMENT`."""
    blob = await read_upload(file, settings.max_image_bytes)

    def work() -> CardData:
        image: Image = decode_image(blob, max_bytes=settings.max_image_bytes, max_pixels=settings.max_image_pixels)
        return card_data(services.documents.read_card(image))

    return ok(await runner.run(work))


@router.post("/cv", status_code=200)
async def read_cv(file: CvFile, services: ServicesDep, runner: RunnerDep, settings: SettingsDep) -> Envelope[CvData]:
    """A CV as a PDF with a text layer, or as a photo (OCR). A language model fills the fields: best effort."""
    blob = await read_upload(file, settings.max_cv_bytes)
    if len(blob) > settings.max_cv_bytes:
        raise PayloadTooLarge(f"file larger than {settings.max_cv_bytes} bytes")

    def to_text() -> str:
        if blob.startswith(b"%PDF-"):
            return pdf_text(blob)
        image: Image = decode_image(blob, max_bytes=settings.max_cv_bytes, max_pixels=settings.max_image_pixels)
        return services.documents.image_text(image)

    text = await runner.run(to_text)
    if not text.strip():
        raise InvalidRequest("no readable text in the file")  # e.g. a scanned PDF: send it as photos instead
    if len(text) > MAX_CV_CHARS:
        raise PayloadTooLarge(f"more than {MAX_CV_CHARS} characters of text")
    return ok(cv_data(await services.documents.read_cv(text)))


@router.post("/business-card", status_code=200)
async def read_business_card(
    file: CardPhoto, services: ServicesDep, runner: RunnerDep, settings: SettingsDep
) -> Envelope[BusinessCardData]:
    """A business card with any layout. Always 200: missing fields are null or listed in `warnings`."""
    blob = await read_upload(file, settings.max_image_bytes)

    def work() -> BusinessCardData:
        image: Image = decode_image(blob, max_bytes=settings.max_image_bytes, max_pixels=settings.max_image_pixels)
        return business_card_data(services.documents.read_business_card(image))

    return ok(await runner.run(work))
