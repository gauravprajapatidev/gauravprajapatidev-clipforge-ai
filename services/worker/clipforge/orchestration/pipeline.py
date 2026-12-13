from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any

from clipforge.contracts import JobStage, PipelineContext


@dataclass
class StageResult:
    stage: JobStage
    payload: dict[str, Any]


StageHandler = Callable[[PipelineContext], Awaitable[StageResult]]


class PipelineNotConfiguredError(RuntimeError):
    pass


class ClipPipeline:
    """Pipeline skeleton. Register real stage handlers before processing media."""

    def __init__(self, handlers: dict[JobStage, StageHandler]) -> None:
        self.handlers = handlers

    async def run(
        self, context: PipelineContext, stages: Sequence[JobStage] | None = None
    ) -> list[StageResult]:
        ordered_stages = (
            stages
            if stages is not None
            else [
                JobStage.ANALYZING,
                JobStage.TRANSCRIBING,
                JobStage.DISCOVERING,
                JobStage.RANKING,
                JobStage.REFRAMING,
                JobStage.RENDERING,
                JobStage.QUALITY_CHECK,
            ]
        )
        results: list[StageResult] = []
        for stage in ordered_stages:
            handler = self.handlers.get(stage)
            if handler is None:
                raise PipelineNotConfiguredError(
                    f"No implementation registered for pipeline stage: {stage.value}"
                )
            results.append(await handler(context))
        return results
