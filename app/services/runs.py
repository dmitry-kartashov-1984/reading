"""Сборка состояния попытки главы для клиента."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ChapterRun, StageAttempt
from app.services.analytics import build_block_histories
from app.services.content import chapter_public_dto, get_chapter_full
from app.services.grading import (
    _iso,
    build_result_dto,
    get_latest_final_attempt,
)


def _latest_submitted_study(db: Session, run_id: int, paragraph_id: int) -> StageAttempt | None:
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


def build_run_state(db: Session, run: ChapterRun) -> dict:
    chapter = get_chapter_full(db, run.chapter_id)
    if chapter is None:
        return {"run": {"id": run.id, "status": run.status, "stage": run.stage}, "chapter": None, "paragraphs": []}

    chapter_dto = chapter_public_dto(chapter)
    histories = build_block_histories(db, run.id)

    paragraph_ids = [paragraph.id for paragraph in chapter.paragraphs]
    current_index = (
        paragraph_ids.index(run.current_paragraph_id)
        if run.current_paragraph_id in paragraph_ids
        else None
    )

    paragraphs = []
    for index, paragraph in enumerate(chapter.paragraphs):
        if run.stage == "study" and current_index is not None:
            if index < current_index:
                status = "done"
            elif index == current_index:
                status = "active"
            else:
                status = "pending"
        else:
            status = "done" if run.stage != "study" else "pending"

        blocks = []
        for block in paragraph.blocks:
            history = histories.get(block.id, [])
            last = history[-1] if history else None
            blocks.append(
                {
                    "id": block.id,
                    "num": block.num,
                    "kicker": block.kicker,
                    "complexity_bars": block.complexity_bars,
                    "title": block.title,
                    "text": block.text,
                    "regular_questions": sum(1 for q in block.questions if q.kind == "regular"),
                    "last_result": last,
                }
            )
        paragraphs.append(
            {
                "id": paragraph.id,
                "num": paragraph.num,
                "title": paragraph.title,
                "lead": paragraph.lead,
                "status": status,
                "blocks": blocks,
            }
        )

    last_attempt = None
    if run.stage == "study" and run.current_paragraph_id is not None:
        latest = _latest_submitted_study(db, run.id, run.current_paragraph_id)
        if latest is not None:
            last_attempt = build_result_dto(db, latest, run)

    final_attempt = get_latest_final_attempt(db, run)
    final_payload = None
    if final_attempt is not None:
        final_payload = {
            "attempt_id": final_attempt.id,
            "status": final_attempt.status,
            "timed_out": final_attempt.timed_out,
            "submitted_at": _iso(final_attempt.submitted_at),
        }

    return {
        "run": {
            "id": run.id,
            "user_id": run.user_id,
            "chapter_id": run.chapter_id,
            "status": run.status,
            "stage": run.stage,
            "current_paragraph_id": run.current_paragraph_id,
            "started_at": _iso(run.started_at),
            "completed_at": _iso(run.completed_at),
        },
        "chapter": {
            "id": chapter_dto["id"],
            "slug": chapter_dto["slug"],
            "title": chapter_dto["title"],
            "description": chapter_dto["description"],
            "final_time_seconds": chapter_dto["final_time_seconds"],
            "stats": chapter_dto["stats"],
        },
        "paragraphs": paragraphs,
        "last_attempt": last_attempt,
        "final_attempt": final_payload,
    }
