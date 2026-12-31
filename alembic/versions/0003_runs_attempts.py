"""Попытки главы, этапные попытки, ответы и результаты по абзацам.

Revision ID: 0003_runs_attempts
Revises: 0002_content_keys
Create Date: 2026-12-23 14:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_runs_attempts"
down_revision: str | None = "0002_content_keys"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chapter_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "chapter_id",
            sa.Integer(),
            sa.ForeignKey("chapters.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="in_progress"),
        sa.Column("stage", sa.String(length=20), nullable=False, server_default="study"),
        sa.Column(
            "current_paragraph_id",
            sa.Integer(),
            sa.ForeignKey("paragraphs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('in_progress', 'completed')", name="ck_chapter_runs_status"),
        sa.CheckConstraint(
            "stage IN ('study', 'final_ready', 'final_in_progress', 'completed')",
            name="ck_chapter_runs_stage",
        ),
    )
    op.create_index(
        "uq_chapter_runs_active_user_chapter",
        "chapter_runs",
        ["user_id", "chapter_id"],
        unique=True,
        sqlite_where=sa.text("status = 'in_progress'"),
        postgresql_where=sa.text("status = 'in_progress'"),
    )
    op.create_index("ix_chapter_runs_user_started", "chapter_runs", ["user_id", "started_at"])
    op.create_index(
        "ix_chapter_runs_status_completed", "chapter_runs", ["status", "completed_at"]
    )

    op.create_table(
        "stage_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "run_id",
            sa.Integer(),
            sa.ForeignKey("chapter_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stage", sa.String(length=16), nullable=False),
        sa.Column(
            "paragraph_id",
            sa.Integer(),
            sa.ForeignKey("paragraphs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="in_progress"),
        sa.Column("block_ids", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_correct", sa.Integer(), nullable=True),
        sa.Column("total_questions", sa.Integer(), nullable=True),
        sa.UniqueConstraint("run_id", "attempt_no", name="uq_stage_attempts_run_attempt_no"),
        sa.CheckConstraint("stage IN ('study', 'final')", name="ck_stage_attempts_stage"),
        sa.CheckConstraint("status IN ('in_progress', 'submitted')", name="ck_stage_attempts_status"),
        sa.CheckConstraint("attempt_no >= 1", name="ck_stage_attempts_attempt_no_positive"),
    )
    op.create_index(
        "ix_stage_attempts_run_stage_paragraph",
        "stage_attempts",
        ["run_id", "stage", "paragraph_id"],
    )

    op.create_table(
        "attempt_answers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "attempt_id",
            sa.Integer(),
            sa.ForeignKey("stage_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "block_id",
            sa.Integer(),
            sa.ForeignKey("blocks.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "selected_option_id",
            sa.Integer(),
            sa.ForeignKey("options.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("selected_answer_text", sa.Text(), nullable=True),
        sa.Column("question_prompt", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("attempt_id", "question_id", name="uq_attempt_answers_attempt_question"),
    )
    op.create_index(
        "ix_attempt_answers_user_question", "attempt_answers", ["user_id", "question_id", "id"]
    )
    op.create_index(
        "ix_attempt_answers_attempt_block", "attempt_answers", ["attempt_id", "block_id"]
    )

    op.create_table(
        "block_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "attempt_id",
            sa.Integer(),
            sa.ForeignKey("stage_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "block_id",
            sa.Integer(),
            sa.ForeignKey("blocks.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("correct_count", sa.Integer(), nullable=False),
        sa.Column("total_count", sa.Integer(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.UniqueConstraint("attempt_id", "block_id", name="uq_block_results_attempt_block"),
        sa.CheckConstraint("correct_count >= 0 AND total_count >= 1", name="ck_block_results_counts"),
        sa.CheckConstraint("correct_count <= total_count", name="ck_block_results_correct_lte_total"),
    )


def downgrade() -> None:
    op.drop_table("block_results")
    op.drop_index("ix_attempt_answers_attempt_block", table_name="attempt_answers")
    op.drop_index("ix_attempt_answers_user_question", table_name="attempt_answers")
    op.drop_table("attempt_answers")
    op.drop_index("ix_stage_attempts_run_stage_paragraph", table_name="stage_attempts")
    op.drop_table("stage_attempts")
    op.drop_index("ix_chapter_runs_status_completed", table_name="chapter_runs")
    op.drop_index("ix_chapter_runs_user_started", table_name="chapter_runs")
    op.drop_index("uq_chapter_runs_active_user_chapter", table_name="chapter_runs")
    op.drop_table("chapter_runs")
