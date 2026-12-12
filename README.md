# ClipForge AI

ClipForge is a local-first video clipping application. Phase 1 provides the application foundation: a Next.js workspace for projects and job history, a FastAPI backend, and SQLite persistence with Alembic migrations. Video acquisition and AI processing are not available yet.

## Requirements

- Node.js 24+ and pnpm 12+
- Python 3.11+ and uv
- Windows is the initial target

FFmpeg and AI model dependencies are not needed to run the Phase 1 application.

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

The API runs on loopback and applies Alembic migrations at startup. Local metadata defaults to `.clipforge-data/clipforge.db`. Configure `CLIPFORGE_DATA_DIR`, `CLIPFORGE_DATABASE_URL`, and `NEXT_PUBLIC_API_BASE_URL` in `.env` as needed. The API host setting accepts loopback addresses only.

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

Project create/list/detail/update/delete and persistent job history are implemented. Job records remain pending until a worker exists. Upload, URL acquisition, transcription, clip generation, subtitles, rendering, and model management are future phases.
