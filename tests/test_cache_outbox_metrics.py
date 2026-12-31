import json
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import get_settings
from app.models import OutboxEvent
from app.services import outbox
from app.services.cache import get_cache
from app.services.metrics import reset_request_metrics, slo_snapshot
from app.timeutils import as_utc, utcnow
from tests.helpers import (
    answers_for,
    attempt_questions,
    login_admin,
    register_student,
    seed_all,
    start_paragraph,
    start_run,
    submit,
)


def _started_student(client, db):
    seed_all(db)
    register_student(client, group="ИУ7-21Б", number=10)
    state = start_run(client)
    return state["run"]["id"], state


def test_chapter_catalog_cache_hit_and_invalidation_after_admin_change(client, db):
    seed_all(db)
    register_student(client, group="ИУ7-21Б", number=11)

    first = client.get("/api/chapters")
    assert first.status_code == 200
    assert first.headers["X-Cache"] == "MISS"

    second = client.get("/api/chapters")
    assert second.status_code == 200
    assert second.headers["X-Cache"] == "HIT"
    assert second.json() == first.json()

    detail_first = client.get("/api/chapters/sky-colors")
    assert detail_first.status_code == 200
    assert detail_first.headers["X-Cache"] == "MISS"
    detail_second = client.get("/api/chapters/sky-colors")
    assert detail_second.headers["X-Cache"] == "HIT"

    admin = TestClient(client.app)
    login_admin(admin)
    update = admin.patch("/api/admin/chapters/1", json={"title": "Спектр: обновлённый заголовок"})
    assert update.status_code == 200, update.text

    after_update = client.get("/api/chapters")
    assert after_update.status_code == 200
    assert after_update.headers["X-Cache"] == "MISS"
    assert after_update.json()["items"][0]["title"] == "Спектр: обновлённый заголовок"

    after_detail = client.get("/api/chapters/sky-colors")
    assert after_detail.headers["X-Cache"] == "MISS"
    assert after_detail.json()["title"] == "Спектр: обновлённый заголовок"

    stats = get_cache().stats()
    assert stats["hits"] >= 2
    assert stats["misses"] >= 2
    assert stats["deletes"] >= 1


def test_outbox_inline_writes_audit_log_and_event_processed(client, db):
    seed_all(db)
    register_student(client, group="ИУ7-21Б", number=12)
    state = start_run(client)
    attempt = start_paragraph(client, state["run"]["id"], state["paragraphs"][0]["id"])
    response = submit(client, attempt["id"], answers_for(attempt, db, set()))
    assert response.status_code == 200, response.text

    db.expire_all()
    events = list(db.scalars(select(OutboxEvent)).all())
    assert len(events) == 1
    assert events[0].event_type == "audit.entries"
    assert events[0].status == "processed"
    assert events[0].attempts == 1

    log_path = Path(get_settings().log_file)
    lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 12
    assert {line["event_id"] for line in lines} == {events[0].event_id}
    assert {"username", "question", "answer", "correct"}.issubset(lines[0])


def test_outbox_background_mode_queues_until_worker_runs(client, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "outbox_inline", False)
    seed_all(db)
    register_student(client, group="ИУ7-21Б", number=13)
    state = start_run(client)
    attempt = start_paragraph(client, state["run"]["id"], state["paragraphs"][0]["id"])
    response = submit(client, attempt["id"], answers_for(attempt, db, set()))
    assert response.status_code == 200

    log_path = Path(get_settings().log_file)
    assert not log_path.exists()
    db.expire_all()
    event = db.scalar(select(OutboxEvent).limit(1))
    assert event is not None and event.status == "pending"

    result = outbox.process_pending_events(db)
    assert result["processed"] == 1
    db.refresh(event)
    assert event.status == "processed"
    assert len(log_path.read_text(encoding="utf-8").splitlines()) == 12


def test_outbox_retry_backoff_dlq_and_idempotency(client, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "outbox_inline", False)
    monkeypatch.setattr(get_settings(), "outbox_max_attempts", 2)

    def broken(_payload: dict) -> None:
        raise RuntimeError("канал недоступен")

    monkeypatch.setitem(outbox.HANDLERS, "audit.entries", broken)
    event = outbox.enqueue_event(db, "audit.entries", {"entries": [], "event_id": "manual"})
    db.commit()

    first_try = outbox.process_pending_events(db)
    assert first_try["retried"] == 1
    db.refresh(event)
    assert event.status == "pending"
    assert event.attempts == 1
    assert event.last_error == "канал недоступен"
    assert as_utc(event.available_at) > utcnow()

    event.available_at = utcnow() - timedelta(seconds=1)
    db.commit()
    second_try = outbox.process_pending_events(db)
    assert second_try["failed"] == 1
    db.refresh(event)
    assert event.status == "failed"
    assert event.attempts == 2

    # Ручной повтор из DLQ возвращает событие в очередь.
    assert outbox.retry_failed_events(db) == 1
    db.refresh(event)
    assert event.status == "pending"
    assert event.attempts == 0
    assert event.last_error is None

    # Идемпотентность обработчика: повторная доставка с тем же event_id не дублирует журнал.
    monkeypatch.setitem(outbox.HANDLERS, "audit.entries", outbox._handle_audit_entries)
    log_path = Path(get_settings().log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("", encoding="utf-8")
    payload = {"event_id": "same-event", "entries": [{"event_id": "same-event", "answer": "x"}]}
    outbox._handle_audit_entries(payload)
    outbox._handle_audit_entries(payload)
    assert len(log_path.read_text(encoding="utf-8").splitlines()) == 1


def test_admin_metrics_slo_business_and_queue(client, db):
    seed_all(db)
    register_student(client, group="ИУ7-21Б", number=14)
    run_id, state = _started_student(client, db)
    assert run_id == state["run"]["id"]
    client.get("/api/chapters")
    client.get("/api/chapters")

    admin = TestClient(client.app)
    login_admin(admin)
    response = admin.get("/api/admin/metrics")
    assert response.status_code == 200, response.text
    payload = response.json()

    slo = payload["slo"]
    assert slo["requests_total"] >= 1
    assert slo["availability_percent"] == 100.0
    assert 0 <= slo["error_budget"]["remaining_percent"] <= 100
    assert {item["key"] for item in slo["objectives"]} == {"availability", "latency_p99"}
    assert slo["cache"]["backend"] == "memory"

    business = payload["business"]
    assert business["students_total"] == 2
    assert business["runs"]["started"] == 1
    assert [step["key"] for step in business["funnel"]] == [
        "registered",
        "started_chapter",
        "completed_study",
        "completed_final",
        "passed_final",
    ]
    assert business["final"]["pass_rate_percent"] >= 0

    queue_view = admin.get("/api/admin/queue")
    assert queue_view.status_code == 200
    assert "stats" in queue_view.json()
    assert admin.post("/api/admin/queue/process").status_code == 200
    assert admin.post("/api/admin/queue/retry-failed").status_code == 200

    # Проверяем расчёт бюджета ошибок на уровне сервиса.
    reset_request_metrics()
    from app.services.metrics import record_api_request

    for _ in range(9):
        record_api_request("GET", "/api/chapters", 200, 20.0)
    record_api_request("GET", "/api/chapters", 500, 900.0)
    snapshot = slo_snapshot()
    assert snapshot["requests_total"] == 10
    assert snapshot["availability_percent"] == 90.0
    assert snapshot["latency_ms"]["p99"] >= 900.0
    assert snapshot["objectives"][0]["ok"] is False
    assert snapshot["error_budget"]["consumed_errors"] == 1
