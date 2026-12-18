# Phase 5: Clip rendering and export

**Status: COMPLETE.** Phase 4 remains PARTIALLY COMPLETE; its human-audio acceptance gate is still open.

## Scope

Turn a reviewed or otherwise explicitly selected discovery candidate into a playable vertical clip. Keep candidate discovery, scoring history, and review state intact. Do not tune scoring as part of rendering.

## First implementation slice

- Added `FFmpegVideoRenderer`, implementing the existing `VideoRenderer` protocol.
- It trims a validated source interval, scales to fill and center-crops to the requested dimensions, encodes H.264/AAC MP4, checks dimensions and duration with FFprobe, then atomically moves the validated temporary file to the destination.
- It rejects invalid intervals, paths, unsupported formats/codecs, missing inputs, and ranges extending beyond the source.
- Version 1 uses centered scale-to-fill cropping, no captions, and no speaker-aware reframing. This keeps rendering independent of unvalidated face/speaker tracking and the open Phase 4 human-audio gate. Render dimensions support vertical, square, and landscape output.

## Acceptance checklist

- [x] Add focused `FFmpegVideoRenderer` tests for valid output, audio/no-audio sources, invalid ranges, and failed-render cleanup. These use a fake toolchain and local fixture files, so they do not require FFmpeg or external media.
- [x] Extend renderer coverage to aspect-ratio variants and cancellation.
- [x] Define and persist the user's selection and render preferences through the API.
- [x] Connect selected candidates to a persistent render queue in the worker, preserving cancellation and marking interrupted renders failed on restart.
- [x] Decide initial caption and reframing behavior: no captions and centered cropping; speaker-aware reframing is deferred until separately validated.
- [x] Persist output metadata and expose storage-confined download/playback in the UI.
- [x] Run backend, worker, frontend, and E2E regression suites after integration.
- [x] Measure render stage time and process working set; the renderer uses CPU `libx264`, and GPU process memory is not attributable in this WDDM session.
- [x] Document limitations and acceptance results from actual rendered clips.

## Current limitation

The renderer does not perform face tracking, speaker-aware reframing, or captions. The local render acceptance used generated color bars and a tone rather than real human footage; subjective framing, caption quality, and the Phase 4 human-audio acceptance gate remain outside this Phase 5 acceptance result.

## Phase 5 test results

- API and worker suites: `uv --cache-dir .uv-cache run pytest --basetemp .pytest-tmp services/api/tests services/worker/tests` — 89 passed.
- Python lint and formatting: `ruff check services/api services/worker` and `ruff format --check services/api services/worker` — passed.
- Frontend lint and type check: `pnpm lint` and `pnpm exec tsc --noEmit` — passed.
- Browser E2E: `pnpm test:e2e` — 5 passed, including queued candidate rendering and persisted render preferences.
- Local FFmpeg acceptance: generated 5-second 640×360 fixtures were trimmed to 3 seconds. The audio fixture produced a 360×640 H.264/AAC MP4 (166,029 bytes); the silent fixture produced a 360×360 H.264 MP4 (196,306 bytes). FFprobe confirmed duration, dimensions, and audio presence/absence.
- One local audio render took 0.58 seconds. The isolated Python render process peak working set was 37.2 MiB. FFmpeg uses CPU `libx264`; an NVIDIA RTX 4050 is present, but `nvidia-smi` reported no attributable per-process GPU memory in WDDM mode.
- Phase 4 remains PARTIALLY COMPLETE, with its human-audio acceptance gate open.
