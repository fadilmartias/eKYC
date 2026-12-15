# Progress Tracker

Single source of truth for work status. Newest entries first within each section.

## Current Plan

**Goal:** Face recognition service (FastAPI + InsightFace buffalo_l) with quality gate, pluggable liveness, multi-shot enroll, verify/identify, batch/video CLI, per-stage timings.
**Scope / decisions:**
- Layout `src/app/{domain,application,infrastructure,delivery}` (user asked `src/`, standards ask `app/`; `src/app` satisfies both).
- Python `>=3.13` (3.15 is beta, no wheels for onnxruntime/insightface).
- Ports as `typing.Protocol`; InsightFace, liveness, SQLite repo are adapters. A pgvector repo is a new adapter of `EmbeddingRepository`.
- Default liveness = InsightFace's official `liveness.onnx` behind the `LivenessChecker` port.
- Auth: static API key (`X-API-Key`), constant-time compare. Single tenant.
- Kept own body-limit middleware: FastAPI's native `max_body_size` answers with a bare 413 outside the error envelope.
**Out of scope:** Taskiq queue, Redis rate limit, PASETO, Postgres/pgvector adapter, active (challenge-response) liveness, duplicate-face check on enroll.

## Todo

- [ ] T-008 Run `docker compose up --build` smoke check | priority: med | tests: Docker is not installed on the dev machine; files are unverified
- [ ] T-009 Measure liveness accuracy on a real attack set (print/screen) and tune default thresholds | priority: high | tests: `calibrate-liveness` on user's data

## In Progress

_(empty)_

## Done

- [x] T-012 List and delete enrolled identities from any time: `GET /v1/identities` (ids only, sorted) + `IdentityService.list_ids` + `/demo` panel with per-row confirm delete | done: 2026-12-14 | summary: delete was only reachable right after enrolling; OpenAPI export regenerated; list refreshes after enroll and delete; clicked through in Chrome (list, cancel, delete, bad key, empty state) | tests: tests/application/test_services.py, tests/delivery/test_api.py, tests/delivery/test_openapi.py | files: src/app/application/services.py, src/app/delivery/http/schemas.py, src/app/delivery/http/routers/identities.py, src/app/delivery/web/demo.html, openapi/internal.json, README.md
- [x] T-011 `/demo` UX pass (ui-skills baseline-ui, clarify, critique lens): mode cards with plain descriptions, one-step search from camera or file, field-level errors, first-use empty state, exit buttons (enroll from no-gallery or unknown ID), delete confirm, camera oval guide, sticky result with technical detail collapsed | done: 2026-12-14 | summary: re-clicked in Chrome at desktop and 390px, camera via stubbed getUserMedia | tests: tests/delivery/test_demo_page.py | files: src/app/delivery/web/demo.html, README.md
- [x] T-010 Browser test page `/demo` (camera + file picker; identify, verify, enroll) | done: 2026-12-14 | summary: static HTML served with per-request CSP nonce, mounted only outside production, excluded from OpenAPI; clicked through in Chrome (empty key, bad id, enroll, duplicate 409, verify, identify, bad key 401, no face, invalid image, delete, mobile and desktop width); camera paths verified with a stubbed getUserMedia because no webcam or permission prompt answer in automation | tests: tests/delivery/test_demo_page.py | files: src/app/delivery/web/demo.html, src/app/delivery/http/routers/demo.py, src/app/main.py
- [x] T-007 Dockerfile (dev/server targets), compose.yaml, .dockerignore, .env.example, README | done: 2026-12-14 | summary: pinned python:3.13-slim-bookworm + uv, non-root, exec-form CMD, healthcheck; .env.example keys match Settings | tests: env-vs-Settings key check (manual) | files: Dockerfile, compose.yaml, README.md
- [x] T-006 CLI: enroll, image, batch, video (frame skip, tracking, best-frame), calibrate-liveness, download-models | done: 2026-12-14 | summary: smoke-tested on real models (single, batch, mp4) | tests: tests/application/test_realtime.py + manual runs | files: scripts/face_cli.py, src/app/application/realtime.py
- [x] T-005 HTTP delivery: envelope, i18n errors, ASGI middleware, API-key auth, routers, openapi export | done: 2026-12-14 | summary: live server smoke-tested with curl | tests: tests/delivery/test_api.py, test_wiring.py, test_openapi.py | files: src/app/delivery/http/, src/app/main.py, openapi/internal.json
- [x] T-004 Infrastructure: settings, InsightFace engine + liveness adapter, SQLite repo, image decode, JSON logging | done: 2026-12-14 | summary: real-model integration tests pass | tests: tests/infrastructure/*, tests/integration/test_real_models.py | files: src/app/infrastructure/
- [x] T-003 Application: pipeline, enroll/verify/identify services, realtime recognizer | done: 2026-12-14 | summary: stages stop early, per-stage timings | tests: tests/application/test_pipeline.py, test_services.py, test_realtime.py | files: src/app/application/
- [x] T-002 Quality gate + match decision | done: 2026-12-14 | summary: size/score/pose/blur reasons; inclusive grey zone | tests: tests/application/test_quality.py, tests/domain/test_matching.py | files: src/app/application/quality.py, src/app/domain/matching.py
- [x] T-001 Domain: embedding math, entities, errors | done: 2026-12-14 | summary: L2 norm, mean of normalized shots, cosine | tests: tests/domain/test_embedding.py | files: src/app/domain/
