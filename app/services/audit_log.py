import json
import threading
from pathlib import Path

from app.config import get_settings

_WRITE_LOCK = threading.Lock()


def append_audit_entries(
    entries: list[dict],
    path: str | Path | None = None,
    *,
    dedupe_event_id: str | None = None,
) -> None:
    """Дописывает записи журнала в JSON Lines. Каждая строка — один ответ пользователя.

    Если передан dedupe_event_id, повторная доставка outbox-события не создаёт
    дубликатов в файле: обработчик идемпотентен по идентификатору события.
    """

    if not entries:
        return
    log_path = Path(path or get_settings().log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with _WRITE_LOCK:
        if dedupe_event_id and log_path.exists():
            with log_path.open("r", encoding="utf-8") as existing:
                for line in existing:
                    if dedupe_event_id not in line:
                        continue
                    try:
                        parsed = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if parsed.get("event_id") == dedupe_event_id:
                        return
        with log_path.open("a", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
            handle.flush()


def read_audit_entries(
    limit: int = 20,
    offset: int = 0,
    username: str | None = None,
    correct: bool | None = None,
    path: str | Path | None = None,
) -> tuple[list[dict], int]:
    """Читает журнал (новые записи первыми) с фильтрами и пагинацией."""

    log_path = Path(path or get_settings().log_file)
    if not log_path.exists():
        return [], 0

    entries: list[dict] = []
    with log_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if username:
                needle = username.strip().lower()
                haystack = f"{entry.get('username', '')} {entry.get('login', '')}".lower()
                if needle not in haystack:
                    continue
            if correct is not None and bool(entry.get("correct")) is not correct:
                continue
            entries.append(entry)

    entries.reverse()
    total = len(entries)
    return entries[offset : offset + limit], total
