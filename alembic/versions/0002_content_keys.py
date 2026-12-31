"""Главы, параграфы, абзацы, вопросы, варианты и захешированные ключи.

Revision ID: 0002_content_keys
Revises: 0001_auth
Create Date: 2026-12-21 11:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_content_keys"
down_revision: str | None = "0001_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chapters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("final_time_seconds", sa.Integer(), nullable=False, server_default="900"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("slug", name="uq_chapters_slug"),
        sa.CheckConstraint("final_time_seconds >= 60", name="ck_chapters_final_time_positive"),
    )

    op.create_table(
        "paragraphs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "chapter_id",
            sa.Integer(),
            sa.ForeignKey("chapters.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("num", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("lead", sa.Text(), nullable=False, server_default=""),
        sa.UniqueConstraint("chapter_id", "num", name="uq_paragraphs_chapter_num"),
        sa.CheckConstraint("num >= 1", name="ck_paragraphs_num_positive"),
    )

    op.create_table(
        "blocks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "paragraph_id",
            sa.Integer(),
            sa.ForeignKey("paragraphs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("num", sa.Integer(), nullable=False),
        sa.Column("kicker", sa.String(length=64), nullable=False, server_default="Основа"),
        sa.Column("complexity_bars", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.UniqueConstraint("paragraph_id", "num", name="uq_blocks_paragraph_num"),
        sa.CheckConstraint("num >= 1", name="ck_blocks_num_positive"),
        sa.CheckConstraint("complexity_bars BETWEEN 1 AND 5", name="ck_blocks_complexity_range"),
    )

    op.create_table(
        "questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "block_id",
            sa.Integer(),
            sa.ForeignKey("blocks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="regular"),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("level_label", sa.String(length=40), nullable=False, server_default="Узнавание"),
        sa.Column(
            "replaces_question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.UniqueConstraint("block_id", "position", name="uq_questions_block_position"),
        sa.UniqueConstraint("replaces_question_id", name="uq_questions_replacement_of"),
        sa.CheckConstraint("position >= 1", name="ck_questions_position_positive"),
        sa.CheckConstraint("level BETWEEN 1 AND 4", name="ck_questions_level_range"),
        sa.CheckConstraint("kind IN ('regular', 'replacement')", name="ck_questions_kind"),
        sa.CheckConstraint(
            "(kind = 'regular' AND replaces_question_id IS NULL) OR "
            "(kind = 'replacement' AND replaces_question_id IS NOT NULL)",
            name="ck_questions_kind_replacement",
        ),
    )
    op.create_index(
        "ix_questions_block_kind_position", "questions", ["block_id", "kind", "position"]
    )

    op.create_table(
        "options",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.UniqueConstraint("question_id", "position", name="uq_options_question_position"),
        sa.CheckConstraint("position BETWEEN 1 AND 4", name="ck_options_position_range"),
    )

    op.create_table(
        "answer_keys",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("scheme", sa.String(length=24), nullable=False, server_default="hmac-sha256"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("question_id", name="uq_answer_keys_question_id"),
        sa.CheckConstraint("length(key_hash) = 64", name="ck_answer_keys_hash_length"),
    )


def downgrade() -> None:
    op.drop_table("answer_keys")
    op.drop_table("options")
    op.drop_index("ix_questions_block_kind_position", table_name="questions")
    op.drop_table("questions")
    op.drop_table("blocks")
    op.drop_table("paragraphs")
    op.drop_table("chapters")
