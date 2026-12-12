from datetime import UTC, datetime

from app.models import JobStatus, ProcessingJob


class InvalidJobTransition(ValueError):
    pass


TRANSITIONS = {
    JobStatus.PENDING: {JobStatus.RUNNING, JobStatus.CANCELLED, JobStatus.FAILED},
    JobStatus.RUNNING: {JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED},
    JobStatus.COMPLETED: set(),
    JobStatus.FAILED: set(),
    JobStatus.CANCELLED: set(),
}


def transition_job(job: ProcessingJob, target: JobStatus) -> None:
    if target not in TRANSITIONS[job.status]:
        raise InvalidJobTransition(
            f"Cannot transition job from {job.status.value} to {target.value}"
        )

    now = datetime.now(UTC)
    job.status = target
    job.updated_at = now
    if target == JobStatus.RUNNING:
        job.started_at = now
    if target in {JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED}:
        job.completed_at = now
    if target == JobStatus.COMPLETED:
        job.progress = 100
