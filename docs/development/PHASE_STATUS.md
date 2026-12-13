# Development Phase Status

## Phase 0: Repository research and dependency feasibility

**Status:** Audit complete; Windows media/AI integration gates remain open for their relevant phases.

- Audited the repository, versions, Windows tools, NVIDIA driver/GPU, and official dependency metadata.
- The machine has Python 3.11, Node 24, pnpm 12, and an RTX 4050 Laptop GPU reporting 6 GiB VRAM.
- FFmpeg/FFprobe and all AI packages remain uninstalled. No CUDA inference claim is made.
- Details: [Dependency Validation](../operations/DEPENDENCY_VALIDATION.md) and [ADR 0002](../architecture/ADRS/0002-python-and-ai-dependency-baseline.md).

## Phase 1: Application foundation

**Status:** COMPLETE

### Delivered

- FastAPI settings validate port/upload limits, load `CLIPFORGE_` variables, and restrict the API host to loopback.
- SQLAlchemy config creates local data directories, manages sessions, enables SQLite foreign keys, and sets a busy timeout.
- Alembic migrations create the project/job schema and upgrade the earlier scaffold database without dropping existing project rows. API startup applies revisions.
- Project create/list/detail/update/delete endpoints with validation, UUID IDs, 404 handling, and associated job-history deletion.
- Persistent processing job records, allowed status transitions, 0–100 progress constraint, timestamps, cancellation, and history endpoints. No worker is claimed.
- Typed FastAPI response contracts and a centralized browser API client with request timeout and normalized errors.
- Dashboard loads backend project/job counts and records. Project UI supports create, inspect, edit, archive, delete, job record creation, and cancellation.
- Explicit loading, empty, API failure, and application error states.
- Python coverage includes CRUD, request validation, jobs, migration of a fresh/legacy database, and persistence across two API lifespan runs.
- Tailwind v4 PostCSS configuration and frontend lint/typecheck/build now work.
- Security ignores cover environment secrets, local database/runtime data, dependency folders, caches, and generated output. A previously tracked TypeScript build cache was removed from the Git index and left on disk.

### Verification

| Command/check | Result |
| --- | --- |
| `uv --cache-dir .uv-cache run pytest` | 10 passed, 1 upstream Starlette/httpx deprecation warning |
| `uv --cache-dir .uv-cache run ruff check .` | Passed |
| `uv --cache-dir .uv-cache run ruff format --check .` | Passed |
| `pnpm.cmd --filter @clipforge/web lint` | Passed |
| `pnpm.cmd --filter @clipforge/web typecheck` | Passed |
| `pnpm.cmd --filter @clipforge/web build` | Passed; static dashboard route generated |
| `pnpm.cmd --filter @clipforge/web test:e2e` | Passed; 2 Playwright tests in Microsoft Edge cover project/job flows and the API failure state |
| Alembic migration test | Passed on clean temporary SQLite and legacy scaffold SQLite |
| API persistence restart test | Passed using a temporary SQLite file and two TestClient lifespan runs |
| Git hygiene inspection | No tracked `.env`, runtime database, virtual environment, dependency tree, or >5 MB files found; working tree contains expected uncommitted implementation changes |

uv uses `.uv-cache` because the default cache under the user profile is inaccessible in this sandbox. The exact `uv run` operations succeeded with that cache override.

### Known limitations

- No worker queue or execution exists. Creating a job records `PENDING`; it does not simulate progress.
- Generated clip count remains zero because Phase 1 has no clip entity or processing capability.
- Browser-driven checks cover project/job flows and the API failure state. They do not exercise media processing, which is outside Phase 1.
- One deprecation warning comes from the installed Starlette TestClient integration with httpx.
- `.git` is read-only in the managed workspace. The tracked build cache was removed from the index with the approved command; no commit was created.

## Phase 2: Secure source acquisition

**Status:** COMPLETE for local upload and mocked URL acquisition acceptance. Live public-site extraction was not exercised.

### Delivered

- Added `source_videos` persistence and Alembic revision `0002_sources`, including a nullable source foreign key for processing jobs.
- Added local source upload initialization, bounded streaming upload, per-source byte progress, cancellation, and cleanup of partial files.
- Validated supported video filename/container signatures and configured size limits before moving files into `CLIPFORGE_STORAGE_DIR`.
- Added source list/detail APIs and job-to-ready-source validation. Project deletion removes source files and metadata.
- Added HTTPS URL validation and DNS checks; URL downloads use the pinned yt-dlp adapter, retries, timeouts, size limits, progress hooks, and cancellation.
- Added a temporary loopback CONNECT proxy that checks and pins each HTTPS destination to a globally routable IP, including redirected/CDN requests.
- Added a source intake UI with upload progress/cancellation, URL import status, and failure reporting.
- API startup marks unfinished acquisitions failed and removes partial files after a restart.
- Pinned `yt-dlp[default]==2026.12.6`; upstream metadata lists Python >=3.11, Windows-compatible pure Python packaging, and Unlicense. See [Dependency Validation](../operations/DEPENDENCY_VALIDATION.md).

### Verification

