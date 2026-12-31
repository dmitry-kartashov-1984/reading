"""Модуль построения графиков и таблиц по результатам прохождения главы."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.errors import DomainError
from app.models import Block, BlockResult, Chapter, ChapterRun, Paragraph, StageAttempt, User
from app.services.content import FINAL_PASS_PERCENT, get_chapter_full
from app.services.correlation import format_r, interpret_correlation, pearson
from app.timeutils import as_utc

PASS_PERCENT = 75


def _iso(value):
    return as_utc(value).isoformat() if value else None


def build_block_histories(db: Session, run_id: int) -> dict[int, list[dict]]:
    """Одна выборка: история результатов по каждому абзацу в порядке попыток."""

    rows = db.execute(
        select(BlockResult, StageAttempt, Block, Paragraph)
        .join(StageAttempt, StageAttempt.id == BlockResult.attempt_id)
        .join(Block, Block.id == BlockResult.block_id)
        .join(Paragraph, Paragraph.id == Block.paragraph_id)
        .where(StageAttempt.run_id == run_id, StageAttempt.status == "submitted")
        .order_by(StageAttempt.attempt_no, Paragraph.num, Block.num)
    ).all()

    histories: dict[int, list[dict]] = {}
    for block_result, attempt, block, paragraph in rows:
        history = histories.setdefault(block.id, [])
        pct = block_result.correct_count / block_result.total_count if block_result.total_count else 0.0
        history.append(
            {
                "attempt_id": attempt.id,
                "run_attempt_no": attempt.attempt_no,
                "stage": attempt.stage,
                "block_attempt_no": len(history) + 1,
                "correct": block_result.correct_count,
                "total": block_result.total_count,
                "pct": pct,
                "percent": round(pct * 100),
                "passed": block_result.passed,
                "submitted_at": _iso(attempt.submitted_at),
                "paragraph_num": paragraph.num,
                "block_num": block.num,
            }
        )
    return histories


def _chart_and_correlation(blocks: list[dict]) -> tuple[dict, float | None, list[dict]]:
    series = []
    xs: list[float] = []
    ys: list[float] = []
    max_attempts = 1

    for block in blocks:
        points = []
        for item in block["history"]:
            points.append(
                {
                    "attempt": item["block_attempt_no"],
                    "pct": item["pct"],
                    "percent": item["percent"],
                    "correct": item["correct"],
                    "total": item["total"],
                    "stage": item["stage"],
                }
            )
            xs.append(float(item["block_attempt_no"]))
            ys.append(float(item["pct"]))
        max_attempts = max(max_attempts, len(block["history"]))
        series.append(
            {
                "block_id": block["block_id"],
                "label": f"§ {block['paragraph_num']}, абзац {block['block_num']}",
                "points": points,
            }
        )

    average_series = []
    for attempt_no in range(1, max_attempts + 1):
        values = [
            item["pct"]
            for block in blocks
            for item in block["history"]
            if item["block_attempt_no"] == attempt_no
        ]
        if not values:
            continue
        average = sum(values) / len(values)
        average_series.append(
            {
                "attempt": attempt_no,
                "pct": average,
                "percent": round(average * 100),
                "count": len(values),
            }
        )

    r_value = pearson(xs, ys)
    chart = {
        "x_label": "Номер попытки абзаца",
        "y_label": "Доля верных ответов, %",
        "threshold_percent": PASS_PERCENT,
        "max_attempts": max_attempts,
        "block_series": series,
        "average_series": average_series,
        "pearson_r": r_value,
        "pearson_r_display": format_r(r_value),
        "interpretation": interpret_correlation(r_value),
    }
    return chart, r_value, average_series


def build_results_report(db: Session, run: ChapterRun, chapter: Chapter | None = None) -> dict:
    """Полный отчёт: показатели, история абзацев, данные графика и таблиц."""

    if run.status != "completed":
        raise DomainError("Результаты доступны только после завершения главы", 409)

    chapter = chapter or get_chapter_full(db, run.chapter_id)
    if chapter is None:
        raise DomainError("Глава не найдена", 404)

    histories = build_block_histories(db, run.id)

    blocks: list[dict] = []
    for paragraph in chapter.paragraphs:
        for block in paragraph.blocks:
            history = histories.get(block.id, [])
            blocks.append(
                {
                    "block_id": block.id,
                    "paragraph_id": paragraph.id,
                    "paragraph_num": paragraph.num,
                    "paragraph_title": paragraph.title,
                    "block_num": block.num,
                    "num": block.num,
                    "kicker": block.kicker,
                    "title": block.title,
                    "text": block.text,
                    "complexity_bars": block.complexity_bars,
                    "history": history,
                    "last": history[-1] if history else None,
                }
            )

    chart, r_value, _average_series = _chart_and_correlation(blocks)
    max_attempts = chart["max_attempts"]

    attempts_db = list(
        db.scalars(
            select(StageAttempt)
            .where(StageAttempt.run_id == run.id, StageAttempt.status == "submitted")
            .order_by(StageAttempt.attempt_no)
        ).all()
    )
    attempt_blocks: dict[int, list[dict]] = {}
    for block in blocks:
        for item in block["history"]:
            attempt_blocks.setdefault(item["attempt_id"], []).append(
                {
                    "block_id": block["block_id"],
                    "paragraph_num": block["paragraph_num"],
                    "block_num": block["block_num"],
                    "correct": item["correct"],
                    "total": item["total"],
                    "pct": item["pct"],
                    "percent": item["percent"],
                    "passed": item["passed"],
                    "attempt_no": item["block_attempt_no"],
                }
            )

    attempts_table = []
    for attempt in attempts_db:
        total_questions = attempt.total_questions or 0
        total_correct = attempt.total_correct or 0
        attempts_table.append(
            {
                "id": attempt.id,
                "stage": attempt.stage,
                "paragraph_id": attempt.paragraph_id,
                "attempt_no": attempt.attempt_no,
                "total_correct": total_correct,
                "total_questions": total_questions,
                "percent": round(total_correct / total_questions * 100) if total_questions else 0,
                "timed_out": attempt.timed_out,
                "submitted_at": _iso(attempt.submitted_at),
                "blocks": attempt_blocks.get(attempt.id, []),
            }
        )

    final_row = next((row for row in reversed(attempts_table) if row["stage"] == "final"), None)
    if final_row is None:
        raise DomainError("Выходной тест ещё не завершён", 409)

    blocks_with_history = [block for block in blocks if block["history"]]
    average_first = (
        sum(block["history"][0]["pct"] for block in blocks_with_history) / len(blocks_with_history)
        if blocks_with_history
        else 0.0
    )
    average_last = (
        sum(block["history"][-1]["pct"] for block in blocks_with_history) / len(blocks_with_history)
        if blocks_with_history
        else 0.0
    )
    growth_pp = round((average_last - average_first) * 100)
    blocks_at_threshold = sum(
        1 for block in blocks_with_history if block["history"][-1]["pct"] >= PASS_PERCENT / 100
    )
    total_attempts = len(attempts_table)
    extra_attempts = max(0, total_attempts - 3)

    summary = {
        "final": {
            "attempt_id": final_row["id"],
            "correct": final_row["total_correct"],
            "total": final_row["total_questions"],
            "percent": final_row["percent"],
            "passed": final_row["percent"] >= FINAL_PASS_PERCENT,
            "passed_percent": FINAL_PASS_PERCENT,
            "timed_out": final_row["timed_out"],
            "submitted_at": final_row["submitted_at"],
        },
        "average_first_percent": round(average_first * 100),
        "average_last_percent": round(average_last * 100),
        "growth_percentage_points": growth_pp,
        "blocks_at_threshold": blocks_at_threshold,
        "blocks_total": len(blocks),
        "total_attempts": total_attempts,
        "extra_attempts": extra_attempts,
        "max_attempts": max_attempts,
        "pearson_r": r_value,
        "pearson_r_display": format_r(r_value),
        "correlation_interpretation": interpret_correlation(r_value),
    }

    return {
        "run": {
            "id": run.id,
            "user_id": run.user_id,
            "chapter_id": run.chapter_id,
            "status": run.status,
            "stage": run.stage,
            "started_at": _iso(run.started_at),
            "completed_at": _iso(run.completed_at),
            "chapter_title": chapter.title,
            "chapter_slug": chapter.slug,
        },
        "summary": summary,
        "chart": chart,
        "blocks": blocks,
        "attempts": attempts_table,
        "heatmap": {
            "iterations": max_attempts,
            "blocks": [
                {
                    "block_id": block["block_id"],
                    "paragraph_num": block["paragraph_num"],
                    "block_num": block["block_num"],
                    "title": block["title"],
                    "text": block["text"],
                    "history": block["history"],
                }
                for block in blocks
            ],
        },
        "tables": {
            "attempts": attempts_table,
        },
    }


def summarize_runs(db: Session, run_ids: list[int]) -> dict[int, dict]:
    """Пакетная сводка по завершённым попыткам без N+1 на список."""

    if not run_ids:
        return {}

    runs = list(
        db.scalars(
            select(ChapterRun)
            .where(ChapterRun.id.in_(run_ids))
            .options(selectinload(ChapterRun.attempts), selectinload(ChapterRun.chapter))
        ).all()
    )
    by_id = {run.id: run for run in runs}

    submitted_attempts = {
        attempt.id: (run.id, attempt)
        for run in runs
        for attempt in run.attempts
        if attempt.status == "submitted"
    }
    user_ids = {run.user_id for run in runs}
    users = {
        user.id: user
        for user in db.scalars(select(User).where(User.id.in_(user_ids))).all()
    } if user_ids else {}

    rows = []
    if submitted_attempts:
        rows = db.execute(
            select(BlockResult, StageAttempt, Block, Paragraph)
            .join(StageAttempt, StageAttempt.id == BlockResult.attempt_id)
            .join(Block, Block.id == BlockResult.block_id)
            .join(Paragraph, Paragraph.id == Block.paragraph_id)
            .where(
                StageAttempt.run_id.in_(run_ids),
                StageAttempt.status == "submitted",
            )
            .order_by(StageAttempt.run_id, StageAttempt.attempt_no, Paragraph.num, Block.num)
        ).all()

    histories: dict[int, dict[int, list[dict]]] = {}
    for block_result, attempt, block, _paragraph in rows:
        run_histories = histories.setdefault(attempt.run_id, {})
        history = run_histories.setdefault(block.id, [])
        pct = block_result.correct_count / block_result.total_count if block_result.total_count else 0.0
        history.append({"block_attempt_no": len(history) + 1, "pct": pct})

    summaries: dict[int, dict] = {}
    for run_id in run_ids:
        run = by_id.get(run_id)
        if run is None:
            continue
        final_attempt = next(
            (
                attempt
                for attempt in sorted(run.attempts, key=lambda item: item.attempt_no, reverse=True)
                if attempt.stage == "final" and attempt.status == "submitted"
            ),
            None,
        )
        points = [
            item
            for block_history in histories.get(run.id, {}).values()
            for item in block_history
        ]
        r_value = pearson(
            [float(item["block_attempt_no"]) for item in points],
            [float(item["pct"]) for item in points],
        )
        submitted_count = sum(1 for attempt in run.attempts if attempt.status == "submitted")
        total_questions = final_attempt.total_questions if final_attempt else 0
        total_correct = final_attempt.total_correct if final_attempt else 0
        percent = round(total_correct / total_questions * 100) if total_questions else 0
        user = users.get(run.user_id)
        summaries[run.id] = {
            "id": run.id,
            "user_id": run.user_id,
            "username": user.login if user else None,
            "group_number": user.group_number if user else None,
            "list_number": user.list_number if user else None,
            "chapter_id": run.chapter_id,
            "chapter_title": run.chapter.title if run.chapter else None,
            "chapter_slug": run.chapter.slug if run.chapter else None,
            "status": run.status,
            "started_at": _iso(run.started_at),
            "completed_at": _iso(run.completed_at),
            "final_correct": total_correct,
            "final_total": total_questions,
            "final_percent": percent,
            "final_passed": percent >= FINAL_PASS_PERCENT if final_attempt else False,
            "timed_out": bool(final_attempt.timed_out) if final_attempt else False,
            "total_attempts": submitted_count,
            "extra_attempts": max(0, submitted_count - 3),
            "pearson_r": r_value,
            "pearson_r_display": format_r(r_value),
        }
    return summaries


def count_completed_runs(db: Session) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(ChapterRun).where(ChapterRun.status == "completed")
        )
        or 0
    )
