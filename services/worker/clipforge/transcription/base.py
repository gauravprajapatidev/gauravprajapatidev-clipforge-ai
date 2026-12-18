from typing import Protocol

from pydantic import BaseModel


class Word(BaseModel):
    text: str
    start: float
    end: float
    speaker_id: str | None = None
    confidence: float | None = None


class TranscriptResult(BaseModel):
    language: str | None = None
    words: list[Word]


class Transcriber(Protocol):
    async def transcribe(self, media_path: str) -> TranscriptResult: ...
