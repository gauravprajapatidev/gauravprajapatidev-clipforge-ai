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

## Runtime

- Next.js reads typed project, job, health, and dashboard responses through one browser API client.
- FastAPI validates requests, uses SQLAlchemy sessions, and stores projects, sources, and job history in SQLite.
- Alembic applies schema revisions at API startup. Revisions preserve the earlier scaffold projects and add source metadata plus the optional job/source relationship.
- Local uploads stream to a staging file under the configured media directory; size/container validation precedes the atomic move to the project source directory.
- URL imports use the worker's yt-dlp adapter with retries, progress hooks, size limits, and cancellation. The API checks HTTPS URLs and rejects hosts that resolve to non-public addresses.
- Source-backed jobs move through media analysis, WhisperX transcription, transcript validation, ClipsAI or local boundary discovery, transcript-based scoring, overlap suppression, and persisted candidate review.
- ClipsAI is an optional adapter because its dependency graph has not been verified in the Phase 3 Windows inference environment. The local fallback uses aligned word timings and sentence/pause boundaries.
- Candidate records remain reviewable as `PENDING`, `KEEP`, or `DISCARD`; final video rendering is not connected yet.
- The backend defaults to loopback binding. CORS is limited to local web origins.

## Reliability principles

- Persistent job state.
- Stage-level checkpoints.
- Idempotent stage handlers.
- Explicit cancellation and retry.
- No expensive inference inside HTTP request handlers.
- CPU/fallback paths where feasible.
