import json

import pytest
from app.database import Base, get_session
from app.main import app
from app.models import (
    ClipCandidate,
    ClipRender,
    JobStatus,
    ProcessingJob,
    Project,
    SourceStatus,
    SourceType,
    SourceVideo,
)
from app.services.candidates import upsert_candidate
from clipforge.discovery.base import ClipCandidate as DiscoveredCandidate
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def client_and_sessions():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)

    def override_session():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            yield client, sessions
    finally:
        app.dependency_overrides.pop(get_session, None)
        engine.dispose()


def add_source_job_candidate(sessions, *, project_name="Phase 4"):
    with sessions.begin() as session:
        project = Project(name=project_name)
        session.add(project)
        session.flush()
        source = SourceVideo(
            project_id=project.id,
            source_type=SourceType.UPLOAD,
            status=SourceStatus.READY,
            stored_path=f"sources/{project.id}.mp4",
            duration_seconds=100,
            file_size=100,
            bytes_received=100,
        )
        session.add(source)
        session.flush()
        job = ProcessingJob(project_id=project.id, source_id=source.id, status=JobStatus.COMPLETED)
        session.add(job)
        session.flush()
        candidate = ClipCandidate(
            job_id=job.id,
            source_id=source.id,
            start_seconds=12,
            end_seconds=32,
            original_start_seconds=11.8,
            original_end_seconds=32.3,
            transcript="Why does the result change? Because the measured input doubled.",
            discovery_source="local-transcript",
            score=0.82,
            score_signals_json=json.dumps({"hook": 0.8}),
            score_explanations_json=json.dumps({"hook": "Opening question heuristic."}),
            score_version="transcript-heuristics-v2",
            diagnostics_json="[]",
            fingerprint=f"fingerprint-{project.id}",
        )
        session.add(candidate)
        session.flush()
        return project.id, source.id, job.id, candidate.id


def test_candidate_api_filters_sorts_pages_and_checks_project_binding(client_and_sessions) -> None:
    client, sessions = client_and_sessions
    project_id, _source_id, job_id, candidate_id = add_source_job_candidate(sessions)
    other_project, _other_source, _other_job, _ = add_source_job_candidate(
        sessions, project_name="Other project"
    )

    assert (
        client.get(f"/api/v1/jobs/{job_id}/clips", params={"project_id": other_project}).status_code
        == 404
    )
    assert client.get(f"/api/v1/jobs/{job_id}/clips", params={"limit": 101}).status_code == 422
    assert (
        client.get(
            f"/api/v1/jobs/{job_id}/clips", params={"sort_by": "filesystem_path"}
        ).status_code
        == 422
    )
    response = client.get(
        f"/api/v1/jobs/{job_id}/clips",
        params={
            "project_id": project_id,
            "review_status": "PENDING",
            "sort_by": "start_seconds",
            "limit": 1,
        },
    )
    assert response.status_code == 200
    assert response.json()[0]["id"] == candidate_id
    assert response.json()[0]["duration_seconds"] == 20
    assert response.json()[0]["original_start_seconds"] == 11.8
    assert response.json()[0]["score_version"] == "transcript-heuristics-v2"
    assert client.get(f"/api/v1/jobs/{job_id}/clips", params={"review_status": "KEEP"}).json() == []
    assert client.get("/api/v1/jobs/not-a-uuid/clips").status_code == 422


def test_candidate_review_is_persisted_idempotent_and_terminal(client_and_sessions) -> None:
    client, sessions = client_and_sessions
    _project_id, _source_id, _job_id, candidate_id = add_source_job_candidate(sessions)
    keep = client.patch(f"/api/v1/clips/{candidate_id}", json={"review_status": "KEEP"})
    assert keep.status_code == 200
    assert keep.json()["review_status"] == "KEEP"
    assert (
        client.patch(f"/api/v1/clips/{candidate_id}", json={"review_status": "KEEP"}).status_code
        == 200
    )
    assert (
        client.patch(f"/api/v1/clips/{candidate_id}", json={"review_status": "DISCARD"}).status_code
        == 409
    )
    assert (
        client.patch(f"/api/v1/clips/{candidate_id}", json={"review_status": "INVALID"}).status_code
        == 422
    )
    assert (
        client.patch(
            "/api/v1/clips/00000000-0000-0000-0000-000000000000", json={"review_status": "KEEP"}
        ).status_code
        == 404
    )
    with sessions() as session:
        assert session.get(ClipCandidate, candidate_id).review_status == "KEEP"


def test_candidate_database_checks_bounds_score_and_review_state(client_and_sessions) -> None:
    _client, sessions = client_and_sessions
    _project, _source, job_id, _candidate_id = add_source_job_candidate(sessions)
    with sessions.begin() as session:
        job = session.get(ProcessingJob, job_id)
        with pytest.raises(IntegrityError):
            with session.begin_nested():
                session.add(
                    ClipCandidate(
                        job_id=job.id,
                        source_id=job.source_id,
                        start_seconds=20,
                        end_seconds=10,
                        transcript="invalid",
                        discovery_source="test",
                        score=1.5,
                        score_signals_json="{}",
                        review_status="ACCEPTED",
                        fingerprint="bad",
                    )
                )


