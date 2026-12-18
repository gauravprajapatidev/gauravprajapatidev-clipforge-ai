"""Seed persistent backend candidate rows for the Playwright acceptance suite."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "services" / "api"))

from app.core.config import settings
from app.database import SessionLocal
from app.models import (
    ClipCandidate,
    ClipRender,
    JobStatus,
    ProcessingJob,
    Project,
    SourceStatus,
    SourceType,
    SourceVideo,
)
from sqlalchemy import select

PROJECT_NAME = "Phase 4 E2E seed"


def stable_id(value: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"clipforge-e2e:{value}"))


def main() -> None:
    now = datetime.now(UTC)
    with SessionLocal.begin() as session:
        for old_project in session.scalars(
            select(Project).where(Project.name.in_([PROJECT_NAME, "Phase 4 Empty seed"]))
        ):
            session.delete(old_project)
        session.flush()

        project = Project(id=stable_id("project"), name=PROJECT_NAME)
        session.add(project)
        session.flush()
        source = SourceVideo(
            id=stable_id("source"),
            project_id=project.id,
            source_type=SourceType.UPLOAD,
            status=SourceStatus.READY,
            original_filename="synthetic-e2e.mp4",
            stored_path="sources/synthetic-e2e.mp4",
            duration_seconds=120,
            file_size=0,
            bytes_received=0,
        )
        session.add(source)
        session.flush()
        job = ProcessingJob(
            id=stable_id("job"),
            project_id=project.id,
            source_id=source.id,
            status=JobStatus.COMPLETED,
            current_stage="COMPLETED",
            progress=100,
            created_at=now,
            updated_at=now,
            started_at=now,
            completed_at=now,
            discovery_diagnostics_json='{"provider":"synthetic-e2e","ranked_candidates":3}',
        )
        session.add(job)
        session.flush()
        examples = [
            (40.0, 60.0, "A useful lesson begins with one clear question.", 0.91),
            (5.0, 25.0, "A different example shows why context matters.", 0.78),
            (90.0, 112.0, "Finally the team can explain the result.", 0.68),
        ]
        signals = {
            "hook": 0.8,
            "completeness": 0.9,
            "information_value": 0.75,
            "intensity": 0.6,
            "standalone_context": 0.8,
            "ending": 0.9,
        }
        explanations = {name: f"Synthetic E2E explanation for {name}." for name in signals}
        candidates = []
        for index, (start, end, transcript, score) in enumerate(examples):
            candidate = ClipCandidate(
                id=stable_id(f"candidate-{index}"),
                job_id=job.id,
                source_id=source.id,
                start_seconds=start,
                end_seconds=end,
                original_start_seconds=start,
                original_end_seconds=end,
                transcript=transcript,
                discovery_source="synthetic-e2e",
                score=score,
                score_signals_json=json.dumps(signals),
                score_explanations_json=json.dumps(explanations),
                score_version="transcript-heuristics-v2",
                diagnostics_json="[]",
                fingerprint=stable_id(f"fingerprint-{index}"),
            )
            candidates.append(candidate)
            session.add(candidate)
        session.flush()
        session.add(
            ClipRender(
                id=stable_id("failed-render"),
                candidate_id=candidates[0].id,
                status="FAILED",
                preferences_json=json.dumps(
                    {"width": 1080, "height": 1920, "aspect_ratio": "9:16"}
                ),
                progress=5,
                error_message="Synthetic E2E render failure",
            )
        )
        completed_render_id = stable_id("completed-render")
        render_output = Path(settings.storage_dir) / "renders" / f"{completed_render_id}.mp4"
        render_output.parent.mkdir(parents=True, exist_ok=True)
        render_output.write_bytes(b"synthetic e2e mp4")
        session.add(
            ClipRender(
                id=completed_render_id,
                candidate_id=candidates[1].id,
                status="COMPLETED",
                preferences_json=json.dumps(
                    {"width": 1080, "height": 1920, "aspect_ratio": "9:16"}
                ),
                output_path=str(render_output),
                file_size_bytes=render_output.stat().st_size,
                duration_seconds=20,
                progress=100,
                completed_at=now,
            )
        )

        empty_project = Project(id=stable_id("empty-project"), name="Phase 4 Empty seed")
        session.add(empty_project)
        session.flush()
        empty_source = SourceVideo(
            id=stable_id("empty-source"),
            project_id=empty_project.id,
            source_type=SourceType.UPLOAD,
            status=SourceStatus.READY,
            duration_seconds=8,
            file_size=0,
            bytes_received=0,
        )
        session.add(empty_source)
        session.flush()
        session.add(
            ProcessingJob(
                id=stable_id("empty-job"),
                project_id=empty_project.id,
                source_id=empty_source.id,
                status=JobStatus.COMPLETED,
                current_stage="COMPLETED",
                progress=100,
                created_at=now,
                updated_at=now,
                started_at=now,
                completed_at=now,
                discovery_diagnostics_json='{"provider":"synthetic-e2e","ranked_candidates":0}',
            )
        )


if __name__ == "__main__":
    main()
