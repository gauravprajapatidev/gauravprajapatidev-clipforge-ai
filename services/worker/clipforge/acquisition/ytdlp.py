from collections.abc import Callable
from pathlib import Path

from clipforge.acquisition.base import (
    AcquiredSource,
    DownloadCancelled,
    DownloadProgress,
)
from clipforge.acquisition.restricted_proxy import PublicHttpsProxy
from clipforge.acquisition.url_safety import validate_source_url


class DownloadLimitExceeded(ValueError):
    pass


class YtDlpSourceAcquirer:
    def acquire(
        self,
        url: str,
        destination: Path,
        maximum_bytes: int,
        progress: Callable[[DownloadProgress], None],
        cancelled: Callable[[], bool],
    ) -> AcquiredSource:
        if cancelled():
            raise DownloadCancelled("URL download cancelled")
        try:
            from yt_dlp import YoutubeDL
        except ImportError as error:
            raise RuntimeError(
                "URL downloads require the worker's download extra. Run uv sync --extra download."
            ) from error

        safe_url = validate_source_url(url)
        destination.parent.mkdir(parents=True, exist_ok=True)

        def on_progress(data: dict[str, object]) -> None:
            if cancelled():
                raise DownloadCancelled("URL download cancelled")
            downloaded = int(data.get("downloaded_bytes") or 0)
            if downloaded > maximum_bytes:
                raise DownloadLimitExceeded("The download exceeded the configured size limit.")
            progress(
                DownloadProgress(
                    downloaded_bytes=downloaded,
                    total_bytes=(
                        int(data.get("total_bytes") or data.get("total_bytes_estimate"))
                        if data.get("total_bytes") or data.get("total_bytes_estimate")
                        else None
                    ),
                    speed_bytes_per_second=(
                        float(data["speed"]) if data.get("speed") is not None else None
                    ),
                    eta_seconds=int(data["eta"]) if data.get("eta") is not None else None,
                )
            )

        options: dict[str, object] = {
            "format": "best[ext=mp4]/best",
            "outtmpl": f"{destination}.%(ext)s",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "socket_timeout": 20,
            "retries": 3,
            "fragment_retries": 3,
            "max_filesize": maximum_bytes,
            "progress_hooks": [on_progress],
        }
        if cancelled():
            raise DownloadCancelled("URL download cancelled")

        with PublicHttpsProxy() as proxy:
            options["proxy"] = proxy.url
            with YoutubeDL(options) as downloader:
                info = downloader.extract_info(safe_url, download=True)
                if not isinstance(info, dict):
                    raise ValueError("The video site returned no downloadable video.")
                output_path = Path(str(info.get("filepath") or downloader.prepare_filename(info)))

        size = output_path.stat().st_size
        if size > maximum_bytes:
            output_path.unlink(missing_ok=True)
            raise DownloadLimitExceeded("The download exceeded the configured size limit.")
        if size <= 0:
            raise ValueError("The video site returned an empty file.")
        progress(DownloadProgress(downloaded_bytes=size, total_bytes=size))
        return AcquiredSource(
            path=output_path,
            title=str(info["title"])[:500] if info.get("title") else None,
            duration_seconds=(float(info["duration"]) if info.get("duration") else None),
            file_size=size,
        )
