"""Report local FFmpeg/FFprobe readiness without installing system software."""

import tempfile
import wave
from pathlib import Path

from clipforge.media.tools import MediaToolchain, MediaToolError, MediaToolUnavailable


def main() -> int:
    tools = MediaToolchain()
    ready = True
    binaries = {}
    for label, binary in (("FFmpeg", tools.ffmpeg), ("FFprobe", tools.ffprobe)):
        try:
            path = tools._binary(binary, label)
            result = tools._run([path, "-version"], label, timeout=10)
            version = result.stdout.splitlines()[0]
            print(f"{label}:\n  Available: true\n  Version: {version}\n  Path: {path}")
            binaries[label] = path
        except (MediaToolError, MediaToolUnavailable) as error:
            ready = False
            print(f"{label}:\n  Available: false\n  Error: {error}")
    if "FFmpeg" in binaries:
        try:
            encoders = tools._run(
                [binaries["FFmpeg"], "-hide_banner", "-encoders"], "FFmpeg", timeout=10
            )
            if "pcm_s16le" not in encoders.stdout:
                raise MediaToolError("FFmpeg lacks the required pcm_s16le encoder")
        except MediaToolError as error:
            ready = False
            print(f"FFmpeg PCM encoder: {error}")
    if "FFprobe" in binaries:
        try:
            with tempfile.TemporaryDirectory() as directory:
                fixture = Path(directory) / "probe.wav"
                with wave.open(str(fixture), "wb") as output:
                    output.setnchannels(1)
                    output.setsampwidth(2)
                    output.setframerate(16000)
                    output.writeframes(b"\0\0" * 160)
                result = tools._run(
                    [
                        binaries["FFprobe"],
                        "-v",
                        "error",
                        "-show_format",
                        "-of",
                        "json",
                        str(fixture),
                    ],
                    "FFprobe",
                    timeout=10,
                )
                if '"format"' not in result.stdout:
                    raise MediaToolError("FFprobe did not return JSON format metadata")
        except MediaToolError as error:
            ready = False
            print(f"FFprobe JSON: {error}")
    print(f"Media processing:\n  Ready: {str(ready).lower()}")
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
