"""Идемпотентное заполнение БД демонстрационной главой и администратором.

Запуск:  python -m app.seed
Пароль администратора берётся из SEED_ADMIN_PASSWORD (см. .env.example).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import Block, Chapter, Paragraph, User
from app.schemas import OptionIn, QuestionCreate
from app.security import hash_password
from app.seed_data import SEED_CHAPTER
from app.services.content import create_question, make_login


def seed_database(db: Session, admin_password: str | None = None) -> dict:
    settings = get_settings()
    password = admin_password or settings.seed_admin_password
    if not password or len(password) < 8:
        raise RuntimeError("Задайте SEED_ADMIN_PASSWORD длиной не менее 8 символов")

    admin_login = make_login(settings.seed_admin_group, settings.seed_admin_list)
    admin = db.scalar(select(User).where(User.login == admin_login))
    created_admin = False
    if admin is None:
        admin = User(
            group_number=settings.seed_admin_group,
            list_number=settings.seed_admin_list,
            login=admin_login,
            password_hash=hash_password(password),
            role="admin",
            is_active=True,
        )
        db.add(admin)
        created_admin = True
        db.flush()

    existing = db.scalar(select(Chapter).where(Chapter.slug == SEED_CHAPTER["slug"]))
    if existing is not None:
        db.commit()
        return {
            "chapter_created": False,
            "chapter_id": existing.id,
            "admin_created": created_admin,
            "admin_login": admin_login,
        }

    chapter = Chapter(
        slug=SEED_CHAPTER["slug"],
        title=SEED_CHAPTER["title"],
        description=SEED_CHAPTER["description"],
        is_published=True,
        final_time_seconds=SEED_CHAPTER["final_time_seconds"],
    )
    db.add(chapter)
    db.flush()

    question_count = 0
    for paragraph_data in SEED_CHAPTER["paragraphs"]:
        paragraph = Paragraph(
            chapter_id=chapter.id,
            num=paragraph_data["num"],
            title=paragraph_data["title"],
            lead=paragraph_data["lead"],
        )
        db.add(paragraph)
        db.flush()
        for block_data in paragraph_data["blocks"]:
            block = Block(
                paragraph_id=paragraph.id,
                num=block_data["num"],
                kicker=block_data["kicker"],
                complexity_bars=block_data["complexity_bars"],
                title=block_data["title"],
                text=block_data["text"],
            )
            db.add(block)
            db.flush()

            regular_ids: dict[int, int] = {}
            regular_position = 0
            # Сначала обычные вопросы, затем замены: замене нужен id исходного вопроса.
            ordered = sorted(
                block_data["questions"], key=lambda item: 0 if item["kind"] == "regular" else 1
            )
            for item in ordered:
                options = [OptionIn(text=text) for text in item["options"]]
                if item["kind"] == "regular":
                    payload = QuestionCreate(
                        prompt=item["prompt"],
                        options=options,
                        correct_index=item["correct_index"],
                        level=item["level"],
                        level_label=item["level_label"],
                        kind="regular",
                    )
                    question = create_question(db, block, payload)
                    regular_position += 1
                    regular_ids[regular_position] = question.id
                else:
                    base_id = regular_ids.get(item["replaces_position"])
                    if base_id is None:
                        raise RuntimeError("Для замены не найден исходный вопрос")
                    payload = QuestionCreate(
                        prompt=item["prompt"],
                        options=options,
                        correct_index=item["correct_index"],
                        level=item["level"],
                        level_label=item["level_label"],
                        kind="replacement",
                        replaces_question_id=base_id,
                    )
                    create_question(db, block, payload)
                question_count += 1

    db.commit()
    return {
        "chapter_created": True,
        "chapter_id": chapter.id,
        "admin_created": created_admin,
        "admin_login": admin_login,
        "questions": question_count,
    }


def main() -> None:
    with SessionLocal() as db:
        result = seed_database(db)
    print("Seed завершён:", result)


if __name__ == "__main__":
    main()
