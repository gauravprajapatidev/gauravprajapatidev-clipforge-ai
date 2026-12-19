# ClipForge AI

ClipForge AI is a local-first video clipping application for Windows. It supports project-based video uploads and public HTTPS URL acquisition, WhisperX transcription, AI clip discovery, manual clip selection, FFmpeg rendering, and a local clip library with individual and ZIP downloads.

## Requirements

- Windows 10/11 (initial target)
- Node.js 24+ and pnpm 12+
- Python 3.11+ and uv
- FFmpeg and FFprobe available on `PATH` (or configured with `CLIPFORGE_FFMPEG_PATH` and `CLIPFORGE_FFPROBE_PATH`)
- NVIDIA CUDA-capable GPU recommended for WhisperX; CPU inference is also supported
- Node.js is used by yt-dlp JavaScript support for some YouTube URLs

## Setup

```powershell
corepack enable
pnpm install
uv sync --all-packages
uv sync --project services/transcriber --locked
Copy-Item .env.example .env
```

The transcriber has its own isolated environment and lockfile. Do not merge its AI dependency tree into the API environment.

## Start the application

Run each command in a separate PowerShell terminal from the repository root.

**Terminal 1 — API**

```powershell
uv run --package clipforge-api uvicorn app.main:app --reload --app-dir services/api
```

**Terminal 2 — Web application**

```powershell
pnpm --filter @clipforge/web dev
```

**Terminal 3 — Persistent media worker**

```powershell
uv run --no-sync --project services/transcriber clipforge-process-jobs
```

Open `http://localhost:3000`. API docs are at `http://127.0.0.1:8000/docs`; API health is `http://127.0.0.1:8000/api/v1/health`; worker health is `http://127.0.0.1:8000/api/v1/worker/health`. Keep all three processes running while using the application.

## Basic clipping workflow

1. Create or select a project.
2. Upload a local video or import a supported public HTTPS video URL.
3. Wait until the source status is `READY`.
4. To use AI suggestions, select **Find clips** and wait for transcription and discovery to finish. Review candidates and render one, or select **Edit range** to adjust its timestamps in the manual editor.
5. To clip without AI, select **Create clip manually** on any ready source. Preview the video, set start/end seconds (or use the playhead buttons), choose the output aspect ratio, and render.
6. Preview completed clips in the Clip library, download individual MP4 files, or select multiple clips and download a ZIP.

Manual clips do not require an AI job or transcript. The current renderer supports MP4/H.264 with AAC when the source has audio. It uses centered scale-to-fill cropping for the selected output dimensions; speaker tracking and burned-in captions are not yet included.

## Workspace checks

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
pnpm lint
pnpm typecheck
pnpm build
pnpm --filter @clipforge/web test:e2e
```

## Local data

The default database is `.clipforge-data/clipforge.db`; source media and rendered clips are stored below `.clipforge-data/media`. Configure `CLIPFORGE_DATA_DIR`, `CLIPFORGE_STORAGE_DIR`, `CLIPFORGE_DATABASE_URL`, `CLIPFORGE_MAX_UPLOAD_MB`, and `NEXT_PUBLIC_API_BASE_URL` as required. The API binds to loopback only.

## Current limitations

- Phase 4 candidate quality still requires human audio review, including the previously observed Hindi zero-candidate case.
- The manual editor accepts timestamps in seconds; it is not yet a frame-accurate nonlinear timeline editor.
- Reframing is centered crop; speaker-aware tracking is deferred.
- Captions/subtitle burn-in are deferred.
- Full real-media end-to-end acceptance on the target Windows machine is still required after applying the latest manual-clipping changes.
