# Development Guide

## Frontend

Run `pnpm --filter @clipforge/web dev`.

## API

Run from the repository root:
`uv run --package clipforge-api uvicorn app.main:app --reload --app-dir services/api`

## Tests

`uv run pytest`

## Lint and format

`uv run ruff check .`
`uv run ruff format .`
`pnpm lint`
`pnpm typecheck`

## Notes

The starter does not yet include the production downloader, transcription, diarization, discovery, or renderer adapters. Implement each behind the protocols in `services/worker/clipforge`.
