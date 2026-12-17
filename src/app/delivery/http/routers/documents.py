"""Read a KTP, SIM or business card photo into fields (OCR). Big phone photos need a higher FACE_MAX_IMAGE_BYTES."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, UploadFile

from app.application.ports import Image
from app.delivery.http.deps import RunnerDep, ServicesDep, SettingsDep, read_upload
from app.delivery.http.mappers import business_card_data, card_data
from app.delivery.http.responses import ok
from app.delivery.http.schemas import BusinessCardData, CardData, Envelope
from app.infrastructure.imaging import decode_image

router = APIRouter(prefix="/documents", tags=["documents"])
CardPhoto = Annotated[UploadFile, File(description="One photo (JPEG, PNG or WebP).")]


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
