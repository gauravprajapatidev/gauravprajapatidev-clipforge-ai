from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import JobStatus, ProcessingJob, Project
from app.schemas import (
    DashboardRead,
    JobCreate,
    JobRead,
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
)
from app.services.jobs import InvalidJobTransition, transition_job

router = APIRouter()
Database = Annotated[Session, Depends(get_session)]


@router.post("/projects", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, session: Database) -> Project:
    project = Project(name=payload.name, description=payload.description)
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@router.get("/projects", response_model=list[ProjectRead])
def list_projects(session: Database) -> list[Project]:
    return list(session.scalars(select(Project).order_by(Project.created_at.desc())))


@router.get("/projects/{project_id}", response_model=ProjectRead)
def get_project(project_id: UUID, session: Database) -> Project:
    project = session.get(Project, str(project_id))
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.patch("/projects/{project_id}", response_model=ProjectRead)
def update_project(project_id: UUID, payload: ProjectUpdate, session: Database) -> Project:
    project = session.get(Project, str(project_id))
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, key, value)
    session.commit()
    session.refresh(project)
    return project


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: UUID, session: Database) -> Response:
    project = session.get(Project, str(project_id))
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    session.delete(project)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/jobs", response_model=JobRead, status_code=status.HTTP_201_CREATED)
def create_job(payload: JobCreate, session: Database) -> ProcessingJob:
    project_id = str(payload.project_id)
    if session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    job = ProcessingJob(project_id=project_id, status=JobStatus.PENDING, progress=0)
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


@router.get("/jobs", response_model=list[JobRead])
def list_jobs(session: Database, project_id: UUID | None = None) -> list[ProcessingJob]:
    query = select(ProcessingJob).order_by(ProcessingJob.created_at.desc())
    if project_id is not None:
        query = query.where(ProcessingJob.project_id == str(project_id))
    return list(session.scalars(query))


@router.get("/jobs/{job_id}", response_model=JobRead)
def get_job(job_id: UUID, session: Database) -> ProcessingJob:
    job = session.get(ProcessingJob, str(job_id))
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.post("/jobs/{job_id}/cancel", response_model=JobRead)
def cancel_job(job_id: UUID, session: Database) -> ProcessingJob:
    job = session.get(ProcessingJob, str(job_id))
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status == JobStatus.CANCELLED:
        return job
    try:
        transition_job(job, JobStatus.CANCELLED)
    except InvalidJobTransition as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    session.commit()
    session.refresh(job)
    return job


@router.get("/dashboard", response_model=DashboardRead, tags=["dashboard"])
def dashboard(session: Database) -> DashboardRead:
    projects = list(session.scalars(select(Project).order_by(Project.updated_at.desc()).limit(5)))
    jobs = list(
        session.scalars(select(ProcessingJob).order_by(ProcessingJob.created_at.desc()).limit(5))
    )
    project_count = session.scalar(select(func.count()).select_from(Project)) or 0
    active_jobs = (
        session.scalar(
            select(func.count())
            .select_from(ProcessingJob)
            .where(ProcessingJob.status.in_([JobStatus.PENDING, JobStatus.RUNNING]))
        )
        or 0
    )
    return DashboardRead(
        project_count=project_count,
        generated_clip_count=0,
        active_job_count=active_jobs,
        processing_available=False,
        recent_projects=[ProjectRead.model_validate(item) for item in projects],
        recent_jobs=[JobRead.model_validate(item) for item in jobs],
    )


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "clipforge-api"}


@router.get("/capabilities", tags=["system"])
def capabilities() -> dict[str, object]:
    return {
        "project_management": True,
        "persistent_jobs": True,
        "source_upload": False,
        "url_download": False,
        "transcription": False,
        "clip_discovery": False,
        "rendering": False,
    }
