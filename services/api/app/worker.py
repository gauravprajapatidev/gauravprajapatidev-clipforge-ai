"""Persistent local worker for discovery jobs and candidate render requests."""

import asyncio
import json
import logging
import os
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from clipforge.contracts import JobStage, PipelineContext, RenderPreferences
from clipforge.discovery.transcript import ClipsAIFinder, validate_transcript
from clipforge.media.tools import MediaOperationCancelled, MediaToolchain
from clipforge.orchestration.pipeline import ClipPipeline, StageResult
from clipforge.ranking.scoring import SCORING_VERSION, rank_candidates
from clipforge.rendering.ffmpeg import FFmpegVideoRenderer
from clipforge.transcription.whisperx import WhisperXTranscriber
from sqlalchemy import select, update

from app import models  # noqa: F401
from app.core.config import settings
from app.database import SessionLocal
from app.models import (
    ClipCandidate,
    ClipRender,
    JobStatus,
    ProcessingJob,
    SourceStatus,
    SourceVideo,
    Transcript,
)
from app.services.candidates import upsert_candidate
from app.services.sources import source_path

logger = logging.getLogger(__name__)


@contextmanager
def single_worker_lock(lock_path: Path):
    """Prevent a second process from treating a live worker's jobs as interrupted."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+b")
    handle.seek(0, 2)
    if handle.tell() == 0:
        handle.write(b"0")
        handle.flush()
    handle.seek(0)
    locked = False
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            locked = True
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
    except OSError as error:
        handle.close()
        raise RuntimeError("Another ClipForge processing worker is already running") from error
    try:
        yield
    finally:
        if locked:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


def _watch_cancellation(job_id: str, cancelled: threading.Event, stop: threading.Event) -> None:
    while not stop.wait(0.25):
        with SessionLocal() as session:
            job = session.get(ProcessingJob, job_id)
            if job is None or job.status == JobStatus.CANCELLED:
                cancelled.set()
                return


def recover_interrupted_jobs() -> int:
    """Fail jobs left RUNNING when the previous single worker process stopped."""
    now = datetime.now(UTC)
    with SessionLocal.begin() as session:
        interrupted = list(
            session.scalars(select(ProcessingJob).where(ProcessingJob.status == JobStatus.RUNNING))
        )
        for job in interrupted:
            job.status = JobStatus.FAILED
            job.current_stage = "FAILED"
            job.error_message = (
                "Worker stopped before this stage completed; create a new job to retry."
            )
            job.completed_at = job.updated_at = now
        renders = list(session.scalars(select(ClipRender).where(ClipRender.status == "RUNNING")))
        for render in renders:
            render.status = "FAILED"
            render.error_message = (
                "Worker stopped before rendering completed; submit a new render to retry."
            )
            render.completed_at = now
            render_root = Path(settings.storage_dir) / "renders"
            (render_root / f"{render.id}.mp4").unlink(missing_ok=True)
            for partial in render_root.glob(f".{render.id}.*.partial.mp4"):
                partial.unlink(missing_ok=True)
        return len(interrupted)


def process_render_one() -> bool:
    now = datetime.now(UTC)
    with SessionLocal.begin() as session:
        render = session.scalar(
            select(ClipRender)
            .where(ClipRender.status == "PENDING")
            .order_by(ClipRender.created_at)
            .limit(1)
        )
        if render is None:
            return False
        claimed = session.execute(
            update(ClipRender)
            .where(ClipRender.id == render.id, ClipRender.status == "PENDING")
            .values(status="RUNNING", progress=5, started_at=now)
        )
        if claimed.rowcount != 1:
            return True
        render_id, source_id = render.id, render.source_id
        clip_start, clip_end = render.start_seconds, render.end_seconds

    with SessionLocal() as session:
        source = session.get(SourceVideo, source_id)
        if source is None or source.status != SourceStatus.READY or not source.stored_path:
            error = "Render source is no longer available"
            source_file = None
            preferences = RenderPreferences()
        else:
            error = None
            source_file = source_path(source.stored_path)
            render = session.get(ClipRender, render_id)
            preferences = RenderPreferences.model_validate_json(render.preferences_json)

    output = Path(settings.storage_dir) / "renders" / f"{render_id}.mp4"
    cancelled, stop_watch = threading.Event(), threading.Event()

    def watch_render() -> None:
        while not stop_watch.wait(0.25):
            with SessionLocal() as session:
                current = session.get(ClipRender, render_id)
                if current is None or current.status == "CANCELLED":
                    cancelled.set()
                    return

    watcher = threading.Thread(target=watch_render, daemon=True)
    watcher.start()
    try:
        if error:
            raise ValueError(error)
        output.parent.mkdir(parents=True, exist_ok=True)
        renderer = FFmpegVideoRenderer(
            MediaToolchain(settings.ffmpeg_path, settings.ffprobe_path), preferences
        )
        asyncio.run(
            renderer.render_vertical(source_file, clip_start, clip_end, output, cancelled)
        )
        with SessionLocal.begin() as session:
            current = session.get(ClipRender, render_id)
            if current and current.status == "RUNNING":
                current.status = "COMPLETED"
                current.progress = 100
                current.output_path = str(output.resolve())
                current.file_size_bytes = output.stat().st_size
                current.duration_seconds = clip_end - clip_start
                current.completed_at = datetime.now(UTC)
            else:
                output.unlink(missing_ok=True)
        return True
    except MediaOperationCancelled:
        output.unlink(missing_ok=True)
        return True
    except Exception as error:
        output.unlink(missing_ok=True)
        with SessionLocal.begin() as session:
            current = session.get(ClipRender, render_id)
            if current and current.status == "RUNNING":
                current.status = "FAILED"
                current.error_message = str(error)[:1000]
                current.completed_at = datetime.now(UTC)
        logger.exception("Clip render %s failed", render_id)
        return True
    finally:
        stop_watch.set()
        watcher.join(timeout=1)


def process_one() -> bool:
    if process_render_one():
        return True
    with SessionLocal.begin() as session:
        job = session.scalar(
            select(ProcessingJob)
            .where(ProcessingJob.status == JobStatus.PENDING)
            .order_by(ProcessingJob.created_at)
            .limit(1)
        )
        if job is None:
            return False
        now = datetime.now(UTC)
        claimed = session.execute(
            update(ProcessingJob)
            .where(ProcessingJob.id == job.id, ProcessingJob.status == JobStatus.PENDING)
            .values(
                status=JobStatus.RUNNING,
                current_stage=JobStage.ANALYZING.value,
                progress=5,
                started_at=now,
                updated_at=now,
            )
        )
        if claimed.rowcount != 1:
            return True
        job_id, source_id = job.id, job.source_id

    stop_watch, cancelled = threading.Event(), threading.Event()
    watcher = threading.Thread(
        target=_watch_cancellation, args=(job_id, cancelled, stop_watch), daemon=True
    )
    watcher.start()
    audio_path: Path | None = None
    pipeline_started = time.perf_counter()
    try:
        if not source_id:
            raise ValueError("Processing job has no source video")
        with SessionLocal() as session:
            source = session.get(SourceVideo, source_id)
            if source is None or source.status != SourceStatus.READY or not source.stored_path:
                raise ValueError("Processing source is not ready")
            media_path = source_path(source.stored_path)

        work_dir = Path(settings.storage_dir) / "work" / "jobs" / job_id
        audio_path = work_dir / "audio.wav"
        toolchain = MediaToolchain(settings.ffmpeg_path, settings.ffprobe_path)
        info_holder = {}

        def ensure_active() -> None:
            if cancelled.is_set():
                raise RuntimeError("Processing job was cancelled")
            with SessionLocal() as session:
                job = session.get(ProcessingJob, job_id)
                if job is None or job.status == JobStatus.CANCELLED:
                    cancelled.set()
                    raise RuntimeError("Processing job was cancelled")

        async def analyze(_context: PipelineContext) -> StageResult:
            ensure_active()
            info = toolchain.probe(media_path)
            toolchain.validate_integrity(media_path, cancelled=cancelled)
            info_holder["info"] = info
            with SessionLocal.begin() as session:
                source = session.get(SourceVideo, source_id)
                job = session.get(ProcessingJob, job_id)
                if source is None or job is None or job.status == JobStatus.CANCELLED:
                    raise RuntimeError("Processing job was cancelled")
                source.duration_seconds = info.duration_seconds
                source.file_size = info.file_size_bytes
                source.media_metadata_json = info.model_dump_json()
                job.current_stage = JobStage.TRANSCRIBING.value
                job.progress = 20
            return StageResult(JobStage.ANALYZING, {"media_info": info.model_dump(mode="json")})

        async def transcribe(_context: PipelineContext) -> StageResult:
            ensure_active()
            info = info_holder["info"]
            if not info.has_audio:
                raise ValueError("Source video has no audio stream to transcribe")
            work_dir.mkdir(parents=True, exist_ok=True)
            toolchain.extract_audio(media_path, audio_path, cancelled=cancelled)
            ensure_active()
            with SessionLocal.begin() as session:
                job = session.get(ProcessingJob, job_id)
                if job is None:
                    raise RuntimeError("Processing job no longer exists")
                job.progress = 35
            transcript = await WhisperXTranscriber().transcribe(str(audio_path))
            ensure_active()
            canonical_words = [word.model_dump(exclude_none=True) for word in transcript.words]
            validation = validate_transcript(
                canonical_words,
                source_duration=info.duration_seconds,
                language=transcript.language,
            )
            return StageResult(
                JobStage.TRANSCRIBING,
                {
                    "language": transcript.language,
                    "words": canonical_words,
                    "candidate_words": validation.words,
                    "validation_warnings": validation.warnings,
                },
            )

        async def discover(_context: PipelineContext) -> StageResult:
            ensure_active()
            with SessionLocal.begin() as session:
                job = session.get(ProcessingJob, job_id)
                if job is None:
                    raise RuntimeError("Processing job no longer exists")
                job.current_stage = JobStage.DISCOVERING.value
                job.progress = 55
            transcript_result = transcript_holder["result"]
            finder = ClipsAIFinder()
            candidates = await finder.find_candidates(
                transcript_result["candidate_words"],
                minimum_duration=context.clips.minimum_duration,
                maximum_duration=context.clips.maximum_duration,
                target_duration=context.clips.target_duration,
                source_duration=info_holder["info"].duration_seconds,
                language=transcript_result.get("language"),
            )
            ensure_active()
            candidate_holder["discovery"] = candidates
            return StageResult(
                JobStage.DISCOVERING,
                {
                    "candidate_count": candidates.refined_candidate_count,
                    "raw_candidate_count": candidates.raw_candidate_count,
                },
            )

        async def rank(_context: PipelineContext) -> StageResult:
            ensure_active()
            with SessionLocal.begin() as session:
                job = session.get(ProcessingJob, job_id)
                if job is None:
                    raise RuntimeError("Processing job no longer exists")
                job.current_stage = JobStage.RANKING.value
                job.progress = 75
            discovery = candidate_holder["discovery"]
            ranked = rank_candidates(
                discovery.candidates,
                threshold=context.clips.ranking_threshold,
                maximum=context.clips.maximum_clips,
                overlap_threshold=context.clips.overlap_threshold,
                transcript_similarity_threshold=context.clips.transcript_similarity_threshold,
                language=transcript_holder["result"].get("language"),
            )
            candidate_holder["ranking"] = ranked
            return StageResult(JobStage.RANKING, {"ranked_count": len(ranked.candidates)})

        context = PipelineContext(
            job_id=job_id,
            source_path=media_path,
            work_dir=work_dir,
            output_dir=work_dir / "output",
        )
        transcript_holder: dict[str, object] = {}
        candidate_holder: dict[str, object] = {"discovery": None, "ranking": None}

        async def save_transcript(context: PipelineContext) -> StageResult:
            result = await transcribe(context)
            transcript_holder["result"] = result.payload
            return result

        asyncio.run(
            ClipPipeline(
                {
                    JobStage.ANALYZING: analyze,
                    JobStage.TRANSCRIBING: save_transcript,
                    JobStage.DISCOVERING: discover,
                    JobStage.RANKING: rank,
                }
            ).run(
                context,
                stages=[
                    JobStage.ANALYZING,
                    JobStage.TRANSCRIBING,
                    JobStage.DISCOVERING,
                    JobStage.RANKING,
                ],
            )
        )
        ensure_active()
        transcript_data = transcript_holder["result"]
        discovery = candidate_holder["discovery"]
        ranking = candidate_holder["ranking"]
        durations = [candidate.duration for candidate in ranking.candidates]
        scores = [candidate.score for candidate in ranking.candidates]
        diagnostics = {
            "provider": discovery.provider,
            "raw_candidates": discovery.raw_candidate_count,
            "refined_candidates": discovery.refined_candidate_count,
            "ranked_candidates": len(ranking.candidates),
            "below_threshold": ranking.below_threshold,
            "suppressed_duplicates": len(ranking.decisions),
            "deduplication_decisions": [decision.__dict__ for decision in ranking.decisions],
            "rejected_reasons": discovery.rejected_reasons,
            "rejection_details": discovery.rejection_details,
            "warnings": [*transcript_data["validation_warnings"], *discovery.warnings],
            "duration_seconds": {
                "minimum": min(durations) if durations else None,
                "median": sorted(durations)[len(durations) // 2] if durations else None,
                "maximum": max(durations) if durations else None,
            },
            "score_range": {
                "minimum": min(scores) if scores else None,
                "maximum": max(scores) if scores else None,
            },
            "scoring_version": SCORING_VERSION,
            "pipeline_seconds": round(time.perf_counter() - pipeline_started, 3),
        }
        with SessionLocal.begin() as session:
            job = session.get(ProcessingJob, job_id)
            if job is None or job.status == JobStatus.CANCELLED:
                return True
            session.add(
                Transcript(
                    job_id=job_id,
                    source_id=source_id,
                    language=transcript_data["language"],
                    words_json=json.dumps(transcript_data["words"]),
                    validation_warnings_json=json.dumps(transcript_data["validation_warnings"]),
                )
            )
            job.discovery_diagnostics_json = json.dumps(diagnostics)
            for candidate in ranking.candidates:
                upsert_candidate(
                    session,
                    job_id=job_id,
                    source_id=source_id,
                    candidate=candidate,
                )
            job.status = JobStatus.COMPLETED
            job.current_stage = JobStage.COMPLETED.value
            job.progress = 100
            job.completed_at = job.updated_at = datetime.now(UTC)
        logger.info("Clip discovery completed for job %s: %s", job_id, diagnostics)
        return True
    except Exception as error:
        logger.exception("Processing job %s failed", job_id)
        with SessionLocal.begin() as session:
            job = session.get(ProcessingJob, job_id)
            if job and job.status == JobStatus.RUNNING:
                job.status = JobStatus.FAILED
                job.current_stage = JobStage.FAILED.value
                job.error_message = str(error)[:1000]
                job.completed_at = job.updated_at = datetime.now(UTC)
        return True
    finally:
        stop_watch.set()
        watcher.join(timeout=1)
        if audio_path:
            audio_path.unlink(missing_ok=True)


def _write_worker_heartbeat(stop: threading.Event) -> None:
    heartbeat = Path(settings.storage_dir) / "worker.heartbeat"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    while not stop.is_set():
        try:
            heartbeat.touch()
        except OSError:
            logger.exception("Unable to update worker heartbeat")
        stop.wait(2)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Process pending ClipForge transcription jobs")
    parser.add_argument("--once", action="store_true", help="Process at most one job and exit")
    args = parser.parse_args()
    try:
        with single_worker_lock(Path(settings.storage_dir) / "worker.lock"):
            recover_interrupted_jobs()
            heartbeat_stop = threading.Event()
            heartbeat_thread = threading.Thread(
                target=_write_worker_heartbeat, args=(heartbeat_stop,), daemon=True
            )
            heartbeat_thread.start()
            try:
                while True:
                    found = process_one()
                    if args.once:
                        return
                    if not found:
                        time.sleep(2)
            finally:
                heartbeat_stop.set()
                heartbeat_thread.join(timeout=3)
                (Path(settings.storage_dir) / "worker.heartbeat").unlink(missing_ok=True)
    except RuntimeError as error:
        logger.error("Could not start processing worker: %s", error)
        raise SystemExit(2) from error


if __name__ == "__main__":
    main()
