from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AttemptAnswer, Question, StageAttempt
from app.seed import seed_database
from app.security import check_answer_key

ADMIN_PASSWORD = "admin-test-pass-123"
STUDENT_PASSWORD = "student-pass-1"


def seed_all(db: Session) -> dict:
    return seed_database(db, admin_password=ADMIN_PASSWORD)


def login_admin(client: TestClient) -> dict:
    response = client.post(
        "/api/auth/login",
        json={"group_number": "ADMIN", "list_number": 1, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()


def login_student(client: TestClient, group: str = "ИУ7-21Б", number: int = 1, password: str = STUDENT_PASSWORD) -> dict:
    response = client.post(
        "/api/auth/login",
        json={"group_number": group, "list_number": number, "password": password},
    )
    assert response.status_code == 200, response.text
    return response.json()


def register_student(
    client: TestClient,
    group: str = "ИУ7-21Б",
    number: int = 1,
    password: str = STUDENT_PASSWORD,
) -> dict:
    response = client.post(
        "/api/auth/register",
        json={"group_number": group, "list_number": number, "password": password},
    )
    assert response.status_code == 201, response.text
    return response.json()


def correct_option_id(db: Session, question_id: int) -> int:
    question = db.get(Question, question_id)
    assert question is not None and question.answer_key is not None
    for option in question.options:
        if check_answer_key(question.answer_key.key_hash, question.id, option.position, option.text):
            return option.id
    raise AssertionError(f"Не найден верный вариант для вопроса {question_id}")


def wrong_option_id(db: Session, question_id: int) -> int:
    question = db.get(Question, question_id)
    assert question is not None
    correct = correct_option_id(db, question_id)
    return next(option.id for option in question.options if option.id != correct)


def attempt_questions(payload: dict) -> list[dict]:
    if payload["stage"] == "study":
        return [question for block in payload["blocks"] for question in block["questions"]]
    return list(payload["questions"])


def answers_for(payload: dict, db: Session, correct_questions: set[int] | None = None) -> list[dict]:
    """correct_questions: какие вопросы ответить верно; остальные — неверно."""

    correct_questions = correct_questions or set()
    result = []
    for question in attempt_questions(payload):
        if question["id"] in correct_questions:
            option_id = correct_option_id(db, question["id"])
        else:
            option_id = wrong_option_id(db, question["id"])
        result.append({"question_id": question["id"], "option_id": option_id})
    return result


def latest_study_attempt(db: Session, run_id: int, paragraph_id: int) -> StageAttempt | None:
    from sqlalchemy import select

    return db.scalar(
        select(StageAttempt)
        .where(
            StageAttempt.run_id == run_id,
            StageAttempt.stage == "study",
            StageAttempt.paragraph_id == paragraph_id,
            StageAttempt.status == "submitted",
        )
        .order_by(StageAttempt.attempt_no.desc())
        .limit(1)
    )


def start_run(client: TestClient, chapter_id: int = 1) -> dict:
    response = client.post(f"/api/chapters/{chapter_id}/runs")
    assert response.status_code in (200, 201), response.text
    return response.json()


def start_paragraph(client: TestClient, run_id: int, paragraph_id: int) -> dict:
    response = client.post(f"/api/runs/{run_id}/paragraphs/{paragraph_id}/attempts")
    assert response.status_code == 200, response.text
    return response.json()


def submit(client: TestClient, attempt_id: int, answers: list[dict]):
    return client.post(f"/api/attempts/{attempt_id}/submit", json={"answers": answers})


def answer_rows_count(db: Session) -> int:
    from sqlalchemy import func, select

    return int(db.scalar(select(func.count()).select_from(AttemptAnswer)) or 0)
