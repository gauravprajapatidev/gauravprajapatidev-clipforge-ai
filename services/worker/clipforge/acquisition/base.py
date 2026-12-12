from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel


class DownloadProgress(BaseModel):
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    speed_bytes_per_second: float | None = None
    eta_seconds: float | None = None


class AcquiredSource(BaseModel):
    path: Path
    title: str | None = None
    duration_seconds: float | None = None
    file_size: int


class DownloadCancelled(Exception):
    pass


class VideoDownloader(Protocol):
    async def download(self, url: str, destination: Path) -> Path:
        """Download a permitted source URL and return the local media path."""
        ...


class SourceAcquirer(Protocol):
    def acquire(
        self,
        url: str,
        destination: Path,
        maximum_bytes: int,
        progress: Callable[[DownloadProgress], None],
        cancelled: Callable[[], bool],
    ) -> AcquiredSource: ...
