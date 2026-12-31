"""SLI/SLO API: счётчики запросов, перцентили задержки и бюджет ошибок."""

from __future__ import annotations

import math
import threading
import time
from collections import deque

from app.config import get_settings
from app.services.cache import get_cache
from app.timeutils import utcnow

_MAX_SAMPLES = 5000
_LOCK = threading.Lock()
_STARTED_AT = utcnow()
_SAMPLES: deque[float] = deque(maxlen=_MAX_SAMPLES)
_TOTAL = 0
_ERRORS_5XX = 0
_TOTAL_MS = 0.0
_STATUS_COUNTS: dict[int, int] = {}


def record_api_request(method: str, path: str, status_code: int, duration_ms: float) -> None:
    """Зафиксировать один HTTP-запрос к API (вызывается middleware)."""

    del method, path  # зарезервировано под разбивку по маршрутам
    global _TOTAL, _ERRORS_5XX, _TOTAL_MS
    with _LOCK:
        _TOTAL += 1
        _TOTAL_MS += max(0.0, duration_ms)
        _SAMPLES.append(max(0.0, duration_ms))
        _STATUS_COUNTS[status_code] = _STATUS_COUNTS.get(status_code, 0) + 1
        if status_code >= 500:
            _ERRORS_5XX += 1


def reset_request_metrics() -> None:
    """Сбросить накопленные метрики (тесты и ручной сброс)."""

    global _STARTED_AT, _TOTAL, _ERRORS_5XX, _TOTAL_MS
    with _LOCK:
        _SAMPLES.clear()
        _STATUS_COUNTS.clear()
        _TOTAL = 0
        _ERRORS_5XX = 0
        _TOTAL_MS = 0.0
        _STARTED_AT = utcnow()


def _percentile(sorted_values: list[float], percentile: float) -> float | None:
    if not sorted_values:
        return None
    rank = max(1, math.ceil(percentile / 100 * len(sorted_values)))
    return round(sorted_values[min(rank, len(sorted_values)) - 1], 2)


def slo_snapshot() -> dict:
    """Текущие SLI и выполнение SLO с момента запуска процесса."""

    settings = get_settings()
    with _LOCK:
        total = _TOTAL
        errors = _ERRORS_5XX
        total_ms = _TOTAL_MS
        samples = sorted(_SAMPLES)
        started_at = _STARTED_AT
        status_counts = {str(code): count for code, count in sorted(_STATUS_COUNTS.items())}

    availability = 100.0 if total == 0 else round((total - errors) / total * 100, 3)
    p50 = _percentile(samples, 50)
    p95 = _percentile(samples, 95)
    p99 = _percentile(samples, 99)
    avg_ms = round(total_ms / total, 2) if total else 0.0
    target_availability = float(settings.slo_availability_target)
    target_p99 = float(settings.slo_latency_p99_ms)

    allowed_errors = total * (1 - target_availability / 100)
    remaining_errors = max(0.0, allowed_errors - errors)
    budget_remaining_percent = (
        100.0 if total == 0 or allowed_errors == 0 else round(remaining_errors / allowed_errors * 100, 1)
    )

    return {
        "window": {
            "started_at": started_at.isoformat(),
            "description": "с момента запуска процесса",
            "samples": len(samples),
            "max_samples": _MAX_SAMPLES,
        },
        "requests_total": total,
        "errors_total": errors,
        "availability_percent": availability,
        "latency_ms": {
            "p50": p50,
            "p95": p95,
            "p99": p99,
            "avg": avg_ms,
            "max": round(max(samples), 2) if samples else None,
        },
        "status_counts": status_counts,
        "targets": {
            "availability_percent": target_availability,
            "latency_p99_ms": target_p99,
        },
        "objectives": [
            {
                "key": "availability",
                "label": "Доступность API",
                "sli": "доля ответов без 5xx",
                "target": f"≥ {target_availability:g}%",
                "value": availability,
                "unit": "%",
                "ok": availability >= target_availability,
            },
            {
                "key": "latency_p99",
                "label": "Задержка API p99",
                "sli": "99% запросов быстрее порога",
                "target": f"< {target_p99:g} мс",
                "value": p99,
                "unit": "мс",
                "ok": None if p99 is None else p99 < target_p99,
            },
        ],
        "error_budget": {
            "allowed_errors": round(allowed_errors, 2),
            "consumed_errors": errors,
            "remaining_errors": round(remaining_errors, 2),
            "remaining_percent": budget_remaining_percent,
        },
        "cache": get_cache().stats(),
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
