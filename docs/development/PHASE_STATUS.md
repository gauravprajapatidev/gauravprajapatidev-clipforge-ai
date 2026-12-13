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

**Status:** IN PROGRESS

### Started

- Added a safe FFprobe wrapper that extracts duration, frame size/rate, video/audio codecs, channels, and sample rate.
- Added an FFmpeg wrapper that produces mono 16 kHz PCM WAV for transcription, uses argument arrays without a shell, validates output, and atomically replaces the target.
- Added a lazy WhisperX adapter with word alignment, typed transcript conversion, configurable model/language/device, and CUDA-to-CPU fallback for CUDA or memory errors.
- Added fixture/mocked tests for metadata parsing, WAV extraction arguments/output validation, transcript mapping, and CPU fallback.
- Reviewed WhisperX's stable 3.8.6 release line, license, supported Python range, and Windows CUDA notes. The large inference stack remains uninstalled pending an isolated compatibility check.

### Verification

| Command/check | Result |
| --- | --- |
| `uv --cache-dir .uv-cache run pytest --basetemp .pytest_cache/phase3-start` | 29 passed, 1 upstream Starlette/httpx deprecation warning |
| `uv --cache-dir .uv-cache run ruff check .` | Passed |
| `uv --cache-dir .uv-cache run ruff format --check .` | Passed |

### Remaining gates

- FFmpeg and FFprobe are not installed or on PATH in this environment. Real media probe/extraction tests are not yet possible.
- WhisperX, PyTorch, and model weights are not installed. No real transcription, Windows CUDA, VRAM, or CPU inference claim is made.
- The adapters are not yet invoked by a processing job stage, and transcript data is not persisted. Phase 3 remains in progress.

Next: resolve WhisperX and PyTorch in an isolated Windows environment, install/verify FFmpeg/FFprobe, run a real media fixture through probe and extraction, then run one CPU/GPU transcription smoke test before wiring the stage into orchestration.
