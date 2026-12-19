import json
from pathlib import Path

import app.worker as processing_worker
from app.database import Base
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
from clipforge.contracts import ClipPreferences, PipelineContext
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
            transcript = "First we explain the question and then we compare the useful results. "
            transcript += "Finally we describe the lesson and why the method works."
            tokens = transcript.split()
            words = [
                Word(
                    text=token,
                    start=index * 0.30,
                    end=index * 0.30 + 0.24,
                    confidence=0.9,
                )
                for index, token in enumerate(tokens)
            ]
            return TranscriptResult(language="en", words=words)

    def short_clip_context(**values):
        return PipelineContext(
            **values,
            clips=ClipPreferences(
                minimum_duration=5,
                maximum_duration=15,
                target_duration=10,
                ranking_threshold=0.1,
            ),
        )

    monkeypatch.setattr(processing_worker, "MediaToolchain", FakeMedia)
    monkeypatch.setattr(processing_worker, "WhisperXTranscriber", FakeTranscriber)
    monkeypatch.setattr(processing_worker, "PipelineContext", short_clip_context)
    assert processing_worker.process_one()

    with sessions() as session:
        job = session.get(ProcessingJob, job_id)
        source = session.get(SourceVideo, source_id)
        transcript = session.query(Transcript).filter_by(job_id=job_id).one()
        from app.models import ClipCandidate

        candidates = session.query(ClipCandidate).filter_by(job_id=job_id).all()
        assert job.status == JobStatus.COMPLETED and job.progress == 100
        assert json.loads(source.media_metadata_json)["video_codec"] == "h264"
        assert json.loads(transcript.words_json)[0]["text"] == "First"
        assert transcript.language == "en"
        assert candidates
        assert candidates[0].score_version == "transcript-heuristics-v5"
        assert candidates[0].original_start_seconds is not None
        assert candidates[0].score_explanations_json != "{}"
        diagnostics = job.discovery_diagnostics
        assert diagnostics["ranked_candidates"] == len(candidates)
        assert diagnostics["scoring_version"] == "transcript-heuristics-v5"
        assert diagnostics["provider"] == "local-transcript"
    assert not (tmp_path / "work" / "jobs" / job_id / "audio.wav").exists()
    engine.dispose()


def test_worker_marks_stale_running_jobs_failed(tmp_path: Path, monkeypatch) -> None:
    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(processing_worker, "SessionLocal", sessions)
    monkeypatch.setattr(processing_worker.settings, "storage_dir", str(tmp_path))
    with sessions.begin() as session:
        project = Project(name="Restart")
        session.add(project)
        session.flush()
        source = SourceVideo(
            project_id=project.id,
            source_type=SourceType.UPLOAD,
            status=SourceStatus.READY,
            stored_path="sources/restart.mp4",
            file_size=1,
            bytes_received=1,
        )
        session.add(source)
        session.flush()
        job = ProcessingJob(project_id=project.id, source_id=source.id, status=JobStatus.RUNNING)
        session.add(job)
        session.flush()
        candidate = ClipCandidate(
            job_id=job.id,
            source_id=source.id,
            start_seconds=1,
            end_seconds=3,
            transcript="Interrupted render candidate.",
            discovery_source="fixture",
            score=0.7,
            score_signals_json="{}",
            score_explanations_json="{}",
            score_version="test",
            diagnostics_json="[]",
        )
        session.add(candidate)
        session.flush()
        render = ClipRender(
            candidate_id=candidate.id,
            status="RUNNING",
            preferences_json="{}",
            progress=50,
        )
        session.add(render)
        session.flush()
        job_id = job.id
        render_id = render.id
    render_root = tmp_path / "renders"
    render_root.mkdir()
    (render_root / f"{render_id}.mp4").write_bytes(b"orphaned final")
    (render_root / f".{render_id}.deadbeef.partial.mp4").write_bytes(b"partial")
    assert processing_worker.recover_interrupted_jobs() == 1
    with sessions() as session:
        recovered = session.get(ProcessingJob, job_id)
        interrupted_render = session.get(ClipRender, render_id)
        assert recovered.status == JobStatus.FAILED
        assert "stopped" in recovered.error_message
        assert interrupted_render.status == "FAILED"
        assert not (render_root / f"{render_id}.mp4").exists()
        assert not list(render_root.glob(f".{render_id}.*.partial.mp4"))
    engine.dispose()


