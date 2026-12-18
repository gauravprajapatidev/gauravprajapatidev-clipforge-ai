"""Add discovery diagnostics, boundary provenance, and candidate fingerprints."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_candidate_audit_and_idempotency"
down_revision: str | None = "0004_clip_candidates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("processing_jobs") as batch:
        batch.add_column(sa.Column("discovery_diagnostics_json", sa.Text(), nullable=True))
    with op.batch_alter_table("transcripts") as batch:
        batch.add_column(
            sa.Column("validation_warnings_json", sa.Text(), nullable=False, server_default="[]")
        )
    with op.batch_alter_table("clip_candidates") as batch:
        batch.add_column(sa.Column("original_start_seconds", sa.Float(), nullable=True))
        batch.add_column(sa.Column("original_end_seconds", sa.Float(), nullable=True))
        batch.add_column(
            sa.Column("score_explanations_json", sa.Text(), nullable=False, server_default="{}")
        )
        batch.add_column(
            sa.Column(
                "score_version",
                sa.String(length=64),
                nullable=False,
                server_default="transcript-heuristics-v1",
            )
        )
        batch.add_column(
            sa.Column("diagnostics_json", sa.Text(), nullable=False, server_default="[]")
        )
        batch.add_column(sa.Column("fingerprint", sa.String(length=64), nullable=True))
        batch.create_check_constraint(
            "ck_clip_candidate_review_status", "review_status IN ('PENDING', 'KEEP', 'DISCARD')"
        )
        batch.create_unique_constraint(
            "uq_clip_candidate_job_fingerprint", ["job_id", "fingerprint"]
        )
    op.execute(
        "UPDATE clip_candidates SET original_start_seconds=start_seconds, "
        "original_end_seconds=end_seconds WHERE original_start_seconds IS NULL"
    )
    op.create_index(
        "ix_clip_candidates_job_review_score",
        "clip_candidates",
        ["job_id", "review_status", "score"],
    )


def downgrade() -> None:
    op.drop_index("ix_clip_candidates_job_review_score", table_name="clip_candidates")
    with op.batch_alter_table("clip_candidates") as batch:
        batch.drop_constraint("uq_clip_candidate_job_fingerprint", type_="unique")
        batch.drop_constraint("ck_clip_candidate_review_status", type_="check")
        batch.drop_column("fingerprint")
        batch.drop_column("diagnostics_json")
        batch.drop_column("score_version")
        batch.drop_column("score_explanations_json")
        batch.drop_column("original_end_seconds")
        batch.drop_column("original_start_seconds")
    with op.batch_alter_table("transcripts") as batch:
        batch.drop_column("validation_warnings_json")
    with op.batch_alter_table("processing_jobs") as batch:
        batch.drop_column("discovery_diagnostics_json")
