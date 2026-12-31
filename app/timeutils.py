from datetime import UTC, datetime
from math import ceil


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite возвращает наивные даты; приводим всё к UTC."""

    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def seconds_left(deadline: datetime | None, now: datetime | None = None) -> int | None:
    if deadline is None:
        return None
    current = now or utcnow()
    return max(0, ceil((as_utc(deadline) - current).total_seconds()))
