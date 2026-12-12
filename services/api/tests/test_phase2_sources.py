from collections.abc import Iterator
from pathlib import Path

import pytest
from app.api import routes
from app.core.config import settings
from app.database import Base, get_session
from app.main import app
from app.models import Project, SourceStatus, SourceType, SourceVideo
from app.services.sources import (
    cancel_source_task,
    finish_upload,
    recover_interrupted_sources,
    register_upload,
    source_stage_path,
    source_task_active,
)
from clipforge.acquisition.url_safety import UnsafeSourceUrl, validate_source_url
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def source_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    original_storage = settings.storage_dir
    settings.storage_dir = str(tmp_path / "media")

    def override_session() -> Iterator[Session]:
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_session, None)
        settings.storage_dir = original_storage
        engine.dispose()


def create_project(client: TestClient) -> str:
    response = client.post("/api/v1/projects", json={"name": "Ingestion"})
    assert response.status_code == 201
    return response.json()["id"]


def test_upload_stream_persists_and_can_back_a_job(source_client: TestClient) -> None:
    project_id = create_project(source_client)
    media = b"\x00\x00\x00\x18ftypisom" + b"fixture video data"
    initialized = source_client.post(
        "/api/v1/sources/uploads",
        json={"project_id": project_id, "filename": "sample.mp4", "file_size": len(media)},
    )
    assert initialized.status_code == 201
    source_id = initialized.json()["id"]
    assert initialized.json()["status"] == "UPLOADING"

    uploaded = source_client.put(
        f"/api/v1/sources/{source_id}/content",
        content=media,
        headers={"content-type": "application/octet-stream"},
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["status"] == "READY"
    assert uploaded.json()["bytes_received"] == len(media)
    assert source_client.get(f"/api/v1/sources/{source_id}").json()["status"] == "READY"

    job = source_client.post(
        "/api/v1/jobs", json={"project_id": project_id, "source_id": source_id}
    )
    assert job.status_code == 201
    assert job.json()["source_id"] == source_id


def test_upload_rejects_invalid_container_and_supports_cancellation(
    source_client: TestClient,
) -> None:
    project_id = create_project(source_client)
    bad_media = b"not a video file"
    initialized = source_client.post(
        "/api/v1/sources/uploads",
        json={"project_id": project_id, "filename": "bad.mp4", "file_size": len(bad_media)},
    )
    source_id = initialized.json()["id"]
    rejected = source_client.put(f"/api/v1/sources/{source_id}/content", content=bad_media)
    assert rejected.status_code == 415
    assert source_client.get(f"/api/v1/sources/{source_id}").json()["status"] == "FAILED"

    waiting = source_client.post(
        "/api/v1/sources/uploads",
        json={"project_id": project_id, "filename": "wait.mp4", "file_size": 100},
    ).json()
    cancelled = source_client.post(f"/api/v1/sources/{waiting['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert (
        source_client.put(
            f"/api/v1/sources/{waiting['id']}/content", content=b"ignored"
        ).status_code
        == 409
    )


def test_url_source_is_validated_and_reported_by_capabilities(
    source_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = create_project(source_client)
    monkeypatch.setattr(routes, "validate_source_url", lambda url: url)
    monkeypatch.setattr(routes, "run_url_acquisition", lambda _source_id, _url: None)
    response = source_client.post(
        "/api/v1/sources/url",
        json={"project_id": project_id, "url": "https://video.example/watch/1"},
    )
    assert response.status_code == 202
    assert response.json()["source_type"] == "URL"
    assert response.json()["status"] == "ACQUIRING"
    assert len(source_client.get("/api/v1/sources", params={"project_id": project_id}).json()) == 1
    capabilities = source_client.get("/api/v1/capabilities").json()
    assert capabilities["source_upload"] is True
    assert capabilities["url_download"] is True


def test_source_url_rejects_local_and_untrusted_destinations() -> None:
    def public_resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34"]

    assert validate_source_url("https://video.example/watch?v=1", public_resolver).startswith(
        "https://video.example/"
    )
    for url in (
        "http://video.example/watch",
        "https://user:pass@video.example/watch",
        "https://127.0.0.1/video",
    ):
        with pytest.raises(UnsafeSourceUrl):
            validate_source_url(url, public_resolver)
    with pytest.raises(UnsafeSourceUrl, match="public addresses"):
        validate_source_url("https://video.example/watch", lambda _host, _port: ["10.0.0.4"])


def test_startup_recovery_marks_interrupted_acquisitions_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_path = tmp_path / "interrupted.db"
    database_url = f"sqlite:///{database_path.as_posix()}"
    engine = create_engine(database_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path / "media"))
    with sessions.begin() as session:
        project = Project(name="Restart recovery")
        session.add(project)
        session.flush()
        source = SourceVideo(
            project_id=project.id,
            source_type=SourceType.URL,
            status=SourceStatus.ACQUIRING,
            source_url="https://video.example/watch",
            file_size=500,
            bytes_received=250,
        )
        session.add(source)
        session.flush()
        source_id = source.id

    partial = Path(f"{source_stage_path(source_id)}.mp4")
    partial.parent.mkdir(parents=True, exist_ok=True)
    partial.write_bytes(b"partial")
    recover_interrupted_sources(database_url)
    with sessions() as session:
        recovered = session.get(SourceVideo, source_id)
        assert recovered is not None
        assert recovered.status == SourceStatus.FAILED
        assert recovered.bytes_received == 0
        assert "API shut down" in (recovered.error_message or "")
    assert not partial.exists()
    engine.dispose()


def test_active_upload_cancellation_signals_writer_for_safe_cleanup() -> None:
    source_id = "phase2-cancellation-test"
    event = register_upload(source_id)
    assert source_task_active(source_id)
    cancel_source_task(source_id)
    assert event.is_set()
    finish_upload(source_id)
    assert not source_task_active(source_id)
