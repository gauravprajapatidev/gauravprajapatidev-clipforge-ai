import json
from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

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


@pytest.mark.parametrize("status", ["FAILED", "CANCELLED"])
def test_failed_or_cancelled_render_retry_creates_new_attempt_without_mutating_history(
    client_and_sessions, status
) -> None:
    client, sessions = client_and_sessions
    _, _, _, candidate_id = add_source_job_candidate(sessions)
    preferences = {
        "width": 1080,
        "height": 1080,
        "aspect_ratio": "1:1",
        "container": "mp4",
        "video_codec": "h264",
        "audio_codec": "aac",
    }
    with sessions.begin() as session:
        original = ClipRender(
            candidate_id=candidate_id,
            status=status,
            preferences_json=json.dumps(preferences),
            progress=100 if status == "FAILED" else 0,
            error_message="synthetic failure" if status == "FAILED" else None,
            output_path=None,
        )
        session.add(original)
        session.flush()
        original_id = original.id
        original_error = original.error_message
        original_progress = original.progress
        original_created_at = original.created_at

    response = client.post(f"/api/v1/renders/{original_id}/retry")

    assert response.status_code == 202
    retry = response.json()
    assert retry["id"] != original_id
    assert retry["candidate_id"] == candidate_id
    assert retry["status"] == "PENDING"
    assert retry["progress"] == 0
    assert retry["preferences"] == preferences
    with sessions() as session:
        original = session.get(ClipRender, original_id)
        assert original.status == status
        assert original.error_message == original_error
        assert original.progress == original_progress
        assert original.created_at == original_created_at
        attempts = list(
            session.scalars(select(ClipRender).where(ClipRender.candidate_id == candidate_id))
        )
        assert {attempt.id for attempt in attempts} == {original_id, retry["id"]}


@pytest.mark.parametrize("status", ["PENDING", "RUNNING", "COMPLETED"])
def test_active_or_completed_render_cannot_be_retried(client_and_sessions, status) -> None:
    client, sessions = client_and_sessions
    _, _, _, candidate_id = add_source_job_candidate(sessions)
    with sessions.begin() as session:
        render = ClipRender(candidate_id=candidate_id, status=status, preferences_json="{}")
        session.add(render)
        session.flush()
        render_id = render.id

    response = client.post(f"/api/v1/renders/{render_id}/retry")

    assert response.status_code == 409
    with sessions() as session:
        assert len(list(session.scalars(select(ClipRender)))) == 1


def test_retry_missing_render_returns_not_found(client_and_sessions) -> None:
    client, _sessions = client_and_sessions

    response = client.post("/api/v1/renders/00000000-0000-0000-0000-000000000000/retry")

    assert response.status_code == 404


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


def test_clip_library_filters_orders_and_pages_available_completed_outputs(
    client_and_sessions, tmp_path, monkeypatch
) -> None:
    client, sessions = client_and_sessions
    first_project, _, _, first_candidate = add_source_job_candidate(sessions)
    second_project, _, _, second_candidate = add_source_job_candidate(
        sessions, project_name="Second library project"
    )
    render_root = tmp_path / "renders"
    render_root.mkdir()
    monkeypatch.setattr("app.api.routes.settings.storage_dir", tmp_path)

    def add_render(candidate_id, *, completed_at, available=True, status="COMPLETED"):
        with sessions.begin() as session:
            render = ClipRender(
                candidate_id=candidate_id,
                status=status,
                preferences_json=json.dumps(
                    {"width": 1080, "height": 1920, "aspect_ratio": "9:16"}
                ),
                progress=100 if status == "COMPLETED" else 0,
                duration_seconds=20 if status == "COMPLETED" else None,
                file_size_bytes=1234 if status == "COMPLETED" else None,
                completed_at=completed_at,
            )
            session.add(render)
            session.flush()
            render_id = render.id
            if status == "COMPLETED":
                output = render_root / f"{render_id}.mp4"
                render.output_path = str(output)
                if available:
                    output.write_bytes(b"synthetic mp4")
            return render_id

    base_time = datetime(2026, 1, 1, tzinfo=UTC)
    newest_id = add_render(second_candidate, completed_at=base_time + timedelta(hours=2))
    older_id = add_render(first_candidate, completed_at=base_time + timedelta(hours=1))
    add_render(first_candidate, completed_at=base_time, available=False)
    add_render(first_candidate, completed_at=base_time + timedelta(hours=3), status="FAILED")

    page = client.get("/api/v1/renders/library", params={"limit": 1, "offset": 0})

    assert page.status_code == 200
    assert page.json()["total_count"] == 2
    assert page.json()["limit"] == 1
    assert page.json()["offset"] == 0
    assert page.json()["items"][0]["id"] == newest_id
    assert page.json()["items"][0]["project_name"] == "Second library project"
    assert page.json()["items"][0]["candidate_id"] == second_candidate
    assert page.json()["items"][0]["width"] == 1080
    assert page.json()["items"][0]["height"] == 1920
    assert page.json()["items"][0]["download_url"] == f"/api/v1/renders/{newest_id}/download"

    next_page = client.get("/api/v1/renders/library", params={"limit": 1, "offset": 1})
    assert next_page.json()["items"][0]["id"] == older_id

    filtered = client.get(
        "/api/v1/renders/library", params={"project_id": first_project, "limit": 10}
    )
    assert filtered.status_code == 200
    assert filtered.json()["total_count"] == 1
    assert filtered.json()["items"][0]["project_id"] == first_project
    assert filtered.json()["items"][0]["transcript"] == (
        "Why does the result change? Because the measured input doubled."
    )
    assert client.get("/api/v1/renders/library", params={"limit": 101}).status_code == 422