| Command/check | Result |
| --- | --- |
| `uv --cache-dir .uv-cache run pytest --basetemp .pytest_cache/phase2-finalaccept` | 22 passed, 1 upstream Starlette/httpx deprecation warning |
| `uv --cache-dir .uv-cache run ruff check .` | Passed |
| `uv --cache-dir .uv-cache run ruff format --check .` | Passed |
| `pnpm.cmd --filter @clipforge/web lint` | Passed |
| `pnpm.cmd --filter @clipforge/web typecheck` | Passed |
| `pnpm.cmd --filter @clipforge/web build` | Passed; static dashboard route generated |
| `pnpm.cmd --filter @clipforge/web test:e2e` | 3 passed; project/job UI, API failure state, video upload, and HTTP URL rejection |
| Alembic migration tests | Passed on fresh and legacy SQLite databases with `0002_sources` |
| yt-dlp adapter tests | Passed with a local fake downloader; no public-site download was run |

### Known limitations

- URL extraction runs as an in-memory FastAPI background task. Restart recovery reports it failed; the task is not resumed automatically.
- The media file check validates extension and container signature, not full decode integrity. FFprobe validation remains future work.
- FFmpeg is not installed. Sources requiring separate audio/video streams cannot be merged until it is installed; the adapter currently selects a single-file format.
- Remote extractor compatibility can change. A live source URL was not tested in this environment.
- Jobs can reference ready sources but remain pending; transcription, discovery, rendering, and clip export are not part of Phase 2.
- Starlette emits one upstream httpx TestClient deprecation warning.

## Phase 3: Media analysis and transcription

**Status:** IMPLEMENTATION COMPLETE; local runtime acceptance remains blocked on machine dependencies and real inference.

### Delivered

- FFmpeg/FFprobe paths resolve from explicit settings, `CLIPFORGE_FFMPEG_PATH` / `CLIPFORGE_FFPROBE_PATH`, then PATH. A diagnostic checks execution, version, PCM encoder, and FFprobe JSON output (`uv run --package clipforge-worker python -m clipforge.media.diagnostics`).
- Typed media analysis stores duration, size, container, video/audio presence and codecs, dimensions, frame rates/VFR, pixel format, rotation, and audio stream metadata. A decode pass rejects corrupt/truncated video before transcription.
- Audio extraction uses argument arrays, bounded file-backed subprocess output, timeouts/cancellation, validates a nonempty mono 16 kHz signed 16-bit PCM WAV, and atomically replaces output only after validation.
- Added a new Alembic revision for source media metadata and per-job transcripts. The isolated worker claims persistent pending jobs through the existing pipeline abstraction, advances analysis/transcription stages, stores word-level output, records failures/cancellation, and marks interrupted `RUNNING` jobs failed on worker restart. Read transcript data at `GET /api/v1/jobs/{job_id}/transcript`.
- Added `services/transcriber/pyproject.toml` and its independent `uv.lock`. Resolution succeeded for Python 3.11/Windows with WhisperX 3.8.6, PyTorch/torchvision/torchaudio 2.8.0/0.23.0/2.8.0 CUDA 12.8 wheels, CTranslate2 4.9.3, faster-whisper 1.2.1, Pyannote Audio 4.2.0, and TorchCodec 0.7.0. Lock resolution does not install packages or verify runtime inference.
- Install the AI environment with `uv sync --project services/transcriber`; start its persistent worker with `uv run --project services/transcriber clipforge-process-jobs`.

### Local machine setup

The current machine has not had FFmpeg/FFprobe or AI packages installed. Get a Windows build from a provider linked by the [FFmpeg download page](https://ffmpeg.org/download.html), extract it, and either add its `bin` directory to PATH or set the two `CLIPFORGE_*_PATH` values to `ffmpeg.exe` and `ffprobe.exe`. For the current PowerShell session:

```powershell
$env:CLIPFORGE_FFMPEG_PATH = 'C:\tools\ffmpeg\bin\ffmpeg.exe'
$env:CLIPFORGE_FFPROBE_PATH = 'C:\tools\ffmpeg\bin\ffprobe.exe'
uv run --package clipforge-worker python -m clipforge.media.diagnostics
```

Use Windows Environment Variables to persist those values or add the `bin` directory to user PATH, then restart the terminal. No binaries are downloaded by ClipForge.

WhisperX's Windows CUDA guide calls for CUDA Toolkit 12.8. The resolved lock pins the matching PyTorch CUDA 12.8 wheels. CTranslate2 documents separate CUDA/cuDNN runtime requirements for GPU speech recognition, so Torch wheel resolution alone does not establish GPU readiness. It does not establish compatibility with the installed driver/toolkit or the RTX 4050 until the runtime smoke test passes. Run CPU and CUDA inference against the same short local sample, record latency and peak VRAM/RAM, and confirm CPU fallback on GPU OOM before enabling automatic processing.

### Verification state

The Phase 3 automated tests cover the local metadata and extraction contracts with deterministic fake subprocesses, plus API migration and transcript persistence. Real FFmpeg media decode/extraction, WhisperX CPU/CUDA inference, model download, and measured resource use are not claimed until the relevant dependencies and local media fixture are available. The pasted acceptance prompt ends at “Validate the” in Task E, so its remaining hardware acceptance criteria were not available.
