"""Verify (1:1) and identify (1:N). Every probe outcome, including SPOOF and NO_FACE, is a 200 with `data.outcome`."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Path, UploadFile

from app.delivery.http.deps import RunnerDep, ServicesDep, SettingsDep, read_upload
from app.delivery.http.mappers import recognition_data
from app.delivery.http.responses import ok
from app.delivery.http.routers.identities import ID_PATTERN
from app.delivery.http.schemas import Envelope, RecognitionData
from app.infrastructure.imaging import decode_image

router = APIRouter(tags=["recognition"])
Photo = Annotated[UploadFile, File(description="One photo (JPEG, PNG or WebP).")]


@router.post("/identities/{identity_id}/verify", status_code=200)
async def verify(
    identity_id: Annotated[str, Path(pattern=ID_PATTERN, max_length=64)],
    file: Photo,
    services: ServicesDep,
    runner: RunnerDep,
    settings: SettingsDep,
) -> Envelope[RecognitionData]:
    blob = await read_upload(file, settings.max_image_bytes)

    def work() -> RecognitionData:
        image = decode_image(blob, max_bytes=settings.max_image_bytes, max_pixels=settings.max_image_pixels)
        return recognition_data(services.recognition.verify(identity_id, image))

    return ok(await runner.run(work))


@router.post("/identify", status_code=200)
async def identify(
    file: Photo, services: ServicesDep, runner: RunnerDep, settings: SettingsDep
) -> Envelope[RecognitionData]:
    blob = await read_upload(file, settings.max_image_bytes)

    def work() -> RecognitionData:
        image = decode_image(blob, max_bytes=settings.max_image_bytes, max_pixels=settings.max_image_pixels)
        return recognition_data(services.recognition.identify(image))

    return ok(await runner.run(work))