def test_candidate_database_rejects_cross_project_source_update(client_and_sessions) -> None:
    _client, sessions = client_and_sessions
    _project_id, _source_id, _job_id, candidate_id = add_source_job_candidate(sessions)
    with sessions.begin() as session:
        other_project = Project(name="Ownership target")
        session.add(other_project)
        session.flush()
        other_source = SourceVideo(
            project_id=other_project.id,
            source_type=SourceType.UPLOAD,
            status=SourceStatus.READY,
            file_size=1,
            bytes_received=1,
        )
        session.add(other_source)
        session.flush()
        candidate = session.get(ClipCandidate, candidate_id)
        with pytest.raises(IntegrityError, match="ownership mismatch"):
            with session.begin_nested():
                candidate.source_id = other_source.id
                session.flush()


def test_project_and_source_deletion_cascade_candidates(client_and_sessions) -> None:
    client, sessions = client_and_sessions
    project_id, source_id, _job_id, candidate_id = add_source_job_candidate(sessions)
    with sessions() as session:
        assert session.get(ClipCandidate, candidate_id) is not None
    assert client.delete(f"/api/v1/projects/{project_id}").status_code == 204
    with sessions() as session:
        assert session.get(ClipCandidate, candidate_id) is None
        assert session.get(SourceVideo, source_id) is None


def test_upsert_is_idempotent_and_keeps_historical_review() -> None:
    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as session:
        project = Project(name="Upsert")
        session.add(project)
        session.flush()
        source = SourceVideo(
            project_id=project.id,
            source_type=SourceType.UPLOAD,
            status=SourceStatus.READY,
            duration_seconds=80,
            file_size=10,
            bytes_received=10,
        )
        session.add(source)
        session.flush()
        job = ProcessingJob(project_id=project.id, source_id=source.id, status=JobStatus.RUNNING)
        session.add(job)
        session.flush()
        candidate = DiscoveredCandidate(
            start=10,
            end=40,
            original_start=9.8,
            original_end=40.2,
            transcript="An explanation that remains identical across attempts.",
            score=0.8,
            signals={"hook": 0.5},
        )
        first = upsert_candidate(session, job_id=job.id, source_id=source.id, candidate=candidate)
        first.review_status = "KEEP"
        first_id = first.id
        second = upsert_candidate(session, job_id=job.id, source_id=source.id, candidate=candidate)
        assert first_id == second.id
        assert second.review_status == "KEEP"
    with sessions() as session:
        assert len(list(session.scalars(select(ClipCandidate)))) == 1
        assert session.scalar(select(ClipCandidate)).review_status == "KEEP"
    engine.dispose()


def test_render_selection_persists_preferences_and_marks_candidate_kept(
    client_and_sessions,
) -> None:
    client, sessions = client_and_sessions
    _, _, _, candidate_id = add_source_job_candidate(sessions)

    response = client.post(
        f"/api/v1/clips/{candidate_id}/renders",
        json={"width": 1080, "height": 1080, "aspect_ratio": "1:1"},
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "PENDING"
    assert payload["preferences"]["aspect_ratio"] == "1:1"
    with sessions() as session:
        assert session.get(ClipCandidate, candidate_id).review_status == "KEEP"
        render = session.get(ClipRender, payload["id"])
        assert render.preferences_json

    assert client.get(f"/api/v1/clips/{candidate_id}/renders").json()[0]["id"] == payload["id"]


def test_render_selection_rejects_discarded_candidate(client_and_sessions) -> None:
    client, sessions = client_and_sessions
    _, _, _, candidate_id = add_source_job_candidate(sessions)
    with sessions.begin() as session:
        session.get(ClipCandidate, candidate_id).review_status = "DISCARD"

    response = client.post(f"/api/v1/clips/{candidate_id}/renders", json={})

    assert response.status_code == 409


def test_render_selection_rejects_mismatched_aspect_ratio(client_and_sessions) -> None:
    client, sessions = client_and_sessions
    _, _, _, candidate_id = add_source_job_candidate(sessions)

    response = client.post(
        f"/api/v1/clips/{candidate_id}/renders",
        json={"width": 1080, "height": 1920, "aspect_ratio": "1:1"},
    )

    assert response.status_code == 422


def test_render_can_be_cancelled_while_queued(client_and_sessions) -> None:
    client, sessions = client_and_sessions
    _, _, _, candidate_id = add_source_job_candidate(sessions)
    render = client.post(f"/api/v1/clips/{candidate_id}/renders", json={}).json()

    response = client.post(f"/api/v1/renders/{render['id']}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"


def test_render_download_rejects_output_outside_storage(client_and_sessions, tmp_path) -> None:
    client, sessions = client_and_sessions
    _, _, _, candidate_id = add_source_job_candidate(sessions)
    outside = tmp_path / "private.mp4"
    outside.write_bytes(b"private")
    with sessions.begin() as session:
        render = ClipRender(
            candidate_id=candidate_id,
            status="COMPLETED",
            preferences_json="{}",
            output_path=str(outside),
            progress=100,
        )
        session.add(render)
        session.flush()
        render_id = render.id

    response = client.get(f"/api/v1/renders/{render_id}/download")

    assert response.status_code == 404
