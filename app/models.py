from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db_base import Base
from app.timeutils import utcnow


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("group_number", "list_number", name="uq_users_group_list"),
        CheckConstraint("list_number >= 1", name="ck_users_list_number_positive"),
        CheckConstraint("role IN ('student', 'admin')", name="ck_users_role"),
        Index("ix_users_role_created", "role", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_number: Mapped[str] = mapped_column(String(32), nullable=False)
    list_number: Mapped[int] = mapped_column(Integer, nullable=False)
    login: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="student", server_default="student")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class UserSession(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        Index("ix_user_sessions_user_expires", "user_id", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Chapter(Base):
    __tablename__ = "chapters"
    __table_args__ = (
        CheckConstraint("final_time_seconds >= 60", name="ck_chapters_final_time_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    final_time_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=900, server_default="900")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    paragraphs: Mapped[list[Paragraph]] = relationship(
        back_populates="chapter",
        order_by="Paragraph.num",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Paragraph(Base):
    __tablename__ = "paragraphs"
    __table_args__ = (
        UniqueConstraint("chapter_id", "num", name="uq_paragraphs_chapter_num"),
        CheckConstraint("num >= 1", name="ck_paragraphs_num_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("chapters.id", ondelete="CASCADE"), nullable=False)
    num: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    lead: Mapped[str] = mapped_column(Text, nullable=False, default="")

    chapter: Mapped[Chapter] = relationship(back_populates="paragraphs")
    blocks: Mapped[list[Block]] = relationship(
        back_populates="paragraph",
        order_by="Block.num",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Block(Base):
    __tablename__ = "blocks"
    __table_args__ = (
        UniqueConstraint("paragraph_id", "num", name="uq_blocks_paragraph_num"),
        CheckConstraint("num >= 1", name="ck_blocks_num_positive"),
        CheckConstraint("complexity_bars BETWEEN 1 AND 5", name="ck_blocks_complexity_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paragraph_id: Mapped[int] = mapped_column(
        ForeignKey("paragraphs.id", ondelete="CASCADE"), nullable=False
    )
    num: Mapped[int] = mapped_column(Integer, nullable=False)
    kicker: Mapped[str] = mapped_column(String(64), nullable=False, default="Основа")
    complexity_bars: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    paragraph: Mapped[Paragraph] = relationship(back_populates="blocks")
    questions: Mapped[list[Question]] = relationship(
        back_populates="block",
        order_by="Question.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("block_id", "position", name="uq_questions_block_position"),
        UniqueConstraint("replaces_question_id", name="uq_questions_replacement_of"),
        CheckConstraint("position >= 1", name="ck_questions_position_positive"),
        CheckConstraint("level BETWEEN 1 AND 4", name="ck_questions_level_range"),
        CheckConstraint("kind IN ('regular', 'replacement')", name="ck_questions_kind"),
        CheckConstraint(
            "(kind = 'regular' AND replaces_question_id IS NULL) OR "
            "(kind = 'replacement' AND replaces_question_id IS NOT NULL)",
            name="ck_questions_kind_replacement",
        ),
        Index("ix_questions_block_kind_position", "block_id", "kind", "position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    block_id: Mapped[int] = mapped_column(ForeignKey("blocks.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="regular", server_default="regular")
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    level_label: Mapped[str] = mapped_column(String(40), nullable=False, default="Узнавание")
    replaces_question_id: Mapped[int | None] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), nullable=True
    )

    block: Mapped[Block] = relationship(back_populates="questions")
    options: Mapped[list[Option]] = relationship(
        back_populates="question",
        order_by="Option.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    answer_key: Mapped[AnswerKey | None] = relationship(
        back_populates="question",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Option(Base):
    __tablename__ = "options"
    __table_args__ = (
        UniqueConstraint("question_id", "position", name="uq_options_question_position"),
        CheckConstraint("position BETWEEN 1 AND 4", name="ck_options_position_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    question: Mapped[Question] = relationship(back_populates="options")


class AnswerKey(Base):
    """Хранит только ключевой хеш правильного ответа; открытый ключ в БД не попадает."""

    __tablename__ = "answer_keys"
    __table_args__ = (
        CheckConstraint("length(key_hash) = 64", name="ck_answer_keys_hash_length"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    scheme: Mapped[str] = mapped_column(
        String(24), nullable=False, default="hmac-sha256", server_default="hmac-sha256"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    question: Mapped[Question] = relationship(back_populates="answer_key")


class ChapterRun(Base):
    __tablename__ = "chapter_runs"
    __table_args__ = (
        CheckConstraint("status IN ('in_progress', 'completed')", name="ck_chapter_runs_status"),
        CheckConstraint(
            "stage IN ('study', 'final_ready', 'final_in_progress', 'completed')",
            name="ck_chapter_runs_stage",
        ),
        Index(
            "uq_chapter_runs_active_user_chapter",
            "user_id",
            "chapter_id",
            unique=True,
            sqlite_where=text("status = 'in_progress'"),
            postgresql_where=text("status = 'in_progress'"),
        ),
        Index("ix_chapter_runs_user_started", "user_id", "started_at"),
        Index("ix_chapter_runs_status_completed", "status", "completed_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("chapters.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="in_progress", server_default="in_progress"
    )
    stage: Mapped[str] = mapped_column(String(20), nullable=False, default="study", server_default="study")
    current_paragraph_id: Mapped[int | None] = mapped_column(
        ForeignKey("paragraphs.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    chapter: Mapped[Chapter] = relationship()
    attempts: Mapped[list[StageAttempt]] = relationship(
        back_populates="run",
        order_by="StageAttempt.attempt_no",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class StageAttempt(Base):
    __tablename__ = "stage_attempts"
    __table_args__ = (
        UniqueConstraint("run_id", "attempt_no", name="uq_stage_attempts_run_attempt_no"),
        CheckConstraint("stage IN ('study', 'final')", name="ck_stage_attempts_stage"),
        CheckConstraint("status IN ('in_progress', 'submitted')", name="ck_stage_attempts_status"),
        CheckConstraint("attempt_no >= 1", name="ck_stage_attempts_attempt_no_positive"),
        Index("ix_stage_attempts_run_stage_paragraph", "run_id", "stage", "paragraph_id"),
        Index("ix_stage_attempts_status_deadline", "status", "deadline_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("chapter_runs.id", ondelete="CASCADE"), nullable=False)
    stage: Mapped[str] = mapped_column(String(16), nullable=False)
    paragraph_id: Mapped[int | None] = mapped_column(
        ForeignKey("paragraphs.id", ondelete="SET NULL"), nullable=True
    )
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="in_progress", server_default="in_progress"
    )
    block_ids: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)
    draft_answers: Mapped[dict] = mapped_column(
        JSON, nullable=False, default=dict, server_default=text("'{}'")
    )
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    timed_out: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_correct: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_questions: Mapped[int | None] = mapped_column(Integer, nullable=True)

    run: Mapped[ChapterRun] = relationship(back_populates="attempts")
    final_items: Mapped[list[FinalTestItem]] = relationship(
        back_populates="attempt",
        order_by="FinalTestItem.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class FinalTestItem(Base):
    __tablename__ = "final_test_items"
    __table_args__ = (
        UniqueConstraint("attempt_id", "position", name="uq_final_items_attempt_position"),
        CheckConstraint("position >= 1", name="ck_final_items_position_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(
        ForeignKey("stage_attempts.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False
    )
    base_question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False
    )
    replacement_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    question: Mapped[Question] = relationship(foreign_keys=[question_id])
    base_question: Mapped[Question] = relationship(foreign_keys=[base_question_id])
    attempt: Mapped[StageAttempt] = relationship(back_populates="final_items")


class AttemptAnswer(Base):
    __tablename__ = "attempt_answers"
    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_attempt_answers_attempt_question"),
        Index("ix_attempt_answers_user_question", "user_id", "question_id", "id"),
        Index("ix_attempt_answers_attempt_block", "attempt_id", "block_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(
        ForeignKey("stage_attempts.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False
    )
    block_id: Mapped[int] = mapped_column(ForeignKey("blocks.id", ondelete="RESTRICT"), nullable=False)
    selected_option_id: Mapped[int | None] = mapped_column(
        ForeignKey("options.id", ondelete="SET NULL"), nullable=True
    )
    selected_answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    question_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class BlockResult(Base):
    __tablename__ = "block_results"
    __table_args__ = (
        UniqueConstraint("attempt_id", "block_id", name="uq_block_results_attempt_block"),
        CheckConstraint("correct_count >= 0 AND total_count >= 1", name="ck_block_results_counts"),
        CheckConstraint("correct_count <= total_count", name="ck_block_results_correct_lte_total"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(
        ForeignKey("stage_attempts.id", ondelete="CASCADE"), nullable=False
    )
    block_id: Mapped[int] = mapped_column(ForeignKey("blocks.id", ondelete="RESTRICT"), nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class OutboxEvent(Base):
    """Транзакционный outbox: события фиксируются вместе с бизнес-данными."""

    __tablename__ = "outbox_events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processed', 'failed')", name="ck_outbox_events_status"
        ),
        CheckConstraint("attempts >= 0", name="ck_outbox_events_attempts_nonnegative"),
        Index(
            "ix_outbox_events_status_available",
            "status",
            "available_at",
            "id",
        ),
        Index("ix_outbox_events_event_type_created", "event_type", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
