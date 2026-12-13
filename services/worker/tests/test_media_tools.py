import json
import threading
import wave
from pathlib import Path

import clipforge.media.tools as media_tools
import pytest
from clipforge.media.tools import (
    MediaOperationCancelled,
    MediaToolchain,
    MediaToolError,
    MediaToolUnavailable,
)


def payload(audio: bool = True) -> str:
    streams = [
        {
            "codec_type": "video",
            "codec_name": "h264",
            "width": 1920,
            "height": 1080,
            "avg_frame_rate": "25/1",
            "r_frame_rate": "30/1",
            "pix_fmt": "yuv420p",
            "tags": {"rotate": "90"},
        }
    ]
    if audio:
        streams.append(
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "channels": 2,
                "sample_rate": "48000",
                "duration": "12.4",
            }
        )
    return json.dumps(
        {"format": {"duration": "12.5", "format_name": "mov,mp4"}, "streams": streams}
    )


def install_mock_tools(
    monkeypatch: pytest.MonkeyPatch, probe: str | None = None
) -> list[list[str]]:
    calls: list[list[str]] = []

    class Process:
        returncode = 0

        def __init__(self, command: list[str], stdout: object, stderr: object, **_: object) -> None:
            calls.append(command)
            self.command = command
            self.stdout = stdout
            self.stderr = stderr
            if command[0] == "ffprobe":
                stdout.write((probe or payload()).encode())
            elif "-version" in command:
                stdout.write(b"tool version 1\n")
            elif "-encoders" in command:
                stdout.write(b" pcm_s16le\n")
            elif "-f" in command and "wav" in command:
                with wave.open(command[-1], "wb") as output:
                    output.setnchannels(1)
                    output.setsampwidth(2)
                    output.setframerate(16000)
                    output.writeframes(b"\0\0" * 160)

        def poll(self) -> int:
            return self.returncode

        def wait(self) -> int:
            return self.returncode

        def kill(self) -> None:
            self.returncode = -9

    monkeypatch.setattr(media_tools.shutil, "which", lambda name: name)
    monkeypatch.setattr(media_tools.subprocess, "Popen", Process)
    return calls


def test_probe_parses_stream_metadata_including_vfr_and_rotation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"fixture")
    calls = install_mock_tools(monkeypatch)
    info = MediaToolchain().probe(source)
    assert (info.duration_seconds, info.file_size_bytes, info.container_format) == (
        12.5,
        7,
        "mov,mp4",
    )
    assert (info.width, info.height, info.video_codec, info.pixel_format) == (
        1920,
        1080,
        "h264",
        "yuv420p",
    )
    assert info.has_audio and info.audio_channels == 2 and info.sample_rate == 48000
    assert info.audio_duration_seconds == 12.4 and info.rotation_degrees == 90
    assert info.variable_frame_rate
    assert "-show_streams" in calls[0]


def test_probe_valid_video_without_audio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "silent.mp4"
    source.write_bytes(b"video")
    install_mock_tools(monkeypatch, payload(audio=False))
    info = MediaToolchain().probe(source)
    assert info.has_video and not info.has_audio
    assert info.audio_codec is None and info.audio_channels is None


def test_probe_rejects_audio_only_and_invalid_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "bad.mp4"
    source.write_bytes(b"not media")
    audio_only = json.dumps({"format": {"duration": "3"}, "streams": [{"codec_type": "audio"}]})
    install_mock_tools(monkeypatch, audio_only)
    with pytest.raises(MediaToolError, match="invalid or unsupported"):
        MediaToolchain().probe(source)
    install_mock_tools(monkeypatch, "not json")
    with pytest.raises(MediaToolError, match="invalid or unsupported"):
        MediaToolchain().probe(source)


