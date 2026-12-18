"""Enforce candidate job/source/project ownership in SQLite."""

from alembic import op

revision = "0006_candidate_ownership"
down_revision = "0005_candidate_audit_and_idempotency"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for operation in ("INSERT", "UPDATE"):
        op.execute(
            f"""
            CREATE TRIGGER trg_clip_candidate_owner_{operation.lower()}
            BEFORE {operation} ON clip_candidates
            FOR EACH ROW
            WHEN NOT EXISTS (
                SELECT 1
                FROM processing_jobs AS job
                JOIN source_videos AS source ON source.id = NEW.source_id
                WHERE job.id = NEW.job_id
                  AND job.source_id = NEW.source_id
                  AND source.project_id = job.project_id
            )
            BEGIN
                SELECT RAISE(ABORT, 'clip candidate job/source ownership mismatch');
            END;
            """
        )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_clip_candidate_owner_insert")
    op.execute("DROP TRIGGER IF EXISTS trg_clip_candidate_owner_update")
