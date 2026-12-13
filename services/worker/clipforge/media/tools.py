import json
import math
import os
import shutil
import subprocess
import tempfile
import time
import wave
from fractions import Fraction
from pathlib import Path
from threading import Event
from uuid import uuid4

from pydantic import BaseModel, Field


class MediaToolError(RuntimeError):
    pass


class MediaToolUnavailable(MediaToolError):
    pass


class MediaOperationCancelled(MediaToolError):
    pass


class MediaInfo(BaseModel):
    duration_seconds: float = Field(gt=0)
    file_size_bytes: int = Field(ge=0)
    container_format: str
    has_video: bool = True
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    frame_rate: float | None = None
    variable_frame_rate: bool = False
    pixel_format: str | None = None
    rotation_degrees: int | None = None
    video_codec: str
    has_audio: bool = False
    audio_codec: str | None = None
    audio_channels: int | None = None
    sample_rate: int | None = None
    audio_duration_seconds: float | None = None


class MediaToolchain:
    output_limit_bytes = 4 * 1024 * 1024

    def __init__(
        self,
        ffmpeg: str | Path | None = None,
        ffprobe: str | Path | None = None,
        timeout_seconds: int = 3600,
    ) -> None:
        self.ffmpeg = ffmpeg or os.getenv("CLIPFORGE_FFMPEG_PATH") or "ffmpeg"
        self.ffprobe = ffprobe or os.getenv("CLIPFORGE_FFPROBE_PATH") or "ffprobe"
        self.timeout_seconds = timeout_seconds

    def probe(self, source: Path) -> MediaInfo:
        source = Path(source)
        if not source.is_file():
            raise MediaToolError("Source media does not exist")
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
            duration = self._number(format_data.get("duration")) or self._number(
                video.get("duration")
            )
            if duration is None or duration <= 0:
                raise ValueError("The source has no valid duration")
            avg_rate = self._frame_rate(video.get("avg_frame_rate"))
            real_rate = self._frame_rate(video.get("r_frame_rate"))
            rotation = self._rotation(video)
            return MediaInfo(
                duration_seconds=duration,
                file_size_bytes=source.stat().st_size,
                container_format=str(format_data.get("format_name") or "unknown"),
                width=int(video["width"]),
                height=int(video["height"]),
                frame_rate=avg_rate or real_rate,
                variable_frame_rate=bool(
                    avg_rate and real_rate and not math.isclose(avg_rate, real_rate, rel_tol=0.01)
                ),
                pixel_format=str(video["pix_fmt"]) if video.get("pix_fmt") else None,
                rotation_degrees=rotation,
                video_codec=str(video["codec_name"]),
                has_audio=audio is not None,
                audio_codec=str(audio["codec_name"]) if audio and audio.get("codec_name") else None,
                audio_channels=int(audio["channels"]) if audio and audio.get("channels") else None,
                sample_rate=int(audio["sample_rate"])
                if audio and audio.get("sample_rate")
                else None,
                audio_duration_seconds=self._number(audio.get("duration")) if audio else None,
            )
        except (KeyError, TypeError, ValueError, StopIteration, json.JSONDecodeError) as error:
            raise MediaToolError(
                f"FFprobe returned invalid or unsupported media metadata: {error}"
            ) from error

    def extract_audio(
        self, source: Path, destination: Path, cancelled: Event | None = None
    ) -> Path:
        source, destination = Path(source), Path(destination)
        if not source.is_file():
            raise MediaToolError("Source media does not exist")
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
            "-xerror",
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
            self._run(command, "FFmpeg", cancelled=cancelled)
            self._validate_wav(temporary)
            temporary.replace(destination)
            return destination
        finally:
            temporary.unlink(missing_ok=True)

    def validate_integrity(self, source: Path, cancelled: Event | None = None) -> None:
        """Decode the video stream so truncated media fails before its job advances."""
        self._run(
            [
                self._binary(self.ffmpeg, "FFmpeg"),
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-i",
                str(source),
                "-map",
                "0:v:0",
                "-f",
                "null",
                "-",
            ],
            "FFmpeg media validation",
            cancelled=cancelled,
        )

    @staticmethod
    def _validate_wav(path: Path) -> None:
        try:
            if not path.is_file() or path.stat().st_size <= 44:
                raise ValueError("WAV output is missing or empty")
            with wave.open(str(path), "rb") as audio:
                if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (
                    1,
                    2,
                    16000,
                ):
                    raise ValueError("WAV output must be mono, signed 16-bit PCM, 16000 Hz")
                if audio.getcomptype() != "NONE" or audio.getnframes() <= 0:
                    raise ValueError("WAV output must contain uncompressed audio frames")
                if audio.getnframes() / audio.getframerate() <= 0:
                    raise ValueError("WAV output has invalid duration")
        except (wave.Error, EOFError, OSError, ValueError) as error:
            raise MediaToolError(f"FFmpeg produced an invalid WAV file: {error}") from error

    def _binary(self, configured: str | Path, tool_name: str) -> str:
        value = str(configured)
        resolved = str(Path(value)) if Path(value).is_file() else shutil.which(value)
        if not resolved:
            raise MediaToolUnavailable(
                f"{tool_name} is not installed or not on PATH. Set its CLIPFORGE path "
                "or install FFmpeg."
            )
        return resolved

    def _run(
        self,
        command: list[str],
        tool_name: str,
        timeout: int | None = None,
        cancelled: Event | None = None,
    ) -> subprocess.CompletedProcess[str]:
        # Temporary files bound captured output even when a broken media file floods stderr.
        try:
            with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
                process = subprocess.Popen(command, stdout=stdout, stderr=stderr, shell=False)
                deadline = time.monotonic() + (timeout or self.timeout_seconds)
                while process.poll() is None:
                    if cancelled and cancelled.is_set():
                        process.kill()
                        process.wait()
                        raise MediaOperationCancelled(f"{tool_name} was cancelled")
                    if time.monotonic() >= deadline:
                        process.kill()
                        process.wait()
                        raise MediaToolError(f"{tool_name} exceeded its execution timeout")
                    if (
                        stdout.tell() > self.output_limit_bytes
                        or stderr.tell() > self.output_limit_bytes
                    ):
                        process.kill()
                        process.wait()
                        raise MediaToolError(f"{tool_name} output exceeded the safety limit")
                    time.sleep(0.05)
                stdout.seek(0)
                stderr.seek(0)
                output = stdout.read(self.output_limit_bytes + 1)
                if len(output) > self.output_limit_bytes:
                    raise MediaToolError(f"{tool_name} output exceeded the safety limit")
                diagnostic = stderr.read(self.output_limit_bytes + 1)[-2000:].decode(
                    "utf-8", "replace"
                )
                result = subprocess.CompletedProcess(
                    command, process.returncode, output.decode("utf-8", "replace"), diagnostic
                )
        except FileNotFoundError as error:
            raise MediaToolUnavailable(f"{tool_name} executable could not be started") from error
        except PermissionError as error:
            raise MediaToolUnavailable(f"Permission denied starting {tool_name}") from error
        except OSError as error:
            raise MediaToolUnavailable(f"Invalid {tool_name} executable: {error}") from error
        if result.returncode != 0:
            details = result.stderr.strip() or "No diagnostic was returned."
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

    @classmethod
    def _rotation(cls, video: dict[str, object]) -> int | None:
        tags = video.get("tags") or {}
        side_data = video.get("side_data_list") or []
        values = [tags.get("rotate")] if isinstance(tags, dict) else []
        values.extend(item.get("rotation") for item in side_data if isinstance(item, dict))
        for value in values:
            number = cls._number(value)
            if number is not None:
                return int(round(number)) % 360
        return None
