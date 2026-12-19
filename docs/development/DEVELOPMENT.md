# Development Guide

## Prerequisites

- Node.js 24 or newer and pnpm 12.
- Python 3.11 and uv.
- yt-dlp is installed from the pinned worker download extra by `uv sync --all-packages`.
- FFmpeg and FFprobe are required to analyze sources and render clips. Check them with `uv run --package clipforge-worker python -m clipforge.media.diagnostics`.
- The transcription worker uses the separate `services/transcriber` environment; install it with `uv sync --project services/transcriber --locked`.

## Install

```powershell
corepack enable
pnpm install
uv sync --all-packages
uv sync --project services/transcriber --locked
Copy-Item .env.example .env
```

## Run locally

Start the API in one terminal:

```powershell
uv run --package clipforge-api uvicorn app.main:app --reload --app-dir services/api
```

Start the web app in another terminal:

```powershell
pnpm --filter @clipforge/web dev
```

Start the persistent transcription/render worker in a third terminal:

```powershell
uv run --no-sync --project services/transcriber clipforge-process-jobs
```

Keep the API, web app, and worker running while processing jobs. The worker uses the same `.env` and database as the API; the transcription project's Python dependencies remain isolated from the API environment. The first transcription may download model files, so configure a persistent Hugging Face cache and access if the selected model requires it.

The UI is at `http://localhost:3000`; API docs are at `http://127.0.0.1:8000/docs`. The API binds to loopback by default and applies pending Alembic migrations on startup. The default database is `.clipforge-data/clipforge.db`; source media is stored in `.clipforge-data/media`.

Set `CLIPFORGE_DATA_DIR`, `CLIPFORGE_STORAGE_DIR`, `CLIPFORGE_MAX_UPLOAD_MB`, and `CLIPFORGE_DATABASE_URL` in `.env` to change local data, media, upload limit, and database locations. Set `NEXT_PUBLIC_API_BASE_URL` to change the browser API origin. The backend refuses non-loopback host values.

## Checks

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
pnpm lint
pnpm typecheck
pnpm build
pnpm --filter @clipforge/web test:e2e
```

In restricted environments where uv cannot write its default user cache, set `UV_CACHE_DIR` to a writable local directory before running those commands.

The browser acceptance test uses the installed Microsoft Edge channel, the local `.venv`, ports 3100/8100, and an isolated `.clipforge-e2e` database. It checks project CRUD, job cancellation, and the local API failure message.

## Migrations

The API upgrades to Alembic `head` during startup. To inspect or run migrations manually from the repository root:

```powershell
uv run --package clipforge-api alembic -c services/api/alembic.ini current
uv run --package clipforge-api alembic -c services/api/alembic.ini upgrade head
```

The API, web app, and processing worker are separate runtime processes. URL import uses yt-dlp in the API acquisition task; the processing worker handles analysis, transcription, discovery, and rendering. Run the media diagnostic before submitting a job. The dashboard processing metric and `GET /api/v1/worker/health` use a worker heartbeat. A healthy heartbeat indicates the worker process is alive; it does not guarantee that media dependencies or a particular job are healthy.

Uploads initialize a source record, then send the raw file body to `PUT /api/v1/sources/{id}/content`. The web client uses XHR to show browser upload progress and can cancel the request. URL import returns an acquisition record immediately and the API reports progress through `GET /api/v1/sources/{id}`. If the API restarts during an acquisition, that in-memory task does not resume; submit the source again after it fails.
