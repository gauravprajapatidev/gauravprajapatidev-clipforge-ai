from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from app.core.config import settings
from app.database import Base, get_session
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def client() -> Iterator[TestClient]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(test_engine)
    test_sessions = sessionmaker(bind=test_engine, expire_on_commit=False)

    def override_session() -> Iterator[Session]:
        with test_sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_session, None)
        test_engine.dispose()


def test_project_crud_and_cascading_job_delete(client: TestClient) -> None:
    created = client.post(
        "/api/v1/projects", json={"name": "Launch review", "description": "Notes"}
    )
    assert created.status_code == 201
    project_id = created.json()["id"]
    assert created.json()["status"] == "ACTIVE"

    assert client.get(f"/api/v1/projects/{project_id}").json()["description"] == "Notes"
    updated = client.patch(
        f"/api/v1/projects/{project_id}", json={"name": "Launch", "status": "ARCHIVED"}
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Launch"
    assert updated.json()["status"] == "ARCHIVED"
    assert updated.json()["updated_at"] >= created.json()["updated_at"]
    assert client.get("/api/v1/projects").json()[0]["id"] == project_id

    job = client.post("/api/v1/jobs", json={"project_id": project_id})
    assert job.status_code == 201
    assert client.delete(f"/api/v1/projects/{project_id}").status_code == 204
    assert client.get(f"/api/v1/projects/{project_id}").status_code == 404
    assert client.get(f"/api/v1/jobs/{job.json()['id']}").status_code == 404


def test_project_and_job_validation_and_cancellation(client: TestClient) -> None:
    assert client.post("/api/v1/projects", json={"name": " "}).status_code == 422
    assert client.post("/api/v1/projects", json={"name": "X" * 121}).status_code == 422
    assert client.get("/api/v1/projects/not-a-uuid").status_code == 422
    assert client.post("/api/v1/jobs", json={"project_id": "not-a-uuid"}).status_code == 422
    assert (
        client.post(
            "/api/v1/jobs", json={"project_id": "00000000-0000-0000-0000-000000000000"}
        ).status_code
        == 404
    )

    project_id = client.post("/api/v1/projects", json={"name": "Queue"}).json()["id"]
    created = client.post("/api/v1/jobs", json={"project_id": project_id})
    job_id = created.json()["id"]
    assert created.json()["status"] == "PENDING"
    assert client.get("/api/v1/jobs", params={"project_id": project_id}).json()[0]["id"] == job_id
    assert client.post(f"/api/v1/jobs/{job_id}/cancel").json()["status"] == "CANCELLED"
    assert client.post(f"/api/v1/jobs/{job_id}/cancel").status_code == 200

    assert client.patch(f"/api/v1/projects/{project_id}", json={"name": None}).status_code == 422


def test_dashboard_and_capabilities_are_explicit(client: TestClient) -> None:
    dashboard = client.get("/api/v1/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["project_count"] == 0
    assert dashboard.json()["processing_available"] is False
    capabilities = client.get("/api/v1/capabilities").json()
    assert capabilities["persistent_jobs"] is True
    assert capabilities["rendering"] is True


def test_api_restart_keeps_projects_and_jobs() -> None:
    with TemporaryDirectory(prefix=".phase1-restart-", dir=Path.cwd()) as directory:
        database_path = Path(directory) / "restart.db"
        database_url = f"sqlite:///{database_path.as_posix()}"
        original_url = settings.database_url
        settings.database_url = database_url
        test_engine = create_engine(database_url, connect_args={"check_same_thread": False})
        test_sessions = sessionmaker(bind=test_engine, expire_on_commit=False)

        def override_session() -> Iterator[Session]:
            with test_sessions() as session:
                yield session

        app.dependency_overrides[get_session] = override_session
        try:
            with TestClient(app) as first_run:
                created = first_run.post("/api/v1/projects", json={"name": "Survives restart"})
                project_id = created.json()["id"]
                job = first_run.post("/api/v1/jobs", json={"project_id": project_id})
                job_id = job.json()["id"]

            with TestClient(app) as second_run:
                assert second_run.get(f"/api/v1/projects/{project_id}").status_code == 200
                assert second_run.get(f"/api/v1/jobs/{job_id}").json()["status"] == "PENDING"
        finally:
            app.dependency_overrides.pop(get_session, None)
            test_engine.dispose()
            settings.database_url = original_url


def test_worker_health_reports_missing_and_fresh_heartbeat(
    client: TestClient, tmp_path, monkeypatch
) -> None:
    from app.api import routes

    monkeypatch.setattr(routes.settings, "storage_dir", str(tmp_path))
    missing = client.get("/api/v1/worker/health")
    assert missing.status_code == 200
    assert missing.json() == {
        "available": False,
        "status": "unavailable",
        "last_heartbeat": None,
    }

    heartbeat = tmp_path / "worker.heartbeat"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.touch()
    fresh = client.get("/api/v1/worker/health")
    assert fresh.status_code == 200
    assert fresh.json()["available"] is True
    assert fresh.json()["status"] == "healthy"
    assert fresh.json()["last_heartbeat"]
