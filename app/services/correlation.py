"""Модуль расчёта коэффициента корреляции Пирсона."""

from __future__ import annotations

import math
from collections.abc import Sequence


def pearson(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Возвращает r Пирсона или None, если данных недостаточно / нет разброса."""

    n = len(xs)
    if n < 2 or len(ys) != n:
        return None
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    numerator = 0.0
    variance_x = 0.0
    variance_y = 0.0
    for x, y in zip(xs, ys, strict=True):
        dx = x - mean_x
        dy = y - mean_y
        numerator += dx * dy
        variance_x += dx * dx
        variance_y += dy * dy
    if variance_x == 0 or variance_y == 0:
        return None
    value = numerator / math.sqrt(variance_x * variance_y)
    return max(-1.0, min(1.0, value))


def format_r(value: float | None) -> str:
    if value is None:
        return "r = —"
    sign = "−" if value < 0 else "+"
    return f"r = {sign}{abs(value):.2f}".replace(".", ",")


def interpret_correlation(value: float | None) -> str:
    if value is None:
        return "Недостаточно разброса данных, чтобы оценить связь."
    magnitude = abs(value)
    if magnitude < 0.2:
        return "Связь почти не выражена: результат слабо зависит от номера попытки."
    strength = (
        "Слабая"
        if magnitude < 0.4
        else "Умеренная"
        if magnitude < 0.6
        else "Заметная"
        if magnitude < 0.8
        else "Сильная"
    )
    direction = "положительная" if value > 0 else "отрицательная"
    tail = (
        "чем больше номер попытки, тем выше результат."
        if value > 0
        else "чем больше номер попытки, тем ниже результат."
    )
    return f"{strength} {direction} связь: {tail} Это описание данных, а не доказательство причины."
