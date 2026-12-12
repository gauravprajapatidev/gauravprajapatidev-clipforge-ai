# Development Guide

## Prerequisites

- Node.js 24 or newer and pnpm 12.
- Python 3.11 and uv.
- FFmpeg is not needed for the Phase 1 project/job foundation.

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

The UI is at `http://localhost:3000`; API docs are at `http://127.0.0.1:8000/docs`. The API binds to loopback by default and applies pending Alembic migrations on startup. The default database is `.clipforge-data/clipforge.db`.

Set `CLIPFORGE_DATA_DIR` and `CLIPFORGE_DATABASE_URL` in `.env` to change local data and database locations. Set `NEXT_PUBLIC_API_BASE_URL` to change the browser API origin. The backend refuses non-loopback host values.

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

The API and worker are separate runtime processes. Phase 1 persists pending job records but does not execute them.
