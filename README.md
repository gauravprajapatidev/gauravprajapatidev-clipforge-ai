# ClipForge AI

Local-first automated vertical video clipping starter.

## Current scope

This is a **base project scaffold**, not a completed clipping engine. It provides:
- Next.js frontend shell
- FastAPI backend with health and project endpoints
- Python worker package with typed pipeline contracts and stage orchestration skeleton
- SQLite + SQLAlchemy persistence
- pnpm workspace and Turbo configuration
- Initial architecture and development documentation

AI integrations (yt-dlp, ClipsAI, WhisperX, Pyannote) are intentionally isolated behind adapters and are not falsely represented as production-ready.

## Prerequisites

- Node.js 24+
- pnpm 12+
- Python 3.11+ (3.12 recommended after dependency compatibility validation)
- uv
- FFmpeg and FFprobe (install separately and add to PATH)
- NVIDIA driver/CUDA environment if GPU inference is desired

## Setup

```bash
corepack enable
pnpm install
uv sync --all-packages
cp .env.example .env
```

Start the API:

```bash
uv run --package clipforge-api uvicorn app.main:app --reload --app-dir services/api
```

Start the frontend:

```bash
pnpm --filter @clipforge/web dev
```

Open:
- Frontend: http://localhost:3000
- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/api/v1/health

## Workspace commands

```bash
pnpm dev
pnpm build
pnpm lint
pnpm typecheck
pnpm format
pnpm format:check

uv run pytest
uv run ruff check .
uv run ruff format --check .
```

## Local storage

By default, runtime data is stored under `./.clipforge-data`. Set `CLIPFORGE_DATA_DIR` to change it. Runtime media and model files must not be committed.

## Next implementation milestones

1. Validate Windows dependency compatibility for yt-dlp, FFmpeg, WhisperX, ClipsAI, and Pyannote.
2. Implement source ingestion and safe URL validation.
3. Add persistent job queue and resumable stage checkpoints.
4. Implement transcription and candidate discovery adapters.
5. Implement ranking, reframing, subtitle composition, rendering, and output QC.
6. Add GPU resource management and Windows desktop packaging.