def test_clip_archive_contains_selected_outputs_and_manifest_then_cleans_temporary_file(
    client_and_sessions, tmp_path, monkeypatch
) -> None:
    client, sessions = client_and_sessions
    _, _, _, candidate_id = add_source_job_candidate(sessions)
    render_root = tmp_path / "renders"
    render_root.mkdir()
    monkeypatch.setattr("app.api.routes.settings.storage_dir", tmp_path)
    output_bytes = [b"first synthetic mp4", b"second synthetic mp4"]
    render_ids = []
    with sessions.begin() as session:
        for contents in output_bytes:
            render = ClipRender(
                candidate_id=candidate_id,
                status="COMPLETED",
                preferences_json=json.dumps(
                    {"width": 1080, "height": 1920, "aspect_ratio": "9:16"}
                ),
                progress=100,
                duration_seconds=20,
                file_size_bytes=len(contents),
                completed_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
            session.add(render)
            session.flush()
            render_ids.append(render.id)
            (render_root / f"{render.id}.mp4").write_bytes(contents)
            render.output_path = str(render_root / f"{render.id}.mp4")

    response = client.post("/api/v1/renders/archive", json={"render_ids": render_ids})

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    with ZipFile(BytesIO(response.content)) as archive:
        assert set(archive.namelist()) == {
            f"clips/{render_ids[0]}.mp4",
            f"clips/{render_ids[1]}.mp4",
            "manifest.json",
        }
        assert archive.read(f"clips/{render_ids[0]}.mp4") == output_bytes[0]
        assert archive.read(f"clips/{render_ids[1]}.mp4") == output_bytes[1]
        manifest_text = archive.read("manifest.json").decode("utf-8")
        manifest = json.loads(manifest_text)
    assert [item["render_id"] for item in manifest["clips"]] == render_ids
    assert manifest["clips"][0]["candidate"]["id"] == candidate_id
    assert manifest["clips"][0]["output"]["width"] == 1080
    assert str(tmp_path) not in manifest_text
    assert all(
        (render_root / f"{render_id}.mp4").read_bytes() == data
        for render_id, data in zip(render_ids, output_bytes, strict=True)
    )
    assert list((tmp_path / "archives").iterdir()) == []


@pytest.mark.parametrize("status", ["PENDING", "RUNNING", "FAILED", "CANCELLED"])
def test_clip_archive_rejects_ineligible_render_without_partial_archive(
    client_and_sessions, tmp_path, monkeypatch, status
) -> None:
    client, sessions = client_and_sessions
    _, _, _, candidate_id = add_source_job_candidate(sessions)
    monkeypatch.setattr("app.api.routes.settings.storage_dir", tmp_path)
    with sessions.begin() as session:
        render = ClipRender(
            candidate_id=candidate_id,
            status=status,
            preferences_json="{}",
        )
        session.add(render)
        session.flush()
        render_id = render.id

    response = client.post("/api/v1/renders/archive", json={"render_ids": [render_id]})

    assert response.status_code == 409
    assert not (tmp_path / "archives").exists()


def test_clip_archive_cleans_temporary_file_when_archive_creation_fails(
    client_and_sessions, tmp_path, monkeypatch
) -> None:
    client, sessions = client_and_sessions
    _, _, _, candidate_id = add_source_job_candidate(sessions)
    render_root = tmp_path / "renders"
    render_root.mkdir()
    monkeypatch.setattr("app.api.routes.settings.storage_dir", tmp_path)
    with sessions.begin() as session:
        render = ClipRender(
            candidate_id=candidate_id,
            status="COMPLETED",
            preferences_json="{}",
            progress=100,
            duration_seconds=20,
            file_size_bytes=10,
        )
        session.add(render)
        session.flush()
        render_id = render.id
        output = render_root / f"{render_id}.mp4"
        output.write_bytes(b"synthetic")
        render.output_path = str(output)

    class FailingZipFile:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def write(self, *_args, **_kwargs):
            raise OSError("synthetic archive write failure")

    monkeypatch.setattr("app.api.routes.ZipFile", FailingZipFile)

    response = client.post("/api/v1/renders/archive", json={"render_ids": [render_id]})

    assert response.status_code == 409
    assert list((tmp_path / "archives").iterdir()) == []
    assert output.read_bytes() == b"synthetic"


def test_clip_archive_rejects_missing_unavailable_and_duplicate_render_ids(
    client_and_sessions, tmp_path, monkeypatch
) -> None:
    client, sessions = client_and_sessions
    _, _, _, candidate_id = add_source_job_candidate(sessions)
    render_root = tmp_path / "renders"
    render_root.mkdir()
    monkeypatch.setattr("app.api.routes.settings.storage_dir", tmp_path)
    with sessions.begin() as session:
        missing_output = ClipRender(
            candidate_id=candidate_id,
            status="COMPLETED",
            preferences_json="{}",
            progress=100,
            duration_seconds=20,
            file_size_bytes=10,
            output_path=str(render_root / "missing.mp4"),
        )
        session.add(missing_output)
        session.flush()
        unavailable_id = missing_output.id

    assert (
        client.post(
            "/api/v1/renders/archive",
            json={"render_ids": [str(uuid4())]},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/renders/archive",
            json={"render_ids": [unavailable_id]},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/renders/archive",
            json={"render_ids": [unavailable_id, unavailable_id]},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/renders/archive",
            json={"render_ids": [str(uuid4())] * 51},
        ).status_code
        == 422
    )


def test_manual_clip_render_is_created_without_an_ai_candidate(
    client_and_sessions, tmp_path, monkeypatch
) -> None:
    client, sessions = client_and_sessions
    _project_id, source_id, _job_id, _candidate_id = add_source_job_candidate(sessions)
    media_file = tmp_path / "source.mp4"
    media_file.write_bytes(b"video fixture")

    class FakeMediaInfo:
        duration_seconds = 100.0

        def model_dump_json(self):
            return '{"duration_seconds":100.0}'

    class FakeToolchain:
        def __init__(self, *_args, **_kwargs):
            pass

        def probe(self, _path):
            return FakeMediaInfo()

    monkeypatch.setattr("app.api.routes.source_path", lambda _path: media_file)
    monkeypatch.setattr("app.api.routes.MediaToolchain", FakeToolchain)
    response = client.post(
        f"/api/v1/sources/{source_id}/renders",
        json={"start_seconds": 12.5, "end_seconds": 42.5},
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["candidate_id"] is None
    assert payload["source_id"] == source_id
    assert payload["start_seconds"] == 12.5
    assert payload["end_seconds"] == 42.5
    assert payload["status"] == "PENDING"
    with sessions() as session:
        render = session.get(ClipRender, payload["id"])
        assert render.candidate_id is None
        assert render.source_id == source_id


def test_manual_clip_render_rejects_ranges_outside_source_duration(
    client_and_sessions, tmp_path, monkeypatch
) -> None:
    client, sessions = client_and_sessions
    _project_id, source_id, _job_id, _candidate_id = add_source_job_candidate(sessions)
    media_file = tmp_path / "source.mp4"
    media_file.write_bytes(b"video fixture")

    class FakeMediaInfo:
        duration_seconds = 40.0

        def model_dump_json(self):
            return "{}"

    class FakeToolchain:
        def __init__(self, *_args, **_kwargs):
            pass

        def probe(self, _path):
            return FakeMediaInfo()

    monkeypatch.setattr("app.api.routes.source_path", lambda _path: media_file)
    monkeypatch.setattr("app.api.routes.MediaToolchain", FakeToolchain)
    response = client.post(
        f"/api/v1/sources/{source_id}/renders",
        json={"start_seconds": 30, "end_seconds": 41},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "Clip end exceeds the source video duration"


def test_manual_clip_render_rejects_invalid_range(client_and_sessions) -> None:
    client, sessions = client_and_sessions
    _project_id, source_id, _job_id, _candidate_id = add_source_job_candidate(sessions)
    response = client.post(
        f"/api/v1/sources/{source_id}/renders",
        json={"start_seconds": 20, "end_seconds": 10},
    )
    assert response.status_code == 422


def test_manual_render_is_in_library_and_zip_export(client_and_sessions, tmp_path, monkeypatch) -> None:
    client, sessions = client_and_sessions
    project_id, source_id, _job_id, _candidate_id = add_source_job_candidate(sessions)
    render_root = tmp_path / "renders"
    render_root.mkdir()
    output = render_root / "manual-render.mp4"
    output.write_bytes(b"manual clip bytes")
    monkeypatch.setattr("app.api.routes.settings.storage_dir", tmp_path)
    with sessions.begin() as session:
        render = ClipRender(
            candidate_id=None,
            source_id=source_id,
            start_seconds=5,
            end_seconds=25,
            status="COMPLETED",
            preferences_json=json.dumps(
                {"width": 1080, "height": 1920, "aspect_ratio": "9:16"}
            ),
            output_path=str(output),
            file_size_bytes=output.stat().st_size,
            duration_seconds=20,
            progress=100,
        )
        session.add(render)
        session.flush()
        render_id = render.id

    library = client.get("/api/v1/renders/library", params={"project_id": project_id})
    assert library.status_code == 200
    item = next(entry for entry in library.json()["items"] if entry["id"] == render_id)
    assert item["origin"] == "MANUAL"
    assert item["candidate_id"] is None
    assert item["transcript"] == ""
    assert item["start_seconds"] == 5
    assert item["end_seconds"] == 25

    archive_response = client.post(
        "/api/v1/renders/archive", json={"render_ids": [render_id]}
    )
    assert archive_response.status_code == 200
    with ZipFile(BytesIO(archive_response.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert archive.read(f"clips/{render_id}.mp4") == b"manual clip bytes"
    assert manifest["clips"][0]["origin"] == "MANUAL"
    assert manifest["clips"][0]["candidate"] is None
    assert manifest["clips"][0]["clip_range"] == {
        "start_seconds": 5,
        "end_seconds": 25,
    }


def test_manual_render_retry_preserves_original_range(client_and_sessions) -> None:
    client, sessions = client_and_sessions
    _project_id, source_id, _job_id, _candidate_id = add_source_job_candidate(sessions)
    with sessions.begin() as session:
        original = ClipRender(
            candidate_id=None,
            source_id=source_id,
            start_seconds=9.5,
            end_seconds=29.5,
            status="FAILED",
            preferences_json=json.dumps(
                {
                    "width": 1080,
                    "height": 1920,
                    "aspect_ratio": "9:16",
                    "container": "mp4",
                    "video_codec": "h264",
                    "audio_codec": "aac",
                }
            ),
            progress=30,
            error_message="Synthetic failure",
        )
        session.add(original)
        session.flush()
        original_id = original.id

    response = client.post(f"/api/v1/renders/{original_id}/retry")
    assert response.status_code == 202
    retry = response.json()
    assert retry["candidate_id"] is None
    assert retry["source_id"] == source_id
    assert retry["start_seconds"] == 9.5
    assert retry["end_seconds"] == 29.5
    with sessions() as session:
        preserved = session.get(ClipRender, original_id)
        assert preserved.status == "FAILED"
        assert preserved.start_seconds == 9.5
        assert preserved.end_seconds == 29.5


def test_ready_source_video_can_be_streamed_for_browser_preview(
    client_and_sessions, tmp_path, monkeypatch
) -> None:
    client, sessions = client_and_sessions
    _project_id, source_id, _job_id, _candidate_id = add_source_job_candidate(sessions)
    media_file = tmp_path / "preview.mp4"
    media_file.write_bytes(b"preview video bytes")
    monkeypatch.setattr("app.api.routes.source_path", lambda _path: media_file)

    response = client.get(f"/api/v1/sources/{source_id}/video")

    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.content == b"preview video bytes"
    assert "content-disposition" not in response.headers

    ranged = client.get(
        f"/api/v1/sources/{source_id}/video", headers={"Range": "bytes=0-6"}
    )
    assert ranged.status_code == 206
    assert ranged.content == b"preview"
    assert ranged.headers["content-range"] == "bytes 0-6/19"
