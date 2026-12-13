"""Persistent local worker for the Phase 3 analysis and transcription stages."""

import asyncio
import json
import logging
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from clipforge.contracts import JobStage, PipelineContext
from clipforge.discovery.transcript import ClipsAIFinder, validate_words
from clipforge.media.tools import MediaToolchain
from clipforge.orchestration.pipeline import ClipPipeline, StageResult
from clipforge.ranking.scoring import rank_candidates
from clipforge.transcription.whisperx import WhisperXTranscriber
from sqlalchemy import select, update

from app import models  # noqa: F401
from app.core.config import settings
from app.database import SessionLocal
from app.models import ClipCandidate, JobStatus, ProcessingJob, SourceStatus, SourceVideo, Transcript
from app.services.sources import source_path

logger = logging.getLogger(__name__)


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
        return len(interrupted)


def process_one() -> bool:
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
            words = validate_words([word.model_dump() for word in transcript.words], info.duration_seconds)
            return StageResult(
                JobStage.TRANSCRIBING,
                {
                    "language": transcript.language,
                    "words": words,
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
                transcript_result["words"],
                minimum_duration=context.clips.minimum_duration,
                maximum_duration=context.clips.maximum_duration,
                language=transcript_result.get("language"),
            )
            ensure_active()
            candidate_holder["items"] = candidates
            return StageResult(JobStage.DISCOVERING, {"candidate_count": len(candidates)})

        async def rank(_context: PipelineContext) -> StageResult:
            ensure_active()
            with SessionLocal.begin() as session:
                job = session.get(ProcessingJob, job_id)
                if job is None:
                    raise RuntimeError("Processing job no longer exists")
                job.current_stage = JobStage.RANKING.value
                job.progress = 75
            ranked = rank_candidates(
                candidate_holder["items"],
                threshold=context.clips.ranking_threshold,
                maximum=context.clips.maximum_clips,
            )
            candidate_holder["ranked"] = ranked
            return StageResult(JobStage.RANKING, {"ranked_count": len(ranked)})

        context = PipelineContext(
            job_id=job_id,
            source_path=media_path,
            work_dir=work_dir,
            output_dir=work_dir / "output",
        )
        transcript_holder: dict[str, object] = {}
        candidate_holder: dict[str, object] = {"items": [], "ranked": []}

        async def save_transcript(context: PipelineContext) -> StageResult:
            result = await transcribe(context)
            transcript_holder["result"] = result.payload
            return result

        asyncio.run(ClipPipeline({
            JobStage.ANALYZING: analyze,
            JobStage.TRANSCRIBING: save_transcript,
            JobStage.DISCOVERING: discover,
            JobStage.RANKING: rank,
        }).run(context, stages=[
            JobStage.ANALYZING, JobStage.TRANSCRIBING, JobStage.DISCOVERING, JobStage.RANKING
        ]))
        ensure_active()
        transcript_data = transcript_holder["result"]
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
                )
            )
            for candidate in candidate_holder["ranked"]:
                session.add(ClipCandidate(
                    job_id=job_id,
                    source_id=source_id,
                    start_seconds=candidate.start,
                    end_seconds=candidate.end,
                    transcript=candidate.transcript,
                    discovery_source=candidate.source,
                    score=candidate.score,
                    score_signals_json=json.dumps(candidate.signals),
                ))
            job.status = JobStatus.COMPLETED
            job.current_stage = JobStage.COMPLETED.value
            job.progress = 100
            job.completed_at = job.updated_at = datetime.now(UTC)
        return True
    except Exception as error:
        logger.exception("Phase 3 job %s failed", job_id)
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


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Process pending ClipForge transcription jobs")
    parser.add_argument("--once", action="store_true", help="Process at most one job and exit")
    args = parser.parse_args()
    recover_interrupted_jobs()
    while True:
        found = process_one()
        if args.once:
            return
        if not found:
            time.sleep(2)


if __name__ == "__main__":
    main()
