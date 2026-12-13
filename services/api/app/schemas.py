import json
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import JobStatus, SourceStatus, SourceType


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


class DashboardRead(BaseModel):
    project_count: int
    generated_clip_count: int
    active_job_count: int
    processing_available: bool
    recent_projects: list[ProjectRead]
    recent_jobs: list[JobRead]
