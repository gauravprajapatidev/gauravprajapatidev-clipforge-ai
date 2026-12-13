from typing import Protocol

from pydantic import BaseModel, Field


class ClipCandidate(BaseModel):
    start: float
    end: float
    transcript: str
    source: str = "unknown"
    score: float = 0.0
    signals: dict[str, float] = Field(default_factory=dict)

    @property
    def duration(self) -> float:
        return self.end - self.start


class ClipFinder(Protocol):
    async def find_candidates(
        self, words: list[dict[str, object]], *, minimum_duration: int, maximum_duration: int
    ) -> list[ClipCandidate]: ...
