# Phase 8: Multi-clip archive export

**Status: COMPLETE.** Phase 7, Phase 6, and Phase 5 remain COMPLETE. Phase 4 remains PARTIALLY COMPLETE; its human-audio acceptance gate is still open.

## Product milestone

Let users package several completed clips from the Clip Library into one downloadable ZIP archive. This shortens the handoff from reviewing clips locally to moving a batch into another editing or publishing workflow.

## Current state

- Phase 7 provides newest-first, paginated completed clips with project filtering, playback, and individual downloads.
- The API can download one render at a time; there is no batch export operation or selection state in the library.
- Completed render outputs are stored independently by render ID and must remain unchanged after export.

## Scope

- Allow selecting one or more clips on the currently displayed library page, including select-visible and clear-selection actions.
- Add a POST archive endpoint accepting 1–50 unique render IDs.
- Validate every requested render as completed and available inside the configured renders directory. Reject the whole request if any ID is missing, ineligible, or unavailable.
- Create a ZIP containing one MP4 per selected clip plus a UTF-8 JSON manifest with render ID, project and candidate context, clip range, output dimensions, duration, file size, and completion time. Use generated safe filenames and do not include local filesystem paths.
- Return the archive as a download and remove the temporary archive after the response is sent or if archive creation fails.
- Add a library action that downloads the selected clips as one archive and reports errors without changing selection or source outputs.
- Preserve all existing candidate history, render history, and render output files. Do not modify scoring, rendering, retry behavior, or Phase 4 acceptance status.

## Acceptance criteria

- [x] A user can select visible clips, clear the selection, and download a ZIP archive.
- [x] The API accepts 1–50 unique completed, available render IDs and rejects invalid, duplicate, missing, active, failed, cancelled, or unavailable renders without returning a partial archive.
- [x] ZIP entries contain each selected MP4 once and a manifest whose metadata matches the selected render records.
- [x] Archive entries use safe generated filenames and contain no local paths.
- [x] Temporary archive files are removed after response completion and after archive creation errors.
- [x] Export does not alter candidate state, render state, or stored render bytes.
- [x] Phase 7, Phase 6, and Phase 5 remain COMPLETE; Phase 4 remains PARTIALLY COMPLETE with its human-audio gate open.

## Tests and checks

- API tests for ZIP contents and manifest, exact membership, file safety, request size/uniqueness, all-or-nothing validation, and cleanup.
- Frontend lint, TypeScript, and formatting checks.
- Browser E2E for selecting clips, downloading an archive, and preserving library entries after export.
- Run backend/worker suites and the browser E2E suite after integration.

## Known limitations

- Export is limited to clips on the current library page and at most 50 clips per archive; users can page through the library and export multiple batches.
- The archive contains MP4 files and a JSON manifest only; it does not include source videos, captions, or editable project files.
- ZIP creation consumes temporary disk space proportional to the selected outputs and does not compress the already encoded MP4 contents meaningfully.
- Captions and speaker-aware reframing remain deferred; Phase 4's human-audio acceptance gate remains open.

## Results

- API and worker suites: `uv --cache-dir .uv-cache run pytest --basetemp .pytest-tmp services/api/tests services/worker/tests` — 103 passed.
- Python lint and formatting: `ruff check services/api services/worker apps/web/e2e/seed_candidates.py` and `ruff format --check services/api services/worker apps/web/e2e/seed_candidates.py` — passed.
- Frontend lint and TypeScript: `pnpm lint` and `pnpm exec tsc --noEmit` — passed.
- Browser E2E: `pnpm test:e2e` — 5 passed, including ZIP download and preservation of library entries.
- Prettier check on changed frontend and plan files — passed.
- Archive API tests verified exact MP4 membership, manifest metadata, invalid and ineligible requests, and cleanup after successful and failed archive creation. Original render bytes and records remain unchanged.
