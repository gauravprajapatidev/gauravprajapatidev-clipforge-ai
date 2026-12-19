import json
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import ClipCandidate, ClipRender, JobStatus, SourceStatus, SourceType


class ProjectCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    status: Literal["ACTIVE", "ARCHIVED"] | None = None

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "ProjectUpdate":
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("status cannot be null")
        return self


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class JobCreate(BaseModel):
    project_id: UUID
    source_id: UUID | None = None


class UploadInitialize(BaseModel):
    project_id: UUID
    filename: str = Field(min_length=1, max_length=255)
    file_size: int = Field(gt=0)


class UrlSourceCreate(BaseModel):
    project_id: UUID
    url: str = Field(min_length=1, max_length=4096)


class SourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    source_type: SourceType
    status: SourceStatus
    original_filename: str | None
    source_url: str | None
    title: str | None
    duration_seconds: float | None
    file_size: int
    bytes_received: int
    error_message: str | None
    media_metadata: dict[str, object] | None
    created_at: datetime
    updated_at: datetime


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    source_id: str | None
    status: JobStatus
    current_stage: str | None
    progress: int = Field(ge=0, le=100)
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    discovery_diagnostics: dict[str, object] | None = None


class TranscriptRead(BaseModel):
    job_id: str
    source_id: str
    language: str | None
    words: list[dict[str, object]]
    created_at: datetime

    @classmethod
    def from_model(cls, transcript: object) -> "TranscriptRead":
        return cls(
            job_id=transcript.job_id,
            source_id=transcript.source_id,
            language=transcript.language,
            words=json.loads(transcript.words_json),
            created_at=transcript.created_at,
        )


class ClipCandidateRead(BaseModel):
    id: str
    job_id: str
    source_id: str
    start_seconds: float
    end_seconds: float
    original_start_seconds: float | None
    original_end_seconds: float | None
    duration_seconds: float
    transcript: str
    discovery_source: str
    score: float
    score_signals: dict[str, float]
    score_explanations: dict[str, str]
    score_version: str
    diagnostics: list[str]
    review_status: Literal["PENDING", "KEEP", "DISCARD"]
    created_at: datetime

    @classmethod
    def from_model(cls, candidate: ClipCandidate) -> "ClipCandidateRead":
        return cls(
            id=candidate.id,
            job_id=candidate.job_id,
            source_id=candidate.source_id,
            start_seconds=candidate.start_seconds,
            end_seconds=candidate.end_seconds,
            original_start_seconds=candidate.original_start_seconds,
            original_end_seconds=candidate.original_end_seconds,
            duration_seconds=candidate.end_seconds - candidate.start_seconds,
            transcript=candidate.transcript,
            discovery_source=candidate.discovery_source,
            score=candidate.score,
            score_signals=json.loads(candidate.score_signals_json),
            score_explanations=json.loads(candidate.score_explanations_json),
            score_version=candidate.score_version,
            diagnostics=json.loads(candidate.diagnostics_json),
            review_status=candidate.review_status,
            created_at=candidate.created_at,
        )


class ClipCandidateReview(BaseModel):
    review_status: Literal["KEEP", "DISCARD"]


class RenderPreferencesInput(BaseModel):
    width: int = Field(default=1080, ge=2, le=3840, multiple_of=2)
    height: int = Field(default=1920, ge=2, le=3840, multiple_of=2)
    aspect_ratio: str = Field(default="9:16", pattern=r"^\d{1,2}:\d{1,2}$")
    container: Literal["mp4"] = "mp4"
    video_codec: Literal["h264"] = "h264"
    audio_codec: Literal["aac"] = "aac"

    @model_validator(mode="after")
    def validate_aspect_ratio(self) -> "RenderPreferencesInput":
        numerator, denominator = (int(value) for value in self.aspect_ratio.split(":"))
        if denominator <= 0 or self.width * denominator != self.height * numerator:
            raise ValueError("aspect_ratio must match the selected render dimensions")
        return self


class ManualClipRenderInput(RenderPreferencesInput):
    start_seconds: float = Field(ge=0, allow_inf_nan=False)
    end_seconds: float = Field(gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_clip_range(self) -> "ManualClipRenderInput":
        if self.end_seconds <= self.start_seconds:
            raise ValueError("end_seconds must be greater than start_seconds")
        if self.end_seconds - self.start_seconds > 180:
            raise ValueError("Manual clips cannot exceed 180 seconds")
        return self


class ClipRenderRead(BaseModel):
    id: str
    candidate_id: str | None
    source_id: str
    start_seconds: float
    end_seconds: float
    status: Literal["PENDING", "RUNNING", "COMPLETED", "FAILED", "CANCELLED"]
    preferences: dict[str, object]
    file_size_bytes: int | None
    duration_seconds: float | None
    error_message: str | None
    progress: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    download_url: str | None

    @classmethod
    def from_model(cls, render: ClipRender) -> "ClipRenderRead":
        return cls(
            id=render.id,
            candidate_id=render.candidate_id,
            source_id=render.source_id,
            start_seconds=render.start_seconds,
            end_seconds=render.end_seconds,
            status=render.status,
            preferences=json.loads(render.preferences_json),
            file_size_bytes=render.file_size_bytes,
            duration_seconds=render.duration_seconds,
            error_message=render.error_message,
            progress=render.progress,
            created_at=render.created_at,
            started_at=render.started_at,
            completed_at=render.completed_at,
            download_url=f"/api/v1/renders/{render.id}/download"
            if render.status == "COMPLETED" and render.output_path
            else None,
        )


class ClipLibraryItem(BaseModel):
    id: str
    project_id: str
    project_name: str
    origin: Literal["MANUAL", "AI_CANDIDATE"]
    candidate_id: str | None
    transcript: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    width: int
    height: int
    completed_at: datetime
    file_size_bytes: int
    download_url: str


class ClipLibraryPage(BaseModel):
    items: list[ClipLibraryItem]
    total_count: int
    limit: int
    offset: int


class ClipArchiveRequest(BaseModel):
    render_ids: list[UUID] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def require_unique_render_ids(self) -> "ClipArchiveRequest":
        if len(set(self.render_ids)) != len(self.render_ids):
            raise ValueError("render_ids must be unique")
        return self


class DashboardRead(BaseModel):
    project_count: int
    generated_clip_count: int
    active_job_count: int
    processing_available: bool
    recent_projects: list[ProjectRead]
    recent_jobs: list[JobRead]
