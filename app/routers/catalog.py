from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, DbSession
from app.models import ChapterRun
from app.services.cache import get_cache
from app.services.content import (
    chapter_public_dto,
    chapter_summary_dto,
    get_chapter_by_slug,
    get_chapter_full,
    list_chapters_full,
)
from app.services.grading import _iso, create_or_resume_run, expire_overdue_final
from app.services.runs import build_run_state

router = APIRouter(tags=["catalog"])


@router.get("/api/chapters")
def list_chapters(
    response: Response,
    db: DbSession,
    current: CurrentUser,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict:
    scope = "admin" if current.role == "admin" else "public"
    cache_key = f"chapters:list:{scope}:{limit}:{offset}"

    def load() -> dict:
        chapters, total = list_chapters_full(
            db, limit=limit, offset=offset, published_only=scope != "admin"
        )
        return {
            "items": [chapter_summary_dto(chapter) for chapter in chapters],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    payload, cached = get_cache().get_or_set(cache_key, load)
    response.headers["X-Cache"] = "HIT" if cached else "MISS"
    return payload


@router.get("/api/chapters/{slug}")
def get_chapter(
    slug: str, response: Response, db: DbSession, current: CurrentUser
) -> dict:
    scope = "admin" if current.role == "admin" else "public"
    cache_key = f"chapters:item:{scope}:{slug}"

    def load() -> dict:
        chapter = get_chapter_by_slug(db, slug)
        if chapter is None or (not chapter.is_published and scope != "admin"):
            raise HTTPException(status_code=404, detail="Глава не найдена")
        return chapter_public_dto(chapter)

    payload, cached = get_cache().get_or_set(cache_key, load)
    response.headers["X-Cache"] = "HIT" if cached else "MISS"
    return payload


@router.post("/api/chapters/{chapter_id}/runs")
def start_chapter_run(
    chapter_id: int, response: Response, db: DbSession, current: CurrentUser
) -> dict:
    chapter = get_chapter_full(db, chapter_id)
    if chapter is None or (not chapter.is_published and current.role != "admin"):
        raise HTTPException(status_code=404, detail="Глава не найдена")
    run, created = create_or_resume_run(db, current, chapter)
    expire_overdue_final(db, run)
    db.refresh(run)
    state = build_run_state(db, run)
    state["resumed"] = not created
    response.status_code = 201 if created else 200
    return state


@router.get("/api/runs")
def list_runs(
    db: DbSession,
    current: CurrentUser,
    status: str | None = Query(None, pattern="^(in_progress|completed)$"),
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0),
) -> dict:
    filters = [ChapterRun.user_id == current.id]
    if status:
        filters.append(ChapterRun.status == status)
    total = db.scalar(select(func.count()).select_from(ChapterRun).where(*filters)) or 0
    runs = list(
        db.scalars(
            select(ChapterRun)
            .where(*filters)
            .options(selectinload(ChapterRun.chapter))
            .order_by(ChapterRun.started_at.desc(), ChapterRun.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    for run in runs:
        if run.status == "in_progress" and run.stage == "final_in_progress":
            expire_overdue_final(db, run)
            db.refresh(run)

    items = [
        {
            "id": run.id,
            "chapter_id": run.chapter_id,
            "chapter_title": run.chapter.title if run.chapter else None,
            "chapter_slug": run.chapter.slug if run.chapter else None,
            "status": run.status,
            "stage": run.stage,
            "started_at": _iso(run.started_at),
            "completed_at": _iso(run.completed_at),
        }
        for run in runs
    ]
    return {"items": items, "total": total, "limit": limit, "offset": offset}
