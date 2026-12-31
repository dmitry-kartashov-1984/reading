import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect

ROOT = Path(__file__).resolve().parents[1]


def test_alembic_upgrades_clean_database_and_creates_indexes(tmp_path):
    db_path = tmp_path / "migrations.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env.pop("ANSWER_KEY_PEPPER", None)

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    migration_engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    inspector = inspect(migration_engine)
    tables = set(inspector.get_table_names())
    assert {
        "users",
        "user_sessions",
        "chapters",
        "paragraphs",
        "blocks",
        "questions",
        "options",
        "answer_keys",
        "chapter_runs",
        "stage_attempts",
        "final_test_items",
        "attempt_answers",
        "block_results",
        "outbox_events",
    }.issubset(tables)

    chapter_run_indexes = {index["name"] for index in inspector.get_indexes("chapter_runs")}
    assert {"uq_chapter_runs_active_user_chapter", "ix_chapter_runs_user_started"}.issubset(
        chapter_run_indexes
    )
    answer_indexes = {index["name"] for index in inspector.get_indexes("attempt_answers")}
    assert "ix_attempt_answers_user_question" in answer_indexes
    question_indexes = {index["name"] for index in inspector.get_indexes("questions")}
    assert "ix_questions_block_kind_position" in question_indexes
    stage_columns = {column["name"] for column in inspector.get_columns("stage_attempts")}
    assert {"draft_answers", "deadline_at", "timed_out"}.issubset(stage_columns)
    outbox_indexes = {index["name"] for index in inspector.get_indexes("outbox_events")}
    assert {
        "ix_outbox_events_status_available",
        "ix_outbox_events_event_type_created",
    }.issubset(outbox_indexes)
    migration_engine.dispose()
