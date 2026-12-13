import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import clipforge.media.tools as media_tools
import pytest
from clipforge.media.tools import MediaToolchain, MediaToolError, MediaToolUnavailable


def probe_payload(audio: bool = True) -> str:
    streams = [
        {
            "codec_type": "video",
            "codec_name": "h264",
            "width": 1920,
            "height": 1080,
            "avg_frame_rate": "30000/1001",
        }
    ]
    if audio:
        streams.append(
            {
                "codec_type": "audio",
                "codec_name": "aac",
                "channels": 2,
                "sample_rate": "48000",
            }
        )
    return json.dumps({"format": {"duration": "12.5"}, "streams": streams})


def test_probe_parses_video_and_audio_stream_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"fixture")
    calls: list[list[str]] = []

    def run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, stdout=probe_payload(), stderr="")

    monkeypatch.setattr(media_tools.shutil, "which", lambda name: name)
    monkeypatch.setattr(media_tools.subprocess, "run", run)
    info = MediaToolchain().probe(source)

    assert info.duration_seconds == 12.5
    assert (info.width, info.height, info.video_codec) == (1920, 1080, "h264")
    assert info.frame_rate == pytest.approx(29.97, rel=1e-3)
    assert info.has_audio and info.audio_channels == 2 and info.sample_rate == 48000
    assert "-show_streams" in calls[0]
    assert source.as_posix() in [part.replace("\\", "/") for part in calls[0]]


def test_extract_audio_writes_mono_16khz_wav_atomically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.mp4"
    destination = tmp_path / "work" / "source.wav"
    source.write_bytes(b"fixture")
    calls: list[list[str]] = []

    def run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        if command[0] == "ffprobe":
            return subprocess.CompletedProcess(command, 0, stdout=probe_payload(), stderr="")
        Path(command[-1]).write_bytes(b"RIFF\x00\x00\x00\x00WAVEfixture")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(media_tools.shutil, "which", lambda name: name)
    monkeypatch.setattr(media_tools.subprocess, "run", run)
    assert MediaToolchain().extract_audio(source, destination) == destination

    assert destination.read_bytes().startswith(b"RIFF")
    assert destination.read_bytes()[8:12] == b"WAVE"
    ffmpeg = calls[1]
    assert ffmpeg[ffmpeg.index("-ac") + 1] == "1"
    assert ffmpeg[ffmpeg.index("-ar") + 1] == "16000"
    assert ffmpeg[ffmpeg.index("-c:a") + 1] == "pcm_s16le"
    assert not list(destination.parent.glob("*.partial.wav"))


def test_media_tools_fail_clearly_when_ffmpeg_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"fixture")
    monkeypatch.setattr(media_tools.shutil, "which", lambda _name: None)
    with pytest.raises(MediaToolUnavailable, match="FFprobe is not installed"):
        MediaToolchain().probe(source)


def test_probe_rejects_audio_only_media(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "audio.m4a"
    source.write_bytes(b"fixture")
    result = json.dumps({"format": {"duration": "3"}, "streams": [{"codec_type": "audio"}]})
    monkeypatch.setattr(media_tools.shutil, "which", lambda name: name)
    monkeypatch.setattr(
        media_tools.subprocess,
        "run",
        lambda command, **_kwargs: subprocess.CompletedProcess(
            command, 0, stdout=result, stderr=""
        ),
    )
    with pytest.raises(MediaToolError, match="invalid or unsupported"):
        MediaToolchain().probe(source)


def test_extract_audio_refuses_to_overwrite_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source.wav"
    source.write_bytes(b"fixture")
    monkeypatch.setattr(
        MediaToolchain, "probe", lambda _self, _source: SimpleNamespace(has_audio=True)
    )
    with pytest.raises(MediaToolError, match="must differ"):
        MediaToolchain().extract_audio(source, source)
