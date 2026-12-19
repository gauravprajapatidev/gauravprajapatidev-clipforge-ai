# Development Phase Status

## Current readiness

Phases 5–8 are complete, and the local application workflows are implemented. The project is not fully accepted for unattended use: Phase 4 still needs human audio judgments and an evidence-based Hindi discovery decision; Phase 0/3 still have peak-memory and optional decoder compatibility checks open. The developer guide documents the API, web, and separate transcription-worker run commands. The dashboard and `/worker/health` now use a periodic worker heartbeat; this confirms process liveness only. Phase 9 manual clipping has been implemented in code but still requires frontend build/E2E and real Windows media acceptance.

Local runtime spot-check (2026-12-18): FFmpeg/FFprobe diagnostics report ready; the isolated worker CLI responds; WhisperX imports from the transcriber environment with Torch 2.8.0+cu128 and CUDA available. This confirms the local dependencies load, but does not replace a fresh end-to-end user-media run or Phase 4 audio acceptance.

## Phase 0: Repository research and dependency feasibility

**Status:** Audit complete; peak inference memory measurement remains open.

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

**Status:** IMPLEMENTATION COMPLETE; visible media, CPU, CUDA, and persistent-worker smoke checks passed. Peak memory and Pyannote/TorchCodec decoder compatibility remain open.

### Delivered

- FFmpeg/FFprobe paths resolve from explicit settings, `CLIPFORGE_FFMPEG_PATH` / `CLIPFORGE_FFPROBE_PATH`, then PATH. A diagnostic checks execution, version, PCM encoder, and FFprobe JSON output (`uv run --package clipforge-worker python -m clipforge.media.diagnostics`).
- Typed media analysis stores duration, size, container, video/audio presence and codecs, dimensions, frame rates/VFR, pixel format, rotation, and audio stream metadata. A decode pass rejects corrupt/truncated video before transcription.
- Audio extraction uses argument arrays, bounded file-backed subprocess output, timeouts/cancellation, validates a nonempty mono 16 kHz signed 16-bit PCM WAV, and atomically replaces output only after validation.
- Added a new Alembic revision for source media metadata and per-job transcripts. The isolated worker claims persistent pending jobs through the existing pipeline abstraction, advances analysis/transcription stages, stores word-level output, records failures/cancellation, and marks interrupted `RUNNING` jobs failed on worker restart. Read transcript data at `GET /api/v1/jobs/{job_id}/transcript`.
- Added `services/transcriber/pyproject.toml` and its independent `uv.lock`. Installed Python 3.11/Windows with WhisperX 3.8.6, PyTorch/torchvision/torchaudio 2.8.0/0.23.0/2.8.0 CUDA 12.8 wheels, CTranslate2 4.9.3, faster-whisper 1.2.1, Pyannote Audio 4.2.0, and TorchCodec 0.7.0. Lock and install are isolated from the API `.venv`.
- The transcription runtime passes a real CPU and CUDA run on an 11-second English speech clip using WhisperX `tiny`: both returned 22 aligned words. The persistent worker then processed an 11-second local video with the default `base` model on CUDA, persisted 22 words, and completed the job at 100%.
- The detected device is NVIDIA GeForce RTX 4050 Laptop GPU; Torch reports CUDA 12.8 and available, and CTranslate2 reports one CUDA device. Peak RAM/VRAM was not sampled.
- Start the persistent worker after syncing with `uv sync --project services/transcriber --locked`; run it with `uv run --no-sync --project services/transcriber clipforge-process-jobs`.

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

**Status:** PARTIALLY COMPLETE — implementation and automated acceptance pass; real-media quality is partially validated and ClipsAI runtime remains unverified.

