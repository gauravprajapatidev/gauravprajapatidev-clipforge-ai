import sys
from pathlib import Path
from types import SimpleNamespace

import anyio
import pytest
from clipforge.transcription.whisperx import WhisperXTranscriber


def install_fake_whisperx(
    monkeypatch: pytest.MonkeyPatch, devices: list[str], cuda_available: bool
) -> None:
    class FakeModel:
        def __init__(self, device: str) -> None:
            self.device = device

        def transcribe(self, _audio: object, batch_size: int) -> dict[str, object]:
            assert batch_size == 4
            if self.device == "cuda":
                raise RuntimeError("CUDA out of memory")
            return {"language": "en", "segments": [{"text": "hello"}]}

    def load_model(_name: str, device: str, **_kwargs: object) -> FakeModel:
        devices.append(device)
        return FakeModel(device)

    aligned = {
        "segments": [
            {"words": [{"word": " hello", "start": 0.1, "end": 0.6, "speaker_id": "speaker_0"}]}
        ]
    }
    fake_whisperx = SimpleNamespace(
        load_model=load_model,
        load_audio=lambda _path: object(),
        load_align_model=lambda **_kwargs: (object(), object()),
        align=lambda *_args, **_kwargs: aligned,
    )
    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(is_available=lambda: cuda_available, empty_cache=lambda: None)
    )
    monkeypatch.setitem(sys.modules, "whisperx", fake_whisperx)
    monkeypatch.setitem(sys.modules, "torch", fake_torch)


def test_whisperx_adapter_aligns_word_timestamps_on_cpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "speech.wav"
    audio.write_bytes(b"fixture")
    devices: list[str] = []
    install_fake_whisperx(monkeypatch, devices, cuda_available=False)
    result = anyio.run(WhisperXTranscriber().transcribe, str(audio))

    assert devices == ["cpu"]
    assert result.language == "en"
    assert result.words[0].text == "hello"
    assert result.words[0].start == 0.1
    assert result.words[0].speaker_id == "speaker_0"


def test_whisperx_adapter_falls_back_to_cpu_after_cuda_memory_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "speech.wav"
    audio.write_bytes(b"fixture")
    devices: list[str] = []
    install_fake_whisperx(monkeypatch, devices, cuda_available=True)
    result = anyio.run(WhisperXTranscriber().transcribe, str(audio))

    assert devices == ["cuda", "cpu"]
    assert result.words[0].text == "hello"
