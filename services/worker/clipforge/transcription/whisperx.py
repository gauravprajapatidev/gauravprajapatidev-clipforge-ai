import asyncio
import importlib
from pathlib import Path
from typing import Any

from clipforge.transcription.base import Transcriber, TranscriptResult, Word


class WhisperXTranscriber(Transcriber):
    def __init__(
        self,
        model_name: str = "base",
        device: str = "auto",
        batch_size: int = 4,
        language: str | None = None,
    ) -> None:
        if device not in {"auto", "cpu", "cuda"}:
            raise ValueError("device must be auto, cpu, or cuda")
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self.language = language

    async def transcribe(self, media_path: str) -> TranscriptResult:
        audio_path = Path(media_path)
        if not audio_path.is_file():
            raise FileNotFoundError(f"Audio file does not exist: {audio_path}")
        try:
            return await asyncio.to_thread(self._transcribe, audio_path)
        except ModuleNotFoundError as error:
            if error.name == "whisperx":
                raise RuntimeError(
                    "WhisperX is not installed. Resolve the Phase 3 transcription environment "
                    "before enabling model inference."
                ) from error
            raise

    def _transcribe(self, audio_path: Path) -> TranscriptResult:
        whisperx = importlib.import_module("whisperx")
        torch = importlib.import_module("torch")
        device = self._choose_device(torch)
        try:
            return self._run_model(whisperx, audio_path, device)
        except RuntimeError as error:
            if device != "cuda" or not self._allows_cpu_fallback(error):
                raise
            torch.cuda.empty_cache()
            return self._run_model(whisperx, audio_path, "cpu")

    def _choose_device(self, torch: Any) -> str:
        if self.device != "auto":
            return self.device
        return "cuda" if torch.cuda.is_available() else "cpu"

    def _run_model(self, whisperx: Any, audio_path: Path, device: str) -> TranscriptResult:
        compute_type = "float16" if device == "cuda" else "int8"
        model = whisperx.load_model(
            self.model_name,
            device,
            compute_type=compute_type,
            language=self.language,
        )
        audio = whisperx.load_audio(str(audio_path))
        result = model.transcribe(audio, batch_size=self.batch_size)
        language = result.get("language")
        segments = result.get("segments", [])
        if not language or not segments:
            return TranscriptResult(language=language, words=[])
        align_model, metadata = whisperx.load_align_model(language_code=language, device=device)
        aligned = whisperx.align(
            segments,
            align_model,
            metadata,
            audio,
            device,
            return_char_alignments=False,
        )
        words = [
            Word(
                text=str(item["word"]).strip(),
                start=float(item["start"]),
                end=float(item["end"]),
                speaker_id=str(item["speaker_id"]) if item.get("speaker_id") is not None else None,
                confidence=float(item["score"]) if item.get("score") is not None else None,
            )
            for segment in aligned.get("segments", [])
            for item in segment.get("words", [])
            if item.get("word") and item.get("start") is not None and item.get("end") is not None
        ]
        return TranscriptResult(language=str(language), words=words)

    @staticmethod
    def _allows_cpu_fallback(error: RuntimeError) -> bool:
        message = str(error).casefold()
        return "cuda" in message or "out of memory" in message or "cudnn" in message
