"""Адаптивный выходной тест, черновик ответов и таймер 15 минут.

Revision ID: 0004_final_timer
Revises: 0003_runs_attempts
Create Date: 2026-12-27 16:45:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_final_timer"
down_revision: str | None = "0003_runs_attempts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "stage_attempts",
        sa.Column("draft_answers", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )
    op.add_column("stage_attempts", sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "stage_attempts",
        sa.Column("timed_out", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index(
        "ix_stage_attempts_status_deadline", "stage_attempts", ["status", "deadline_at"]
    )

    op.create_table(
        "final_test_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "attempt_id",
            sa.Integer(),
            sa.ForeignKey("stage_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "base_question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("replacement_used", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.UniqueConstraint("attempt_id", "position", name="uq_final_items_attempt_position"),
        sa.CheckConstraint("position >= 1", name="ck_final_items_position_positive"),
    )


def downgrade() -> None:
    op.drop_table("final_test_items")
    op.drop_index("ix_stage_attempts_status_deadline", table_name="stage_attempts")
    with op.batch_alter_table("stage_attempts") as batch_op:
        batch_op.drop_column("timed_out")
        batch_op.drop_column("deadline_at")
        batch_op.drop_column("draft_answers")
