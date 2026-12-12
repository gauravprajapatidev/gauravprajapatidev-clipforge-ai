from pathlib import Path
from typing import Protocol


class VideoDownloader(Protocol):
    async def download(self, url: str, destination: Path) -> Path:
        """Download a permitted source URL and return the local media path."""
        ...
