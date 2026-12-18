# Phase 0: Repository and Dependency Feasibility

**Reviewed:** 2026-12-12  
**Result:** Repository audit complete; full inference compatibility is not yet verified.

## Repository audit

- The repository is a starter scaffold, not a functioning clipping application. The README accurately calls out that upload, URL download, inference, and rendering are not implemented.
- Existing structure separates `apps/web`, `services/api`, and `services/worker`. Python uses a uv workspace and the web app uses pnpm/Turbo.
- The API currently exposes health and capability endpoints. The worker has typed pipeline contracts and a deterministic weighted-score primitive, but no real processing adapters or persistent job system.
- The API and worker each have a small unit test suite. Current Python test run: **3 passed** on this machine.
- No repository Git metadata was available to inspect (`git status` reports that the working directory is not a Git repository).
- There are no CI workflows or architecture docs beyond the initial system and pipeline overviews. Detailed subsystem docs should be added as those subsystems are implemented, not copied in as claims about nonexistent behavior.

## Environment observed

| Item | Observed | Assessment |
| --- | --- | --- |
| OS / Python | Windows, CPython 3.11.15 x64 | Compatible starting point for yt-dlp and current WhisperX metadata |
| uv | 0.11.26 | Available; default cache under the user profile is sandbox-denied, so `uv run` could not initialize its cache |
| Node.js / pnpm | Node 24.18.0 / pnpm 12.18.0 | Matches repository expectations; invoke `pnpm.cmd` because PowerShell blocks `pnpm.ps1` |
| NVIDIA | GeForce RTX 4050 Laptop GPU, 6141 MiB reported; driver 621.40 | Driver and device visible to `nvidia-smi`; no PyTorch/CUDA inference environment is installed |
| FFmpeg / FFprobe | Not found on PATH | Required before media integration can be smoke-tested |
| Existing Python env | FastAPI 0.168.0, SQLAlchemy 2.1.10, Pydantic 2.14.4 | Scaffold dependencies present; yt-dlp, Torch, WhisperX, ClipsAI, and Pyannote absent |
| Web lint/typecheck | ESLint started but did not return within the command window; interrupted | Not counted as passing; rerun after resolving tooling behavior |

## Compatibility matrix

| Component | Official metadata / license | Windows and CUDA assessment | Decision |
| --- | --- | --- | --- |
| yt-dlp | Python >=3.11; Unlicense for Python package | Pure Python and Windows supported. Requires external FFmpeg for merge/postprocessing; recent YouTube support also expects `yt-dlp-ejs` plus a supported JS runtime. | Integrate through Python API; pin a reviewed release and test against fixture-free mocked extraction before network integration. |
| WhisperX | Current repository metadata: Python >=3.10,<3.14; BSD-2-Clause; current tree pins Torch 2.8.x and torchvision 0.23.x, with Pyannote Audio 4 and TorchCodec 0.6–0.7 constraints. | Python 3.11 fits. Windows is documented, but CUDA Torch must be selected from the matching PyTorch CUDA index. Transcription uses CTranslate2 and has CUDA/cuBLAS/cuDNN runtime considerations; TorchCodec/FFmpeg Windows compatibility needs a real smoke test. | Candidate baseline: Python 3.11, WhisperX 3.8.6 release line, Torch 2.8.0 + torchvision 0.23.0 + torchaudio 2.8.0 CUDA 12.8 build. Do not install in the shared environment until isolated resolution and smoke tests. |
| Pyannote Audio | Current project is PyTorch based; pretrained community pipelines are hosted on Hugging Face. | Windows is possible through Torch, but audio decode depends on FFmpeg/TorchCodec versions. Community model access requires accepting model conditions and a Hugging Face token. | Use WhisperX's pinned Pyannote integration initially; make diarization optional and test CPU fallback. Keep token outside project files. |
| ClipsAI | PyPI 0.2.1, MIT, Python >=3.9; setup installs PyTorch, Pyannote, MediaPipe, OpenCV, Sentence Transformers and many other packages. | Metadata says OS independent, which does not establish Windows/CUDA compatibility. Its dependency graph overlaps and may conflict with WhisperX's pinned Torch/Pyannote stack; no installation or runtime test has passed here. | Isolate behind an adapter and evaluate in a separate Windows environment. If incompatible, preserve ClipsAI as the requested reference and document any adapter-level replacement before changing architecture. |
| FFmpeg / FFprobe | External executables; build license depends on distribution | Neither is installed or on PATH on this machine. | Install a documented Windows build in a later setup step; record `-version` and codec list before claiming rendering support. |
| SQLite / SQLAlchemy / Alembic | Already in project dependencies; local file database | Suitable for single-user local persistence. | Keep metadata in SQLite and media on disk. |

The version suggestions above are a **candidate matrix**, not a verified lock resolution. Exact versions must be locked after an isolated Windows resolver run, and CUDA support must only be claimed after a real tensor and WhisperX inference smoke test.

## Main risks and mitigations

