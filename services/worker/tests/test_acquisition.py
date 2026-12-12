import sys
from pathlib import Path
from types import SimpleNamespace

import clipforge.acquisition.ytdlp as ytdlp
import pytest
from clipforge.acquisition.base import DownloadCancelled, DownloadProgress
from clipforge.acquisition.restricted_proxy import (
    UnsafeProxyDestination,
    resolve_connect_target,
)
from clipforge.acquisition.ytdlp import DownloadLimitExceeded, YtDlpSourceAcquirer


class FakeYoutubeDL:
    def __init__(self, options: dict[str, object]) -> None:
        self.options = options
        self.path: Path | None = None

    def __enter__(self) -> "FakeYoutubeDL":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def extract_info(self, _url: str, download: bool) -> dict[str, object]:
        assert download is True
        output = str(self.options["outtmpl"]).replace("%(ext)s", "mp4")
        self.path = Path(output)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(b"\x00\x00\x00\x18ftypisomfixture")
        hook = self.options["progress_hooks"][0]  # type: ignore[index]
        hook(
            {
                "status": "downloading",
                "downloaded_bytes": self.path.stat().st_size,
                "total_bytes": self.path.stat().st_size,
            }
        )
        return {"filepath": str(self.path), "title": "Local fixture", "duration": 12.5}

    def prepare_filename(self, _info: dict[str, object]) -> str:
        assert self.path is not None
        return str(self.path)


def test_ytdlp_adapter_uses_bounded_retry_options_and_reports_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, object] = {}

    def factory(options: dict[str, object]) -> FakeYoutubeDL:
        captured.update(options)
        return FakeYoutubeDL(options)

    monkeypatch.setattr(ytdlp, "validate_source_url", lambda url: url)
    monkeypatch.setitem(sys.modules, "yt_dlp", SimpleNamespace(YoutubeDL=factory))
    progress: list[DownloadProgress] = []
    result = YtDlpSourceAcquirer().acquire(
        "https://video.example/watch",
        tmp_path / "source.download",
        1024,
        progress.append,
        lambda: False,
    )
    assert result.title == "Local fixture"
    assert result.duration_seconds == 12.5
    assert result.path.exists()
    assert captured["noplaylist"] is True
    assert captured["retries"] == 3
    assert captured["max_filesize"] == 1024
    assert str(captured["proxy"]).startswith("http://127.0.0.1:")
    assert progress[-1].downloaded_bytes == result.file_size


def test_ytdlp_adapter_honors_cancellation_before_network_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ytdlp, "validate_source_url", lambda url: url)
    with pytest.raises(DownloadCancelled):
        YtDlpSourceAcquirer().acquire(
            "https://video.example/watch",
            tmp_path / "source.download",
            1024,
            lambda _progress: None,
            lambda: True,
        )


def test_ytdlp_adapter_stops_when_progress_exceeds_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def factory(options: dict[str, object]) -> FakeYoutubeDL:
        return FakeYoutubeDL(options)

    monkeypatch.setattr(ytdlp, "validate_source_url", lambda url: url)
    monkeypatch.setitem(sys.modules, "yt_dlp", SimpleNamespace(YoutubeDL=factory))
    with pytest.raises(DownloadLimitExceeded):
        YtDlpSourceAcquirer().acquire(
            "https://video.example/watch",
            tmp_path / "source.download",
            4,
            lambda _progress: None,
            lambda: False,
        )


def test_network_proxy_rejects_private_redirect_targets() -> None:
    def public_resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34"]

    assert resolve_connect_target("media.example:443", public_resolver) == ("93.184.216.34", 443)
    for destination, resolver in (
        ("127.0.0.1:443", public_resolver),
        ("media.example:443", lambda _host, _port: ["192.168.1.4"]),
        ("media.example:80", public_resolver),
    ):
        with pytest.raises(UnsafeProxyDestination):
            resolve_connect_target(destination, resolver)
