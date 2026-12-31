from sqlalchemy import func, select

from app.models import AnswerKey, Question
from app.security import check_answer_key
from tests.helpers import login_admin, register_student, seed_all


def _flatten_questions(chapter_json: dict) -> list[dict]:
    return [
        question
        for paragraph in chapter_json["paragraphs"]
        for block in paragraph["blocks"]
        for question in block["questions"]
    ]


def test_seed_structure_and_hashed_keys_are_not_exposed(client, db):
    seed_all(db)
    from fastapi.testclient import TestClient
    from app.main import app

    admin_client = TestClient(app)
    login_admin(admin_client)

    response = admin_client.get("/api/admin/chapters/1")
    assert response.status_code == 200
    chapter = response.json()
    assert len(chapter["paragraphs"]) == 2
    blocks = [block for paragraph in chapter["paragraphs"] for block in paragraph["blocks"]]
    assert len(blocks) == 6
    questions = _flatten_questions(chapter)
    regular = [q for q in questions if q["kind"] == "regular"]
    replacements = [q for q in questions if q["kind"] == "replacement"]
    assert len(regular) == 24
    assert len(replacements) == 12
    assert sum(1 for q in regular if q["exit_candidate"]) == 12
    assert all(r["replaces_question_id"] in {q["id"] for q in regular if q["exit_candidate"]} for r in replacements)
    assert all(len(q["options"]) == 4 and q["has_key"] is True for q in questions)

    raw = response.text.lower()
    assert "key_hash" not in raw
    assert "correct_index" not in raw
    assert "is_correct" not in raw

    keys = list(db.scalars(select(AnswerKey)).all())
    assert len(keys) == 36
    assert all(len(key.key_hash) == 64 and key.scheme == "hmac-sha256" for key in keys)
    for question in db.scalars(select(Question)).all():
        matches = [
            option.position
            for option in question.options
            if check_answer_key(question.answer_key.key_hash, question.id, option.position, option.text)
        ]
        assert len(matches) == 1
        assert question.prompt not in question.answer_key.key_hash

    student_client = TestClient(app)
    register_student(student_client, group="ПИ-21", number=4)
    public = student_client.get("/api/chapters/sky-colors")
    assert public.status_code == 200
    public_json = public.json()
    for paragraph in public_json["paragraphs"]:
        for block in paragraph["blocks"]:
            assert "questions" not in block
            assert "prompt" not in block
    assert "key_hash" not in public.text.lower()
    assert "prompt" not in public.text
    assert student_client.get("/api/admin/chapters/1").status_code == 403


def test_chapter_paragraph_block_question_crud_and_hash_update(client, db):
    seed_all(db)
    from tests.helpers import login_admin

    login_admin(client)

    created = client.post(
        "/api/admin/chapters",
        json={
            "slug": "test-chapter",
            "title": "Тестовая глава",
            "description": "Для проверки CRUD",
            "final_time_seconds": 300,
        },
    )
    assert created.status_code == 201, created.text
    chapter_id = created.json()["id"]
    assert created.json()["paragraphs"] == []

    duplicate = client.post(
        "/api/admin/chapters",
        json={"slug": "test-chapter", "title": "Дубль"},
    )
    assert duplicate.status_code == 409

    patched = client.patch(f"/api/admin/chapters/{chapter_id}", json={"title": "Новое имя"})
    assert patched.status_code == 200
    assert patched.json()["title"] == "Новое имя"

    put = client.put(
        f"/api/admin/chapters/{chapter_id}",
        json={
            "slug": "test-chapter",
            "title": "Полное обновление",
            "description": "Описание",
            "is_published": True,
            "final_time_seconds": 600,
        },
    )
    assert put.status_code == 200
    assert put.json()["final_time_seconds"] == 600

    paragraph = client.post(
        f"/api/admin/chapters/{chapter_id}/paragraphs",
        json={"title": "Первый параграф", "lead": "Вступление"},
    )
    assert paragraph.status_code == 201, paragraph.text
    paragraph_id = paragraph.json()["id"]
    assert paragraph.json()["num"] == 1

    block = client.post(
        f"/api/admin/paragraphs/{paragraph_id}/blocks",
        json={
            "title": "Абзац про свет",
            "text": "Текст абзаца для проверки добавления.",
            "kicker": "Основа",
            "complexity_bars": 2,
        },
    )
    assert block.status_code == 201, block.text
    block_id = block.json()["id"]
    assert block.json()["num"] == 1

    options = ["Вариант 1", "Вариант 2", "Вариант 3", "Вариант 4"]
    question = client.post(
        f"/api/admin/blocks/{block_id}/questions",
        json={
            "prompt": "Пробный вопрос?",
            "options": [{"text": text} for text in options],
            "correct_index": 0,
            "level": 1,
        },
    )
    assert question.status_code == 201, question.text
    question_id = question.json()["id"]
    assert question.json()["position"] == 1
    assert question.json()["has_key"] is True
    first_key = db.scalar(select(AnswerKey).where(AnswerKey.question_id == question_id))
    first_hash = first_key.key_hash

    updated = client.put(
        f"/api/admin/questions/{question_id}",
        json={
            "prompt": "Обновлённый вопрос?",
            "options": [{"text": text} for text in options],
            "correct_index": 2,
            "level": 2,
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["prompt"] == "Обновлённый вопрос?"
    db.expire_all()
    new_key = db.scalar(select(AnswerKey).where(AnswerKey.question_id == question_id))
    assert new_key.key_hash != first_hash

    # Добавим обычные вопросы до выходной позиции 2 и проверим запрет замены не для выходного вопроса.
    for position in range(2, 5):
        extra = client.post(
            f"/api/admin/blocks/{block_id}/questions",
            json={
                "prompt": f"Вопрос {position}?",
                "options": [{"text": text} for text in options],
                "correct_index": position % 4,
                "level": position,
            },
        )
        assert extra.status_code == 201, extra.text
    invalid_replacement = client.post(
        f"/api/admin/blocks/{block_id}/questions",
        json={
            "prompt": "Замена не для выходного вопроса",
            "options": [{"text": text} for text in options],
            "correct_index": 0,
            "level": 2,
            "kind": "replacement",
            "replaces_question_id": question_id,
        },
    )
    assert invalid_replacement.status_code == 400

    deleted_question = client.delete(f"/api/admin/questions/{question_id}")
    assert deleted_question.status_code == 204
    assert db.get(Question, question_id) is None
    assert client.delete(f"/api/admin/blocks/{block_id}").status_code == 204
    assert client.delete(f"/api/admin/paragraphs/{paragraph_id}").status_code == 204
    assert client.delete(f"/api/admin/chapters/{chapter_id}").status_code == 204
    assert client.get(f"/api/admin/chapters/{chapter_id}").status_code == 404


def test_admin_lists_are_paginated(client, db):
    from tests.helpers import login_admin

    seed_all(db)
    login_admin(client)
    all_items = client.get("/api/admin/chapters", params={"limit": 1, "offset": 0})
    assert all_items.status_code == 200
    assert all_items.json()["total"] == 1
    assert len(all_items.json()["items"]) == 1

    users = client.get("/api/admin/users", params={"limit": 1, "offset": 1})
    assert users.status_code == 200
    assert users.json()["total"] == 1
    assert users.json()["items"] == []
    assert db.scalar(select(func.count()).select_from(AnswerKey)) == 36
