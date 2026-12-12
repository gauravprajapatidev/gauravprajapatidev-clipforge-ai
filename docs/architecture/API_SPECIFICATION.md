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
| POST | `/jobs/{job_id}/cancel` | 200 | Cancels pending/running jobs; terminal state conflict is 409; repeated cancellation is safe |

Invalid input returns 422, absent records return 404, invalid state transitions return 409. The API binds to loopback by default and only permits loopback bind addresses. CORS allows the single `CLIPFORGE_WEB_ORIGIN`, which must itself use a localhost address.

Source, clip, and settings routes are not yet implemented. The capabilities endpoint reports those features as unavailable.
