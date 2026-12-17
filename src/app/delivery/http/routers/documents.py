"""Read a KTP or SIM photo into fields (OCR). Full-size phone photos need a higher `FACE_MAX_IMAGE_BYTES`."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, UploadFile

from app.delivery.http.deps import RunnerDep, ServicesDep, SettingsDep, read_upload
from app.delivery.http.mappers import card_data
from app.delivery.http.responses import ok
from app.delivery.http.schemas import CardData, Envelope
from app.infrastructure.imaging import decode_image

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/read", status_code=200)
async def read_card(
    file: Annotated[UploadFile, File(description="Photo of one KTP or SIM (JPEG, PNG or WebP).")],
    services: ServicesDep,
    runner: RunnerDep,
    settings: SettingsDep,
) -> Envelope[CardData]:
    blob = await read_upload(file, settings.max_image_bytes)

    def work() -> CardData:
        image = decode_image(blob, max_bytes=settings.max_image_bytes, max_pixels=settings.max_image_pixels)
        return card_data(services.documents.read_card(image))

    return ok(await runner.run(work))
