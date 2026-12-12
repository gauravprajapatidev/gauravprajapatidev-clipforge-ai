from typing import Protocol
from pydantic import BaseModel, Field


class ClipCandidate(BaseModel):
    start: float
    end: float
    transcript: str
    source: str = "unknown"


class ClipFinder(Protocol):
    async def find_candidates(self, transcript: str) -> list[ClipCandidate]:
        ...
