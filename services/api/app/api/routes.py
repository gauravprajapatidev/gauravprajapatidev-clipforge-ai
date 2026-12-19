import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID
from zipfile import ZIP_STORED, ZipFile

from clipforge.acquisition.url_safety import UnsafeSourceUrl, validate_source_url
from clipforge.media.tools import MediaToolchain
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_session
from app.models import (
    ClipCandidate,
    ClipRender,
    JobStatus,
    ProcessingJob,
    Project,
    SourceStatus,
    SourceType,
    SourceVideo,
    Transcript,
)
from app.schemas import (
    ClipArchiveRequest,
    ClipCandidateRead,
    ClipCandidateReview,
    ClipLibraryItem,
    ClipLibraryPage,
    ClipRenderRead,
    DashboardRead,
    ManualClipRenderInput,
    JobCreate,
    JobRead,
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
    RenderPreferencesInput,
    SourceRead,
    TranscriptRead,
    UploadInitialize,
    UrlSourceCreate,
)
from app.services.jobs import InvalidJobTransition, transition_job
from app.services.sources import (
    cancel_source_task,
    finish_upload,
    is_supported_video_file,
    register_upload,
    run_url_acquisition,
    source_destination,
    source_path,
    source_stage_path,
    source_task_active,
)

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
    sources = list(
        session.scalars(select(SourceVideo).where(SourceVideo.project_id == str(project_id)))
    )
    project_source_ids = select(SourceVideo.id).where(SourceVideo.project_id == str(project_id))
    renders = list(
        session.scalars(select(ClipRender).where(ClipRender.source_id.in_(project_source_ids)))
    )
    render_root = (Path(settings.storage_dir) / "renders").resolve()
    for render in renders:
        if render.status in {"PENDING", "RUNNING"}:
            render.status = "CANCELLED"
            render.completed_at = datetime.now(UTC)
        if render.output_path:
            output = Path(render.output_path).resolve()
            if output.is_relative_to(render_root):
                output.unlink(missing_ok=True)
    session.commit()
    for source in sources:
        cancel_source_task(source.id)
        if source.stored_path:
            source_path(source.stored_path).unlink(missing_ok=True)
        if not source_task_active(source.id):
            source_stage_path(source.id).unlink(missing_ok=True)
            for staged in source_stage_path(source.id).parent.glob(
                f"{source_stage_path(source.id).name}.*"
            ):
                staged.unlink(missing_ok=True)
    session.delete(project)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/jobs", response_model=JobRead, status_code=status.HTTP_201_CREATED)
