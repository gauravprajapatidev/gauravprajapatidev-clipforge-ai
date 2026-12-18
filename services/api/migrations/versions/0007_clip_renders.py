"""Persist selected candidate render requests and output metadata."""

import sqlalchemy as sa
from alembic import op

revision = "0007_clip_renders"
down_revision = "0006_candidate_ownership"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clip_renders",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "candidate_id",
            sa.String(length=36),
            sa.ForeignKey("clip_candidates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("preferences_json", sa.Text(), nullable=False),
        sa.Column("output_path", sa.Text()),
        sa.Column("file_size_bytes", sa.Integer()),
        sa.Column("duration_seconds", sa.Float()),
        sa.Column("error_message", sa.Text()),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.current_timestamp(),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED')",
            name="ck_clip_renders_status",
        ),
        sa.CheckConstraint("progress >= 0 AND progress <= 100", name="ck_clip_renders_progress"),
    )
    op.create_index("ix_clip_renders_candidate_id", "clip_renders", ["candidate_id"])
    op.create_index("ix_clip_renders_status", "clip_renders", ["status"])


def downgrade() -> None:
    op.drop_index("ix_clip_renders_status", table_name="clip_renders")
    op.drop_index("ix_clip_renders_candidate_id", table_name="clip_renders")
    op.drop_table("clip_renders")
