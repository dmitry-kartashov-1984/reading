"""Кеш чтения по шаблону cache-aside.

Если задан REDIS_URL, используется общий Redis-кеш (общий для всех экземпляров).
Без Redis или при его недоступности приложение продолжает работать с локальным
TTL-кешем процесса — база данных остаётся источником истины.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)

_MISS = object()


class LocalTTLCache:
    """Потокобезопасный локальный кеш с TTL и LRU-вытеснением."""

    def __init__(self) -> None:
        self._items: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self._lock = threading.RLock()

    def _purge_expired_locked(self, now: float) -> None:
        expired = [key for key, (expires_at, _) in self._items.items() if expires_at <= now]
        for key in expired:
            self._items.pop(key, None)

    def get(self, key: str) -> str | None:
        now = time.monotonic()
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            expires_at, value = item
            if expires_at <= now:
                self._items.pop(key, None)
                return None
            self._items.move_to_end(key)
            return value

    def set(self, key: str, value: str, ttl_seconds: int, max_entries: int) -> None:
        now = time.monotonic()
        with self._lock:
            self._purge_expired_locked(now)
            self._items[key] = (now + ttl_seconds, value)
            self._items.move_to_end(key)
            while len(self._items) > max_entries:
                self._items.popitem(last=False)

    def delete(self, key: str) -> None:
        with self._lock:
            self._items.pop(key, None)

    def delete_prefix(self, prefix: str) -> int:
        with self._lock:
            keys = [key for key in self._items if key.startswith(prefix)]
            for key in keys:
                self._items.pop(key, None)
            return len(keys)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


class CacheService:
    """Cache-aside поверх Redis с локальным fallback и защитой от stampede."""

    def __init__(self, *, redis_url: str, ttl_seconds: int, max_entries: int) -> None:
        self.redis_url = redis_url
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self.local = LocalTTLCache()
        self._redis: Any | None = None
        self._redis_checked = False
        self._stats_lock = threading.RLock()
        self._key_locks: dict[str, threading.Lock] = {}
        self._key_locks_guard = threading.Lock()
        self._stats = {"hits": 0, "misses": 0, "sets": 0, "deletes": 0, "errors": 0}

    def _bump(self, name: str) -> None:
        with self._stats_lock:
            self._stats[name] = self._stats.get(name, 0) + 1

    def _client(self) -> Any | None:
        if not self.redis_url:
            return None
        if self._redis_checked:
            return self._redis
        with self._stats_lock:
            if self._redis_checked:
                return self._redis
            try:
                import redis

                client = redis.Redis.from_url(
                    self.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=0.4,
                    socket_timeout=0.4,
                )
                client.ping()
                self._redis = client
                logger.info("Кеш: подключён Redis")
            except Exception as exc:  # pragma: no cover - зависит от окружения
                self._redis = None
                self._bump("errors")
                logger.warning("Кеш: Redis недоступен, используется локальный кеш: %s", exc)
            finally:
                self._redis_checked = True
            return self._redis

    def backend_name(self) -> str:
        return "redis" if self._client() is not None else "memory"

    def _redis_error(self, exc: Exception) -> None:
        self._bump("errors")
        logger.warning("Кеш: ошибка Redis, переключаюсь на локальный кеш: %s", exc)

    def _key_lock(self, key: str) -> threading.Lock:
        with self._key_locks_guard:
            lock = self._key_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._key_locks[key] = lock
            return lock

    def get_raw(self, key: str) -> str | None:
        client = self._client()
        if client is not None:
            try:
                value = client.get(key)
                if value is not None:
                    return value
            except Exception as exc:  # pragma: no cover - зависит от окружения
                self._redis_error(exc)
        return self.local.get(key)

    def set_raw(self, key: str, value: str) -> None:
        self._bump("sets")
        client = self._client()
        if client is not None:
            try:
                client.set(key, value, ex=self.ttl_seconds)
                return
            except Exception as exc:  # pragma: no cover - зависит от окружения
                self._redis_error(exc)
        self.local.set(key, value, self.ttl_seconds, self.max_entries)

    def delete(self, key: str) -> None:
        self._bump("deletes")
        client = self._client()
        if client is not None:
            try:
                client.delete(key)
            except Exception as exc:  # pragma: no cover - зависит от окружения
                self._redis_error(exc)
        self.local.delete(key)

    def delete_prefix(self, prefix: str) -> int:
        """Инвалидация по префиксу: SCAN в Redis и обход локального кеша."""

        self._bump("deletes")
        removed = self.local.delete_prefix(prefix)
        client = self._client()
        if client is not None:
            try:
                keys = list(client.scan_iter(match=f"{prefix}*", count=200))
                if keys:
                    removed += int(client.delete(*keys))
            except Exception as exc:  # pragma: no cover - зависит от окружения
                self._redis_error(exc)
        return removed

    def get_or_set(self, key: str, loader: Callable[[], Any]) -> tuple[Any, bool]:
        """Вернуть (значение, попадание_в_кеш), защищаясь от cache stampede."""

        raw = self.get_raw(key)
        if raw is not None:
            try:
                self._bump("hits")
                return json.loads(raw), True
            except json.JSONDecodeError:
                self.delete(key)

        # Single-flight внутри процесса: пока первый запрос читает БД,
        # остальные ждут и затем получают уже сохранённое значение.
        with self._key_lock(key):
            raw = self.get_raw(key)
            if raw is not None:
                try:
                    self._bump("hits")
                    return json.loads(raw), True
                except json.JSONDecodeError:
                    self.delete(key)
            self._bump("misses")
            value = loader()
            self.set_raw(key, json.dumps(value, ensure_ascii=False))
            return value, False

    def stats(self) -> dict:
        with self._stats_lock:
            stats = dict(self._stats)
        total_lookups = stats["hits"] + stats["misses"]
        hit_rate = round(stats["hits"] / total_lookups * 100, 1) if total_lookups else 0.0
        return {
            **stats,
            "hit_rate_percent": hit_rate,
            "backend": self.backend_name(),
            "ttl_seconds": self.ttl_seconds,
            "max_entries": self.max_entries,
        }

    def reset(self) -> None:
        """Очистить кеш и статистику (используется в тестах)."""

        self.local.clear()
        client = self._client()
        if client is not None:
            try:
                keys = list(client.scan_iter(match="spektr:*", count=200))
                if keys:
                    client.delete(*keys)
            except Exception as exc:  # pragma: no cover - зависит от окружения
                self._redis_error(exc)
        with self._stats_lock:
            for key in self._stats:
                self._stats[key] = 0
        self._redis_checked = False


_cache: CacheService | None = None
_cache_url = object()
_cache_lock = threading.Lock()


def get_cache() -> CacheService:
    global _cache, _cache_url
    settings = get_settings()
    if _cache is None or _cache_url != settings.redis_url:
        with _cache_lock:
            if _cache is None or _cache_url != settings.redis_url:
                _cache = CacheService(
                    redis_url=settings.redis_url,
                    ttl_seconds=settings.cache_ttl_seconds,
                    max_entries=settings.cache_max_entries,
                )
                _cache_url = settings.redis_url
    return _cache


def invalidate_cache_prefix(prefix: str) -> int:
    return get_cache().delete_prefix(prefix)


def reset_cache() -> None:
    """Сбросить экземпляр кеша (например, между тестами)."""

    global _cache, _cache_url
    with _cache_lock:
        if _cache is not None:
            _cache.reset()
        _cache = None
        _cache_url = object()
