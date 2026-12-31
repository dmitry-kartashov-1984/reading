import os
import tempfile
from pathlib import Path

import pytest

_TMP_DIR = Path(tempfile.mkdtemp(prefix="spektr-tests-"))
os.environ["ENVIRONMENT"] = "test"
# В CI передаётся TEST_DATABASE_URL (PostgreSQL); локально по умолчанию — временная SQLite.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", f"sqlite:///{(_TMP_DIR / 'test.db').as_posix()}"
)
os.environ["ANSWER_KEY_PEPPER"] = "test-pepper-0123456789abcdef-0123456789"
os.environ["SEED_ADMIN_PASSWORD"] = "admin-test-pass-123"
os.environ["LOG_FILE"] = str(_TMP_DIR / "answers.log")
os.environ["COOKIE_SECURE"] = "false"
os.environ["CORS_ORIGINS"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.db_base import Base  # noqa: E402
from app.main import app  # noqa: E402
from app.services.cache import reset_cache  # noqa: E402
from app.services.metrics import reset_request_metrics  # noqa: E402


DROP_ORDER = [
    "outbox_events",
    "final_test_items",
    "block_results",
    "attempt_answers",
    "stage_attempts",
    "chapter_runs",
    "answer_keys",
    "options",
    "questions",
    "blocks",
    "paragraphs",
    "chapters",
    "user_sessions",
    "users",
]


@pytest.fixture(autouse=True)
def clean_database():
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            for table_name in DROP_ORDER:
                connection.exec_driver_sql(f'DROP TABLE IF EXISTS "{table_name}" CASCADE')
    else:
        raw = engine.raw_connection()
        try:
            cursor = raw.cursor()
            cursor.execute("PRAGMA foreign_keys=OFF")
            for table_name in DROP_ORDER:
                cursor.execute(f"DROP TABLE IF EXISTS {table_name}")
            cursor.execute("PRAGMA foreign_keys=ON")
            raw.commit()
        finally:
            raw.close()
    Base.metadata.create_all(bind=engine)
    reset_cache()
    reset_request_metrics()
    log_path = Path(get_settings().log_file)
    if log_path.exists():
        log_path.unlink()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
