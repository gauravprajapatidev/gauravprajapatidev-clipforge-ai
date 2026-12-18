# Phase 5: Clip rendering and export

**Status: IN PROGRESS.** Phase 4 remains PARTIALLY COMPLETE; its human-audio acceptance gate is still open.

## Scope

Turn a reviewed or otherwise explicitly selected discovery candidate into a playable vertical clip. Keep candidate discovery, scoring history, and review state intact. Do not tune scoring as part of rendering.

## First implementation slice

- Added `FFmpegVideoRenderer`, implementing the existing `VideoRenderer` protocol.
- It trims a validated source interval, scales to fill and center-crops to the requested dimensions, encodes H.264/AAC MP4, checks dimensions and duration with FFprobe, then atomically moves the validated temporary file to the destination.
- It rejects invalid intervals, paths, unsupported formats/codecs, missing inputs, and ranges extending beyond the source.
- This is an adapter only. The persistent worker, API, candidate selection, caption generation, reframing, output registration, and user download flow are not connected yet.

## Acceptance checklist

- [x] Add focused `FFmpegVideoRenderer` tests for valid output, audio/no-audio sources, invalid ranges, and failed-render cleanup. These use a fake toolchain and local fixture files, so they do not require FFmpeg or external media.
- [ ] Extend renderer coverage to aspect-ratio variants and cancellation.
- [ ] Define and persist the user's selection and render preferences through the API.
- [ ] Connect selected candidates to persistent worker stages, preserving job cancellation and restart behavior.
- [ ] Decide caption and speaker-aware reframing requirements before pipeline integration.
- [ ] Persist output metadata and expose secure download/playback in the UI.
- [ ] Run backend, worker, frontend, and E2E regression suites after integration.
- [ ] Measure render stage time, worker RSS, and GPU memory where available.
- [ ] Document limitations and acceptance results from actual rendered clips.

## Current limitation

The adapter uses a centered crop and does not perform face tracking, speaker-aware reframing, captions, or UI integration. No Phase 5 rendering acceptance run has been performed yet.

## Phase 5 test results

- Worker suite: `uv --cache-dir .uv-cache run pytest --basetemp .pytest-tmp services/worker/tests` — 51 passed.
- Worker lint: `uv --cache-dir .uv-cache run ruff check services/worker` — passed.
- Worker formatting: `uv --cache-dir .uv-cache run ruff format --check services/worker` — passed.
- The renderer remains an adapter without API or persistent-worker integration. Phase 4 remains PARTIALLY COMPLETE, with its human-audio acceptance gate open.
