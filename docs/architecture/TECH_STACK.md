# Technology Stack

## Current implementation

| Layer | Technology | Status |
| --- | --- | --- |
| Web | Next.js 16, React 19, TypeScript, pnpm/Turbo | Starter dashboard; lint invocation did not finish, typecheck passes |
| API | FastAPI, Pydantic 2, SQLAlchemy 2 | Health/capabilities and SQLite project create/list endpoints |
| Persistence | SQLite | Project table is created on API startup; Alembic migrations are not yet wired |
| Worker | Python 3.11, Pydantic contracts | Stage skeleton and deterministic ranking primitive only |
| Media / AI | yt-dlp, FFmpeg, WhisperX, Pyannote, ClipsAI | Not installed or integrated; feasibility gates in `../operations/DEPENDENCY_VALIDATION.md` |
| Local runtime | uv, local storage root | uv workspace present; default uv cache path was blocked in this sandbox |

## Target stack

- Python 3.11 for the first Windows inference environment. It satisfies yt-dlp's current Python floor and WhisperX's declared range.
- FastAPI + Pydantic + SQLAlchemy + Alembic + SQLite for the local API and metadata.
- Independently executed Python worker with local stage checkpoints.
- Next.js 16 + React + TypeScript for localhost UI.
- FFmpeg/FFprobe executables for deterministic media operations.
- yt-dlp Python API for supported URL acquisition.
- WhisperX, Pyannote, and ClipsAI behind internal typed interfaces; exact locked versions remain gated on clean Windows dependency resolution and CUDA smoke tests.

## Platform-specific constraints

Do not treat successful driver detection as CUDA support. The CUDA Torch build, CTranslate2 libraries, FFmpeg/TorchCodec combination, and model inference must all be tested together. The observed GPU reports 6 GiB VRAM; the initial model and concurrency defaults must account for that limit.
