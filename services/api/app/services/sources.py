from __future__ import annotations

import logging
import threading
from pathlib import Path

from app.core.config import settings
from app.database import SessionLocal
from app.models import SourceStatus, SourceVideo
from clipforge.acquisition.base import DownloadCancelled, DownloadProgress
from clipforge.acquisition.ytdlp import YtDlpSourceAcquirer
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)
_cancel_events: dict[str, threading.Event] = {}
_upload_events: dict[str, threading.Event] = {}
_cancel_lock = threading.Lock()


def source_path(relative_path: str) -> Path:
    root = Path(settings.storage_dir).resolve()
    path = (root / relative_path).resolve()
    if root not in path.parents:
        raise ValueError("Stored source path escapes the configured media directory")
    return path


def source_stage_path(source_id: str) -> Path:
    root = Path(settings.storage_dir).resolve()
    return root / ".staging" / f"{source_id}.download"


def source_destination(source: SourceVideo, suffix: str) -> tuple[Path, str]:
    relative = Path("sources") / source.project_id / f"{source.id}{suffix}"
    return source_path(relative.as_posix()), relative.as_posix()


def register_cancellation(source_id: str) -> threading.Event:
    with _cancel_lock:
        return _cancel_events.setdefault(source_id, threading.Event())


def cancel_source_task(source_id: str) -> None:
    with _cancel_lock:
        events = [_cancel_events.get(source_id), _upload_events.get(source_id)]
    for event in events:
        if event:
            event.set()


def register_upload(source_id: str) -> threading.Event:
    with _cancel_lock:
        event = threading.Event()
        _upload_events[source_id] = event
        return event


def finish_upload(source_id: str) -> None:
    with _cancel_lock:
        _upload_events.pop(source_id, None)


def source_task_active(source_id: str) -> bool:
    with _cancel_lock:
        return source_id in _cancel_events or source_id in _upload_events


def run_url_acquisition(source_id: str, safe_url: str) -> None:
    event = register_cancellation(source_id)
    stage = source_stage_path(source_id)
    stage.parent.mkdir(parents=True, exist_ok=True)
    last_saved = 0
    try:
        with SessionLocal() as session:
            source = session.get(SourceVideo, source_id)
            if source is None or source.status == SourceStatus.CANCELLED:
                return

        def report(progress: DownloadProgress) -> None:
            nonlocal last_saved
            if progress.downloaded_bytes - last_saved < 1024 * 1024:
                return
            last_saved = progress.downloaded_bytes
            with SessionLocal.begin() as session:
                source = session.get(SourceVideo, source_id)
                if source and source.status == SourceStatus.ACQUIRING:
                    source.bytes_received = progress.downloaded_bytes
                    if progress.total_bytes:
                        source.file_size = progress.total_bytes

        acquired = YtDlpSourceAcquirer().acquire(
            safe_url,
            stage,
            settings.max_upload_mb * 1024 * 1024,
            report,
            event.is_set,
        )
        suffix = acquired.path.suffix.casefold()
        if not is_supported_video_file(acquired.path, suffix):
            raise ValueError("The URL did not produce a supported video file.")
        with SessionLocal.begin() as session:
            source = session.get(SourceVideo, source_id)
            if source is None or source.status == SourceStatus.CANCELLED or event.is_set():
                return
            destination, relative = source_destination(source, suffix)
            destination.parent.mkdir(parents=True, exist_ok=True)
            acquired.path.replace(destination)
            source.stored_path = relative
            source.title = acquired.title
            source.duration_seconds = acquired.duration_seconds
            source.file_size = acquired.file_size
            source.bytes_received = acquired.file_size
            source.status = SourceStatus.READY
            source.error_message = None
    except DownloadCancelled:
        with SessionLocal.begin() as session:
            source = session.get(SourceVideo, source_id)
            if source and source.status != SourceStatus.READY:
                source.status = SourceStatus.CANCELLED
    except Exception as error:
        logger.exception("URL source acquisition failed for %s", source_id)
        with SessionLocal.begin() as session:
            source = session.get(SourceVideo, source_id)
            if source and source.status not in {SourceStatus.CANCELLED, SourceStatus.READY}:
                source.status = SourceStatus.FAILED
                source.error_message = str(error)[:1000]
    finally:
        stage.unlink(missing_ok=True)
        for path in stage.parent.glob(f"{stage.name}.*"):
            path.unlink(missing_ok=True)
        with _cancel_lock:
            _cancel_events.pop(source_id, None)


def is_supported_video_file(path: Path, extension: str) -> bool:
    if extension not in {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi"}:
        return False
    try:
        with path.open("rb") as media:
            header = media.read(12)
    except OSError:
        return False
    if extension in {".mp4", ".m4v", ".mov"}:
        return len(header) >= 8 and header[4:8] == b"ftyp"
    if extension in {".mkv", ".webm"}:
        return header.startswith(b"\x1aE\xdf\xa3")
    return len(header) >= 12 and header.startswith(b"RIFF") and header[8:12] == b"AVI "


def recover_interrupted_sources(database_url: str = settings.database_url) -> None:
    interrupted: list[str] = []
    recovery_engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False} if database_url.startswith("sqlite") else {},
    )
    recovery_sessions = sessionmaker(bind=recovery_engine, expire_on_commit=False)
    try:
        with recovery_sessions.begin() as session:
            sources = list(
                session.scalars(
                    select(SourceVideo).where(
                        SourceVideo.status.in_([SourceStatus.UPLOADING, SourceStatus.ACQUIRING])
                    )
                )
            )
            for source in sources:
                source.status = SourceStatus.FAILED
                source.bytes_received = 0
                source.error_message = (
                    "Acquisition stopped when the local API shut down. Start it again."
                )
                interrupted.append(source.id)
    finally:
        recovery_engine.dispose()
    for source_id in interrupted:
        stage = source_stage_path(source_id)
        stage.unlink(missing_ok=True)
        for staged in stage.parent.glob(f"{stage.name}.*"):
            staged.unlink(missing_ok=True)


def list_project_sources(project_id: str) -> list[SourceVideo]:
    with SessionLocal() as session:
        return list(
            session.scalars(
                select(SourceVideo)
                .where(SourceVideo.project_id == project_id)
                .order_by(SourceVideo.created_at.desc())
            )
        )
