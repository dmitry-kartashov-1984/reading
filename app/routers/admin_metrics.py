from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.deps import AdminUser, DbSession
from app.models import OutboxEvent
from app.services.business_metrics import build_business_metrics
from app.services.metrics import slo_snapshot
from app.services.outbox import (
    process_pending_events,
    queue_stats,
    retry_failed_events,
)
from app.timeutils import as_utc

router = APIRouter(prefix="/api/admin", tags=["admin-metrics"])


def _iso(value) -> str | None:
    return as_utc(value).isoformat() if value else None


def _event_view(event: OutboxEvent) -> dict:
    return {
        "id": event.id,
        "event_id": event.event_id,
        "event_type": event.event_type,
        "status": event.status,
        "attempts": event.attempts,
        "available_at": _iso(event.available_at),
        "created_at": _iso(event.created_at),
        "processed_at": _iso(event.processed_at),
        "last_error": event.last_error,
    }


@router.get("/metrics")
def admin_metrics(db: DbSession, _admin: AdminUser) -> dict:
    """Единый ответ для дашборда: SLO, бизнес-метрики, очередь и кеш."""

    return {
        "slo": slo_snapshot(),
        "business": build_business_metrics(db),
        "queue": queue_stats(db),
    }


@router.get("/metrics/slo")
def admin_slo(_admin: AdminUser) -> dict:
    return slo_snapshot()


@router.get("/metrics/business")
def admin_business_metrics(db: DbSession, _admin: AdminUser) -> dict:
    return build_business_metrics(db)


@router.get("/queue")
def admin_queue(
    db: DbSession,
    _admin: AdminUser,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict:
    total = int(db.scalar(select(func.count()).select_from(OutboxEvent)) or 0)
    events = list(
        db.scalars(
            select(OutboxEvent)
            .order_by(OutboxEvent.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return {
        "stats": queue_stats(db),
        "items": [_event_view(event) for event in events],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.post("/queue/process")
def admin_queue_process(db: DbSession, _admin: AdminUser) -> dict:
    result = process_pending_events(db, limit=100)
    return {"result": result, "stats": queue_stats(db)}


@router.post("/queue/retry-failed")
def admin_queue_retry_failed(db: DbSession, _admin: AdminUser) -> dict:
    retried = retry_failed_events(db)
    return {"retried": retried, "stats": queue_stats(db)}
