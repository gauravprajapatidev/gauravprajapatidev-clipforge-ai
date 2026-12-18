# Phase 7: Completed clip library

**Status: COMPLETE.** Phase 6 remains COMPLETE. Phase 5 remains COMPLETE. Phase 4 remains PARTIALLY COMPLETE; its human-audio acceptance gate is still open.

## Product milestone

Give users one place to find and play completed clips after they leave the processing history. The library will list existing completed render outputs with enough project and candidate context to identify each clip and download it again.

## Current state

- The dashboard reports a total count of completed renders.
- Render history is fetched per candidate and displayed nested under completed processing jobs.
- The API can list a candidate's render attempts and download a completed render, but has no workspace-wide completed-render listing.
- Users must locate the original job and candidate to find a rendered clip again.

## Scope

- Add a read-only API endpoint for completed render records across projects, ordered newest first, with bounded pagination and an optional project filter.
- Include project name, candidate transcript and time range, render dimensions, completion time, file size, and the existing storage-confined download URL.
- Add a Clip Library view in the existing workspace with project filtering, newest-first results, inline playback, and download links.
- Refresh the library when the user refreshes the workspace and after a render completes or is retried and completes.
- Keep existing candidate render history available and unchanged.
- Do not modify scoring, discovery, review state, render output bytes, retry behavior, or storage layout. Preserve Phase 4's open human-audio gate.

## Acceptance criteria

- [x] The API lists only completed renders with available outputs and returns identifying project/candidate metadata and pagination information.
- [x] Results are ordered newest first; project filtering and pagination are stable and validated.
- [x] Existing download URL confinement still applies to every library download.
- [x] The UI shows an empty state, project filter, clip metadata, inline playback, and download action.
- [x] New renders appear in the library after completion without changing existing candidate history.
- [x] A missing or unavailable output is not presented as a playable/downloadable clip.
- [x] Phase 6 and Phase 5 remain COMPLETE; Phase 4 remains PARTIALLY COMPLETE with its human-audio gate open.

## Tests and checks

- API tests for completed-only listing, metadata, ordering, project filtering, pagination bounds, and unavailable outputs.
- API regression test for storage-confined downloads from library results.
- Frontend lint, TypeScript, and formatting checks.
- Browser E2E for library empty/populated states, filtering, playback source, download link, and refresh after render completion.
- Run backend/worker suites and the browser E2E suite after integration.

## Known limitations

- This milestone is for local browsing and downloads; it does not upload clips to social platforms or provide share links.
- It does not delete renders, change project/candidate retention, or repair missing output files.
- The library lists completed clips only; failed, cancelled, and active attempts remain in candidate render history.
- The API checks stored files while counting and paging completed outputs, so listing cost can grow with render history.
- Captions and speaker-aware reframing remain deferred, and Phase 4's human-audio acceptance gate remains open.

## Results

- API and worker suites: `uv --cache-dir .uv-cache run pytest --basetemp .pytest-tmp services/api/tests services/worker/tests` — 96 passed.
- Python lint and formatting: `ruff check services/api services/worker apps/web/e2e/seed_candidates.py` and `ruff format --check services/api services/worker apps/web/e2e/seed_candidates.py` — passed.
- Frontend lint and TypeScript: `pnpm lint` and `pnpm exec tsc --noEmit` — passed.
- Browser E2E: `pnpm test:e2e` — 5 passed, including populated/empty library states, project filtering, playback source, and download link.
- Prettier check on changed frontend and plan files — passed.
- Existing download confinement tests passed. No scoring, candidate history, Phase 4 human-audio acceptance, render bytes, or storage layout were changed.
