from typing import Protocol

from pydantic import BaseModel, Field


class ClipCandidate(BaseModel):
    """A candidate stores its refined range and the pre-refinement source range."""

    start: float
    end: float
    transcript: str
    source: str = "unknown"
    original_start: float | None = None
    original_end: float | None = None
    score: float = 0.0
    signals: dict[str, float] = Field(default_factory=dict)
    score_version: str = "transcript-heuristics-v3"
    diagnostics: list[str] = Field(default_factory=list)
    signal_explanations: dict[str, str] = Field(default_factory=dict)

    @property
    def duration(self) -> float:
        return self.end - self.start


class ClipFinder(Protocol):
    async def find_candidates(
        self,
        words: list[dict[str, object]],
        *,
        minimum_duration: int,
        maximum_duration: int,
        target_duration: int,
        source_duration: float,
        language: str | None,
    ) -> "DiscoveryOutput": ...


class DiscoveryOutput(BaseModel):
    candidates: list[ClipCandidate]
    raw_candidate_count: int
    refined_candidate_count: int
    rejected_reasons: dict[str, int] = Field(default_factory=dict)
    rejection_details: list[dict[str, object]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    provider: str