1. **AI dependency conflict:** ClipsAI's broad, unpinned requirements overlap with WhisperX and Pyannote. Keep optional AI dependencies isolated and adapter-bound; resolve the whole set in one clean environment before adoption.
2. **CUDA stack mismatch:** GPU availability in the driver does not prove the Python environment can use it. Explicitly install a compatible CUDA Torch wheel and test inference, memory use, and CPU fallback.
3. **Small VRAM budget:** The observed GPU has about 6 GiB. Start with Whisper `base` or `small`, single inference concurrency, and OOM fallback; benchmark larger models before enabling them.
4. **Media tooling absent:** FFmpeg/FFprobe are prerequisites for ingestion and output validation. Setup should check binaries and report actionable errors.
5. **Model access and downloads:** Pyannote may require user-authenticated Hugging Face access; model weights must stay outside source control and cloud inference must remain optional.
6. **URL safety:** yt-dlp handles arbitrary schemes and redirects unless constrained. URL support must use strict scheme/host validation, private-address rejection, redirect checks, and download limits at the acquisition boundary.
7. **Workspace state visibility:** Git metadata is not present, limiting change review. Establish or restore normal repository metadata outside this task before relying on diff-based review.

## Initial architecture

Retain the current modular monolith: Next.js UI -> localhost FastAPI -> persistent SQLite job records -> separately executed Python worker -> local media/model directories. Keep processing adapters behind the existing worker contracts. Do not add Redis or cloud services. Introduce durable stage checkpoints before connecting expensive AI operations, so rendering retries reuse prior artifacts.

## Implementation sequence

1. Phase 0: this repository/environment audit and dependency feasibility record.
2. Phase 1: complete the application foundation (SQLite schema and migrations, project/job contracts, persistent queue boundary, API test setup, environment checks, and docs).
3. Phase 2: secure upload and URL acquisition with local fixtures/mocks.
4. Phases 3–5: transcription/discovery, deterministic ranking, diarization/reframing, subtitles, rendering, and quality checks.
5. Phase 6: persistent orchestration, events, frontend integration.
6. Phase 7: robustness, performance, security and CI.
7. Phase 8: optional Windows desktop packaging after local pipeline stability.

## Phase 0 acceptance checklist

- [x] Inspect repository structure and existing implementation before edits.
- [x] Record machine toolchain, GPU visibility, and missing system tools.
- [x] Review official dependency metadata and license for yt-dlp, WhisperX, ClipsAI, and Pyannote.
- [x] Identify unresolved Windows/CUDA and dependency-interaction checks without claiming unsupported compatibility.
- [x] Run existing Python tests: 3 passed.
- [x] Resolve and install an isolated AI dependency set.
- [x] Install FFmpeg/FFprobe and run real media smoke tests.
- [x] Run real CPU and CUDA WhisperX inference and persistent-worker transcription.
- [ ] Measure peak inference VRAM and RAM.

Peak memory measurement remains open. WhisperX CPU/CUDA inference, FFmpeg/FFprobe execution, model loading, and persistent transcript writes have since passed on this machine.

Phase 1 added only the web tooling dependencies needed for the declared Tailwind CSS v4 setup and browser acceptance tests. It did not add or install any video/AI inference dependency.

## Phase 2 acquisition dependency

The worker download extra pins `yt-dlp[default]==2026.12.6`. PyPI metadata reports Python >=3.11, an OS-independent wheel, and the Unlicense for the Python wheel/source distribution. The package installed successfully in the existing Windows Python 3.11 environment. The acquisition adapter is tested with a local fake downloader; no public-site download was run in acceptance tests.

The upstream project identifies FFmpeg/FFprobe and `yt-dlp-ejs` plus a JavaScript runtime as strongly recommended; FFmpeg is required when separate streams must be merged. The default extra installs `yt-dlp-ejs`; Node 24 is already part of the observed environment. This phase chooses a single best progressive MP4 or best combined format to avoid making FFmpeg a hard prerequisite. A real YouTube request still depends on the remote site's current extractor behavior and may require yt-dlp updates.

URL checks require HTTPS/port 443 and public DNS results at API submission and inside the downloader adapter. yt-dlp requests use a temporary loopback HTTPS CONNECT proxy that resolves and pins every destination to globally routable IPs; redirects and extracted media hosts pass through the same check. The proxy fails closed for non-HTTPS traffic. Keep the API bound to loopback and use source URLs from trusted sites.

## Phase 3 media and transcription

The independent `services/transcriber/uv.lock` resolves and is installed in its own Python 3.11 Windows environment. It pins WhisperX 3.8.6, Torch 2.8.0+cu128, torchvision 0.23.0+cu128, torchaudio 2.8.0+cu128, CTranslate2 4.9.3, faster-whisper 1.2.1, Pyannote Audio 4.2.0, and TorchCodec 0.7.0. Rebuild with `uv sync --project services/transcriber --locked`; this does not install into the API `.venv`.

