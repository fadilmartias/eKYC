"""Enroll, list, inspect and delete identities."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Form, Path, Response, UploadFile

from app.application.ports import Image
from app.delivery.http.deps import RunnerDep, ServicesDep, SettingsDep, read_upload
from app.delivery.http.mappers import enroll_data
from app.delivery.http.responses import ok
from app.delivery.http.schemas import EnrollData, Envelope, IdentityData, IdentityListData
from app.domain.errors import InvalidRequest
from app.infrastructure.config import Settings
from app.infrastructure.imaging import decode_image

ID_PATTERN = r"^[A-Za-z0-9_.-]{1,64}$"
IdentityId = Annotated[str, Path(pattern=ID_PATTERN, max_length=64)]

router = APIRouter(prefix="/identities", tags=["identities"])


def _decode_all(settings: Settings, blobs: list[bytes]) -> list[Image]:
    return [decode_image(b, max_bytes=settings.max_image_bytes, max_pixels=settings.max_image_pixels) for b in blobs]


@router.post("", status_code=201)
async def enroll_identity(
    identity_id: Annotated[str, Form(alias="identityId", pattern=ID_PATTERN, max_length=64)],
    files: Annotated[list[UploadFile], File(description="One or more photos of the same person (multi-shot).")],
    services: ServicesDep,
    runner: RunnerDep,
    settings: SettingsDep,
) -> Envelope[EnrollData]:
    if len(files) > settings.max_shots:
        raise InvalidRequest(f"at most {settings.max_shots} photos per enrollment")
    blobs = [await read_upload(f, settings.max_image_bytes) for f in files]

    def work() -> EnrollData:
        return enroll_data(services.enrollment.enroll(identity_id, _decode_all(settings, blobs)))

    return ok(await runner.run(work))


@router.get("", status_code=200)
async def list_identities(services: ServicesDep, runner: RunnerDep) -> Envelope[IdentityListData]:
    """Ids of every enrolled identity, sorted. Embeddings are never returned."""
    return ok(IdentityListData(identity_ids=await runner.run(services.identities.list_ids)))


@router.get("/{identity_id}", status_code=200)
async def get_identity(identity_id: IdentityId, services: ServicesDep, runner: RunnerDep) -> Envelope[IdentityData]:
    identity = await runner.run(services.identities.get, identity_id)
    return ok(IdentityData(identity_id=identity.identity_id, shots=identity.shots))


@router.delete("/{identity_id}", status_code=204)
async def delete_identity(identity_id: IdentityId, services: ServicesDep, runner: RunnerDep) -> Response:
    await runner.run(services.identities.delete, identity_id)
    return Response(status_code=204)
