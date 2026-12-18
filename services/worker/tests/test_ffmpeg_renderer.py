import asyncio
from pathlib import Path
from threading import Event

import pytest
from clipforge.contracts import RenderPreferences
from clipforge.media.tools import MediaInfo, MediaOperationCancelled, MediaToolError
from clipforge.rendering.ffmpeg import FFmpegVideoRenderer


class FakeToolchain:
    ffmpeg = "ffmpeg"

    def __init__(
        self,
        *,
        audio: bool = True,
        fail_render: bool = False,
        dimensions: tuple[int, int] = (360, 640),
        cancel_during_render: bool = False,
    ) -> None:
        self.audio = audio
        self.fail_render = fail_render
        self.dimensions = dimensions
        self.cancel_during_render = cancel_during_render
        self.commands: list[list[str]] = []

    def _binary(self, binary: str, _name: str) -> str:
        return binary

    def probe(self, source: Path) -> MediaInfo:
        rendered = ".partial.mp4" in source.name
        return MediaInfo(
            duration_seconds=2 if rendered else 10,
            file_size_bytes=source.stat().st_size,
            container_format="mp4",
            width=self.dimensions[0] if rendered else 1920,
            height=self.dimensions[1] if rendered else 1080,
            video_codec="h264",
            has_audio=self.audio,
            audio_codec="aac" if self.audio else None,
        )

    def _run(self, command: list[str], _operation: str, cancelled: Event | None = None) -> None:
        self.commands.append(command)
        Path(command[-1]).write_bytes(b"rendered fixture")
        if self.cancel_during_render and cancelled:
            cancelled.set()
        if self.fail_render:
            raise MediaToolError("fixture render failed")


@pytest.mark.parametrize("audio", [True, False], ids=["with-audio", "without-audio"])
@pytest.mark.parametrize("dimensions", [(360, 640), (640, 640), (640, 360)])
def test_render_vertical_creates_validated_mp4(
    tmp_path: Path, audio: bool, dimensions: tuple[int, int]
) -> None:
    source = tmp_path / "source.mp4"
    output = tmp_path / "nested" / "clip.mp4"
    source.write_bytes(b"source fixture")
    toolchain = FakeToolchain(audio=audio, dimensions=dimensions)
    renderer = FFmpegVideoRenderer(
        toolchain=toolchain,
        preferences=RenderPreferences(width=dimensions[0], height=dimensions[1]),
    )

    result = asyncio.run(renderer.render_vertical(source, 2, 4, output))

    assert result == output
    assert output.read_bytes() == b"rendered fixture"
    command = toolchain.commands[0]
    assert command[command.index("-map") + 1] == "0:v:0"
    assert command[command.index("-map") + 3] == "0:a:0?"
    assert command[command.index("-vf") + 1] == (
        f"scale={dimensions[0]}:{dimensions[1]}:force_original_aspect_ratio=increase,"
        f"crop={dimensions[0]}:{dimensions[1]},setsar=1"
    )
    assert not list(output.parent.glob("*.partial.mp4"))


@pytest.mark.parametrize(
    ("start", "end"),
    [(0, 0), (-1, 2), (3, 2), (float("inf"), 4), (1, float("nan")), (9, 11)],
)
def test_render_vertical_rejects_invalid_ranges(tmp_path: Path, start: float, end: float) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source fixture")
    toolchain = FakeToolchain()
    renderer = FFmpegVideoRenderer(toolchain=toolchain)

    with pytest.raises(ValueError):
        renderer._render_vertical(source, start, end, tmp_path / "clip.mp4")

    assert not toolchain.commands
    assert not (tmp_path / "clip.mp4").exists()


def test_render_vertical_cleans_partial_file_when_ffmpeg_fails(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    output = tmp_path / "clip.mp4"
    source.write_bytes(b"source fixture")
    output.write_bytes(b"previous valid output")
    toolchain = FakeToolchain(fail_render=True)
    renderer = FFmpegVideoRenderer(toolchain=toolchain)

    with pytest.raises(MediaToolError, match="fixture render failed"):
        renderer._render_vertical(source, 1, 3, output)

    assert output.read_bytes() == b"previous valid output"
    assert not list(tmp_path.glob("*.partial.mp4"))


def test_render_vertical_honors_cancellation_before_start(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source fixture")
    cancelled = Event()
    cancelled.set()
    toolchain = FakeToolchain()
    renderer = FFmpegVideoRenderer(toolchain=toolchain)

    with pytest.raises(MediaToolError, match="cancelled"):
        renderer._render_vertical(source, 1, 3, tmp_path / "clip.mp4", cancelled)

    assert not toolchain.commands


def test_render_vertical_cleans_partial_file_when_cancelled(tmp_path: Path) -> None:
    source = tmp_path / "source.mp4"
    output = tmp_path / "clip.mp4"
    source.write_bytes(b"source fixture")
    cancelled = Event()
    renderer = FFmpegVideoRenderer(toolchain=FakeToolchain(cancel_during_render=True))

    with pytest.raises(MediaOperationCancelled, match="cancelled"):
        renderer._render_vertical(source, 1, 3, output, cancelled)

    assert not output.exists()
    assert not list(tmp_path.glob("*.partial.mp4"))
