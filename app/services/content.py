from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.errors import DomainError
from app.models import (
    AnswerKey,
    AttemptAnswer,
    Block,
    Chapter,
    FinalTestItem,
    Option,
    Paragraph,
    Question,
)
from app.schemas import QuestionCreate, QuestionUpdate, normalize_group
from app.security import hash_answer_key
from app.timeutils import utcnow

EXIT_POSITIONS = (2, 4)
REGULAR_QUESTIONS_PER_BLOCK = 4
FINAL_QUESTIONS = 12
FINAL_PASS_PERCENT = 75


def make_login(group_number: str, list_number: int) -> str:
    return f"{normalize_group(group_number)}-{list_number}"


def _chapter_options():
    return (
        selectinload(Chapter.paragraphs)
        .selectinload(Paragraph.blocks)
        .selectinload(Block.questions)
        .selectinload(Question.options),
        selectinload(Chapter.paragraphs)
        .selectinload(Paragraph.blocks)
        .selectinload(Block.questions)
        .selectinload(Question.answer_key),
    )


def get_chapter_full(db: Session, chapter_id: int) -> Chapter | None:
    stmt = select(Chapter).where(Chapter.id == chapter_id).options(*_chapter_options())
    return db.scalar(stmt)


def get_chapter_by_slug(db: Session, slug: str) -> Chapter | None:
    stmt = select(Chapter).where(Chapter.slug == slug).options(*_chapter_options())
    return db.scalar(stmt)


def list_chapters_full(
    db: Session, limit: int = 50, offset: int = 0, published_only: bool = False
) -> tuple[list[Chapter], int]:
    filters = [Chapter.is_published.is_(True)] if published_only else []
    total = db.scalar(select(func.count()).select_from(Chapter).where(*filters)) or 0
    stmt = (
        select(Chapter)
        .where(*filters)
        .options(*_chapter_options())
        .order_by(Chapter.id)
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt).all()), total


def admin_block_dto(block: Block) -> dict:
    return {
        "id": block.id,
        "paragraph_id": block.paragraph_id,
        "num": block.num,
        "kicker": block.kicker,
        "complexity_bars": block.complexity_bars,
        "title": block.title,
        "text": block.text,
        "questions": [admin_question_dto(question) for question in block.questions],
    }


def admin_paragraph_dto(paragraph: Paragraph) -> dict:
    return {
        "id": paragraph.id,
        "chapter_id": paragraph.chapter_id,
        "num": paragraph.num,
        "title": paragraph.title,
        "lead": paragraph.lead,
        "blocks": [admin_block_dto(block) for block in paragraph.blocks],
    }


def public_option_dto(option: Option) -> dict:
    return {"id": option.id, "text": option.text}


def admin_question_dto(question: Question) -> dict:
    return {
        "id": question.id,
        "block_id": question.block_id,
        "kind": question.kind,
        "position": question.position,
        "prompt": question.prompt,
        "level": question.level,
        "level_label": question.level_label,
        "replaces_question_id": question.replaces_question_id,
        "exit_candidate": question.kind == "regular" and question.position in EXIT_POSITIONS,
        "has_key": question.answer_key is not None,
        "key_scheme": question.answer_key.scheme if question.answer_key else None,
        "options": [
            {"id": option.id, "position": option.position, "text": option.text}
            for option in question.options
        ],
    }


def _regular_questions(block: Block) -> list[Question]:
    return [question for question in block.questions if question.kind == "regular"]


def chapter_public_dto(chapter: Chapter, include_admin: bool = False) -> dict:
    paragraphs = []
    stage_questions = 0
    block_count = 0
    for paragraph in chapter.paragraphs:
        blocks = []
        for block in paragraph.blocks:
            regular = _regular_questions(block)
            stage_questions += len(regular)
            block_count += 1
            block_dto = {
                "id": block.id,
                "num": block.num,
                "kicker": block.kicker,
                "complexity_bars": block.complexity_bars,
                "title": block.title,
                "text": block.text,
                "regular_questions": len(regular),
            }
            if include_admin:
                block_dto["questions"] = [admin_question_dto(question) for question in block.questions]
            blocks.append(block_dto)
        paragraphs.append(
            {
                "id": paragraph.id,
                "num": paragraph.num,
                "title": paragraph.title,
                "lead": paragraph.lead,
                "blocks": blocks,
            }
        )
    return {
        "id": chapter.id,
        "slug": chapter.slug,
        "title": chapter.title,
        "description": chapter.description,
        "is_published": chapter.is_published,
        "final_time_seconds": chapter.final_time_seconds,
        "stats": {
            "paragraphs": len(paragraphs),
            "blocks": block_count,
            "stage_questions": stage_questions,
            "final_questions": FINAL_QUESTIONS,
        },
        "paragraphs": paragraphs,
    }


