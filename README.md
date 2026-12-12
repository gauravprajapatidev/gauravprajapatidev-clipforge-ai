# ClipForge AI

ClipForge is a local-first video clipping application. Phases 1 and 2 provide project and job management, secure local source uploads, and yt-dlp URL acquisition. AI processing and clip rendering are not available yet.

## Requirements

- Node.js 24+ and pnpm 12+
- Python 3.11+ and uv
- Node.js is used by yt-dlp's JavaScript support for some YouTube URLs
- Windows is the initial target

FFmpeg and AI model dependencies are not required for local upload or progressive URL downloads. FFmpeg is required when a site provides separate audio/video streams that need merging.

## Setup

```powershell
corepack enable
pnpm install
uv sync --all-packages
Copy-Item .env.example .env
```

Start the API:

```powershell
uv run --package clipforge-api uvicorn app.main:app --reload --app-dir services/api
```

Start the frontend in another terminal:

```powershell
pnpm --filter @clipforge/web dev
```

Open `http://localhost:3000`. The API OpenAPI page is `http://127.0.0.1:8000/docs` and health check is `http://127.0.0.1:8000/api/v1/health`.

The API runs on loopback and applies Alembic migrations at startup. Local metadata defaults to `.clipforge-data/clipforge.db`, and media defaults to `.clipforge-data/media`. Configure `CLIPFORGE_DATA_DIR`, `CLIPFORGE_STORAGE_DIR`, `CLIPFORGE_DATABASE_URL`, and `NEXT_PUBLIC_API_BASE_URL` in `.env` as needed. The API host setting accepts loopback addresses only.

## Workspace checks

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
pnpm lint
pnpm typecheck
pnpm build
```

See [Development Guide](docs/development/DEVELOPMENT.md), [API Specification](docs/architecture/API_SPECIFICATION.md), and [Database Schema](docs/architecture/DATABASE_SCHEMA.md).

## Current limits

Project create/list/detail/update/delete and persistent job history are implemented. Uploads support progress and cancellation; URL imports run through the pinned yt-dlp adapter and enforce size limits. Processing job records remain pending until the processing worker phase. Transcription, clip generation, subtitles, rendering, and model management are future phases.