def test_worker_renders_persisted_candidate_and_records_output(tmp_path: Path, monkeypatch) -> None:
    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(processing_worker, "SessionLocal", sessions)
    monkeypatch.setattr(processing_worker.settings, "storage_dir", str(tmp_path))
    source_path = tmp_path / "sources" / "source.mp4"
    source_path.parent.mkdir()
    source_path.write_bytes(b"local fixture")
    with sessions.begin() as session:
        project = Project(name="Render worker")
        session.add(project)
        session.flush()
        source = SourceVideo(
            project_id=project.id,
            source_type=SourceType.UPLOAD,
            status=SourceStatus.READY,
            stored_path="sources/source.mp4",
            file_size=13,
            bytes_received=13,
        )
        session.add(source)
        session.flush()
        job = ProcessingJob(project_id=project.id, source_id=source.id, status=JobStatus.COMPLETED)
        session.add(job)
        session.flush()
        candidate = ClipCandidate(
            job_id=job.id,
            source_id=source.id,
            start_seconds=1,
            end_seconds=4,
            transcript="A selected candidate for rendering.",
            discovery_source="fixture",
            score=0.8,
            score_signals_json="{}",
            score_explanations_json="{}",
            score_version="test",
            diagnostics_json="[]",
        )
        session.add(candidate)
        session.flush()
        render = ClipRender(
            candidate_id=candidate.id,
            status="PENDING",
            preferences_json=(
                '{"width":360,"height":640,"aspect_ratio":"9:16",'
                '"container":"mp4","video_codec":"h264","audio_codec":"aac"}'
            ),
            progress=0,
        )
        session.add(render)
        session.flush()
        render_id = render.id

    class FakeRenderer:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def render_vertical(self, _source, _start, _end, output, _cancelled=None):
            output.write_bytes(b"rendered fixture")
            return output

    monkeypatch.setattr(processing_worker, "FFmpegVideoRenderer", FakeRenderer)

    assert processing_worker.process_one()

    with sessions() as session:
        rendered = session.get(ClipRender, render_id)
        assert rendered.status == "COMPLETED"
        assert rendered.file_size_bytes == len(b"rendered fixture")
        assert rendered.duration_seconds == 3
        assert Path(rendered.output_path).read_bytes() == b"rendered fixture"
    engine.dispose()


def test_worker_renders_manual_clip_from_persisted_source_and_range(
    tmp_path: Path, monkeypatch
) -> None:
    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(processing_worker, "SessionLocal", sessions)
    monkeypatch.setattr(processing_worker.settings, "storage_dir", str(tmp_path))
    source_path = tmp_path / "sources" / "manual.mp4"
    source_path.parent.mkdir()
    source_path.write_bytes(b"local fixture")
    with sessions.begin() as session:
        project = Project(name="Manual render")
        session.add(project)
        session.flush()
        source = SourceVideo(
            project_id=project.id,
            source_type=SourceType.UPLOAD,
            status=SourceStatus.READY,
            stored_path="sources/manual.mp4",
            file_size=13,
            bytes_received=13,
        )
        session.add(source)
        session.flush()
        render = ClipRender(
            candidate_id=None,
            source_id=source.id,
            start_seconds=7.5,
            end_seconds=22.5,
            status="PENDING",
            preferences_json=(
                '{"width":360,"height":640,"aspect_ratio":"9:16",'
                '"container":"mp4","video_codec":"h264","audio_codec":"aac"}'
            ),
            progress=0,
        )
        session.add(render)
        session.flush()
        render_id = render.id

    class FakeRenderer:
        def __init__(self, *_args, **_kwargs) -> None:
            pass

        async def render_vertical(self, _source, start, end, output, _cancelled=None):
            assert start == 7.5
            assert end == 22.5
            output.write_bytes(b"manual rendered fixture")
            return output

    monkeypatch.setattr(processing_worker, "FFmpegVideoRenderer", FakeRenderer)
    assert processing_worker.process_one()
    with sessions() as session:
        rendered = session.get(ClipRender, render_id)
        assert rendered.status == "COMPLETED"
        assert rendered.duration_seconds == 15
        assert rendered.candidate_id is None
        assert Path(rendered.output_path).read_bytes() == b"manual rendered fixture"
    engine.dispose()
