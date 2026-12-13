import json
from pathlib import Path

import app.worker as processing_worker
from app.database import Base
from app.models import (
    JobStatus,
    ProcessingJob,
    Project,
    SourceStatus,
    SourceType,
    SourceVideo,
    Transcript,
)
from clipforge.media.tools import MediaInfo
from clipforge.transcription.base import TranscriptResult, Word
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


def test_worker_persists_analysis_transcript_and_completed_job(tmp_path: Path, monkeypatch) -> None:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(processing_worker, "SessionLocal", sessions)
    monkeypatch.setattr(processing_worker.settings, "storage_dir", str(tmp_path))
    source_path = tmp_path / "sources" / "source.mp4"
    source_path.parent.mkdir()
    source_path.write_bytes(b"fixture")

    with sessions.begin() as session:
        project = Project(name="Worker")
        session.add(project)
        session.flush()
        source = SourceVideo(
            project_id=project.id,
            source_type=SourceType.UPLOAD,
            status=SourceStatus.READY,
            stored_path="sources/source.mp4",
            file_size=7,
            bytes_received=7,
        )
        session.add(source)
        session.flush()
        job = ProcessingJob(project_id=project.id, source_id=source.id, status=JobStatus.PENDING)
        session.add(job)
        session.flush()
        job_id, source_id = job.id, source.id

    class FakeMedia:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        def probe(self, _source: Path) -> MediaInfo:
            return MediaInfo(
                duration_seconds=12.5,
                file_size_bytes=7,
                container_format="mp4",
                width=1920,
                height=1080,
                video_codec="h264",
                has_audio=True,
                audio_codec="aac",
            )

        def validate_integrity(self, _source: Path, **_kwargs) -> None:
            pass

        def extract_audio(self, _source: Path, destination: Path, **_kwargs) -> Path:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(b"fake-wav")
            return destination

    class FakeTranscriber:
        async def transcribe(self, _media_path: str) -> TranscriptResult:
            return TranscriptResult(language="en", words=[Word(text="hello", start=0.0, end=0.4)])

    monkeypatch.setattr(processing_worker, "MediaToolchain", FakeMedia)
    monkeypatch.setattr(processing_worker, "WhisperXTranscriber", FakeTranscriber)
    assert processing_worker.process_one()

    with sessions() as session:
        job = session.get(ProcessingJob, job_id)
        source = session.get(SourceVideo, source_id)
        transcript = session.query(Transcript).filter_by(job_id=job_id).one()
        assert job.status == JobStatus.COMPLETED and job.progress == 100
        assert json.loads(source.media_metadata_json)["video_codec"] == "h264"
        assert json.loads(transcript.words_json)[0]["text"] == "hello"
        assert transcript.language == "en"
    assert not (tmp_path / "work" / "jobs" / job_id / "audio.wav").exists()
    engine.dispose()


def test_worker_marks_stale_running_jobs_failed(tmp_path: Path, monkeypatch) -> None:
    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(processing_worker, "SessionLocal", sessions)
    with sessions.begin() as session:
        project = Project(name="Restart")
        session.add(project)
        session.flush()
        job = ProcessingJob(project_id=project.id, status=JobStatus.RUNNING)
        session.add(job)
        session.flush()
        job_id = job.id
    assert processing_worker.recover_interrupted_jobs() == 1
    with sessions() as session:
        recovered = session.get(ProcessingJob, job_id)
        assert recovered.status == JobStatus.FAILED
        assert "stopped" in recovered.error_message
    engine.dispose()
