"""Allow source-based manual renders and persist immutable render ranges."""

import sqlalchemy as sa
from alembic import op

revision = "0008_manual_clips"
down_revision = "0007_clip_renders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "clip_renders", sa.Column("source_id", sa.String(length=36), nullable=True)
    )
    op.add_column("clip_renders", sa.Column("start_seconds", sa.Float(), nullable=True))
    op.add_column("clip_renders", sa.Column("end_seconds", sa.Float(), nullable=True))
    op.execute(
        "UPDATE clip_renders SET "
        "source_id = (SELECT source_id FROM clip_candidates "
        "WHERE clip_candidates.id = clip_renders.candidate_id), "
        "start_seconds = (SELECT start_seconds FROM clip_candidates "
        "WHERE clip_candidates.id = clip_renders.candidate_id), "
        "end_seconds = (SELECT end_seconds FROM clip_candidates "
        "WHERE clip_candidates.id = clip_renders.candidate_id)"
    )
    with op.batch_alter_table("clip_renders") as batch:
        batch.alter_column("candidate_id", existing_type=sa.String(length=36), nullable=True)
        batch.alter_column("source_id", existing_type=sa.String(length=36), nullable=False)
        batch.alter_column("start_seconds", existing_type=sa.Float(), nullable=False)
        batch.alter_column("end_seconds", existing_type=sa.Float(), nullable=False)
        batch.create_foreign_key(
            "fk_clip_renders_source_id_source_videos",
            "source_videos",
            ["source_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_check_constraint(
            "ck_clip_renders_time_range", "start_seconds >= 0 AND end_seconds > start_seconds"
        )
    op.create_index("ix_clip_renders_source_id", "clip_renders", ["source_id"])


def downgrade() -> None:
    # Manual renders cannot be represented by the original candidate-only schema.
    op.execute("DELETE FROM clip_renders WHERE candidate_id IS NULL")
    op.drop_index("ix_clip_renders_source_id", table_name="clip_renders")
    with op.batch_alter_table("clip_renders") as batch:
        batch.drop_constraint("ck_clip_renders_time_range", type_="check")
        batch.drop_constraint("fk_clip_renders_source_id_source_videos", type_="foreignkey")
        batch.drop_column("end_seconds")
        batch.drop_column("start_seconds")
        batch.drop_column("source_id")
        batch.alter_column("candidate_id", existing_type=sa.String(length=36), nullable=False)
