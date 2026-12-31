from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.deps import AdminUser, DbSession
from app.models import Chapter, ChapterRun, User
from app.services.analytics import build_results_report, summarize_runs
from app.services.content import get_chapter_full

router = APIRouter(prefix="/api/admin", tags=["admin-reports"])


@router.get("/overview")
def admin_overview(db: DbSession, _admin: AdminUser) -> dict:
    return {
        "users": db.scalar(select(func.count()).select_from(User)) or 0,
        "students": db.scalar(select(func.count()).select_from(User).where(User.role == "student")) or 0,
        "chapters": db.scalar(select(func.count()).select_from(Chapter)) or 0,
        "completed_runs": db.scalar(
            select(func.count()).select_from(ChapterRun).where(ChapterRun.status == "completed")
        )
        or 0,
        "active_runs": db.scalar(
            select(func.count()).select_from(ChapterRun).where(ChapterRun.status == "in_progress")
        )
        or 0,
    }


@router.get("/results")
def admin_results(
    db: DbSession,
    _admin: AdminUser,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user_id: int | None = Query(None, ge=1),
    chapter_id: int | None = Query(None, ge=1),
) -> dict:
    filters = [ChapterRun.status == "completed"]
    if user_id is not None:
        filters.append(ChapterRun.user_id == user_id)
    if chapter_id is not None:
        filters.append(ChapterRun.chapter_id == chapter_id)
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


@router.get("/results/{run_id}")
def admin_run_report(run_id: int, db: DbSession, _admin: AdminUser) -> dict:
    from fastapi import HTTPException

    run = db.get(ChapterRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Попытка главы не найдена")
    if run.status != "completed":
        raise HTTPException(status_code=409, detail="Глава ещё не завершена")
    chapter = get_chapter_full(db, run.chapter_id)
    return build_results_report(db, run, chapter)