def create_job(payload: JobCreate, session: Database) -> ProcessingJob:
    project_id = str(payload.project_id)
    if session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    source_id = str(payload.source_id) if payload.source_id else None
    if source_id:
        source = session.get(SourceVideo, source_id)
        if source is None or source.project_id != project_id:
            raise HTTPException(status_code=404, detail="Source not found in this project")
        if source.status != SourceStatus.READY:
            raise HTTPException(
                status_code=409, detail="Source must be ready before creating a job"
            )
    job = ProcessingJob(
        project_id=project_id, source_id=source_id, status=JobStatus.PENDING, progress=0
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


@router.post("/sources/uploads", response_model=SourceRead, status_code=status.HTTP_201_CREATED)
def initialize_upload(payload: UploadInitialize, session: Database) -> SourceVideo:
    if session.get(Project, str(payload.project_id)) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    filename = Path(payload.filename.replace("\\", "/")).name.strip()
    suffix = Path(filename).suffix.casefold()
    if not filename or any(ord(char) < 32 for char in filename):
        raise HTTPException(status_code=422, detail="Enter a valid video filename")
    if suffix not in {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi"}:
        raise HTTPException(status_code=415, detail="Supported formats: MP4, MOV, MKV, WebM, AVI")
    maximum = settings.max_upload_mb * 1024 * 1024
    if payload.file_size > maximum:
        raise HTTPException(status_code=413, detail="Video exceeds the configured upload limit")
    source = SourceVideo(
        project_id=str(payload.project_id),
        source_type=SourceType.UPLOAD,
        status=SourceStatus.UPLOADING,
        original_filename=filename[:255],
        file_size=payload.file_size,
        bytes_received=0,
    )
    session.add(source)
    session.commit()
    session.refresh(source)
    source_stage_path(source.id).parent.mkdir(parents=True, exist_ok=True)
    return source


@router.put("/sources/{source_id}/content", response_model=SourceRead)
async def upload_source_content(
    source_id: UUID, request: Request, session: Database
) -> SourceVideo:
    source = session.get(SourceVideo, str(source_id))
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    if source.status != SourceStatus.UPLOADING:
        raise HTTPException(status_code=409, detail="Source is not waiting for an upload")
    content_length = request.headers.get("content-length")
    try:
        if content_length and int(content_length) != source.file_size:
            raise HTTPException(
                status_code=400, detail="Upload size did not match the initialized size"
            )
    except ValueError as error:
        raise HTTPException(status_code=400, detail="Invalid content length") from error

    stage = source_stage_path(source.id)
    cancellation = register_upload(str(source_id))
    received = 0
    try:
        with stage.open("wb") as output:
            async for chunk in request.stream():
                if not chunk:
                    continue
                session.refresh(source, attribute_names=["status"])
                if source.status == SourceStatus.CANCELLED or cancellation.is_set():
                    raise UploadCancelled
                received += len(chunk)
                if received > source.file_size or received > settings.max_upload_mb * 1024 * 1024:
                    raise HTTPException(
                        status_code=413, detail="Upload exceeded the declared size limit"
                    )
                output.write(chunk)
                if received - source.bytes_received >= 1024 * 1024:
                    source.bytes_received = received
                    session.commit()
        if received != source.file_size:
            raise HTTPException(status_code=400, detail="Upload ended before the declared size")
        session.refresh(source, attribute_names=["status"])
        if source.status == SourceStatus.CANCELLED or cancellation.is_set():
            raise UploadCancelled
        if not is_supported_video_file(
            stage, Path(source.original_filename or "").suffix.casefold()
        ):
            raise HTTPException(
                status_code=415, detail="Uploaded file is not a supported video container"
            )
        destination, relative = source_destination(
            source, Path(source.original_filename or "video.mp4").suffix.casefold()
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        stage.replace(destination)
        source.status = SourceStatus.READY
        source.stored_path = relative
        source.bytes_received = received
        source.error_message = None
        session.commit()
        session.refresh(source)
        return source
    except UploadCancelled:
        stage.unlink(missing_ok=True)
        raise HTTPException(status_code=409, detail="Upload was cancelled") from None
    except Exception as error:
        stage.unlink(missing_ok=True)
        source = session.get(SourceVideo, str(source_id))
        if source and source.status != SourceStatus.CANCELLED:
            source.status = SourceStatus.FAILED
            source.bytes_received = 0
            source.error_message = str(getattr(error, "detail", error))[:1000]
            session.commit()
        raise
    finally:
        finish_upload(str(source_id))


class UploadCancelled(Exception):
    pass


@router.post("/sources/url", response_model=SourceRead, status_code=status.HTTP_202_ACCEPTED)
def create_url_source(
    payload: UrlSourceCreate,
    background_tasks: BackgroundTasks,
    session: Database,
) -> SourceVideo:
    if session.get(Project, str(payload.project_id)) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    try:
        safe_url = validate_source_url(payload.url)
    except UnsafeSourceUrl as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    source = SourceVideo(
        project_id=str(payload.project_id),
        source_type=SourceType.URL,
        status=SourceStatus.ACQUIRING,
        source_url=safe_url,
        file_size=0,
        bytes_received=0,
    )
    session.add(source)
    session.commit()
    session.refresh(source)
    background_tasks.add_task(run_url_acquisition, source.id, safe_url)
    return source


@router.get("/sources", response_model=list[SourceRead])
def list_sources(session: Database, project_id: UUID) -> list[SourceVideo]:
    if session.get(Project, str(project_id)) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return list(
        session.scalars(
            select(SourceVideo)
            .where(SourceVideo.project_id == str(project_id))
            .order_by(SourceVideo.created_at.desc())
        )
    )


@router.get("/sources/{source_id}", response_model=SourceRead)
def get_source(source_id: UUID, session: Database) -> SourceVideo:
    source = session.get(SourceVideo, str(source_id))
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    return source


@router.get("/sources/{source_id}/video")
def stream_source_video(source_id: UUID, session: Database) -> FileResponse:
    source = session.get(SourceVideo, str(source_id))
    if source is None or source.status != SourceStatus.READY or not source.stored_path:
        raise HTTPException(status_code=404, detail="Ready source video not found")
    try:
        path = source_path(source.stored_path)
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Source video is unavailable") from error
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Source video is unavailable")
    media_type = {
        ".mp4": "video/mp4",
        ".m4v": "video/mp4",
        ".mov": "video/quicktime",
        ".mkv": "video/x-matroska",
        ".webm": "video/webm",
        ".avi": "video/x-msvideo",
    }.get(path.suffix.casefold(), "application/octet-stream")
    return FileResponse(path, media_type=media_type)


@router.post(
    "/sources/{source_id}/renders",
    response_model=ClipRenderRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_manual_clip_render(
    source_id: UUID, payload: ManualClipRenderInput, session: Database
) -> ClipRender:
    source = session.get(SourceVideo, str(source_id))
    if source is None or source.status != SourceStatus.READY or not source.stored_path:
        raise HTTPException(status_code=404, detail="Ready source video not found")
    try:
        media_path = source_path(source.stored_path)
        if not media_path.is_file():
            raise HTTPException(status_code=404, detail="Source video is unavailable")
        media_info = MediaToolchain(settings.ffmpeg_path, settings.ffprobe_path).probe(media_path)
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(
            status_code=422, detail="Unable to read source video metadata"
        ) from error
    if payload.end_seconds > media_info.duration_seconds:
        raise HTTPException(status_code=422, detail="Clip end exceeds the source video duration")
    source.duration_seconds = media_info.duration_seconds
    source.media_metadata_json = media_info.model_dump_json()
    preferences = RenderPreferencesInput.model_validate(
        payload.model_dump(exclude={"start_seconds", "end_seconds"})
    )
    render = ClipRender(
        candidate_id=None,
        source_id=source.id,
        start_seconds=payload.start_seconds,
        end_seconds=payload.end_seconds,
        preferences_json=preferences.model_dump_json(),
        status="PENDING",
        progress=0,
    )
    session.add(render)
    session.commit()
    session.refresh(render)
    return ClipRenderRead.from_model(render)


@router.post("/sources/{source_id}/cancel", response_model=SourceRead)
def cancel_source(source_id: UUID, session: Database) -> SourceVideo:
    source = session.get(SourceVideo, str(source_id))
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    if source.status not in {SourceStatus.UPLOADING, SourceStatus.ACQUIRING}:
        raise HTTPException(status_code=409, detail="Source is not being acquired")
    cancel_source_task(source.id)
    source.status = SourceStatus.CANCELLED
    source.error_message = None
    session.commit()
    session.refresh(source)
    if not source_task_active(source.id):
        stage = source_stage_path(source.id)
        stage.unlink(missing_ok=True)
        for staged in stage.parent.glob(f"{stage.name}.*"):
            staged.unlink(missing_ok=True)
    return source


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


@router.get("/jobs/{job_id}/transcript", response_model=TranscriptRead)
def get_transcript(job_id: UUID, session: Database) -> TranscriptRead:
    transcript = session.scalar(select(Transcript).where(Transcript.job_id == str(job_id)))
    if transcript is None:
        raise HTTPException(status_code=404, detail="Transcript is not available")
    return TranscriptRead.from_model(transcript)


@router.get("/jobs/{job_id}/clips", response_model=list[ClipCandidateRead])
def list_clip_candidates(
    job_id: UUID,
    session: Database,
    review_status: Literal["PENDING", "KEEP", "DISCARD"] | None = None,
    sort_by: Literal["score", "start_seconds", "created_at"] = "score",
    sort_order: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    project_id: UUID | None = None,
) -> list[ClipCandidateRead]:
    job = session.get(ProcessingJob, str(job_id))
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if project_id is not None and job.project_id != str(project_id):
        raise HTTPException(status_code=404, detail="Job not found in this project")
    if job.source_id is not None:
        source = session.get(SourceVideo, job.source_id)
        if source is None or source.project_id != job.project_id:
            raise HTTPException(status_code=409, detail="Job source ownership is inconsistent")
    query = select(ClipCandidate).where(ClipCandidate.job_id == str(job_id))
    if job.source_id is None:
        query = query.where(ClipCandidate.id == "")
    else:
        query = query.where(ClipCandidate.source_id == job.source_id)
    if review_status is not None:
        query = query.where(ClipCandidate.review_status == review_status)
    sort_column = {
        "score": ClipCandidate.score,
        "start_seconds": ClipCandidate.start_seconds,
        "created_at": ClipCandidate.created_at,
    }[sort_by]
    ordering = sort_column.asc() if sort_order == "asc" else sort_column.desc()
    query = query.order_by(ordering, ClipCandidate.start_seconds.asc(), ClipCandidate.id.asc())
    candidates = session.scalars(query.limit(limit).offset(offset))
    return [ClipCandidateRead.from_model(item) for item in candidates]


@router.patch("/clips/{candidate_id}", response_model=ClipCandidateRead)
def review_clip_candidate(
    candidate_id: UUID, payload: ClipCandidateReview, session: Database
) -> ClipCandidateRead:
    candidate = session.get(ClipCandidate, str(candidate_id))
    if candidate is None:
        raise HTTPException(status_code=404, detail="Clip candidate not found")
    job = session.get(ProcessingJob, candidate.job_id)
    source = session.get(SourceVideo, candidate.source_id)
    if (
        job is None
        or source is None
        or job.source_id != candidate.source_id
        or job.project_id != source.project_id
    ):
        raise HTTPException(status_code=404, detail="Clip candidate not found")
    if candidate.review_status == payload.review_status:
        return ClipCandidateRead.from_model(candidate)
    if candidate.review_status != "PENDING":
        raise HTTPException(status_code=409, detail="Reviewed candidates cannot be changed")
    result = session.execute(
        update(ClipCandidate)
        .where(
            ClipCandidate.id == str(candidate_id),
            ClipCandidate.review_status == "PENDING",
        )
        .values(review_status=payload.review_status)
    )
    if result.rowcount != 1:
        session.refresh(candidate)
        if candidate.review_status == payload.review_status:
            return ClipCandidateRead.from_model(candidate)
        raise HTTPException(status_code=409, detail="Candidate review changed concurrently")
    session.commit()
    session.refresh(candidate)
    return ClipCandidateRead.from_model(candidate)


@router.post(
    "/clips/{candidate_id}/renders",
    response_model=ClipRenderRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_clip_render(
    candidate_id: UUID, payload: RenderPreferencesInput, session: Database
) -> ClipRender:
    candidate = session.get(ClipCandidate, str(candidate_id))
    if candidate is None:
        raise HTTPException(status_code=404, detail="Clip candidate not found")
    job = session.get(ProcessingJob, candidate.job_id)
    source = session.get(SourceVideo, candidate.source_id)
    if (
        job is None
        or source is None
        or job.source_id != candidate.source_id
        or job.project_id != source.project_id
        or not source.stored_path
        or source.status != SourceStatus.READY
    ):
        raise HTTPException(status_code=404, detail="Clip candidate not found")
    if candidate.review_status == "DISCARD":
        raise HTTPException(status_code=409, detail="Discarded candidates cannot be rendered")
    candidate.review_status = "KEEP"
    render = ClipRender(
        candidate_id=candidate.id,
        source_id=source.id,
        start_seconds=candidate.start_seconds,
        end_seconds=candidate.end_seconds,
        preferences_json=payload.model_dump_json(),
        status="PENDING",
        progress=0,
    )
    session.add(render)
    session.commit()
    session.refresh(render)
    return ClipRenderRead.from_model(render)


@router.get("/clips/{candidate_id}/renders", response_model=list[ClipRenderRead])
def list_clip_renders(candidate_id: UUID, session: Database) -> list[ClipRenderRead]:
    candidate = session.get(ClipCandidate, str(candidate_id))
    if candidate is None:
        raise HTTPException(status_code=404, detail="Clip candidate not found")
    renders = session.scalars(
        select(ClipRender)
        .where(ClipRender.candidate_id == candidate.id)
        .order_by(ClipRender.created_at)
    )
    return [ClipRenderRead.from_model(item) for item in renders]


@router.get("/renders/library", response_model=ClipLibraryPage)
def list_clip_library(
    session: Database,
    project_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ClipLibraryPage:
    statement = (
        select(ClipRender, ClipCandidate, SourceVideo, Project)
        .outerjoin(ClipCandidate, ClipRender.candidate_id == ClipCandidate.id)
        .join(SourceVideo, ClipRender.source_id == SourceVideo.id)
        .join(Project, SourceVideo.project_id == Project.id)
        .where(ClipRender.status == "COMPLETED", ClipRender.output_path.is_not(None))
    )
    if project_id is not None:
        statement = statement.where(Project.id == str(project_id))
    records = session.execute(
        statement.order_by(
            ClipRender.completed_at.desc(), ClipRender.created_at.desc(), ClipRender.id.desc()
        )
    ).all()

    available: list[ClipLibraryItem] = []
    for render, candidate, _source, project in records:
        output = _render_output_file(render)
        if output is None or render.file_size_bytes is None or render.duration_seconds is None:
            continue
        preferences = json.loads(render.preferences_json)
        available.append(
            ClipLibraryItem(
                id=render.id,
                project_id=project.id,
                project_name=project.name,
                origin="AI_CANDIDATE" if candidate else "MANUAL",
                candidate_id=candidate.id if candidate else None,
                transcript=candidate.transcript if candidate else "",
                start_seconds=render.start_seconds,
                end_seconds=render.end_seconds,
                duration_seconds=render.duration_seconds,
                width=int(preferences.get("width", 0)),
                height=int(preferences.get("height", 0)),
                completed_at=render.completed_at or render.created_at,
                file_size_bytes=render.file_size_bytes,
                download_url=f"/api/v1/renders/{render.id}/download",
            )
        )
    return ClipLibraryPage(
        items=available[offset : offset + limit],
        total_count=len(available),
        limit=limit,
        offset=offset,
    )


@router.get("/renders/{render_id}", response_model=ClipRenderRead)
def get_clip_render(render_id: UUID, session: Database) -> ClipRenderRead:
    render = session.get(ClipRender, str(render_id))
    if render is None:
        raise HTTPException(status_code=404, detail="Render not found")
    return ClipRenderRead.from_model(render)


@router.post("/renders/{render_id}/cancel", response_model=ClipRenderRead)
def cancel_clip_render(render_id: UUID, session: Database) -> ClipRenderRead:
    render = session.get(ClipRender, str(render_id))
    if render is None:
        raise HTTPException(status_code=404, detail="Render not found")
    if render.status not in {"PENDING", "RUNNING"}:
        raise HTTPException(status_code=409, detail="Render is no longer active")
    render.status = "CANCELLED"
    render.error_message = None
    render.completed_at = datetime.now(UTC)
    session.commit()
    session.refresh(render)
    return ClipRenderRead.from_model(render)


@router.post(
    "/renders/{render_id}/retry",
    response_model=ClipRenderRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def retry_clip_render(render_id: UUID, session: Database) -> ClipRenderRead:
    render = session.get(ClipRender, str(render_id))
    if render is None:
        raise HTTPException(status_code=404, detail="Render not found")
    if render.status not in {"FAILED", "CANCELLED"}:
        raise HTTPException(
            status_code=409, detail="Only failed or cancelled renders can be retried"
        )
    try:
        preferences = RenderPreferencesInput.model_validate_json(render.preferences_json)
    except ValueError as error:
        raise HTTPException(
            status_code=409, detail="Render preferences cannot be retried"
        ) from error
    retry = ClipRender(
        candidate_id=render.candidate_id,
        source_id=render.source_id,
        start_seconds=render.start_seconds,
        end_seconds=render.end_seconds,
        status="PENDING",
        preferences_json=preferences.model_dump_json(),
        progress=0,
    )
    session.add(retry)
    session.commit()
    session.refresh(retry)
    return ClipRenderRead.from_model(retry)


def _render_output_file(render: ClipRender) -> Path | None:
    if render.status != "COMPLETED" or not render.output_path:
        return None
    root = (Path(settings.storage_dir) / "renders").resolve()
    try:
        output = Path(render.output_path).resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if not output.is_relative_to(root) or not output.is_file():
        return None
    return output


def _remove_archive_file(path: Path) -> None:
    path.unlink(missing_ok=True)


@router.post("/renders/archive")
def download_clip_archive(
    payload: ClipArchiveRequest,
    background_tasks: BackgroundTasks,
    session: Database,
) -> FileResponse:
    records = session.execute(
        select(ClipRender, ClipCandidate, Project)
        .outerjoin(ClipCandidate, ClipRender.candidate_id == ClipCandidate.id)
        .join(SourceVideo, ClipRender.source_id == SourceVideo.id)
        .join(Project, SourceVideo.project_id == Project.id)
        .where(ClipRender.id.in_([str(render_id) for render_id in payload.render_ids]))
    ).all()
    by_id = {render.id: (render, candidate, project) for render, candidate, project in records}
    if len(by_id) != len(payload.render_ids):
        raise HTTPException(status_code=404, detail="One or more renders were not found")

    selected: list[tuple[ClipRender, ClipCandidate | None, Project, Path]] = []
    for render_id in payload.render_ids:
        render, candidate, project = by_id[str(render_id)]
        if render.status != "COMPLETED":
            raise HTTPException(status_code=409, detail="Only completed renders can be exported")
        output = _render_output_file(render)
        if output is None or render.file_size_bytes is None or render.duration_seconds is None:
            raise HTTPException(
                status_code=409, detail="One or more render outputs are unavailable"
            )
        selected.append((render, candidate, project, output))

    archive_root = Path(settings.storage_dir) / "archives"
    archive_root.mkdir(parents=True, exist_ok=True)
    temporary = tempfile.NamedTemporaryFile(
        prefix="clipforge-", suffix=".zip", dir=archive_root, delete=False
    )
    archive_path = Path(temporary.name)
    temporary.close()
    manifest_clips: list[dict[str, object]] = []
    try:
        with ZipFile(archive_path, "w", compression=ZIP_STORED) as archive:
            for render, candidate, project, output in selected:
                archive.write(output, arcname=f"clips/{render.id}.mp4")
                preferences = json.loads(render.preferences_json)
                manifest_clips.append(
                    {
                        "render_id": render.id,
                        "project": {"id": project.id, "name": project.name},
                        "origin": "AI_CANDIDATE" if candidate else "MANUAL",
                        "candidate": ({
                            "id": candidate.id,
                            "transcript": candidate.transcript,
                        } if candidate else None),
                        "clip_range": {
                            "start_seconds": render.start_seconds,
                            "end_seconds": render.end_seconds,
                        },
                        "output": {
                            "width": int(preferences.get("width", 0)),
                            "height": int(preferences.get("height", 0)),
                            "duration_seconds": render.duration_seconds,
                            "file_size_bytes": render.file_size_bytes,
                            "completed_at": (render.completed_at or render.created_at).isoformat(),
                        },
                    }
                )
            archive.writestr(
                "manifest.json",
                json.dumps({"clips": manifest_clips}, ensure_ascii=False, indent=2),
            )
    except Exception as error:
        _remove_archive_file(archive_path)
        if isinstance(error, OSError):
            raise HTTPException(
                status_code=409, detail="A render output became unavailable"
            ) from error
        raise

    background_tasks.add_task(_remove_archive_file, archive_path)
    return FileResponse(
        archive_path,
        media_type="application/zip",
        filename="clipforge-clips.zip",
        background=background_tasks,
    )


@router.get("/renders/{render_id}/download")
def download_clip_render(render_id: UUID, session: Database) -> FileResponse:
    render = session.get(ClipRender, str(render_id))
    output = _render_output_file(render) if render else None
    if output is None:
        raise HTTPException(status_code=404, detail="Rendered clip not found")
    return FileResponse(output, media_type="video/mp4", filename=f"clip-{render.id}.mp4")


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
    generated_clip_count = (
        session.scalar(
            select(func.count()).select_from(ClipRender).where(ClipRender.status == "COMPLETED")
        )
        or 0
    )
    heartbeat = Path(settings.storage_dir) / "worker.heartbeat"
    processing_available = False
    if heartbeat.is_file():
        try:
            processing_available = datetime.now(UTC).timestamp() - heartbeat.stat().st_mtime <= 8
        except OSError:
            processing_available = False
    return DashboardRead(
        project_count=project_count,
        generated_clip_count=generated_clip_count,
        active_job_count=active_jobs,
        processing_available=processing_available,
        recent_projects=[ProjectRead.model_validate(item) for item in projects],
        recent_jobs=[JobRead.model_validate(item) for item in jobs],
    )


@router.get("/worker/health", tags=["system"])
def worker_health() -> dict[str, object]:
    heartbeat = Path(settings.storage_dir) / "worker.heartbeat"
    last_heartbeat = None
    available = False
    if heartbeat.is_file():
        try:
            modified = heartbeat.stat().st_mtime
            last_heartbeat = datetime.fromtimestamp(modified, UTC).isoformat()
            available = datetime.now(UTC).timestamp() - modified <= 8
        except OSError:
            available = False
    return {
        "available": available,
        "status": "healthy" if available else "unavailable",
        "last_heartbeat": last_heartbeat,
    }


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "clipforge-api"}


@router.get("/capabilities", tags=["system"])
def capabilities() -> dict[str, object]:
    return {
        "project_management": True,
        "persistent_jobs": True,
        "source_upload": True,
        "url_download": True,
        "transcription": True,
        "clip_discovery": True,
        "manual_clipping": True,
        "rendering": True,
        "worker_health": True,
    }
