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

**Status:** IMPLEMENTATION COMPLETE; visible media, CPU, CUDA, and persistent-worker smoke checks passed.

### Delivered

- FFmpeg/FFprobe paths resolve from explicit settings, `CLIPFORGE_FFMPEG_PATH` / `CLIPFORGE_FFPROBE_PATH`, then PATH. A diagnostic checks execution, version, PCM encoder, and FFprobe JSON output (`uv run --package clipforge-worker python -m clipforge.media.diagnostics`).
- Typed media analysis stores duration, size, container, video/audio presence and codecs, dimensions, frame rates/VFR, pixel format, rotation, and audio stream metadata. A decode pass rejects corrupt/truncated video before transcription.
- Audio extraction uses argument arrays, bounded file-backed subprocess output, timeouts/cancellation, validates a nonempty mono 16 kHz signed 16-bit PCM WAV, and atomically replaces output only after validation.
- Added a new Alembic revision for source media metadata and per-job transcripts. The isolated worker claims persistent pending jobs through the existing pipeline abstraction, advances analysis/transcription stages, stores word-level output, records failures/cancellation, and marks interrupted `RUNNING` jobs failed on worker restart. Read transcript data at `GET /api/v1/jobs/{job_id}/transcript`.
- Added `services/transcriber/pyproject.toml` and its independent `uv.lock`. Installed Python 3.11/Windows with WhisperX 3.8.6, PyTorch/torchvision/torchaudio 2.8.0/0.23.0/2.8.0 CUDA 12.8 wheels, CTranslate2 4.9.3, faster-whisper 1.2.1, Pyannote Audio 4.2.0, and TorchCodec 0.7.0. Lock and install are isolated from the API `.venv`.
- The transcription runtime passes a real CPU and CUDA run on an 11-second English speech clip using WhisperX `tiny`: both returned 22 aligned words. The persistent worker then processed an 11-second local video with the default `base` model on CUDA, persisted 22 words, and completed the job at 100%.
- The detected device is NVIDIA GeForce RTX 4050 Laptop GPU; Torch reports CUDA 12.8 and available, and CTranslate2 reports one CUDA device. Peak RAM/VRAM was not sampled.
- Start the persistent worker with `uv run --project services/transcriber clipforge-process-jobs`.

### Local machine setup

FFmpeg 9.1 Essentials from Chocolatey is on PATH (`C:\ProgramData\chocolatey\bin\ffmpeg.EXE` and `ffprobe.EXE`). The diagnostic reports both available, version 9.1, the `pcm_s16le` encoder, FFprobe JSON support, and `Media processing: Ready: true`. Explicit `CLIPFORGE_*_PATH` settings are optional while PATH resolves both programs. To override them for a PowerShell session:

```powershell
$env:CLIPFORGE_FFMPEG_PATH = 'C:\tools\ffmpeg\bin\ffmpeg.exe'
$env:CLIPFORGE_FFPROBE_PATH = 'C:\tools\ffmpeg\bin\ffprobe.exe'
uv run --package clipforge-worker python -m clipforge.media.diagnostics
```

Use Windows Environment Variables to persist those overrides. No binaries are downloaded by ClipForge.

Real media smoke checks passed on generated local fixtures: a one-second MP4 probed as 320×240 MPEG-4/AAC, full video decode succeeded, and extraction produced a 32,078-byte mono 16 kHz signed 16-bit WAV. A silent MP4 was identified with `has_audio: false`; a truncated MP4 was rejected by FFprobe (`moov atom not found`).

The WhisperX Windows setup guide calls for CUDA Toolkit 12.8; the installed CUDA 12.8 Torch wheel and CTranslate2 runtime both passed actual inference without `nvcc` present. CPU and CUDA `tiny` runs returned the same 22 word-aligned tokens. The persistent default-model worker also passed on CUDA. A non-blocking Pyannote warning remains: TorchCodec 0.7.0 could not load its Windows FFmpeg decoder DLLs with FFmpeg 9.1. ASR and alignment passed, but diarization/TorchCodec decoding has not been validated. Peak VRAM/RAM profiling and the remainder of Task E are open; the pasted prompt ends mid-sentence after “Validate the”.

### Verification state

The Phase 3 automated tests cover media metadata/extraction, cancellation/timeouts, API migration, transcript persistence, worker completion, and restart recovery. Real FFmpeg probe/decode/extraction and real CPU/CUDA WhisperX inference were also exercised. Remaining scope is limited to peak resource profiling, TorchCodec-backed Pyannote operations, and hardware acceptance details omitted because the pasted prompt ends at “Validate the” in Task E.

## Phase 4: Intelligent clip discovery and candidate ranking

**Status:** Implementation added; Phase 4 verification has not been run.

### Delivered

- Extended the persistent worker pipeline through transcript validation, discovery, ranking, overlap suppression, and candidate persistence.
- Added a lazy ClipsAI adapter that converts Phase 3 word timings into ClipsAI's transcript shape without retranscribing. ClipsAI failures or missing packages fall back to local sentence and pause boundaries.
- Added transcript-only ranking signals for hooks, completeness, information value, intensity, standalone context, and endings. Candidates include their score breakdown and are de-duplicated by temporal overlap.
- Added Alembic revision `0004_clip_candidates`, candidate listing and review APIs, and Keep/Discard review controls in the dashboard.
- Added a source-specific **Find clips** action and progress polling for queued jobs.

### ClipsAI compatibility assessment

PyPI currently publishes ClipsAI 0.2.1 (MIT, Python >=3.9). Its package metadata brings in Torch, Pyannote, Sentence Transformers, MediaPipe, OpenCV, and other broad dependencies. That graph has not been installed or runtime-verified with the working Phase 3 Windows CUDA environment. The integration therefore stays optional and isolated behind an adapter; normal discovery remains local and does not require a ClipsAI install or cloud inference. The adapter uses ClipsAI's `ClipFinder`/`Transcription` API and existing aligned words when that optional package is usable.

### Verification

No Phase 4 tests, lint, or frontend build were run in this change. The Phase 3 environment and its separate transcription lock were left untouched. Root `uv.lock` was updated for the optional ClipsAI extra only.