WhisperX 3.8.6 is the latest stable release shown upstream; 3.8.7rc1 is a pre-release. Upstream metadata supports Python `>=3.10,<3.14` and documents CUDA Toolkit 12.8 for Windows. Runtime checks passed: Torch reports CUDA 12.8 and the RTX 4050 available, CTranslate2 reports one CUDA device, and WhisperX `tiny` returned 22 aligned words on both CPU and CUDA. The persistent worker then ran its default `base` model on CUDA and persisted the same 22 words for an 11-second video. This confirms the chosen local stack for ASR/alignment, without claiming peak memory measurements. [WhisperX release list](https://github.com/m-bain/whisperX/releases), [project metadata](https://github.com/m-bain/whisperX/blob/main/pyproject.toml), [Windows installation guidance](https://github.com/m-bain/whisperX#setup), [PyTorch 2.8.0 wheel commands](https://pytorch.org/get-started/previous-versions/), [CTranslate2 CUDA requirements](https://opennmt.net/CTranslate2/installation.html).

Pyannote emits a TorchCodec warning because its Windows decoder DLLs did not load with FFmpeg 9.1 Essentials; it reports FFmpeg 4–7 support. WhisperX's FFmpeg-based ASR and alignment completed despite this warning. Pyannote/TorchCodec decoding and diarization remain unvalidated and should not be enabled based on these checks.

## Phase 4 candidate discovery and ClipsAI

The root worker declares `clipsai==0.2.1` under the optional `clipsai` extra. The root `uv.lock` resolves that extra and its broad dependency graph, including Torch, Pyannote, Sentence Transformers, MediaPipe, and OpenCV. The normal API dependency is `clipforge-worker[download]`; it does not request the ClipsAI extra. The separate `services/transcriber/uv.lock` does not include ClipsAI and was not changed.

The local transcript fallback and its test fixtures are verified on Windows/Python 3.11. The ClipsAI adapter has mocked API-shape/conversion tests only. The ClipsAI extra was not installed into either environment; actual package import, GPU behavior, Windows runtime dependencies, FFmpeg integration, model cache behavior, and whether its TextTiling path initiates downloads are UNVERIFIED. Keep this provider optional. Do not add it to the transcriber lock or infer Windows/CUDA compatibility from PyPI's `OS Independent` wheel tag. If enabling it, first create a separate disposable environment and test with network disabled and pre-provisioned model cache; compare Torch/Pyannote versions before considering any shared environment change.

On 2026-12-18, yt-dlp metadata and downloads succeeded for three user-supplied public YouTube URLs after enabling the installed Node 24 JS runtime. Downloads used combined MP4 format 18 at 360p (H.264/AAC). WhisperX `base` completed current-source persistent-worker inference and alignment for recordings of 276, 8,117, and 15,043 seconds on the RTX 4050/CUDA; no package or lock changes were made. Required Hugging Face model files were fetched to ignored project data after sandboxed attempts showed the cache was empty. Intermittent memory readings were not continuous peak measurements. ClipsAI remains uninstalled and UNVERIFIED.

Phase 4 automated results and outstanding local-media limitations are recorded in [the acceptance report](PHASE4_ACCEPTANCE.md).

Phase 4.1 made no dependency or lockfile changes. A transcript-only replay used the existing installed project Python and persisted word timings; WhisperX, GPU inference, and ClipsAI were not run. The focused test invocation through `uv run` attempted to fetch `setuptools` and was blocked by sandbox network policy, so the focused suite was run with the already-installed `.venv` Python. No packages were installed. See [Phase 4.1 quality validation](PHASE4_1_QUALITY_VALIDATION.md) for replay timings and acceptance limits.

The v5 weak-terminal-punctuation scoring adjustment also made no dependency or lockfile changes. It uses existing Python and transcript text only; WhisperX, GPU inference, FFmpeg, and ClipsAI are not involved. The focused score tests and full worker/API test suites passed using the existing `.venv` Python. See the quality validation report for test output and remaining media-review limits.

The machine's Chocolatey FFmpeg 9.1 Essentials binaries resolve from `C:\ProgramData\chocolatey\bin`. The diagnostic passed executable, version, PCM encoder, and FFprobe JSON checks. Real generated media checks covered metadata, full decode, 16 kHz mono PCM WAV extraction, silent video, and truncated MP4 rejection. Rerun the diagnostic with `uv run --package clipforge-worker python -m clipforge.media.diagnostics`. Windows build providers are linked from the [FFmpeg download page](https://ffmpeg.org/download.html).

## Sources

- [yt-dlp repository and installation/dependency notes](https://github.com/yt-dlp/yt-dlp)
- [WhisperX repository installation guide](https://github.com/m-bain/whisperX)
- [WhisperX package metadata](https://github.com/m-bain/whisperX/blob/main/pyproject.toml)
- [ClipsAI setup metadata](https://github.com/ClipsAI/clipsai/blob/main/setup.py)
- [ClipsAI license](https://github.com/ClipsAI/clipsai/blob/main/LICENSE)
- [Pyannote Audio repository](https://github.com/pyannote/pyannote-audio)
