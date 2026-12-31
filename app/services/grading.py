"""Модуль прохождения теста: попытки, оценивание по захешированным ключам,
повторы, сдача, выходной тест с таймером и адаптивной выборкой."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.errors import DomainError
from app.models import (
    AttemptAnswer,
    Block,
    BlockResult,
    Chapter,
    ChapterRun,
    FinalTestItem,
    Option,
    Paragraph,
    Question,
    StageAttempt,
    User,
)
from app.security import check_answer_key
from app.services.content import (
    FINAL_PASS_PERCENT,
    get_chapter_full,
)
from app.services.outbox import enqueue_event, process_pending_events
from app.services.selection import select_final_questions
from app.timeutils import as_utc, seconds_left, utcnow

PASS_CORRECT = 3


def _enqueue_audit_entries(db: Session, log_entries: list[dict]) -> None:
    """Записать журнал ответов в outbox в той же транзакции, что и результат."""

    if not log_entries:
        return
    event_id = uuid4().hex
    for entry in log_entries:
        entry["event_id"] = event_id
    enqueue_event(
        db,
        "audit.entries",
        {"event_id": event_id, "entries": log_entries},
        event_id=event_id,
    )


def _dispatch_outbox_if_inline(db: Session) -> None:
    if get_settings().outbox_inline:
        process_pending_events(db)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return as_utc(value).isoformat()


def _is_correct(question: Question, option: Option | None) -> bool:
    if option is None:
        return False
    key = question.answer_key
    if key is None:
        raise DomainError("Для вопроса не настроен ключ ответа", 409)
    return check_answer_key(key.key_hash, question.id, option.position, option.text)


def _ordered_options(question: Question, attempt_id: int) -> list[Option]:
    options = list(question.options)
    rng = random.Random(f"{attempt_id}:{question.id}")
    rng.shuffle(options)
    return options


def _block_attempt_no_before(db: Session, run_id: int, block_id: int, before_attempt_no: int) -> int:
    count = db.scalar(
        select(func.count())
        .select_from(BlockResult)
        .join(StageAttempt, BlockResult.attempt_id == StageAttempt.id)
        .where(
            StageAttempt.run_id == run_id,
            StageAttempt.status == "submitted",
            StageAttempt.attempt_no < before_attempt_no,
            BlockResult.block_id == block_id,
        )
    )
    return int(count or 0)


def _load_final_items(db: Session, attempt_id: int) -> list[FinalTestItem]:
    stmt = (
        select(FinalTestItem)
        .where(FinalTestItem.attempt_id == attempt_id)
        .order_by(FinalTestItem.position)
        .options(
            selectinload(FinalTestItem.question).selectinload(Question.options),
            selectinload(FinalTestItem.question).selectinload(Question.answer_key),
        )
    )
    return list(db.scalars(stmt).all())


# ---------------------------------------------------------------------------
# DTO попытки и результата
# ---------------------------------------------------------------------------
def build_attempt_payload(db: Session, attempt: StageAttempt, run: ChapterRun) -> dict:
    """Вопросы и варианты для прохождения. Ключи и правильные ответы не возвращаются."""

    payload: dict = {
        "id": attempt.id,
        "run_id": attempt.run_id,
        "stage": attempt.stage,
        "status": attempt.status,
        "paragraph_id": attempt.paragraph_id,
        "attempt_no": attempt.attempt_no,
        "started_at": _iso(attempt.started_at),
        "deadline_at": _iso(attempt.deadline_at),
        "remaining_seconds": seconds_left(attempt.deadline_at) if attempt.stage == "final" else None,
    }

    if attempt.stage == "study":
        blocks = list(
            db.scalars(
                select(Block)
                .where(Block.id.in_(attempt.block_ids))
                .options(
                    selectinload(Block.questions).selectinload(Question.options),
                )
            ).all()
        )
        blocks_by_id = {block.id: block for block in blocks}
        result_blocks = []
        for block_id in attempt.block_ids:
            block = blocks_by_id.get(block_id)
            if block is None:
                continue
            questions = []
            for question in sorted(block.questions, key=lambda item: item.position):
                if question.kind != "regular":
                    continue
                questions.append(
                    {
                        "id": question.id,
                        "prompt": question.prompt,
                        "level": question.level,
                        "level_label": question.level_label,
                        "options": [
                            {"id": option.id, "text": option.text}
                            for option in _ordered_options(question, attempt.id)
                        ],
                    }
                )
            result_blocks.append(
                {
                    "id": block.id,
                    "paragraph_id": block.paragraph_id,
                    "num": block.num,
                    "title": block.title,
                    "kicker": block.kicker,
                    "attempt_no": _block_attempt_no_before(db, run.id, block.id, attempt.attempt_no) + 1,
                    "questions": questions,
                }
            )
        payload["blocks"] = result_blocks
        payload["draft"] = {}
    else:
        items = _load_final_items(db, attempt.id)
        questions = []
        for item in items:
            question = item.question
            questions.append(
                {
                    "number": item.position,
                    "id": question.id,
                    "prompt": question.prompt,
                    "level": question.level,
                    "level_label": question.level_label,
                    "options": [
                        {"id": option.id, "text": option.text}
                        for option in _ordered_options(question, attempt.id)
                    ],
                }
            )
        payload["questions"] = questions
        payload["draft"] = {str(key): value for key, value in (attempt.draft_answers or {}).items()}
        payload["total_questions"] = len(questions)
    return payload


def build_result_dto(db: Session, attempt: StageAttempt, run: ChapterRun) -> dict:
    rows = db.execute(
        select(BlockResult, Block, Paragraph)
        .join(Block, Block.id == BlockResult.block_id)
        .join(Paragraph, Paragraph.id == Block.paragraph_id)
        .where(BlockResult.attempt_id == attempt.id)
        .order_by(Paragraph.num, Block.num)
    ).all()

    blocks = []
    failed_block_ids: list[int] = []
    for block_result, block, paragraph in rows:
        pct = block_result.correct_count / block_result.total_count if block_result.total_count else 0.0
        block_attempt_no = (
            _block_attempt_no_before(db, run.id, block.id, attempt.attempt_no) + 1
        )
        block_item = {
            "block_id": block.id,
            "paragraph_id": paragraph.id,
            "paragraph_num": paragraph.num,
            "block_num": block.num,
            "num": block.num,
            "title": block.title,
            "kicker": block.kicker,
            "correct": block_result.correct_count,
            "total": block_result.total_count,
            "pct": pct,
            "percent": round(pct * 100),
            "passed": block_result.passed,
            "attempt_no": block_attempt_no,
        }
        blocks.append(block_item)
        if attempt.stage == "study" and not block_result.passed:
            failed_block_ids.append(block.id)

    total_questions = attempt.total_questions or 0
    total_correct = attempt.total_correct or 0
    percent = round((total_correct / total_questions) * 100) if total_questions else 0
    if attempt.stage == "study":
        passed = len(failed_block_ids) == 0 and bool(blocks)
    else:
        passed = percent >= FINAL_PASS_PERCENT

    return {
        "id": attempt.id,
        "run_id": attempt.run_id,
        "stage": attempt.stage,
        "status": attempt.status,
        "paragraph_id": attempt.paragraph_id,
        "attempt_no": attempt.attempt_no,
        "timed_out": attempt.timed_out,
        "started_at": _iso(attempt.started_at),
        "submitted_at": _iso(attempt.submitted_at),
        "deadline_at": _iso(attempt.deadline_at),
        "remaining_seconds": 0 if attempt.status == "submitted" else seconds_left(attempt.deadline_at),
        "total_correct": total_correct,
        "total_questions": total_questions,
        "percent": percent,
        "passed": passed,
        "blocks": blocks,
        "failed_block_ids": failed_block_ids,
    }


# ---------------------------------------------------------------------------
# Запуск и продвижение по главе
# ---------------------------------------------------------------------------
def create_or_resume_run(db: Session, user: User, chapter: Chapter) -> tuple[ChapterRun, bool]:
    if not chapter.is_published and user.role != "admin":
        raise DomainError("Глава не найдена", 404)

    existing = db.scalar(
        select(ChapterRun).where(
            ChapterRun.user_id == user.id,
            ChapterRun.chapter_id == chapter.id,
            ChapterRun.status == "in_progress",
        )
    )
    if existing is not None:
        return existing, False

    first_paragraph = db.scalar(
        select(Paragraph).where(Paragraph.chapter_id == chapter.id).order_by(Paragraph.num).limit(1)
    )
    if first_paragraph is None:
        raise DomainError("В главе пока нет параграфов", 409)

    run = ChapterRun(
        user_id=user.id,
        chapter_id=chapter.id,
        status="in_progress",
        stage="study",
        current_paragraph_id=first_paragraph.id,
    )
    db.add(run)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(ChapterRun).where(
                ChapterRun.user_id == user.id,
                ChapterRun.chapter_id == chapter.id,
                ChapterRun.status == "in_progress",
            )
        )
        if existing is None:
            raise DomainError("Не удалось создать попытку главы", 409) from None
        return existing, False
    db.refresh(run)
    return run, True


def start_paragraph_attempt(db: Session, run: ChapterRun, paragraph: Paragraph) -> StageAttempt:
    if run.status != "in_progress" or run.stage != "study":
        raise DomainError("Сейчас нельзя начать тест параграфа", 409)
    if run.current_paragraph_id != paragraph.id:
        raise DomainError("Этот параграф сейчас не активен", 409)

    latest_any = db.scalar(
        select(StageAttempt)
        .where(
            StageAttempt.run_id == run.id,
            StageAttempt.stage == "study",
            StageAttempt.paragraph_id == paragraph.id,
        )
        .order_by(StageAttempt.attempt_no.desc())
        .limit(1)
    )
    if latest_any is not None and latest_any.status == "in_progress":
        return latest_any

    blocks = list(
        db.scalars(
            select(Block).where(Block.paragraph_id == paragraph.id).order_by(Block.num)
        ).all()
    )
    if not blocks:
        raise DomainError("В параграфе нет абзацев", 409)

    latest_submitted = latest_any if latest_any is not None and latest_any.status == "submitted" else None
    if latest_submitted is not None:
        failed = set(
            db.scalars(
                select(BlockResult.block_id).where(
                    BlockResult.attempt_id == latest_submitted.id,
                    BlockResult.passed.is_(False),
                )
            ).all()
        )
        if not failed:
            raise DomainError("Параграф уже пройден — перейдите к следующему этапу", 409)
        queue = [block.id for block in blocks if block.id in failed]
    else:
        queue = [block.id for block in blocks]
    if not queue:
        raise DomainError("Нет абзацев для повторной попытки", 409)

    next_no = (db.scalar(select(func.max(StageAttempt.attempt_no)).where(StageAttempt.run_id == run.id)) or 0) + 1
    attempt = StageAttempt(
        run_id=run.id,
        stage="study",
        paragraph_id=paragraph.id,
        attempt_no=next_no,
        status="in_progress",
        block_ids=queue,
        draft_answers={},
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt


def _latest_submitted_for_paragraph(
    db: Session, run: ChapterRun, paragraph_id: int
) -> StageAttempt | None:
    return db.scalar(
        select(StageAttempt)
        .where(
            StageAttempt.run_id == run.id,
            StageAttempt.stage == "study",
            StageAttempt.paragraph_id == paragraph_id,
            StageAttempt.status == "submitted",
        )
        .order_by(StageAttempt.attempt_no.desc())
        .limit(1)
    )


def _failed_block_ids(db: Session, attempt_id: int) -> list[int]:
    return list(
        db.scalars(
            select(BlockResult.block_id).where(
                BlockResult.attempt_id == attempt_id, BlockResult.passed.is_(False)
            )
        ).all()
    )


def _move_to_next_paragraph_or_final(db: Session, run: ChapterRun) -> None:
    paragraphs = list(
        db.scalars(
            select(Paragraph).where(Paragraph.chapter_id == run.chapter_id).order_by(Paragraph.num)
        ).all()
    )
    current_index = next(
        (index for index, paragraph in enumerate(paragraphs) if paragraph.id == run.current_paragraph_id),
        None,
    )
    if current_index is None:
        raise DomainError("Текущий параграф не найден", 409)
    if current_index + 1 < len(paragraphs):
        run.current_paragraph_id = paragraphs[current_index + 1].id
    else:
        run.stage = "final_ready"
        run.current_paragraph_id = None


def advance_run(db: Session, run: ChapterRun) -> ChapterRun:
    if run.status != "in_progress" or run.stage != "study" or run.current_paragraph_id is None:
        raise DomainError("Сейчас нельзя перейти к следующему этапу", 409)
    latest = _latest_submitted_for_paragraph(db, run, run.current_paragraph_id)
    if latest is None:
        raise DomainError("Сначала пройдите тест параграфа", 409)
    if _failed_block_ids(db, latest.id):
        raise DomainError("Есть абзацы ниже порога — повторите их или сдайтесь", 409)
    _move_to_next_paragraph_or_final(db, run)
    db.commit()
    db.refresh(run)
    return run


def surrender_run(db: Session, run: ChapterRun) -> ChapterRun:
    if run.status != "in_progress" or run.stage != "study" or run.current_paragraph_id is None:
        raise DomainError("Сейчас нельзя сдаться и перейти дальше", 409)
    latest = _latest_submitted_for_paragraph(db, run, run.current_paragraph_id)
    if latest is None:
        raise DomainError("Сначала пройдите тест параграфа", 409)
    if not _failed_block_ids(db, latest.id):
        raise DomainError("Параграф уже пройден — переходите к следующему этапу", 409)
    _move_to_next_paragraph_or_final(db, run)
    db.commit()
    db.refresh(run)
    return run


# ---------------------------------------------------------------------------
# Выходной тест
# ---------------------------------------------------------------------------
def finalize_final_attempt(
    db: Session,
    attempt: StageAttempt,
    *,
    timed_out: bool,
    now: datetime | None = None,
) -> dict:
    if attempt.status == "submitted":
        run = db.get(ChapterRun, attempt.run_id)
        if run is None:
            raise DomainError("Попытка главы не найдена", 404)
        return build_result_dto(db, attempt, run)

    current_time = now or utcnow()
    run = db.get(ChapterRun, attempt.run_id)
    if run is None:
        raise DomainError("Попытка главы не найдена", 404)
    user = db.get(User, run.user_id)

    items = _load_final_items(db, attempt.id)
    draft = {str(key): value for key, value in (attempt.draft_answers or {}).items()}
    log_entries: list[dict] = []
    aggregates: dict[int, dict[str, int]] = {}
    total_correct = 0

    for item in items:
        question = item.question
        raw_option = draft.get(str(question.id))
        option: Option | None = None
        if raw_option is not None:
            try:
                wanted_id = int(raw_option)
            except (TypeError, ValueError):
                wanted_id = -1
            option = next((candidate for candidate in question.options if candidate.id == wanted_id), None)
        correct = _is_correct(question, option)

        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                user_id=run.user_id,
                question_id=question.id,
                block_id=question.block_id,
                selected_option_id=option.id if option is not None else None,
                selected_answer_text=option.text if option is not None else None,
                question_prompt=question.prompt,
                is_correct=correct,
                answered_at=current_time,
            )
        )
        aggregate = aggregates.setdefault(question.block_id, {"correct": 0, "total": 0})
        aggregate["total"] += 1
        if correct:
            aggregate["correct"] += 1
            total_correct += 1

        log_entries.append(
            {
                "ts": current_time.isoformat(),
                "user_id": run.user_id,
                "username": user.login if user else str(run.user_id),
                "run_id": run.id,
                "attempt_id": attempt.id,
                "stage": "final",
                "question_id": question.id,
                "question": question.prompt,
                "answer": option.text if option is not None else None,
                "answered": option is not None,
                "correct": correct,
            }
        )

    for block_id in attempt.block_ids:
        aggregate = aggregates.get(block_id)
        if not aggregate or aggregate["total"] == 0:
            continue
        db.add(
            BlockResult(
                attempt_id=attempt.id,
                block_id=block_id,
                correct_count=aggregate["correct"],
                total_count=aggregate["total"],
                passed=aggregate["correct"] == aggregate["total"],
            )
        )

    attempt.status = "submitted"
    attempt.timed_out = bool(timed_out)
    attempt.submitted_at = current_time
    attempt.total_correct = total_correct
    attempt.total_questions = len(items)
    attempt.draft_answers = draft

    run.status = "completed"
    run.stage = "completed"
    run.current_paragraph_id = None
    run.completed_at = current_time

    _enqueue_audit_entries(db, log_entries)
    db.commit()
    _dispatch_outbox_if_inline(db)
    db.refresh(attempt)
    db.refresh(run)
    return build_result_dto(db, attempt, run)


def _expire_final_attempt_if_needed(db: Session, run: ChapterRun) -> tuple[StageAttempt | None, dict | None]:
    attempt = db.scalar(
        select(StageAttempt)
        .where(
            StageAttempt.run_id == run.id,
            StageAttempt.stage == "final",
            StageAttempt.status == "in_progress",
        )
        .order_by(StageAttempt.attempt_no.desc())
        .limit(1)
    )
    if attempt is None:
        return None, None
    if attempt.deadline_at is not None and utcnow() >= as_utc(attempt.deadline_at):
        result = finalize_final_attempt(db, attempt, timed_out=True)
        return attempt, result
    return attempt, None


def expire_overdue_final(db: Session, run: ChapterRun) -> StageAttempt | None:
    """Если выходной тест просрочен, завершает его по сохранённому черновику."""

    attempt = db.scalar(
        select(StageAttempt)
        .where(
            StageAttempt.run_id == run.id,
            StageAttempt.stage == "final",
            StageAttempt.status == "in_progress",
        )
        .order_by(StageAttempt.attempt_no.desc())
        .limit(1)
    )
    if attempt is None:
        return None
    if attempt.deadline_at is not None and utcnow() >= as_utc(attempt.deadline_at):
        finalize_final_attempt(db, attempt, timed_out=True)
        db.refresh(attempt)
        return attempt
    return None


def start_final_attempt(db: Session, run: ChapterRun) -> dict:
    if run.status != "in_progress" or run.stage not in ("final_ready", "final_in_progress"):
        raise DomainError("Сейчас нельзя начать выходной тест", 409)

    existing = db.scalar(
        select(StageAttempt)
        .where(StageAttempt.run_id == run.id, StageAttempt.stage == "final")
        .order_by(StageAttempt.attempt_no.desc())
        .limit(1)
    )
    if existing is not None:
        if existing.status == "submitted":
            raise DomainError("Выходной тест уже завершён", 409)
        if existing.deadline_at is not None and utcnow() >= as_utc(existing.deadline_at):
            return finalize_final_attempt(db, existing, timed_out=True)
        return build_attempt_payload(db, existing, run)

    selected = select_final_questions(db, run.id, run.chapter_id)
    chapter = get_chapter_full(db, run.chapter_id)
    if chapter is None:
        raise DomainError("Глава не найдена", 404)

    next_no = (db.scalar(select(func.max(StageAttempt.attempt_no)).where(StageAttempt.run_id == run.id)) or 0) + 1
    now = utcnow()
    block_ids: list[int] = []
    for item in selected:
        if item.block.id not in block_ids:
            block_ids.append(item.block.id)

    attempt = StageAttempt(
        run_id=run.id,
        stage="final",
        paragraph_id=None,
        attempt_no=next_no,
        status="in_progress",
        block_ids=block_ids,
        draft_answers={},
        deadline_at=now + timedelta(seconds=chapter.final_time_seconds),
    )
    db.add(attempt)
    db.flush()
    for position, item in enumerate(selected, start=1):
        db.add(
            FinalTestItem(
                attempt_id=attempt.id,
                position=position,
                question_id=item.question.id,
                base_question_id=item.base.id,
                replacement_used=item.replacement_used,
            )
        )
    run.stage = "final_in_progress"
    run.current_paragraph_id = None
    db.commit()
    db.refresh(attempt)
    db.refresh(run)
    return build_attempt_payload(db, attempt, run)


# ---------------------------------------------------------------------------
# Отправка ответов и черновик выходного теста
# ---------------------------------------------------------------------------
def _submit_study(
    db: Session, attempt: StageAttempt, run: ChapterRun, answers: list
) -> dict:
    blocks = list(
        db.scalars(
            select(Block)
            .where(Block.id.in_(attempt.block_ids))
            .options(
                selectinload(Block.questions).selectinload(Question.options),
                selectinload(Block.questions).selectinload(Question.answer_key),
            )
        ).all()
    )
    blocks_by_id = {block.id: block for block in blocks}

    expected: list[tuple[Block, Question, dict[int, Option]]] = []
    for block_id in attempt.block_ids:
        block = blocks_by_id.get(block_id)
        if block is None:
            continue
        for question in sorted(block.questions, key=lambda item: item.position):
            if question.kind != "regular":
                continue
            expected.append((block, question, {option.id: option for option in question.options}))

    expected_by_id = {question.id: (block, question, options) for block, question, options in expected}

    chosen: dict[int, Option] = {}
    for answer in answers:
        if answer.question_id in chosen:
            raise DomainError("В ответах повторяется один и тот же вопрос", 400)
        target = expected_by_id.get(answer.question_id)
        if target is None:
            raise DomainError("Вопрос не относится к этой попытке", 400)
        _, _, options = target
        option = options.get(answer.option_id)
        if option is None:
            raise DomainError("Вариант ответа не относится к вопросу", 400)
        chosen[answer.question_id] = option

    missing = [question.id for _, question, _ in expected if question.id not in chosen]
    if missing:
        raise DomainError(f"Ответьте на все вопросы перед отправкой (не отвечено: {len(missing)})", 400)

    now = utcnow()
    user = db.get(User, run.user_id)
    log_entries: list[dict] = []
    aggregate: dict[int, dict[str, int]] = {}
    total_correct = 0

    for block, question, _options in expected:
        option = chosen[question.id]
        correct = _is_correct(question, option)
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                user_id=run.user_id,
                question_id=question.id,
                block_id=block.id,
                selected_option_id=option.id,
                selected_answer_text=option.text,
                question_prompt=question.prompt,
                is_correct=correct,
                answered_at=now,
            )
        )
        bucket = aggregate.setdefault(block.id, {"correct": 0, "total": 0})
        bucket["total"] += 1
        if correct:
            bucket["correct"] += 1
            total_correct += 1
        log_entries.append(
            {
                "ts": now.isoformat(),
                "user_id": run.user_id,
                "username": user.login if user else str(run.user_id),
                "run_id": run.id,
                "attempt_id": attempt.id,
                "stage": "study",
                "question_id": question.id,
                "question": question.prompt,
                "answer": option.text,
                "answered": True,
                "correct": correct,
            }
        )

    for block_id in attempt.block_ids:
        bucket = aggregate.get(block_id)
        if bucket is None or bucket["total"] == 0:
            continue
        db.add(
            BlockResult(
                attempt_id=attempt.id,
                block_id=block_id,
                correct_count=bucket["correct"],
                total_count=bucket["total"],
                passed=bucket["correct"] >= PASS_CORRECT,
            )
        )

    attempt.status = "submitted"
    attempt.submitted_at = now
    attempt.total_correct = total_correct
    attempt.total_questions = len(expected)
    attempt.draft_answers = {str(key): value.id for key, value in chosen.items()}

    _enqueue_audit_entries(db, log_entries)
    db.commit()
    _dispatch_outbox_if_inline(db)
    db.refresh(attempt)
    return build_result_dto(db, attempt, run)


def _submit_final(
    db: Session, attempt: StageAttempt, run: ChapterRun, answers: list
) -> dict:
    now = utcnow()
    if attempt.deadline_at is not None and now >= as_utc(attempt.deadline_at):
        return finalize_final_attempt(db, attempt, timed_out=True, now=now)

    items = _load_final_items(db, attempt.id)
    question_options = {
        item.question.id: {option.id: option for option in item.question.options} for item in items
    }
    draft = {str(key): value for key, value in (attempt.draft_answers or {}).items()}
    for answer in answers:
        options = question_options.get(answer.question_id)
        if options is None:
            raise DomainError("Вопрос не относится к выходному тесту", 400)
        option = options.get(answer.option_id)
        if option is None:
            raise DomainError("Вариант ответа не относится к вопросу", 400)
        draft[str(answer.question_id)] = option.id
    attempt.draft_answers = draft
    return finalize_final_attempt(db, attempt, timed_out=False, now=now)


def submit_attempt(db: Session, attempt: StageAttempt, answers: list) -> dict:
    run = db.get(ChapterRun, attempt.run_id)
    if run is None:
        raise DomainError("Попытка главы не найдена", 404)
    if run.status != "in_progress":
        raise DomainError("Глава уже завершена", 409)
    if attempt.status != "in_progress":
        raise DomainError("Попытка уже завершена", 409)
    if attempt.stage == "final":
        if run.stage != "final_in_progress":
            raise DomainError("Выходной тест сейчас не активен", 409)
        return _submit_final(db, attempt, run, answers)
    return _submit_study(db, attempt, run, answers)


def save_draft(
    db: Session, attempt: StageAttempt, question_id: int, option_id: int | None
) -> dict:
    run = db.get(ChapterRun, attempt.run_id)
    if run is None:
        raise DomainError("Попытка главы не найдена", 404)
    if attempt.stage != "final" or attempt.status != "in_progress" or run.stage != "final_in_progress":
        raise DomainError("Черновик доступен только для активного выходного теста", 409)

    now = utcnow()
    if attempt.deadline_at is not None and now >= as_utc(attempt.deadline_at):
        result = finalize_final_attempt(db, attempt, timed_out=True, now=now)
        return {"expired": True, "attempt": result}

    items = _load_final_items(db, attempt.id)
    question = next((item.question for item in items if item.question.id == question_id), None)
    if question is None:
        raise DomainError("Вопрос не относится к выходному тесту", 400)

    draft = {str(key): value for key, value in (attempt.draft_answers or {}).items()}
    if option_id is None:
        draft.pop(str(question_id), None)
    else:
        option = next((candidate for candidate in question.options if candidate.id == option_id), None)
        if option is None:
            raise DomainError("Вариант ответа не относится к вопросу", 400)
        draft[str(question_id)] = option.id

    attempt.draft_answers = draft
    db.commit()
    return {
        "expired": False,
        "saved": True,
        "answered_count": len(draft),
        "remaining_seconds": seconds_left(attempt.deadline_at, now),
    }


def get_attempt_view(db: Session, attempt: StageAttempt) -> dict:
    run = db.get(ChapterRun, attempt.run_id)
    if run is None:
        raise DomainError("Попытка главы не найдена", 404)
    if attempt.status == "in_progress" and attempt.stage == "final" and attempt.deadline_at is not None:
        if utcnow() >= as_utc(attempt.deadline_at):
            return finalize_final_attempt(db, attempt, timed_out=True)
    if attempt.status == "in_progress":
        return build_attempt_payload(db, attempt, run)
    return build_result_dto(db, attempt, run)


def get_latest_final_attempt(db: Session, run: ChapterRun) -> StageAttempt | None:
    return db.scalar(
        select(StageAttempt)
        .where(StageAttempt.run_id == run.id, StageAttempt.stage == "final")
        .order_by(StageAttempt.attempt_no.desc())
        .limit(1)
    )
