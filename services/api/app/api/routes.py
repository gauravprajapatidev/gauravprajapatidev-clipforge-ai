from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import Project
from app.schemas import ProjectCreate, ProjectRead

router = APIRouter()


@router.post("/projects", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate, session: Annotated[Session, Depends(get_session)]
) -> Project:
    project = Project(name=payload.name)
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@router.get("/projects", response_model=list[ProjectRead])
def list_projects(session: Annotated[Session, Depends(get_session)]) -> list[Project]:
    return list(session.scalars(select(Project).order_by(Project.created_at.desc())))


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "clipforge-api"}


@router.get("/capabilities", tags=["system"])
def capabilities() -> dict[str, object]:
    return {
        "source_upload": False,
        "url_download": False,
        "transcription": False,
        "clip_discovery": False,
        "rendering": False,
        "note": "Base scaffold only. Integrations are not implemented yet.",
    }
