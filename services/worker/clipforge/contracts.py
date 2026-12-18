from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field, model_validator


class JobStage(StrEnum):
    PENDING = "PENDING"
    ACQUIRING = "ACQUIRING"
    ANALYZING = "ANALYZING"
    TRANSCRIBING = "TRANSCRIBING"
    DISCOVERING = "DISCOVERING"
    RANKING = "RANKING"
    REFRAMING = "REFRAMING"
    RENDERING = "RENDERING"
    QUALITY_CHECK = "QUALITY_CHECK"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    INTERRUPTED = "INTERRUPTED"


class ClipPreferences(BaseModel):
    minimum_duration: int = Field(default=20, ge=5)
    maximum_duration: int = Field(default=60, ge=10)
    target_duration: int = Field(default=38, ge=10)
    maximum_clips: int = Field(default=10, ge=1, le=100)
    ranking_threshold: float = Field(default=0.65, ge=0, le=1)
    overlap_threshold: float = Field(default=0.85, ge=0.5, le=1)
    transcript_similarity_threshold: float = Field(default=0.88, ge=0.5, le=1)

    @model_validator(mode="after")
    def validate_durations(self) -> "ClipPreferences":
        if self.minimum_duration > self.maximum_duration:
            raise ValueError("minimum_duration cannot exceed maximum_duration")
        if not self.minimum_duration <= self.target_duration <= self.maximum_duration:
            raise ValueError(
                "target_duration must be between minimum_duration and maximum_duration"
            )
        return self


class RenderPreferences(BaseModel):
    width: int = 1080
    height: int = 1920
    aspect_ratio: str = "9:16"
    container: str = "mp4"
    video_codec: str = "h264"
    audio_codec: str = "aac"


class PipelineContext(BaseModel):
    job_id: str
    source_path: Path
    work_dir: Path
    output_dir: Path
    clips: ClipPreferences = ClipPreferences()
    render: RenderPreferences = RenderPreferences()
