"""Persist discovered and ranked clip candidates."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_clip_candidates"
down_revision: str | None = "0003_media_transcripts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "clip_candidates",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("start_seconds", sa.Float(), nullable=False),
        sa.Column("end_seconds", sa.Float(), nullable=False),
        sa.Column("transcript", sa.Text(), nullable=False),
        sa.Column("discovery_source", sa.String(length=64), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("score_signals_json", sa.Text(), nullable=False),
        sa.Column("review_status", sa.String(length=16), nullable=False, server_default="PENDING"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "start_seconds >= 0 AND end_seconds > start_seconds", name="ck_clip_candidate_bounds"
        ),
        sa.CheckConstraint("score >= 0 AND score <= 1", name="ck_clip_candidate_score"),
        sa.ForeignKeyConstraint(["job_id"], ["processing_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["source_videos.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_clip_candidates_job_id", "clip_candidates", ["job_id"])
    op.create_index("ix_clip_candidates_source_id", "clip_candidates", ["source_id"])


def downgrade() -> None:
    op.drop_index("ix_clip_candidates_source_id", table_name="clip_candidates")
    op.drop_index("ix_clip_candidates_job_id", table_name="clip_candidates")
    op.drop_table("clip_candidates")