The implementation audit confirmed the documented discovery, validation, refinement, scoring, deduplication, persistence, and review behavior, and found that the worker re-transcribes every claimed job instead of reusing a persisted transcript. On 2026-12-18, the three user-supplied YouTube sources completed the current Phase 4 worker: the educational and conversation runs each produced ten candidates and had five candidates manually reviewed through the API; the monologue produced zero candidates despite 812 transcript words. Manual review found high-scoring poor/nested candidates, and no audio playback review was performed. The results, source metadata, timings, and failure separation are in the [acceptance report](../operations/PHASE4_ACCEPTANCE.md). Phase 4 remains PARTIALLY COMPLETE.

### Delivered

- Extended the persistent worker pipeline through transcript validation, discovery, ranking, overlap suppression, and candidate persistence.
- Added a lazy ClipsAI adapter that converts Phase 3 word timings into ClipsAI's transcript shape without retranscribing. ClipsAI failures or missing packages fall back to local sentence and pause boundaries.
- Added six explainable transcript-only ranking heuristics; scores and explanations carry a scoring version. Duplicate suppression combines temporal coverage and transcript similarity.
- Added Alembic revisions `0004_clip_candidates` through `0006_candidate_ownership`, candidate listing/review APIs, persisted review state, and Keep/Discard controls in the dashboard.
- Added a source-specific **Find clips** action and progress polling for queued jobs.
- Added validation diagnostics, original/refined boundary provenance, candidate fingerprints for idempotent reruns, query limits, and a single-worker process lock.

### ClipsAI compatibility assessment

The project resolves ClipsAI 0.2.1 (MIT, Python >=3.9) only through the worker's optional `clipsai` extra. It is not installed in the API or verified transcriber environments. Its broad Torch, Pyannote, Sentence Transformers, MediaPipe, OpenCV, and other dependencies have not been installed or runtime-verified on Windows/CUDA. Mocked provider-output tests cover candidate boundary refinement only; actual adapter import, conversion, and runtime compatibility are UNVERIFIED. The local fallback remains the exercised provider when the package is absent.

### Verification

Automated Phase 4 verification on 2026-12-18 passed 64 Python tests, Ruff, frontend lint/typecheck/build, five E2E tests, and fresh/Phase 3-to-head migration checks. The later supplied-URL pipeline used the existing transcriber environment and local discovery; no dependency lock or package environment changed. All three jobs completed with the current worker source and persisted transcripts/diagnostics/candidates where generated. Real-media candidate evidence remains partial because the monologue returned no candidates and text/timing review did not include audio playback. See [Phase 4 acceptance report](../operations/PHASE4_ACCEPTANCE.md) and [discovery/scoring design](../architecture/CLIP_DISCOVERY.md).

### Phase 4.1 quality follow-up (2026-12-18)

**Status: PARTIALLY COMPLETE.** The Hindi zero-candidate cause is confirmed from the persisted transcript: 30 sampled windows stop at long pauses or transcript end below the 20-second minimum. Per-window diagnostics and Hindi danda recognition are implemented. Candidate scoring is versioned v5 with dependent-opening and weak-terminal-punctuation penalties; nested transcript-contained ranges are suppressed. Full persisted-transcript replay returned 10 education candidates (3 nested suppressions), 10 conversation candidates (5), and no Hindi candidates. Fresh persistent-worker v5 runs completed on all three recordings and persisted v5 scores for the 20 English candidates; historical v3 records remain unchanged. The listening kit is ready, but audio labels and a Hindi duration/pause decision remain open. See [Phase 4.1 quality validation](../operations/PHASE4_1_QUALITY_VALIDATION.md); the original baseline remains in [Phase 4 acceptance](../operations/PHASE4_ACCEPTANCE.md).

## Phase 5: Clip rendering and export

**Status: COMPLETE.** Candidate rendering, persistent queueing, output metadata, confined playback/download, aspect-ratio options, cancellation, and renderer checks are implemented. Captions and speaker-aware reframing remain deferred. See the [Phase 5 plan](../operations/PHASE5_PLAN.md). Phase 4 remains PARTIALLY COMPLETE.

## Phase 6: Recoverable clip renders

