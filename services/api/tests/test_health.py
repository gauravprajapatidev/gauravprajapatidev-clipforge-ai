from app.database import Base, get_session
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

client = TestClient(app)


def test_health() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_projects_persist_and_validate_names() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(test_engine)
    test_sessions = sessionmaker(bind=test_engine, expire_on_commit=False)

    def override_session():
        with test_sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as test_client:
            created = test_client.post("/api/v1/projects", json={"name": "  Demo  "})
            assert created.status_code == 201
            assert created.json()["name"] == "Demo"
            project_id = created.json()["id"]

            listed = test_client.get("/api/v1/projects")
            assert listed.status_code == 200
            assert [project["id"] for project in listed.json()] == [project_id]
            assert test_client.post("/api/v1/projects", json={"name": "  "}).status_code == 422
    finally:
        app.dependency_overrides.pop(get_session, None)
        test_engine.dispose()
