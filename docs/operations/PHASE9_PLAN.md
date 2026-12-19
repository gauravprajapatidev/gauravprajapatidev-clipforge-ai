# Phase 9 — Manual clipping workspace and operational readiness

## Objective

Make ClipForge usable for clipping without requiring AI discovery to produce a candidate. A user must be able to preview a ready source, select a start/end range, render it, preview the output, and download it. AI candidates remain an optional discovery path.

## Implemented scope

- Source video streaming endpoint for browser preview.
- Manual source-based render creation with FFprobe duration validation.
- Render snapshots (`source_id`, `start_seconds`, `end_seconds`) independent of candidate timestamps.
- Alembic migration `0008_manual_clips`.
- Worker support for candidate and manual render origins.
- Manual editor UI with playhead boundary selection, segment preview, aspect-ratio selection, render status, cancellation, retry, and output preview.
- Manual render support in clip library and ZIP manifest.
- Worker heartbeat and API liveness status.
- Updated setup documentation and `.env.example`.

## Acceptance criteria

- [x] Manual clips can be queued without an AI candidate.
- [x] Source/time range is persisted with each render attempt.
- [x] Invalid ranges and ranges beyond source duration are rejected.
- [x] Worker uses persisted range snapshots.
- [x] Retry preserves the same source and timestamps.
- [x] Manual renders appear in the same clip library and ZIP export path.
- [x] Dashboard can distinguish a live worker from a missing/stale worker.
- [x] Backend tests cover manual queueing, validation, worker execution, and heartbeat.
- [ ] Frontend lint, typecheck, production build, and E2E on Windows.
- [ ] Real source preview/seek and FFmpeg render acceptance on Windows.
- [ ] Verify migration against a copy of an existing user database.
- [ ] Full upload-to-download end-to-end run on the target machine.

## Known limits

- Timestamp controls are second-based, not frame-accurate.
- Crop behavior remains centered scale-to-fill.
- Captions and speaker-aware reframing are not part of this phase.
- Phase 4 candidate quality remains partially accepted pending human audio review.
