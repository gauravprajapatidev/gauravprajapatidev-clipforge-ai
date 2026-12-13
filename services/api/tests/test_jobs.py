import pytest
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
from app.schemas import TranscriptRead
from app.services.jobs import InvalidJobTransition, transition_job
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def test_job_status_transitions_and_timestamps() -> None:
    job = ProcessingJob(project_id="project", status=JobStatus.PENDING, progress=0)
    transition_job(job, JobStatus.RUNNING)
    assert job.started_at is not None

    transition_job(job, JobStatus.COMPLETED)
    assert job.completed_at is not None
    assert job.progress == 100

    with pytest.raises(InvalidJobTransition):
        transition_job(job, JobStatus.FAILED)


def test_database_rejects_out_of_range_progress() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        project = Project(name="Progress")
        session.add(project)
        session.flush()
        session.add(ProcessingJob(project_id=project.id, progress=101))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()
    engine.dispose()


def test_transcript_words_survive_database_reload() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        project = Project(name="Transcript")
        session.add(project)
        session.flush()
        source = SourceVideo(
            project_id=project.id,
            source_type=SourceType.UPLOAD,
            status=SourceStatus.READY,
            file_size=1,
            bytes_received=1,
        )
        session.add(source)
        session.flush()
        job = ProcessingJob(project_id=project.id, source_id=source.id, status=JobStatus.COMPLETED)
        session.add(job)
        session.flush()
        session.add(
            Transcript(
                job_id=job.id,
                source_id=source.id,
                language="en",
                words_json='[{"text":"hello","start":0.0,"end":0.4,"speaker_id":null}]',
            )
        )
        session.commit()
        session.expire_all()
        result = TranscriptRead.from_model(session.query(Transcript).filter_by(job_id=job.id).one())
        assert result.language == "en"
        assert result.words == [{"text": "hello", "start": 0.0, "end": 0.4, "speaker_id": None}]
    engine.dispose()