**Status: COMPLETE.** Failed or cancelled attempts can be retried as new render records with saved preferences; the original history remains intact. See the [Phase 6 plan](../operations/PHASE6_PLAN.md).

## Phase 7: Completed clip library

**Status: COMPLETE.** Completed renders can be browsed, filtered by project, played, and downloaded from the workspace library. Missing and out-of-storage files are excluded. See the [Phase 7 plan](../operations/PHASE7_PLAN.md).

## Phase 8: Multi-clip archive export

**Status: COMPLETE.** Users can select library clips and download a validated ZIP containing the MP4s and a metadata manifest. Temporary archives are cleaned up and source outputs remain unchanged. See the [Phase 8 plan](../operations/PHASE8_PLAN.md).

## Phase 9: Manual clipping workspace and operational readiness

**Status:** IMPLEMENTED IN SOURCE; automated backend tests pass. Frontend package checks and real Windows media acceptance remain open.

### Delivered in this implementation

- Added source-video streaming endpoint for browser preview without exposing storage paths.
- Added a manual source render endpoint that works without a processing job, transcript, or AI candidate. It probes the source, validates the requested range against source duration, and queues the render.
- Added immutable `source_id`, `start_seconds`, and `end_seconds` snapshots to render attempts. Candidate renders populate these snapshots; retries reuse them.
- Added Alembic revision `0008_manual_clips`, preserving existing render rows while making candidate provenance optional.
- Updated the persistent worker to render from the stored source/range snapshot rather than resolving timestamps from a candidate.
- Updated the clip library and ZIP manifest to include manual renders as well as AI candidate renders.
- Added a manual clipping editor to the dashboard with source preview, numeric start/end controls, playhead-to-boundary controls, segment preview, output format selection, render status, cancellation, retry, and completed output preview/download. AI candidate ranges can be loaded into this editor for adjustment.
- Added worker heartbeat writes every two seconds and API/dashboard health reporting with an eight-second staleness threshold.
- Added `.env.example` and corrected README setup/workflow documentation.

### Verification performed in the implementation environment

- Backend API/worker test suite: **112 passed** (including the cancellation-before-downloader-import regression test).
- Added tests for manual render creation without an AI candidate, source-duration rejection, invalid ranges, worker processing of manual render snapshots, and worker heartbeat reporting.
- Python `compileall` passed.
- File-backed source preview supports HTTP byte-range seeking; the API test verified a `206 Partial Content` response and the requested byte range.
- A real synthetic FFmpeg smoke render completed: 4.5-second MP4, 360×640, H.264 video, AAC audio, and output duration/dimensions/audio were verified with FFprobe.
- TypeScript/TSX syntax transpilation passed for the modified page, API client, and Playwright test. A standalone TypeScript check with temporary React/Next module stubs and strict null checking also passed for the page and API client.
- Full frontend lint, typecheck, production build, and Playwright E2E were not run because the uploaded archive does not include `node_modules` and package installation could not access the network in this environment.
- Downloader cancellation behavior is tested without importing yt-dlp. A real URL download was not attempted because the yt-dlp download extra is not installed in this environment.
- The synthetic FFmpeg smoke ran in this Linux implementation environment, not on the user's Windows machine. Browser seeking against an actual source file, CUDA transcription, and complete Windows end-to-end workflow remain unverified.

### Remaining acceptance gates

1. Run `uv run --package clipforge-api alembic -c services/api/alembic.ini upgrade head` against a copy of the existing database and verify existing renders remain available.
2. Run frontend lint, typecheck, build, and Playwright E2E on Windows with dependencies installed.
3. Start API, web, and persistent worker; confirm `/api/v1/worker/health` becomes healthy.
4. Upload a real video, open the manual editor, seek/preview a range, render 9:16 MP4, and verify duration, dimensions, and audio.
5. Verify retry preserves the exact original source range and ZIP export includes a manual clip.
6. Complete Phase 4 human audio review before treating AI candidate selection as production-accepted.

Do not describe the project as fully production-accepted until these gates pass.
