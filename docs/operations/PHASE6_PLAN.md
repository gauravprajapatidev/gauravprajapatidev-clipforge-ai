# Phase 6: Recoverable clip renders

**Status: COMPLETE.** Phase 5 remains COMPLETE. Phase 4 remains PARTIALLY COMPLETE; its human-audio acceptance gate is still open.

## Product milestone

Let a user recover from a failed or cancelled clip render without losing its history. Retrying creates a new persistent render record for the same candidate with the original render preferences. The original attempt and any completed render output remain unchanged.

## Scope

- Add an API operation to retry a `FAILED` or `CANCELLED` render.
- Copy its candidate association and validated persisted render preferences into a new `PENDING` render; enqueue it through the existing persistent render queue.
- Reject retries for `PENDING`, `RUNNING`, and `COMPLETED` renders.
- Add a retry action for eligible attempts in the workspace UI, refresh render history, and show a clear result or error.
- Keep Phase 4's human-audio gate open. Do not modify discovery, ranking/scoring, review decisions, rendering behavior, candidate history, or existing output files.

## Acceptance criteria

- [x] Retrying a failed or cancelled render adds a new render record with the same candidate and preferences and a pending status.
- [x] The source render's status, error, timestamps, and output metadata are unchanged.
- [x] Existing completed renders cannot be replaced or removed by a retry.
- [x] Missing render IDs return 404; ineligible render states return 409.
- [x] The UI offers retry only for failed/cancelled attempts and displays the newly queued attempt in history.
- [x] Phase 5 remains COMPLETE and Phase 4 remains PARTIALLY COMPLETE with its human-audio gate open.

## Tests and checks

- API tests for retry eligibility, copied candidate/preferences, new queued record, and unchanged source attempt.
- Frontend lint and TypeScript check.
- Backend and worker test suites, Python lint and formatting check.
- Browser E2E coverage for retrying an eligible render and observing the new attempt.
- Run the repository's formatting and E2E checks after implementation.

## Known limitations

- Retry reuses the original candidate time range and render preferences; it does not edit either.
- A retry can fail again for the same underlying media or toolchain problem.
- This milestone does not add render deletion, cancellation changes, automatic retries, retry limits, captions, or speaker-aware reframing.
- The Phase 4 human-audio acceptance gate remains open and is not addressed by this milestone.

## Results

- API and worker suites: `uv --cache-dir .uv-cache run pytest --basetemp .pytest-tmp services/api/tests services/worker/tests` — 95 passed.
- Python lint and formatting: `ruff check services/api services/worker apps/web/e2e/seed_candidates.py` and `ruff format --check services/api services/worker apps/web/e2e/seed_candidates.py` — passed.
- Frontend lint and type check: `pnpm lint` and `pnpm exec tsc --noEmit` (from `apps/web`) — passed.
- Browser E2E: `pnpm test:e2e` (from `apps/web`) — 5 passed, including retrying a failed render and preserving its visible error history.
- Frontend and plan formatting: targeted Prettier check on changed TS/TSX and plan files — passed.
- Repository-wide `pnpm format:check` reported `EPERM` while traversing pytest-generated `.pytest-tmp` and `.pytest_cache` directories; Prettier reported all matched files formatted, and the targeted changed-file check passed.
- No scoring, Phase 4 human-audio acceptance, rendering behavior, candidate history, or existing output files were changed.
