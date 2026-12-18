"""Composition of concrete adapters. Imported by the HTTP app and by the CLI; has no import-time side effects."""

from __future__ import annotations

from app.application.pipeline import FacePipeline
from app.application.quality import QualityGate
from app.application.services import DocumentService, EnrollmentService, IdentityService, RecognitionService
from app.delivery.http.deps import Services
from app.infrastructure.config import Settings
from app.infrastructure.insightface_engine import InsightFaceEngine, InsightFaceLivenessChecker
from app.infrastructure.openai_cv import OpenAiCvExtractor
from app.infrastructure.rapidocr_reader import RapidOcrReader
from app.infrastructure.sqlite_repository import SqliteEmbeddingRepository


def build_pipeline(settings: Settings) -> FacePipeline:
    """Detector + embedder + optional liveness + quality gate, from settings. Also used by the CLI."""
    engine = InsightFaceEngine(
        settings.model_name, settings.model_root, settings.device, settings.det_size, settings.det_thresh
    )
    liveness = (
        InsightFaceLivenessChecker(
            settings.model_root, settings.device, settings.liveness_real_threshold, settings.liveness_spoof_threshold
        )
        if settings.liveness_enabled
        else None
    )
    return FacePipeline(engine, engine, liveness, QualityGate(settings.quality_config))


def build_cv_extractor(settings: Settings) -> OpenAiCvExtractor | None:
    if settings.llm_api_key is None:
        return None
    return OpenAiCvExtractor(settings.llm_base_url, settings.llm_api_key.get_secret_value(), settings.llm_model)


def build_services(settings: Settings) -> Services:
    repo = SqliteEmbeddingRepository(settings.db_path)
    pipeline = build_pipeline(settings)
    return Services(
        enrollment=EnrollmentService(pipeline, repo),
        recognition=RecognitionService(pipeline, repo, settings.match_policy),
        identities=IdentityService(repo),
        documents=DocumentService(RapidOcrReader(), build_cv_extractor(settings)),
        is_ready=lambda: repo.get("__readyz__") is None,
        close=repo.close,
    )
