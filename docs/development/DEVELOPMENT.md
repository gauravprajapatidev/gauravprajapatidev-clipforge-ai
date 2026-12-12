# Development Guide

## Prerequisites

- Node.js 24 or newer and pnpm 12.
- Python 3.11 and uv.
- yt-dlp is installed from the pinned worker download extra by `uv sync --all-packages`.
- FFmpeg is not required for uploads or progressive downloads; merging separate streams requires it.

## Install

```powershell
corepack enable
pnpm install
uv sync --all-packages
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

The API and worker are separate runtime processes. Phase 2 uses yt-dlp in the acquisition adapter for URL import; it does not start the processing pipeline. Pending jobs remain unprocessed.

Uploads initialize a source record, then send the raw file body to `PUT /api/v1/sources/{id}/content`. The web client uses XHR to show browser upload progress and can cancel the request. URL import returns an acquisition record immediately and the API reports progress through `GET /api/v1/sources/{id}`. If the API restarts during an acquisition, that in-memory task does not resume; submit the source again after it fails.