def test_extract_audio_validates_wav_and_replaces_atomically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, destination = tmp_path / "source.mp4", tmp_path / "work" / "source.wav"
    source.write_bytes(b"fixture")
    destination.parent.mkdir()
    destination.write_bytes(b"previous valid artifact")
    calls = install_mock_tools(monkeypatch)
    assert MediaToolchain().extract_audio(source, destination) == destination
    assert destination.stat().st_size > 44
    ffmpeg = calls[1]
    assert ffmpeg[ffmpeg.index("-ac") + 1] == "1"
    assert ffmpeg[ffmpeg.index("-ar") + 1] == "16000"
    assert ffmpeg[ffmpeg.index("-c:a") + 1] == "pcm_s16le"
    assert not list(destination.parent.glob("*.partial.wav"))


def test_extract_audio_refuses_missing_ffmpeg_and_silent_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"fixture")
    install_mock_tools(monkeypatch, payload())
    monkeypatch.setattr(
        media_tools.shutil,
        "which",
        lambda name: None if name == "missing-ffmpeg" else name,
    )
    with pytest.raises(MediaToolUnavailable, match="FFmpeg is not installed"):
        MediaToolchain(ffmpeg="missing-ffmpeg").extract_audio(source, tmp_path / "missing.wav")
    install_mock_tools(monkeypatch, payload(audio=False))
    with pytest.raises(MediaToolError, match="no audio stream"):
        MediaToolchain().extract_audio(source, tmp_path / "out.wav")


def test_extract_audio_cleans_partial_on_invalid_wav(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, destination = tmp_path / "source.mp4", tmp_path / "out.wav"
    source.write_bytes(b"fixture")
    destination.write_bytes(b"previous validated audio")
    calls = install_mock_tools(monkeypatch)

    def invalid_output(command: list[str], stdout: object, stderr: object, **_: object) -> object:
        class Invalid:
            returncode = 0

            def poll(self) -> int:
                return 0

            def wait(self) -> int:
                return 0

            def kill(self) -> None:
                pass

        calls.append(command)
        if command[0] == "ffprobe":
            stdout.write(payload().encode())
        else:
            Path(command[-1]).write_bytes(b"invalid")
        return Invalid()

    monkeypatch.setattr(media_tools.subprocess, "Popen", invalid_output)
    with pytest.raises(MediaToolError, match="invalid WAV"):
        MediaToolchain().extract_audio(source, destination)
    assert destination.read_bytes() == b"previous validated audio"
    assert not list(tmp_path.glob("*.partial.wav"))


def test_configured_binary_uses_env_var(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    binary = tmp_path / "ffprobe.exe"
    binary.write_text("fake")
    monkeypatch.setenv("CLIPFORGE_FFPROBE_PATH", str(binary))
    assert str(MediaToolchain().ffprobe) == str(binary)


def test_subprocess_nonzero_and_timeout_are_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    class Failed:
        returncode = 2

        def __init__(
            self, _command: list[str], stdout: object, stderr: object, **_: object
        ) -> None:
            stderr.write(b"fixture decode failed")

        def poll(self) -> int:
            return 2

        def wait(self) -> int:
            return 2

        def kill(self) -> None:
            pass

    monkeypatch.setattr(media_tools.subprocess, "Popen", Failed)
    with pytest.raises(MediaToolError, match="fixture decode failed"):
        MediaToolchain()._run(["ffmpeg"], "FFmpeg")

    class Hanging(Failed):
        returncode = None

        def poll(self) -> None:
            return None

        def kill(self) -> None:
            self.returncode = -9

    ticks = iter([0.0, 0.1, 2.0])
    monkeypatch.setattr(media_tools.subprocess, "Popen", Hanging)
    monkeypatch.setattr(media_tools.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(media_tools.time, "sleep", lambda _seconds: None)
    with pytest.raises(MediaToolError, match="timeout"):
        MediaToolchain(timeout_seconds=1)._run(["ffmpeg"], "FFmpeg")


def test_subprocess_cancellation_kills_process(monkeypatch: pytest.MonkeyPatch) -> None:
    class Hanging:
        returncode = None

        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def poll(self) -> None:
            return None

        def kill(self) -> None:
            self.returncode = -9

        def wait(self) -> int:
            return -9

    monkeypatch.setattr(media_tools.subprocess, "Popen", Hanging)
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(MediaOperationCancelled):
        MediaToolchain()._run(["ffmpeg"], "FFmpeg", cancelled=cancelled)
