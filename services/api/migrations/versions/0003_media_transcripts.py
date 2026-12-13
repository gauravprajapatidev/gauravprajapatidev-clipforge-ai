"""Persist media analysis and transcription results."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_media_transcripts"
down_revision: str | None = "0002_sources"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("source_videos", sa.Column("media_metadata_json", sa.Text(), nullable=True))
    op.create_table(
        "transcripts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("language", sa.String(length=32), nullable=True),
        sa.Column("words_json", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["job_id"], ["processing_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["source_videos.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id"),
    )
    op.create_index("ix_transcripts_source_id", "transcripts", ["source_id"])


def downgrade() -> None:
    op.drop_index("ix_transcripts_source_id", table_name="transcripts")
    op.drop_table("transcripts")
    op.drop_column("source_videos", "media_metadata_json")
