"""Add source video metadata and link jobs to sources."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_sources"
down_revision: str | None = "0001_projects_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_videos",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column(
            "source_type",
            sa.Enum("UPLOAD", "URL", name="sourcetype", native_enum=False),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "UPLOADING",
                "ACQUIRING",
                "READY",
                "FAILED",
                "CANCELLED",
                name="sourcestatus",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("original_filename", sa.String(length=255), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("stored_path", sa.Text(), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("bytes_received", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_source_videos_project_id", "source_videos", ["project_id"])
    op.create_index("ix_source_videos_status", "source_videos", ["status"])
    op.create_index("ix_source_videos_created_at", "source_videos", ["created_at"])
    with op.batch_alter_table("processing_jobs") as batch:
        batch.create_foreign_key(
            "fk_processing_jobs_source_id_source_videos",
            "source_videos",
            ["source_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_processing_jobs_source_id", ["source_id"])


def downgrade() -> None:
    with op.batch_alter_table("processing_jobs") as batch:
        batch.drop_index("ix_processing_jobs_source_id")
        batch.drop_constraint("fk_processing_jobs_source_id_source_videos", type_="foreignkey")
    op.drop_index("ix_source_videos_created_at", table_name="source_videos")
    op.drop_index("ix_source_videos_status", table_name="source_videos")
    op.drop_index("ix_source_videos_project_id", table_name="source_videos")
    op.drop_table("source_videos")
