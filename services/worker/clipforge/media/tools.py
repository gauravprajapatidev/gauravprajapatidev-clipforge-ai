import json
import math
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, Field


class MediaToolError(RuntimeError):
    pass


class MediaToolUnavailable(MediaToolError):
    pass


class MediaInfo(BaseModel):
    duration_seconds: float = Field(gt=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    frame_rate: float | None = None
    video_codec: str
    audio_codec: str | None = None
    audio_channels: int | None = None
    sample_rate: int | None = None

    @property
    def has_audio(self) -> bool:
        return self.audio_codec is not None


class MediaToolchain:
    def __init__(
        self,
        ffmpeg: str | Path = "ffmpeg",
        ffprobe: str | Path = "ffprobe",
        timeout_seconds: int = 3600,
    ) -> None:
        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe
        self.timeout_seconds = timeout_seconds

    def probe(self, source: Path) -> MediaInfo:
        source = Path(source)
        if not source.is_file():
            raise MediaToolError(f"Source media does not exist: {source}")
        command = [
            self._binary(self.ffprobe, "FFprobe"),
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(source),
        ]
        result = self._run(command, "FFprobe", timeout=min(self.timeout_seconds, 120))
        try:
            payload = json.loads(result.stdout)
            streams = payload["streams"]
            format_data = payload.get("format") or {}
            if not isinstance(format_data, dict) or not isinstance(streams, list):
                raise ValueError("Missing stream or container metadata")
            video = next(
                stream
                for stream in streams
                if isinstance(stream, dict)
                and stream.get("codec_type") == "video"
                and not (stream.get("disposition") or {}).get("attached_pic", 0)
            )
            audio = next(
                (
                    stream
                    for stream in streams
                    if isinstance(stream, dict) and stream.get("codec_type") == "audio"
                ),
                None,
            )
            duration = self._number(format_data.get("duration"))
            if duration is None:
                duration = self._number(video.get("duration"))
            if duration is None or duration <= 0:
                raise ValueError("The source has no valid duration")
            return MediaInfo(
                duration_seconds=duration,
                width=int(video["width"]),
                height=int(video["height"]),
                frame_rate=self._frame_rate(
                    video.get("avg_frame_rate") or video.get("r_frame_rate")
                ),
                video_codec=str(video["codec_name"]),
                audio_codec=str(audio["codec_name"]) if audio else None,
                audio_channels=int(audio["channels"]) if audio and audio.get("channels") else None,
                sample_rate=int(audio["sample_rate"])
                if audio and audio.get("sample_rate")
                else None,
            )
        except (KeyError, TypeError, ValueError, StopIteration, json.JSONDecodeError) as error:
            raise MediaToolError(
                f"FFprobe returned invalid or unsupported media metadata: {error}"
            ) from error

    def extract_audio(self, source: Path, destination: Path) -> Path:
        source = Path(source)
        destination = Path(destination)
        if not source.is_file():
            raise MediaToolError(f"Source media does not exist: {source}")
        if source.resolve() == destination.resolve():
            raise MediaToolError("Audio output path must differ from the source media path")
        if destination.suffix.casefold() != ".wav":
            raise MediaToolError("Normalized audio output must use a .wav extension")
        if not self.probe(source).has_audio:
            raise MediaToolError("Source media has no audio stream to extract")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.stem}.{uuid4().hex}.partial.wav")
        command = [
            self._binary(self.ffmpeg, "FFmpeg"),
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-map",
            "0:a:0",
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            "-f",
            "wav",
            str(temporary),
        ]
        try:
            self._run(command, "FFmpeg")
            if not temporary.is_file():
                raise MediaToolError("FFmpeg completed without creating an audio file")
            with temporary.open("rb") as audio:
                header = audio.read(12)
            if len(header) < 12 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
                raise MediaToolError("FFmpeg did not produce a valid WAV audio file")
            temporary.replace(destination)
            return destination
        finally:
            temporary.unlink(missing_ok=True)

    def _binary(self, configured: str | Path, tool_name: str) -> str:
        value = str(configured)
        path = Path(value)
        resolved = str(path) if path.is_file() else shutil.which(value)
        if not resolved:
            raise MediaToolUnavailable(
                f"{tool_name} is not installed or not on PATH. Install FFmpeg and FFprobe, "
                "then restart ClipForge."
            )
        return resolved

    def _run(
        self, command: list[str], tool_name: str, timeout: int | None = None
    ) -> subprocess.CompletedProcess[str]:
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout or self.timeout_seconds,
                check=False,
                shell=False,
            )
        except FileNotFoundError as error:
            raise MediaToolUnavailable(f"{tool_name} executable could not be started") from error
        except subprocess.TimeoutExpired as error:
            raise MediaToolError(f"{tool_name} exceeded its execution timeout") from error
        if result.returncode != 0:
            details = result.stderr.strip()[-2000:] or "No diagnostic was returned."
            raise MediaToolError(f"{tool_name} failed: {details}")
        return result

    @staticmethod
    def _number(value: object) -> float | None:
        try:
            number = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    @classmethod
    def _frame_rate(cls, value: object) -> float | None:
        if not isinstance(value, str) or value in {"", "N/A", "0/0"}:
            return None
        try:
            rate = float(Fraction(value))
        except (ValueError, ZeroDivisionError):
            return None
        return rate if math.isfinite(rate) and rate > 0 else None
