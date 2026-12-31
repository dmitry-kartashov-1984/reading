from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from app.deps import CurrentUser, DbSession
from app.models import ChapterRun, Paragraph, StageAttempt
from app.schemas import DraftAnswerRequest, SubmitAttemptRequest
from app.services.analytics import build_results_report, summarize_runs
from app.services.content import get_chapter_full
from app.services.grading import (
    advance_run,
    build_attempt_payload,
    expire_overdue_final,
    get_attempt_view,
    save_draft,
    start_final_attempt,
    start_paragraph_attempt,
    submit_attempt,
    surrender_run,
)
from app.services.runs import build_run_state

router = APIRouter(tags=["testing"])


def _owned_run(db: DbSession, run_id: int, user) -> ChapterRun:
    run = db.get(ChapterRun, run_id)
    if run is None or run.user_id != user.id:
        raise HTTPException(status_code=404, detail="Попытка главы не найдена")
    return run


def _owned_attempt(db: DbSession, attempt_id: int, user) -> tuple[StageAttempt, ChapterRun]:
    attempt = db.get(StageAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Попытка не найдена")
    run = db.get(ChapterRun, attempt.run_id)
    if run is None or run.user_id != user.id:
        raise HTTPException(status_code=404, detail="Попытка не найдена")
    return attempt, run


@router.get("/api/runs/{run_id}")
def get_run(run_id: int, db: DbSession, current: CurrentUser) -> dict:
    run = _owned_run(db, run_id, current)
    expire_overdue_final(db, run)
    db.refresh(run)
    return build_run_state(db, run)


@router.post("/api/runs/{run_id}/paragraphs/{paragraph_id}/attempts")
def create_paragraph_attempt(
    run_id: int, paragraph_id: int, db: DbSession, current: CurrentUser
) -> dict:
    run = _owned_run(db, run_id, current)
    paragraph = db.get(Paragraph, paragraph_id)
    if paragraph is None or paragraph.chapter_id != run.chapter_id:
        raise HTTPException(status_code=404, detail="Параграф не найден")
    attempt = start_paragraph_attempt(db, run, paragraph)
    return build_attempt_payload(db, attempt, run)


@router.get("/api/attempts/{attempt_id}")
def get_attempt(attempt_id: int, db: DbSession, current: CurrentUser) -> dict:
    attempt, _run = _owned_attempt(db, attempt_id, current)
    return get_attempt_view(db, attempt)


@router.post("/api/attempts/{attempt_id}/submit")
def submit_attempt_endpoint(
    attempt_id: int, payload: SubmitAttemptRequest, db: DbSession, current: CurrentUser
) -> dict:
    attempt, _run = _owned_attempt(db, attempt_id, current)
    return submit_attempt(db, attempt, payload.answers)


@router.patch("/api/attempts/{attempt_id}/draft")
def save_draft_endpoint(
    attempt_id: int, payload: DraftAnswerRequest, db: DbSession, current: CurrentUser
) -> dict:
    attempt, _run = _owned_attempt(db, attempt_id, current)
    return save_draft(db, attempt, payload.question_id, payload.option_id)


@router.post("/api/runs/{run_id}/advance")
def advance_run_endpoint(run_id: int, db: DbSession, current: CurrentUser) -> dict:
    run = _owned_run(db, run_id, current)
    advance_run(db, run)
    return build_run_state(db, run)


@router.post("/api/runs/{run_id}/surrender")
def surrender_run_endpoint(run_id: int, db: DbSession, current: CurrentUser) -> dict:
    run = _owned_run(db, run_id, current)
    surrender_run(db, run)
    return build_run_state(db, run)


@router.post("/api/runs/{run_id}/final/start")
def start_final_endpoint(run_id: int, db: DbSession, current: CurrentUser) -> dict:
    run = _owned_run(db, run_id, current)
    return start_final_attempt(db, run)


@router.get("/api/runs/{run_id}/results")
def run_results(run_id: int, db: DbSession, current: CurrentUser) -> dict:
    run = db.get(ChapterRun, run_id)
    if run is None or (run.user_id != current.id and current.role != "admin"):
        raise HTTPException(status_code=404, detail="Попытка главы не найдена")
    expire_overdue_final(db, run)
    db.refresh(run)
    if run.status != "completed":
        raise HTTPException(status_code=409, detail="Глава ещё не завершена")
    chapter = get_chapter_full(db, run.chapter_id)
    report = build_results_report(db, run, chapter)
    if current.role == "admin" and run.user_id != current.id:
        report["student"] = {"id": run.user_id}
    return report


@router.get("/api/results")
def my_results(
    db: DbSession,
    current: CurrentUser,
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0),
) -> dict:
    filters = [ChapterRun.user_id == current.id, ChapterRun.status == "completed"]
    total = db.scalar(select(func.count()).select_from(ChapterRun).where(*filters)) or 0
    run_ids = list(
        db.scalars(
            select(ChapterRun.id)
            .where(*filters)
            .order_by(ChapterRun.completed_at.desc(), ChapterRun.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    summaries = summarize_runs(db, run_ids)
    return {
        "items": [summaries[run_id] for run_id in run_ids if run_id in summaries],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
