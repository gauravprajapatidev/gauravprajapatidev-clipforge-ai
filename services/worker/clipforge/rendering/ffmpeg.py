import asyncio
import math
from pathlib import Path
from threading import Event
from uuid import uuid4

from clipforge.contracts import RenderPreferences
from clipforge.media.tools import MediaOperationCancelled, MediaToolchain, MediaToolError


class FFmpegVideoRenderer:
    """Render a time range as a centered, scale-to-fill vertical MP4."""

    def __init__(
        self,
        toolchain: MediaToolchain | None = None,
        preferences: RenderPreferences | None = None,
    ) -> None:
        self.toolchain = toolchain or MediaToolchain()
        self.preferences = preferences or RenderPreferences()
        if self.preferences.container.casefold() != "mp4":
            raise ValueError("FFmpegVideoRenderer currently supports MP4 output only")
        if self.preferences.video_codec.casefold() != "h264":
            raise ValueError("FFmpegVideoRenderer currently supports H.264 video only")
        if self.preferences.audio_codec.casefold() != "aac":
            raise ValueError("FFmpegVideoRenderer currently supports AAC audio only")
        if self.preferences.width <= 0 or self.preferences.height <= 0:
            raise ValueError("Render dimensions must be positive")

    async def render_vertical(
        self, source: Path, start: float, end: float, output: Path, cancelled: Event | None = None
    ) -> Path:
        return await asyncio.to_thread(self._render_vertical, source, start, end, output, cancelled)

    def _render_vertical(
        self, source: Path, start: float, end: float, output: Path, cancelled: Event | None = None
    ) -> Path:
        source, output = Path(source), Path(output)
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            raise ValueError("Render range must have finite timestamps with 0 <= start < end")
        if output.suffix.casefold() != ".mp4":
            raise ValueError("Vertical render output must use an .mp4 extension")
        if not source.is_file():
            raise MediaToolError("Source media does not exist")
        if source.resolve() == output.resolve():
            raise MediaToolError("Render output path must differ from the source media path")
        if cancelled and cancelled.is_set():
            raise MediaOperationCancelled("FFmpeg vertical render cancelled")

        source_info = self.toolchain.probe(source)
        if end > source_info.duration_seconds:
            raise ValueError("Render range extends beyond the source duration")

        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_name(f".{output.stem}.{uuid4().hex}.partial.mp4")
        width, height = self.preferences.width, self.preferences.height
        video_filter = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1"
        )
        command = [
            self.toolchain._binary(self.toolchain.ffmpeg, "FFmpeg"),
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-xerror",
            "-y",
            "-i",
            str(source),
            "-ss",
            f"{start:.6f}",
            "-t",
            f"{end - start:.6f}",
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-vf",
            video_filter,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            "-f",
            "mp4",
            str(temporary),
        ]
        try:
            self.toolchain._run(command, "FFmpeg vertical render", cancelled=cancelled)
            if cancelled and cancelled.is_set():
                raise MediaOperationCancelled("FFmpeg vertical render cancelled")
            rendered_info = self.toolchain.probe(temporary)
            if (rendered_info.width, rendered_info.height) != (width, height):
                raise MediaToolError("FFmpeg output dimensions do not match render preferences")
            expected_duration = end - start
            if abs(rendered_info.duration_seconds - expected_duration) > 0.5:
                raise MediaToolError("FFmpeg output duration does not match the requested range")
            temporary.replace(output)
            return output
        finally:
            temporary.unlink(missing_ok=True)
