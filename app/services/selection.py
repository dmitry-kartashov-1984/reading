"""Адаптивный подбор 12 вопросов выходного теста.

Для каждого абзаца берутся два выходных вопроса (позиции 2 и 4).
Если последний ответ студента на исходный вопрос в этапах параграфов был
правильным, вопрос остаётся. Если неверным (или ответа не было) — он
заменяется ближайшим вопросом-заменой из того же абзаца и того же уровня.
Студенту не сообщается, был ли вопрос заменён.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.models import AttemptAnswer, Block, Chapter, Paragraph, Question, StageAttempt
from app.services.content import EXIT_POSITIONS, FINAL_QUESTIONS, get_chapter_full


@dataclass
class FinalSelection:
    base: Question
    question: Question
    replacement_used: bool
    block: Block
    paragraph: Paragraph


def select_final_questions(db: Session, run_id: int, chapter_id: int) -> list[FinalSelection]:
    chapter: Chapter | None = get_chapter_full(db, chapter_id)
    if chapter is None:
        raise DomainError("Глава не найдена", 404)

    selected: list[FinalSelection] = []
    for paragraph in chapter.paragraphs:
        for block in paragraph.blocks:
            regular_by_position = {
                question.position: question
                for question in block.questions
                if question.kind == "regular" and question.position in EXIT_POSITIONS
            }
            for position in EXIT_POSITIONS:
                base = regular_by_position.get(position)
                if base is None:
                    raise DomainError(
                        f"В абзаце «{block.title}» нет выходного вопроса на позиции {position}", 409
                    )

                last_answer = db.scalar(
                    select(AttemptAnswer)
                    .join(StageAttempt, AttemptAnswer.attempt_id == StageAttempt.id)
                    .where(
                        StageAttempt.run_id == run_id,
                        StageAttempt.stage == "study",
                        StageAttempt.status == "submitted",
                        AttemptAnswer.question_id == base.id,
                    )
                    .order_by(StageAttempt.attempt_no.desc(), AttemptAnswer.id.desc())
                    .limit(1)
                )

                if last_answer is not None and last_answer.is_correct:
                    chosen = base
                    replacement_used = False
                else:
                    replacement = next(
                        (
                            question
                            for question in block.questions
                            if question.kind == "replacement" and question.replaces_question_id == base.id
                        ),
                        None,
                    )
                    if replacement is None:
                        raise DomainError(
                            f"Для выходного вопроса «{base.prompt[:60]}…» не настроена замена", 409
                        )
                    chosen = replacement
                    replacement_used = True

                selected.append(
                    FinalSelection(
                        base=base,
                        question=chosen,
                        replacement_used=replacement_used,
                        block=block,
                        paragraph=paragraph,
                    )
                )

    if len(selected) != FINAL_QUESTIONS:
        raise DomainError(
            f"Для выходного теста требуется {FINAL_QUESTIONS} вопросов, собрано {len(selected)}", 409
        )
    return selected
