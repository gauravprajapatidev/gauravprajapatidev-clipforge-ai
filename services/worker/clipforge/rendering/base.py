from pathlib import Path
from typing import Protocol


class VideoRenderer(Protocol):
    async def render_vertical(
        self, source: Path, start: float, end: float, output: Path
    ) -> Path:
        """Render a 9:16 MP4 clip. Concrete FFmpeg adapter is not yet implemented."""
        ...
