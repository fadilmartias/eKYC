"""Command line front end: enroll, single image, batch folder, webcam/video, liveness calibration.

Run with `uv run python scripts/face_cli.py <command> --help`. Settings come from `FACE_*` env vars / `.env`.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from pydantic import SecretStr

from app.application.pipeline import Assessment, FacePipeline
from app.application.ports import Image
from app.application.realtime import FrameUpdate, RealtimeRecognizer, RealtimeState
from app.application.services import EnrollmentService, RecognitionResult, RecognitionService
from app.delivery.http.mappers import enroll_data, recognition_data
from app.domain.errors import DomainError
from app.domain.models import Outcome
from app.infrastructure.config import Settings
from app.infrastructure.imaging import decode_image
from app.infrastructure.logging import configure_logging
from app.infrastructure.sqlite_repository import SqliteEmbeddingRepository
from app.wiring import build_pipeline

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
CLI_MAX_BYTES = 50 * 1024 * 1024  # local files: allow full-size phone photos
ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
COLORS = {  # BGR
    Outcome.MATCH: (0, 200, 0),
    Outcome.SPOOF: (0, 0, 230),
    Outcome.NO_MATCH: (0, 140, 255),
    Outcome.AMBIGUOUS: (0, 215, 255),
}


def load_settings() -> Settings:
    # The CLI never authenticates, but Settings requires an API key for the HTTP service.
    return Settings(api_key=SecretStr("cli-does-not-use-an-api-key"))


def read_image(path: Path) -> Image:
    return decode_image(path.read_bytes(), max_bytes=CLI_MAX_BYTES, max_pixels=200_000_000)


def list_images(folder: Path, recursive: bool) -> list[Path]:
    files = folder.rglob("*") if recursive else folder.glob("*")
    return sorted(p for p in files if p.suffix.lower() in IMAGE_SUFFIXES)


def emit(obj: object) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")


class Runtime:
    """Pipeline, repository and services built once from settings."""

    def __init__(self) -> None:
        self.settings = load_settings()
        configure_logging("WARNING")  # keep stdout for results; set FACE_LOG_LEVEL=INFO to see stage logs
        self.pipeline: FacePipeline = build_pipeline(self.settings)
        self.repo = SqliteEmbeddingRepository(self.settings.db_path)
        self.enrollment = EnrollmentService(self.pipeline, self.repo)
        self.recognition = RecognitionService(self.pipeline, self.repo, self.settings.match_policy)

    def recognize(self, image: Image, verify_id: str | None) -> RecognitionResult:
        if verify_id:
            return self.recognition.verify(verify_id, image)
        return self.recognition.identify(image)


def cmd_download_models(_: argparse.Namespace) -> int:
    settings = load_settings()
    build_pipeline(settings)  # downloads buffalo_l and the liveness model if missing, then loads them
    emit({"status": "ok", "modelRoot": str(settings.model_root.expanduser())})
    return 0


def cmd_enroll(args: argparse.Namespace) -> int:
    if not ID_RE.match(args.identity):
        emit({"error": "identity must match [A-Za-z0-9_.-]{1,64}"})
        return 2
    paths: list[Path] = []
    for item in args.paths:
        paths.extend(list_images(item, recursive=False) if item.is_dir() else [item])
    rt = Runtime()
    try:
        result = rt.enrollment.enroll(args.identity, [read_image(p) for p in paths])
    except DomainError as err:
        emit({"error": err.type, "detail": err.detail})
        return 1
    finally:
        rt.repo.close()
    emit(enroll_data(result).model_dump(mode="json", by_alias=True))
    return 0


def cmd_image(args: argparse.Namespace) -> int:
    rt = Runtime()
    try:
        result = rt.recognize(read_image(args.path), args.verify)
    except DomainError as err:
        emit({"error": err.type, "detail": err.detail})
        return 1
    finally:
        rt.repo.close()
    emit(recognition_data(result).model_dump(mode="json", by_alias=True))
    return 0


def _percentile(values: Sequence[float], pct: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1)))]


def stage_summary(timings: Sequence[dict[str, float]]) -> dict[str, dict[str, float]]:
    stages: dict[str, list[float]] = {}
    for t in timings:
        for stage, ms in t.items():
            stages.setdefault(stage, []).append(ms)
    return {
        s: {
            "n": len(v),
            "mean": round(statistics.fmean(v), 2),
            "p50": round(_percentile(v, 50), 2),
            "p95": round(_percentile(v, 95), 2),
        }
        for s, v in stages.items()
    }


def cmd_batch(args: argparse.Namespace) -> int:
    images = list_images(args.folder, args.recursive)
    if not images:
        emit({"error": f"no images in {args.folder}"})
        return 1
    rt = Runtime()
    outcomes: dict[str, int] = {}
    timings: list[dict[str, float]] = []
    out = args.out.open("w", encoding="utf-8") if args.out else None
    wall = time.perf_counter()
    try:
        for path in images:
            try:
                data = recognition_data(rt.recognize(read_image(path), args.verify)).model_dump(
                    mode="json", by_alias=True
                )
            except DomainError as err:
                data = {"outcome": f"ERROR_{err.type}"}
            row = {"file": str(path), **data}
            emit(row)
            if out:
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
            outcomes[str(data["outcome"])] = outcomes.get(str(data["outcome"]), 0) + 1
            timings.append(data.get("timingsMs", {}))
    except DomainError as err:  # e.g. unknown --verify identity
        emit({"error": err.type, "detail": err.detail})
        return 1
    finally:
        rt.repo.close()
        if out:
            out.close()
    elapsed = time.perf_counter() - wall
    emit(
        {
            "summary": {
                "images": len(images),
                "outcomes": outcomes,
                "wallSeconds": round(elapsed, 2),
                "imagesPerSecond": round(len(images) / elapsed, 2),
                "stagesMs": stage_summary(timings),
            }
        }
    )
    return 0


def _frames(source: str) -> Iterator[Image]:
    cap = cv2.VideoCapture(int(source) if source.isdigit() else source)
    if not cap.isOpened():
        raise SystemExit(f"cannot open video source: {source}")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                return
            yield np.asarray(frame, dtype=np.uint8)
    finally:
        cap.release()


def _annotate(frame: Image, update: FrameUpdate, fps: float) -> None:
    lines = [f"{fps:4.1f} fps  {update.state.value}"]
    color = (200, 200, 200)
    if update.result is not None:
        r = update.result
        color = COLORS.get(r.outcome, (0, 140, 255))
        who = f" {r.candidate_id}" if r.outcome is Outcome.MATCH else ""
        sim = f" sim={r.similarity:.2f}" if r.similarity is not None else ""
        lines.append(f"{r.outcome.value}{who}{sim}")
        if r.liveness is not None:
            score = f" {r.liveness.score:.2f}" if r.liveness.score is not None else ""
            lines.append(f"liveness {r.liveness.status.value}{score}")
    elif update.quality is not None and not update.quality.passed:
        lines.append("quality: " + ", ".join(x.value for x in update.quality.reasons))
    if update.bbox is not None:
        b = update.bbox
        cv2.rectangle(frame, (int(b.x1), int(b.y1)), (int(b.x2), int(b.y2)), color, 2)
    for i, text in enumerate(lines):
        cv2.putText(frame, text, (10, 24 + 22 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)


def cmd_video(args: argparse.Namespace) -> int:
    rt = Runtime()
    realtime = RealtimeRecognizer(
        rt.pipeline, lambda img, assessment: _decide(rt, args.verify, img, assessment), rt.settings.realtime_config
    )
    writer: Any = None
    display_ok = args.display
    last_result: RecognitionResult | None = None
    decision_timings: list[dict[str, float]] = []
    frame_ms: list[float] = []
    detect_frame_ms: list[float] = []
    fps = 0.0
    count = 0
    try:
        for frame in _frames(args.source):
            t0 = time.perf_counter()
            update = realtime.feed(frame)
            dt = time.perf_counter() - t0
            (detect_frame_ms if update.detected else frame_ms).append(dt * 1000)
            fps = 1 / dt if fps == 0 else 0.9 * fps + 0.1 * (1 / max(dt, 1e-6))
            if update.result is not None and update.result is not last_result:
                last_result = update.result
                decision_timings.append(last_result.timings_ms)
                emit(
                    {
                        "frame": update.frame_index,
                        **recognition_data(last_result).model_dump(mode="json", by_alias=True),
                    }
                )
            elif update.state is RealtimeState.NO_FACE:
                last_result = None
            if args.output or display_ok:
                _annotate(frame, update, fps)
            if args.output:
                if writer is None:
                    h, w = frame.shape[:2]
                    writer = cv2.VideoWriter(str(args.output), cv2.VideoWriter_fourcc(*"mp4v"), 25.0, (w, h))  # type: ignore[attr-defined]
                writer.write(frame)
            if display_ok:
                try:
                    cv2.imshow("face-recognition (q to quit)", frame)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break
                except cv2.error:
                    display_ok = False
                    sys.stderr.write(
                        "No GUI available (opencv-python-headless). Use --output to save annotated video.\n"
                    )
            count += 1
            if args.max_frames and count >= args.max_frames:
                break
    except KeyboardInterrupt:
        pass
    finally:
        if writer is not None:
            writer.release()
        if display_ok:
            cv2.destroyAllWindows()
        rt.repo.close()
    emit(
        {
            "summary": {
                "frames": count,
                "skippedFrameMs": stage_summary([{"skipped": v} for v in frame_ms]).get("skipped"),
                "processedFrameMs": stage_summary([{"processed": v} for v in detect_frame_ms]).get("processed"),
                "decisionStagesMs": stage_summary(decision_timings),
            }
        }
    )
    return 0


def _decide(rt: Runtime, verify_id: str | None, image: Image, assessment: Assessment) -> RecognitionResult:
    if verify_id:
        return rt.recognition.verify(verify_id, image, assessment)
    return rt.recognition.identify(image, assessment)


def cmd_calibrate_liveness(args: argparse.Namespace) -> int:
    """Score folders of known-real and known-spoof photos taken with YOUR camera, then suggest thresholds."""
    rt = Runtime()
    rt.repo.close()
    scores: dict[str, list[float]] = {"real": [], "spoof": []}
    skipped: dict[str, int] = {"real": 0, "spoof": 0}
    for label, folder in (("real", args.real), ("spoof", args.spoof)):
        for path in list_images(folder, recursive=True):
            probe = rt.pipeline.probe(read_image(path))
            if probe.liveness is not None and probe.liveness.score is not None:
                scores[label].append(probe.liveness.score)
            else:
                skipped[label] += 1  # no face, low quality, or crop out of bounds
    if not scores["real"] or not scores["spoof"]:
        emit(
            {
                "error": "need at least one usable image in both folders",
                "usable": {k: len(v) for k, v in scores.items()},
                "skipped": skipped,
            }
        )
        return 1
    grid = [round(x / 20, 2) for x in range(1, 20)]
    table = [
        {
            "threshold": t,
            "realAccepted": round(sum(s >= t for s in scores["real"]) / len(scores["real"]), 3),
            "spoofAccepted": round(sum(s >= t for s in scores["spoof"]) / len(scores["spoof"]), 3),
        }
        for t in grid
    ]
    # real: lowest threshold letting at most 1% of spoofs through.
    # spoof: highest threshold rejecting at most 1% of real faces.
    real_t = next((r["threshold"] for r in table if r["spoofAccepted"] <= 0.01), None)
    spoof_t = max(
        (
            r["threshold"]
            for r in table
            if sum(s < r["threshold"] for s in scores["real"]) / len(scores["real"]) <= 0.01
        ),
        default=None,
    )
    emit(
        {
            "usable": {k: len(v) for k, v in scores.items()},
            "skipped": skipped,
            "median": {k: round(statistics.median(v), 3) for k, v in scores.items()},
            "table": table,
            "suggest": {"FACE_LIVENESS_REAL_THRESHOLD": real_t, "FACE_LIVENESS_SPOOF_THRESHOLD": spoof_t},
        }
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("download-models", help="download buffalo_l and the liveness model").set_defaults(
        func=cmd_download_models
    )

    e = sub.add_parser("enroll", help="enroll one identity from one or more photos (multi-shot)")
    e.add_argument("identity")
    e.add_argument("paths", nargs="+", type=Path, help="image files and/or folders")
    e.set_defaults(func=cmd_enroll)

    i = sub.add_parser("image", help="process one image")
    i.add_argument("path", type=Path)
    i.add_argument("--verify", metavar="IDENTITY", help="1:1 verify against this identity (default: 1:N identify)")
    i.set_defaults(func=cmd_image)

    b = sub.add_parser("batch", help="process every image in a folder, with per-stage timing summary")
    b.add_argument("folder", type=Path)
    b.add_argument("--verify", metavar="IDENTITY")
    b.add_argument("--recursive", action="store_true")
    b.add_argument("--out", type=Path, help="also write JSON lines here")
    b.set_defaults(func=cmd_batch)

    v = sub.add_parser("video", help="webcam index (0) or video file, with frame skipping and best-frame sampling")
    v.add_argument("source", nargs="?", default="0")
    v.add_argument("--verify", metavar="IDENTITY")
    v.add_argument("--display", action="store_true", help="show a window (needs opencv-python, not headless)")
    v.add_argument("--output", type=Path, help="write the annotated video here (mp4)")
    v.add_argument("--max-frames", type=int, default=0)
    v.set_defaults(func=cmd_video)

    c = sub.add_parser("calibrate-liveness", help="score real/spoof photo folders and suggest liveness thresholds")
    c.add_argument("--real", type=Path, required=True)
    c.add_argument("--spoof", type=Path, required=True)
    c.set_defaults(func=cmd_calibrate_liveness)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
