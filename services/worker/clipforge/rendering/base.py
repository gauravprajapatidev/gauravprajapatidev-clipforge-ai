from pathlib import Path
from typing import Protocol


class VideoRenderer(Protocol):
    async def render_vertical(self, source: Path, start: float, end: float, output: Path) -> Path:
        """Render a vertical MP4 clip for a source time range."""
        ...
