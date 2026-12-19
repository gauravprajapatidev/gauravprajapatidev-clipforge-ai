# Phase 9 Acceptance Record

## Current status

Implementation is present in the source archive. Backend automated verification passed in the available Linux container. Windows/browser/real-media acceptance is pending.

## Verified

- API and worker test suite: 112 passed, including downloader cancellation-before-import behavior.
- Python bytecode compilation: passed.
- TypeScript/TSX syntax transpilation: passed for the modified page, API client, and Playwright test. A standalone TypeScript check with temporary React/Next module stubs and strict null checking passed for the page and API client.
- Manual clip request validates range and source duration.
- Manual render worker path uses persisted source and timestamps.
- Source video preview supports byte-range requests; an API test verified HTTP 206 and the requested byte range.
- A real synthetic FFmpeg render smoke passed in the Linux implementation environment: 4.5-second MP4, 360×640, H.264/AAC, verified with FFprobe.
- Existing candidate render, retry, library, and archive tests pass after schema extension.

## Not verified

- pnpm lint/typecheck/build and Playwright E2E (no installed frontend dependencies and network unavailable).
- Real FFmpeg source preview and seeking. The added Playwright test for the manual editor has not been run in this environment.
- Full API/worker/manual-editor real-media workflow and output playback on Windows. The renderer itself passed a synthetic Linux FFmpeg smoke test, but Windows acceptance is still pending.
- Windows migration against a copy of the existing `.clipforge-data/clipforge.db`.
- CUDA/WhisperX pipeline on the target machine.
- Live yt-dlp URL acquisition.
- Phase 4 human audio labels and Hindi discovery decision.

## Required local acceptance

1. Back up `.clipforge-data/clipforge.db`.
2. Start the API and confirm Alembic reaches `0008_manual_clips`.
3. Start the worker and confirm `GET /api/v1/worker/health` reports `healthy`.
4. Start the frontend, upload a real source, open **Create clip manually**, and verify the browser video can seek.
5. Select a 15–30 second range, render 9:16, and verify the MP4 dimensions, duration, audio, and playback.
6. Retry a deliberately failed render and confirm the saved time range is unchanged.
7. Download the manual render and include it in a ZIP export.
