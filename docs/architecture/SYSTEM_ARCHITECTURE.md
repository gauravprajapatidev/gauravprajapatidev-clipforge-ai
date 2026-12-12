# System Architecture

## Context

ClipForge AI is a local-first application that turns permitted long-form source videos into vertical short-form clips.

## Architectural style

A modular monolith with a separately executable Python worker. The frontend communicates with FastAPI over localhost HTTP and WebSocket. SQLite stores application metadata; media and model assets live on disk.

## Main boundaries

- Web: presentation and user interaction.
- API: validation, persistence, job submission, event delivery.
- Worker: media acquisition and CPU/GPU processing.
- Adapters: yt-dlp, ClipsAI, WhisperX, Pyannote, FFmpeg.
- Storage: source media, intermediate artifacts, models, final exports.

## Phase 1 runtime

- Next.js reads typed project, job, health, and dashboard responses through one browser API client.
- FastAPI validates requests, uses SQLAlchemy sessions, and stores projects and job history in SQLite.
- Alembic applies schema revisions at API startup. The initial revision also upgrades the earlier scaffold project table without discarding existing projects.
- Job creation records `PENDING` state only. There is no worker queue or processing progress until a later phase.
- The backend defaults to loopback binding. CORS is limited to local web origins.

## Reliability principles

- Persistent job state.
- Stage-level checkpoints.
- Idempotent stage handlers.
- Explicit cancellation and retry.
- No expensive inference inside HTTP request handlers.
- CPU/fallback paths where feasible.
