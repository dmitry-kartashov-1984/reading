"""Очередь сообщений на транзакционном outbox.

Событие записывается в ту же транзакцию, что и бизнес-изменения. Воркер
обрабатывает события по принципу at-least-once: повторяет временные ошибки с
экспоненциальной задержкой, а после исчерпания попыток отправляет событие в DLQ
(статус failed). Обработчики идемпотентны по event_id.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import OutboxEvent
from app.services.audit_log import append_audit_entries
from app.timeutils import utcnow

logger = logging.getLogger(__name__)

HANDLERS: dict[str, object] = {}


def _handle_audit_entries(payload: dict) -> None:
    entries = payload.get("entries") or []
    event_id = payload.get("event_id")
    append_audit_entries(entries, dedupe_event_id=event_id)


HANDLERS["audit.entries"] = _handle_audit_entries


def enqueue_event(db: Session, event_type: str, payload: dict, event_id: str | None = None) -> OutboxEvent:
    """Добавить событие в outbox в текущей транзакции (без commit)."""

    now = utcnow()
    event = OutboxEvent(
        event_id=event_id or uuid4().hex,
        event_type=event_type,
        payload=payload,
        status="pending",
        attempts=0,
        available_at=now,
        created_at=now,
    )
    db.add(event)
    db.flush()
    return event


def process_pending_events(db: Session, limit: int = 50) -> dict[str, int]:
    """Обработать готовые события. Возвращает счётчики для мониторинга."""

    now = utcnow()
    settings = get_settings()
    statement = (
        select(OutboxEvent)
        .where(OutboxEvent.status == "pending", OutboxEvent.available_at <= now)
        .order_by(OutboxEvent.id)
        .limit(limit)
    )
    bind = db.get_bind()
    if bind is not None and bind.dialect.name != "sqlite":
        statement = statement.with_for_update(skip_locked=True)

    events = list(db.scalars(statement).all())
    result = {"processed": 0, "retried": 0, "failed": 0, "picked": len(events)}
    for event in events:
        handler = HANDLERS.get(event.event_type)
        event.attempts += 1
        try:
            if handler is None:
                raise RuntimeError(f"Нет обработчика для события {event.event_type}")
            handler(event.payload if isinstance(event.payload, dict) else {})
        except Exception as exc:  # noqa: BLE001 - ошибка обработчика должна попасть в outbox
            event.last_error = str(exc)[:2000]
            if event.attempts >= settings.outbox_max_attempts:
                event.status = "failed"
                event.processed_at = now
                result["failed"] += 1
            else:
                delay_seconds = min(300, 2 ** event.attempts)
                event.available_at = now + timedelta(seconds=delay_seconds)
                result["retried"] += 1
            logger.warning(
                "Outbox: событие %s (%s) не обработано, попытка %s: %s",
                event.id,
                event.event_type,
                event.attempts,
                exc,
            )
        else:
            event.status = "processed"
            event.processed_at = now
            event.last_error = None
            result["processed"] += 1

    if events:
        db.commit()
    return result


def retry_failed_events(db: Session) -> int:
    """Вернуть события из DLQ в очередь для ручного повтора."""

    now = utcnow()
    events = list(db.scalars(select(OutboxEvent).where(OutboxEvent.status == "failed")).all())
    for event in events:
        event.status = "pending"
        event.attempts = 0
        event.available_at = now
        event.processed_at = None
        event.last_error = None
    if events:
        db.commit()
    return len(events)


def queue_stats(db: Session) -> dict:
    rows = db.execute(
        select(OutboxEvent.status, func.count()).group_by(OutboxEvent.status)
    ).all()
    counts = {"pending": 0, "processed": 0, "failed": 0}
    counts.update({status: count for status, count in rows})
    settings = get_settings()
    return {
        "pending": int(counts["pending"]),
        "processed": int(counts["processed"]),
        "failed": int(counts["failed"]),
        "total": int(sum(counts.values())),
        "mode": "inline" if settings.outbox_inline else "background",
        "max_attempts": settings.outbox_max_attempts,
        "poll_seconds": settings.outbox_poll_seconds,
    }


def drain_outbox_in_new_session(limit: int = 50) -> dict[str, int]:
    """Один шаг фонового воркера; импорт SessionLocal отложен для тестов."""

    from app.database import SessionLocal

    with SessionLocal() as session:
        return process_pending_events(session, limit=limit)