def chapter_summary_dto(chapter: Chapter) -> dict:
    block_count = sum(len(paragraph.blocks) for paragraph in chapter.paragraphs)
    stage_questions = sum(
        len(_regular_questions(block)) for paragraph in chapter.paragraphs for block in paragraph.blocks
    )
    return {
        "id": chapter.id,
        "slug": chapter.slug,
        "title": chapter.title,
        "description": chapter.description,
        "is_published": chapter.is_published,
        "final_time_seconds": chapter.final_time_seconds,
        "stats": {
            "paragraphs": len(chapter.paragraphs),
            "blocks": block_count,
            "stage_questions": stage_questions,
            "final_questions": FINAL_QUESTIONS,
        },
    }


def create_question(db: Session, block: Block, payload: QuestionCreate) -> Question:
    max_position = db.scalar(
        select(func.max(Question.position)).where(Question.block_id == block.id)
    ) or 0

    if payload.kind == "regular":
        position = max_position + 1
        replaces_id = None
    else:
        base = db.get(Question, payload.replaces_question_id)
        if base is None or base.block_id != block.id:
            raise DomainError("Заменяемый вопрос должен принадлежать тому же абзацу", 400)
        if base.kind != "regular" or base.position not in EXIT_POSITIONS:
            raise DomainError("Замена допустима только для выходных вопросов (позиции 2 и 4)", 400)
        existing = db.scalar(select(Question.id).where(Question.replaces_question_id == base.id))
        if existing is not None:
            raise DomainError("Для этого вопроса уже существует замена", 409)
        position = max_position + 1
        replaces_id = base.id

    question = Question(
        block_id=block.id,
        kind=payload.kind,
        position=position,
        prompt=payload.prompt,
        level=payload.level,
        level_label=payload.resolved_level_label,
        replaces_question_id=replaces_id,
    )
    db.add(question)
    db.flush()

    for index, option_in in enumerate(payload.options, start=1):
        db.add(Option(question_id=question.id, position=index, text=option_in.text))
    db.flush()

    chosen = payload.options[payload.correct_index]
    db.add(
        AnswerKey(
            question_id=question.id,
            key_hash=hash_answer_key(question.id, payload.correct_index + 1, chosen.text),
            scheme="hmac-sha256",
        )
    )
    db.flush()
    return question


def update_question(db: Session, question: Question, payload: QuestionUpdate) -> Question:
    question.prompt = payload.prompt
    question.level = payload.level
    question.level_label = payload.resolved_level_label

    existing_by_position = {option.position: option for option in question.options}
    for index, option_in in enumerate(payload.options, start=1):
        option = existing_by_position.get(index)
        if option is None:
            db.add(Option(question_id=question.id, position=index, text=option_in.text))
        else:
            option.text = option_in.text
    db.flush()

    chosen = payload.options[payload.correct_index]
    new_hash = hash_answer_key(question.id, payload.correct_index + 1, chosen.text)
    if question.answer_key is None:
        db.add(AnswerKey(question_id=question.id, key_hash=new_hash, scheme="hmac-sha256"))
    else:
        question.answer_key.key_hash = new_hash
        question.answer_key.scheme = "hmac-sha256"
        question.answer_key.updated_at = utcnow()
    db.flush()
    return question


def delete_question(db: Session, question: Question) -> None:
    used_in_answers = db.scalar(
        select(func.count()).select_from(AttemptAnswer).where(AttemptAnswer.question_id == question.id)
    )
    if used_in_answers:
        raise DomainError("Вопрос уже используется в попытках — удаление запрещено", 409)

    used_in_final = db.scalar(
        select(func.count())
        .select_from(FinalTestItem)
        .where(or_(FinalTestItem.question_id == question.id, FinalTestItem.base_question_id == question.id))
    )
    if used_in_final:
        raise DomainError("Вопрос входит в выходной тест — удаление запрещено", 409)

    replacement = db.scalar(select(Question.id).where(Question.replaces_question_id == question.id))
    if replacement is not None:
        raise DomainError("Сначала удалите замену этого вопроса", 409)

    db.delete(question)
    db.flush()
