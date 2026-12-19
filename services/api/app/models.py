import json
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from sqlalchemy import (
    DDL,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
    func,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class JobStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class SourceType(StrEnum):
    UPLOAD = "UPLOAD"
    URL = "URL"


class SourceStatus(StrEnum):
    UPLOADING = "UPLOADING"
    ACQUIRING = "ACQUIRING"
    READY = "READY"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    jobs: Mapped[list["ProcessingJob"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    sources: Mapped[list["SourceVideo"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class SourceVideo(Base):
    __tablename__ = "source_videos"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_type: Mapped[SourceType] = mapped_column(
        Enum(
            SourceType,
            values_callable=lambda enum: [item.value for item in enum],
            native_enum=False,
        ),
        nullable=False,
    )
    status: Mapped[SourceStatus] = mapped_column(
        Enum(
            SourceStatus,
            values_callable=lambda enum: [item.value for item in enum],
            native_enum=False,
        ),
        nullable=False,
        index=True,
    )
    original_filename: Mapped[str | None] = mapped_column(String(255))
    source_url: Mapped[str | None] = mapped_column(Text)
    stored_path: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(String(500))
    duration_seconds: Mapped[float | None] = mapped_column()
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bytes_received: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    media_metadata_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp(), nullable=False, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    project: Mapped[Project] = relationship(back_populates="sources")

    @property
    def media_metadata(self) -> dict[str, object] | None:
        return json.loads(self.media_metadata_json) if self.media_metadata_json else None


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        CheckConstraint("progress >= 0 AND progress <= 100", name="ck_job_progress_range"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("source_videos.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[JobStatus] = mapped_column(
        Enum(
            JobStatus,
            values_callable=lambda enum: [item.value for item in enum],
            native_enum=False,
        ),
        nullable=False,
        default=JobStatus.PENDING,
        index=True,
    )
    current_stage: Mapped[str | None] = mapped_column(String(40))
    discovery_diagnostics_json: Mapped[str | None] = mapped_column(Text)
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp(), nullable=False, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    project: Mapped[Project] = relationship(back_populates="jobs")

    @property
    def discovery_diagnostics(self) -> dict[str, object] | None:
        return (
            json.loads(self.discovery_diagnostics_json) if self.discovery_diagnostics_json else None
        )


class Transcript(Base):
    __tablename__ = "transcripts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    job_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("processing_jobs.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("source_videos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    language: Mapped[str | None] = mapped_column(String(32))
    words_json: Mapped[str] = mapped_column(Text, nullable=False)
    validation_warnings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp(), nullable=False
    )


class ClipCandidate(Base):
    __tablename__ = "clip_candidates"
    __table_args__ = (
        CheckConstraint(
            "start_seconds >= 0 AND end_seconds > start_seconds", name="ck_clip_candidate_bounds"
        ),
        CheckConstraint("score >= 0 AND score <= 1", name="ck_clip_candidate_score"),
        CheckConstraint(
            "review_status IN ('PENDING', 'KEEP', 'DISCARD')",
            name="ck_clip_candidate_review_status",
        ),
        UniqueConstraint("job_id", "fingerprint", name="uq_clip_candidate_job_fingerprint"),
        Index("ix_clip_candidates_job_review_score", "job_id", "review_status", "score"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("processing_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("source_videos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_seconds: Mapped[float] = mapped_column(nullable=False)
    end_seconds: Mapped[float] = mapped_column(nullable=False)
    original_start_seconds: Mapped[float | None] = mapped_column()
    original_end_seconds: Mapped[float | None] = mapped_column()
    transcript: Mapped[str] = mapped_column(Text, nullable=False)
    discovery_source: Mapped[str] = mapped_column(String(64), nullable=False)
    score: Mapped[float] = mapped_column(nullable=False)
    score_signals_json: Mapped[str] = mapped_column(Text, nullable=False)
    score_explanations_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    score_version: Mapped[str] = mapped_column(
        String(64), nullable=False, default="transcript-heuristics-v5"
    )
    diagnostics_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    fingerprint: Mapped[str | None] = mapped_column(String(64))
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp(), nullable=False
    )


class ClipRender(Base):
    __tablename__ = "clip_renders"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED')"),
        CheckConstraint("progress >= 0 AND progress <= 100"),
        CheckConstraint("start_seconds >= 0 AND end_seconds > start_seconds"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    candidate_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("clip_candidates.id", ondelete="CASCADE"), nullable=True, index=True
    )
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("source_videos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_seconds: Mapped[float] = mapped_column(nullable=False)
    end_seconds: Mapped[float] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING", index=True)
    preferences_json: Mapped[str] = mapped_column(Text, nullable=False)
    output_path: Mapped[str | None] = mapped_column(Text)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer)
    duration_seconds: Mapped[float | None] = mapped_column()
    error_message: Mapped[str | None] = mapped_column(Text)
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.current_timestamp(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def _snapshot_candidate_range(_mapper, connection, target: ClipRender) -> None:
    """Keep older candidate-render call sites safe while persisting an immutable range."""
    if not target.candidate_id:
        return
    if target.source_id and target.start_seconds is not None and target.end_seconds is not None:
        return
    row = connection.execute(
        select(ClipCandidate.source_id, ClipCandidate.start_seconds, ClipCandidate.end_seconds)
        .where(ClipCandidate.id == target.candidate_id)
    ).one_or_none()
    if row is not None:
        target.source_id = target.source_id or row.source_id
        target.start_seconds = (
            target.start_seconds if target.start_seconds is not None else row.start_seconds
        )
        target.end_seconds = (
            target.end_seconds if target.end_seconds is not None else row.end_seconds
        )


event.listen(ClipRender, "before_insert", _snapshot_candidate_range)


_CANDIDATE_OWNER_TRIGGER = """
CREATE TRIGGER IF NOT EXISTS trg_clip_candidate_owner_{operation}
BEFORE {operation} ON clip_candidates
FOR EACH ROW
WHEN NOT EXISTS (
    SELECT 1
    FROM processing_jobs AS job
    JOIN source_videos AS source ON source.id = NEW.source_id
    WHERE job.id = NEW.job_id
      AND job.source_id = NEW.source_id
      AND source.project_id = job.project_id
)
BEGIN
    SELECT RAISE(ABORT, 'clip candidate job/source ownership mismatch');
END
"""
for _operation in ("INSERT", "UPDATE"):
    event.listen(
        ClipCandidate.__table__,
        "after_create",
        DDL(_CANDIDATE_OWNER_TRIGGER.format(operation=_operation)).execute_if(dialect="sqlite"),
    )
