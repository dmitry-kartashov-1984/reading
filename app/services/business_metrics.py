"""Бизнес-метрики: воронка прохождения главы и качество выходного теста."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ChapterRun, StageAttempt, User
from app.services.content import FINAL_PASS_PERCENT


def _percent(part: int, total: int) -> float:
    return round(part / total * 100, 1) if total else 0.0


def build_business_metrics(db: Session) -> dict:
    student_filter = User.role == "student"

    students_total = int(
        db.scalar(select(func.count(User.id)).where(student_filter)) or 0
    )
    students_active = int(
        db.scalar(
            select(func.count(User.id)).where(student_filter, User.is_active.is_(True))
        )
        or 0
    )

    runs_started = int(
        db.scalar(
            select(func.count(ChapterRun.id))
            .join(User, ChapterRun.user_id == User.id)
            .where(student_filter)
        )
        or 0
    )
    runs_active = int(
        db.scalar(
            select(func.count(ChapterRun.id))
            .join(User, ChapterRun.user_id == User.id)
            .where(student_filter, ChapterRun.status == "in_progress")
        )
        or 0
    )
    runs_completed = int(
        db.scalar(
            select(func.count(ChapterRun.id))
            .join(User, ChapterRun.user_id == User.id)
            .where(student_filter, ChapterRun.status == "completed")
        )
        or 0
    )

    started_users = int(
        db.scalar(
            select(func.count(func.distinct(ChapterRun.user_id)))
            .join(User, ChapterRun.user_id == User.id)
            .where(student_filter)
        )
        or 0
    )
    completed_study_users = int(
        db.scalar(
            select(func.count(func.distinct(ChapterRun.user_id)))
            .join(User, ChapterRun.user_id == User.id)
            .where(
                student_filter,
                ChapterRun.stage.in_(("final_ready", "final_in_progress", "completed")),
            )
        )
        or 0
    )
    completed_final_users = int(
        db.scalar(
            select(func.count(func.distinct(ChapterRun.user_id)))
            .join(User, ChapterRun.user_id == User.id)
            .where(student_filter, ChapterRun.status == "completed")
        )
        or 0
    )
    passed_final_users = int(
        db.scalar(
            select(func.count(func.distinct(ChapterRun.user_id)))
            .join(User, ChapterRun.user_id == User.id)
            .join(StageAttempt, StageAttempt.run_id == ChapterRun.id)
            .where(
                student_filter,
                StageAttempt.stage == "final",
                StageAttempt.status == "submitted",
                StageAttempt.total_questions.is_not(None),
                StageAttempt.total_questions > 0,
                StageAttempt.total_correct * 100
                >= StageAttempt.total_questions * FINAL_PASS_PERCENT,
            )
        )
        or 0
    )

    study_attempts = int(
        db.scalar(
            select(func.count(StageAttempt.id))
            .join(ChapterRun, StageAttempt.run_id == ChapterRun.id)
            .join(User, ChapterRun.user_id == User.id)
            .where(
                student_filter,
                StageAttempt.stage == "study",
                StageAttempt.status == "submitted",
            )
        )
        or 0
    )

    final_rows = db.execute(
        select(
            StageAttempt.total_correct,
            StageAttempt.total_questions,
            StageAttempt.timed_out,
        )
        .join(ChapterRun, StageAttempt.run_id == ChapterRun.id)
        .join(User, ChapterRun.user_id == User.id)
        .where(
            student_filter,
            StageAttempt.stage == "final",
            StageAttempt.status == "submitted",
            StageAttempt.total_questions.is_not(None),
            StageAttempt.total_questions > 0,
        )
    ).all()
    final_attempts = len(final_rows)
    passed_final_attempts = sum(
        1
        for correct, total, _timed_out in final_rows
        if (correct or 0) * 100 >= (total or 0) * FINAL_PASS_PERCENT
    )
    timed_out_finals = sum(1 for _correct, _total, timed_out in final_rows if timed_out)
    avg_final_percent = (
        round(
            sum((correct or 0) / total * 100 for correct, total, _ in final_rows)
            / final_attempts,
            1,
        )
        if final_attempts
        else 0.0
    )

    funnel_steps = [
        ("registered", "Зарегистрированы", students_total),
        ("started_chapter", "Начали прохождение главы", started_users),
        ("completed_study", "Завершили изучение параграфов", completed_study_users),
        ("completed_final", "Завершили выходной тест", completed_final_users),
        ("passed_final", "Сдали выходной тест (≥ 75%)", passed_final_users),
    ]
    funnel = []
    previous = None
    for key, label, count in funnel_steps:
        funnel.append(
            {
                "key": key,
                "label": label,
                "count": int(count),
                "from_previous_percent": None if previous is None else _percent(int(count), int(previous)),
                "from_registered_percent": _percent(int(count), students_total),
            }
        )
        previous = count

    return {
        "students_total": students_total,
        "students_active": students_active,
        "runs": {
            "started": runs_started,
            "active": runs_active,
            "completed": runs_completed,
            "completion_rate_percent": _percent(runs_completed, runs_started),
            "avg_per_student": round(runs_started / students_total, 2) if students_total else 0.0,
        },
        "funnel": funnel,
        "final": {
            "attempts": final_attempts,
            "passed_attempts": passed_final_attempts,
            "pass_rate_percent": _percent(passed_final_attempts, final_attempts),
            "avg_percent": avg_final_percent,
            "timed_out": timed_out_finals,
            "attempts_per_pass_rate_note": "учитываются только завершённые выходные попытки студентов",
        },
        "engagement": {
            "study_attempts": study_attempts,
            "avg_study_attempts_per_started_run": round(study_attempts / runs_started, 2)
            if runs_started
            else 0.0,
        },
        "thresholds": {"final_pass_percent": FINAL_PASS_PERCENT},
    }
