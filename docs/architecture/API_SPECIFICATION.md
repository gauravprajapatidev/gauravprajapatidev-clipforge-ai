# API Specification

FastAPI publishes OpenAPI at `/openapi.json` and Swagger UI at `/docs` while the local API is running. All application endpoints use `/api/v1`.

## System and dashboard

| Method | Path | Behavior |
| --- | --- | --- |
| GET | `/health` | API health response |
| GET | `/capabilities` | Explicitly reports implemented and unavailable capabilities |
| GET | `/dashboard` | Project/job counts, processing availability, and recent records |

## Projects

| Method | Path | Success | Behavior |
| --- | --- | --- | --- |
| POST | `/projects` | 201 | Creates a project; name is required and limited to 120 chars; description up to 1000 chars |
| GET | `/projects` | 200 | Lists projects newest first |
| GET | `/projects/{project_id}` | 200 | Returns one project; malformed UUID is 422, missing project is 404 |
| PATCH | `/projects/{project_id}` | 200 | Updates supplied name, description, or `ACTIVE`/`ARCHIVED` status |
| DELETE | `/projects/{project_id}` | 204 | Deletes the project and its associated job history |

## Jobs

| Method | Path | Success | Behavior |
| --- | --- | --- | --- |
| POST | `/jobs` | 201 | Creates a `PENDING` record for an existing project; does not start processing |
| GET | `/jobs?project_id={uuid}` | 200 | Lists persistent job history, optionally filtered by project |
| GET | `/jobs/{job_id}` | 200 | Returns one job |
| GET | `/jobs/{job_id}/transcript` | 200 | Returns persisted aligned transcript words |
| GET | `/jobs/{job_id}/clips` | 200 | Returns ranked candidates; optional `project_id`, `review_status`, `sort_by=score|start_seconds|created_at`, `sort_order=asc|desc`, `limit` (1–100, default 50), and non-negative `offset` filters/page the result |
| POST | `/jobs/{job_id}/cancel` | 200 | Cancels pending/running jobs; terminal state conflict is 409; repeated cancellation is safe |
| PATCH | `/clips/{candidate_id}` | 200 | Transition `PENDING` to `KEEP` or `DISCARD`; repeating the same choice is idempotent and changing a terminal choice returns 409 |

## Sources

| Method | Path | Success | Behavior |
| --- | --- | --- | --- |
| POST | `/sources/uploads` | 201 | Initializes a bounded upload session for a project and supported video filename |
| PUT | `/sources/{source_id}/content` | 200 | Streams raw video bytes to a temporary file, checks size/container, then atomically marks the source ready |
| POST | `/sources/url` | 202 | Validates a public HTTPS URL and starts a local yt-dlp acquisition task |
| GET | `/sources?project_id={uuid}` | 200 | Lists sources and acquisition progress for one project |
| GET | `/sources/{source_id}` | 200 | Returns source metadata and byte progress, without exposing local paths |
| GET | `/sources/{source_id}/video` | 200 | Streams a ready source video for browser preview; local storage paths are never exposed |
| POST | `/sources/{source_id}/renders` | 202 | Queues a manual clip from a ready source and explicit start/end timestamps; does not require an AI job or candidate |
| POST | `/sources/{source_id}/cancel` | 200 | Cancels an upload or URL acquisition while it is active |

Upload bytes stream directly to local storage; initialization declares the size, which must not exceed `CLIPFORGE_MAX_UPLOAD_MB`. Source files stay under `CLIPFORGE_STORAGE_DIR`. URL acquisition requires HTTPS on port 443, rejects credentials/IP literals, and requires all resolved addresses to be globally routable. yt-dlp uses retries, a socket timeout, playlist disabling, a file size limit, and progress hooks. Source status is `UPLOADING`, `ACQUIRING`, `READY`, `FAILED`, or `CANCELLED`.

Job creation accepts an optional `source_id`. When provided, the source must be ready and belong to the same project. The persistent worker analyzes, transcribes, discovers, and ranks candidates for source-backed jobs.

Candidate reads reject a supplied project ID that does not own the job. The response includes original and refined timestamps, score signals and explanations, scoring version, discovery source, diagnostics, and review status. The SQLite schema enforces candidate/job/source/project ownership.

Invalid input returns 422, absent records return 404, invalid state transitions return 409. The API binds to loopback by default and only permits loopback bind addresses. CORS allows the single `CLIPFORGE_WEB_ORIGIN`, which must itself use a localhost address.

## Rendering and clip library

| Method | Path | Success | Behavior |
| --- | --- | --- | --- |
| POST | `/clips/{candidate_id}/renders` | 202 | Queues an AI candidate render and snapshots its source and time range |
| GET | `/clips/{candidate_id}/renders` | 200 | Lists render attempts for one candidate |
| GET | `/renders/{render_id}` | 200 | Returns render status and persisted time range |
| POST | `/renders/{render_id}/cancel` | 200 | Cancels a pending/running render |
| POST | `/renders/{render_id}/retry` | 202 | Creates a new attempt using the original source, timestamps, and preferences |
| GET | `/renders/library` | 200 | Lists completed AI and manual renders, optionally filtered by project |
| GET | `/renders/{render_id}/download` | 200 | Downloads one completed MP4 |
| POST | `/renders/archive` | 200 | Downloads 1–50 completed renders as a ZIP with a JSON manifest |
| GET | `/worker/health` | 200 | Reports worker availability from a heartbeat no older than eight seconds |

Manual render input includes `start_seconds`, `end_seconds`, output `width`, `height`, and matching `aspect_ratio`. The API probes the ready source, rejects invalid/out-of-duration ranges and ranges longer than 180 seconds, and persists source/time snapshots on the render row. AI and manual renders share the persistent render queue and clip library. Manual renders have no candidate ID and are labeled `MANUAL` in the library/export manifest. The renderer currently uses centered scale-to-fill cropping and produces MP4/H.264 with AAC audio when present.

The worker updates `.clipforge-data/media/worker.heartbeat` every two seconds while running. The API treats a missing or older-than-eight-second heartbeat as unavailable. This is a liveness signal, not proof that a particular job will succeed.

The capabilities endpoint reports transcription, clip discovery, and rendering as available. Phase 4's human audio-quality acceptance remains open; the existence of rendering does not imply that candidate quality has passed that gate.
