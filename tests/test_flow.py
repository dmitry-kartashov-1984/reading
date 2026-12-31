import json
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import get_settings
from app.models import (
    AttemptAnswer,
    Block,
    FinalTestItem,
    Paragraph,
    Question,
    StageAttempt,
)
from app.services.correlation import pearson
from app.timeutils import utcnow
from tests.helpers import (
    STUDENT_PASSWORD,
    answer_rows_count,
    answers_for,
    attempt_questions,
    login_admin,
    register_student,
    seed_all,
    start_paragraph,
    start_run,
    submit,
)


def _questions_by_block(db) -> dict[tuple[int, int], list[Question]]:
    rows = db.scalars(
        select(Question)
        .join(Block, Question.block_id == Block.id)
        .join(Paragraph, Block.paragraph_id == Paragraph.id)
        .where(Question.kind == "regular")
        .order_by(Paragraph.num, Block.num, Question.position)
    ).all()
    mapping: dict[tuple[int, int], list[Question]] = {}
    for question in rows:
        paragraph = db.get(Paragraph, db.get(Block, question.block_id).paragraph_id)
        block = db.get(Block, question.block_id)
        mapping.setdefault((paragraph.num, block.num), []).append(question)
    return mapping


def _submit_with_correct(client, db, payload, correct_ids):
    return submit(client, payload["id"], answers_for(payload, db, set(correct_ids)))


def _complete_study_all_correct(client, db, run_id):
    state = client.get(f"/api/runs/{run_id}").json()
    while state["run"]["stage"] == "study":
        paragraph = next(item for item in state["paragraphs"] if item["status"] == "active")
        payload = start_paragraph(client, run_id, paragraph["id"])
        response = _submit_with_correct(
            client, db, payload, [q["id"] for q in attempt_questions(payload)]
        )
        assert response.status_code == 200, response.text
        assert response.json()["failed_block_ids"] == []
        advanced = client.post(f"/api/runs/{run_id}/advance")
        assert advanced.status_code == 200, advanced.text
        state = advanced.json()
    return state


def test_full_flow_adaptive_final_results_and_audit(client, db, tmp_path):
    seed_all(db)
    register_student(client, group="ИУ7-21Б", number=1)
    student = TestClient(client.app)

    register_student(student, group="ИУ7-21Б", number=2)
    # Вернём первого студента: TestClient(app) не имеет cookie второго.
    first = TestClient(client.app)
    from tests.helpers import login_student

    login_student(first, group="ИУ7-21Б", number=1)

    chapters = first.get("/api/chapters").json()
    assert chapters["total"] == 1
    chapter = first.get("/api/chapters/sky-colors").json()
    assert chapter["stats"]["paragraphs"] == 2
    assert chapter["stats"]["blocks"] == 6
    assert chapter["stats"]["stage_questions"] == 24
    assert chapter["stats"]["final_questions"] == 12
    assert "prompt" not in first.get("/api/chapters/sky-colors").text

    first_run = first.post("/api/chapters/1/runs")
    assert first_run.status_code == 201, first_run.text
    state = first_run.json()
    run_id = state["run"]["id"]
    assert state["run"]["stage"] == "study"
    assert state["run"]["current_paragraph_id"] == state["paragraphs"][0]["id"]
    assert state["resumed"] is False
    same = first.post("/api/chapters/1/runs")
    assert same.status_code == 200
    assert same.json()["run"]["id"] == run_id
    assert same.json()["resumed"] is True

    intruder = TestClient(client.app)
    register_student(intruder, group="ИУ7-21Б", number=3)
    assert intruder.get(f"/api/runs/{run_id}").status_code == 404

    p1, p2 = state["paragraphs"]
    assert first.post(f"/api/runs/{run_id}/final/start").status_code == 409
    assert first.post(f"/api/runs/{run_id}/paragraphs/{p2['id']}/attempts").status_code == 409

    qmap = _questions_by_block(db)
    # --- Параграф 1: первый абзац и третий — верно, второй — 2 из 4 ---
    attempt1 = start_paragraph(first, run_id, p1["id"])
    assert attempt1["stage"] == "study"
    assert len(attempt1["blocks"]) == 3
    assert len(attempt_questions(attempt1)) == 12
    assert "correct" not in json.dumps(attempt1).lower()
    assert "key_hash" not in json.dumps(attempt1).lower()

    incomplete = submit(first, attempt1["id"], answers_for(attempt1, db, set())[:-1])
    assert incomplete.status_code == 400
    assert "все вопросы" in incomplete.json()["detail"].lower()

    p1_b1, p1_b2, p1_b3 = qmap[(1, 1)], qmap[(1, 2)], qmap[(1, 3)]
    correct_ids = {
        *(q.id for q in p1_b1),
        p1_b2[0].id,
        p1_b2[1].id,
        *(q.id for q in p1_b3),
    }
    result1 = _submit_with_correct(first, db, attempt1, correct_ids)
    assert result1.status_code == 200, result1.text
    result1 = result1.json()
    assert result1["passed"] is False
    assert result1["failed_block_ids"] == [p1["blocks"][1]["id"]]
    by_block = {item["block_id"]: item for item in result1["blocks"]}
    assert by_block[p1["blocks"][0]["id"]]["correct"] == 4
    assert by_block[p1["blocks"][1]["id"]]["correct"] == 2
    assert by_block[p1["blocks"][1]["id"]]["passed"] is False
    assert by_block[p1["blocks"][2]["id"]]["passed"] is True
    assert first.post(f"/api/runs/{run_id}/advance").status_code == 409
    assert answer_rows_count(db) == 12

    log_path = Path(get_settings().log_file)
    lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 12
    assert lines[0]["username"] == "ИУ7-21Б-1"
    assert {"user_id", "question", "answer", "correct"}.issubset(lines[0])

    # Повтор только по проваленному абзацу.
    retry1 = start_paragraph(first, run_id, p1["id"])
    assert len(retry1["blocks"]) == 1
    assert retry1["blocks"][0]["id"] == p1["blocks"][1]["id"]
    assert retry1["blocks"][0]["attempt_no"] == 2
    retry1_result = _submit_with_correct(
        first, db, retry1, [q.id for q in qmap[(1, 2)]]
    )
    assert retry1_result.status_code == 200, retry1_result.text
    assert retry1_result.json()["failed_block_ids"] == []
    advanced = first.post(f"/api/runs/{run_id}/advance")
    assert advanced.status_code == 200
    state = advanced.json()
    assert state["run"]["current_paragraph_id"] == p2["id"]
    assert state["last_attempt"] is None

    # --- Параграф 2: первый абзац не сдан (2/4), затем 3/4 с неверным выходным q4 ---
    q_p2_b1, q_p2_b2, q_p2_b3 = qmap[(2, 1)], qmap[(2, 2)], qmap[(2, 3)]
    attempt2 = start_paragraph(first, run_id, p2["id"])
    correct2 = {
        q_p2_b1[0].id,
        q_p2_b1[2].id,
        q_p2_b2[0].id,
        q_p2_b2[1].id,
        q_p2_b2[2].id,
        *(q.id for q in q_p2_b3),
    }
    result2 = _submit_with_correct(first, db, attempt2, correct2).json()
    assert result2["passed"] is False
    assert result2["failed_block_ids"] == [p2["blocks"][0]["id"]]

    retry2 = start_paragraph(first, run_id, p2["id"])
    assert [b["id"] for b in retry2["blocks"]] == [p2["blocks"][0]["id"]]
    # q2 (позиция 2) — верно, q4 (позиция 4) — неверно, итого 3 из 4.
    retry_correct = {q_p2_b1[0].id, q_p2_b1[1].id, q_p2_b1[2].id}
    retry2_result = _submit_with_correct(first, db, retry2, retry_correct)
    assert retry2_result.status_code == 200, retry2_result.text
    assert retry2_result.json()["passed"] is True
    advanced = first.post(f"/api/runs/{run_id}/advance")
    assert advanced.status_code == 200
    state = advanced.json()
    assert state["run"]["stage"] == "final_ready"
    assert state["run"]["current_paragraph_id"] is None
    assert all(paragraph["status"] == "done" for paragraph in state["paragraphs"])

    # --- Выходной тест: 12 вопросов, адаптивная замена двух неверных ---
    final_payload = first.post(f"/api/runs/{run_id}/final/start")
    assert final_payload.status_code == 200, final_payload.text
    final_payload = final_payload.json()
    assert final_payload["stage"] == "final"
    assert final_payload["status"] == "in_progress"
    assert len(final_payload["questions"]) == 12
    assert 850 <= final_payload["remaining_seconds"] <= 900
    final_text = json.dumps(final_payload, ensure_ascii=False)
    assert "replacement" not in final_text
    assert "base_question" not in final_text
    assert "correct" not in final_text.lower()

    items = list(
        db.scalars(
            select(FinalTestItem)
            .where(FinalTestItem.attempt_id == final_payload["id"])
            .order_by(FinalTestItem.position)
        ).all()
    )
    assert len(items) == 12
    replaced = [item for item in items if item.replacement_used]
    assert len(replaced) == 2
    assert {item.base_question_id for item in replaced} == {q_p2_b1[3].id, q_p2_b2[3].id}
    assert [item.position for item in replaced] == [8, 10]
    for item in replaced:
        replacement = db.scalar(
            select(Question).where(Question.replaces_question_id == item.base_question_id)
        )
        assert item.question_id == replacement.id
    kept = [item for item in items if not item.replacement_used]
    assert all(item.question_id == item.base_question_id for item in kept)
    assert [q["id"] for q in final_payload["questions"]] == [item.question_id for item in items]

    state = first.get(f"/api/runs/{run_id}").json()
    assert state["run"]["stage"] == "final_in_progress"
    assert state["final_attempt"]["attempt_id"] == final_payload["id"]

    # Черновик и отправка.
    first_two = final_payload["questions"][:2]
    draft = first.patch(
        f"/api/attempts/{final_payload['id']}/draft",
        json={"question_id": first_two[0]["id"], "option_id": first_two[0]["options"][0]["id"]},
    )
    assert draft.status_code == 200 and draft.json()["answered_count"] == 1
    from tests.helpers import correct_option_id

    draft = first.patch(
        f"/api/attempts/{final_payload['id']}/draft",
        json={"question_id": first_two[1]["id"], "option_id": correct_option_id(db, first_two[1]["id"])},
    )
    assert draft.status_code == 200 and draft.json()["answered_count"] == 2
    bad_draft = first.patch(
        f"/api/attempts/{final_payload['id']}/draft",
        json={"question_id": first_two[0]["id"], "option_id": 999999},
    )
    assert bad_draft.status_code == 400

    all_final_correct = [q["id"] for q in final_payload["questions"]]
    final_result = submit(
        first, final_payload["id"], answers_for(final_payload, db, set(all_final_correct))
    )
    assert final_result.status_code == 200, final_result.text
    final_result = final_result.json()
    assert final_result["status"] == "submitted"
    assert final_result["timed_out"] is False
    assert final_result["total_correct"] == 12
    assert final_result["total_questions"] == 12
    assert final_result["percent"] == 100
    assert final_result["passed"] is True
    assert len(final_result["blocks"]) == 6
    assert all(block["total"] == 2 and block["correct"] == 2 for block in final_result["blocks"])

    state = first.get(f"/api/runs/{run_id}").json()
    assert state["run"]["status"] == "completed"
    assert state["run"]["stage"] == "completed"

    # Повторная отправка и повторный выходной тест запрещены.
    assert first.post(f"/api/runs/{run_id}/final/start").status_code == 409
    assert first.post(f"/api/runs/{run_id}/advance").status_code == 409
    assert submit(first, final_payload["id"], []).status_code == 409

    # Аудит: 12 + 4 + 12 + 4 + 12 = 44 записи.
    lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 44
    assert {entry["correct"] for entry in lines} == {True, False}
    assert all(entry["username"] == "ИУ7-21Б-1" for entry in lines)

    # Результаты и аналитика.
    report_response = first.get(f"/api/runs/{run_id}/results")
    assert report_response.status_code == 200, report_response.text
    report = report_response.json()
    summary = report["summary"]
    assert summary["final"]["correct"] == 12
    assert summary["final"]["percent"] == 100
    assert summary["final"]["passed"] is True
    assert summary["total_attempts"] == 5
    assert summary["extra_attempts"] == 2
    assert summary["max_attempts"] == 3
    assert len(report["blocks"]) == 6
    assert len(report["attempts"]) == 5
    assert len(report["chart"]["block_series"]) == 6
    assert len(report["chart"]["average_series"]) == 3
    assert report["chart"]["pearson_r"] == summary["pearson_r"]
    flat_points = [
        point for series in report["chart"]["block_series"] for point in series["points"]
    ]
    assert pearson(
        [float(point["attempt"]) for point in flat_points],
        [float(point["pct"]) for point in flat_points],
    ) is not None

    by_key = {(b["paragraph_num"], b["block_num"]): b for b in report["blocks"]}
    assert [h["percent"] for h in by_key[(1, 2)]["history"]] == [50, 100, 100]
    assert [h["percent"] for h in by_key[(2, 1)]["history"]] == [50, 75, 100]
    assert [h["block_attempt_no"] for h in by_key[(1, 2)]["history"]] == [1, 2, 3]
    assert report["heatmap"]["iterations"] == 3

    history = first.get("/api/results").json()
    assert history["total"] == 1
    assert history["items"][0]["final_percent"] == 100
    assert history["items"][0]["total_attempts"] == 5

    # Новая попытка главы разрешена после завершения предыдущей.
    new_run = first.post("/api/chapters/1/runs")
    assert new_run.status_code == 201
    assert new_run.json()["run"]["id"] != run_id

    # Проверка прав администратора, журнала и запрета удаления использованного вопроса.
    admin_client = TestClient(client.app)
    login_admin(admin_client)
    admin_results = admin_client.get("/api/admin/results").json()
    assert admin_results["total"] == 1
    assert admin_results["items"][0]["username"] == "ИУ7-21Б-1"
    audit = admin_client.get("/api/admin/audit-log", params={"limit": 5, "offset": 0}).json()
    assert audit["total"] == 44
    assert len(audit["items"]) == 5
    wrong_only = admin_client.get(
        "/api/admin/audit-log", params={"username": "иу7-21б-1", "correct": False}
    ).json()
    assert wrong_only["total"] == 6
    assert all(item["correct"] is False for item in wrong_only["items"])
    assert all("question" in item and "answer" in item for item in wrong_only["items"])
    assert admin_client.delete(f"/api/admin/questions/{p1_b1[0].id}").status_code == 409
    assert admin_client.get("/api/admin/overview").json()["users"] == 4


def test_final_timer_expires_and_grades_saved_draft(client, db):
    seed_all(db)
    register_student(client, group="ТМ-41", number=5)
    state = start_run(client)
    run_id = state["run"]["id"]
    state = _complete_study_all_correct(client, db, run_id)
    assert state["run"]["stage"] == "final_ready"

    final_payload = client.post(f"/api/runs/{run_id}/final/start")
    assert final_payload.status_code == 200, final_payload.text
    final_payload = final_payload.json()
    assert final_payload["stage"] == "final"
    assert len(final_payload["questions"]) == 12

    first_question, second_question = final_payload["questions"][:2]
    from tests.helpers import correct_option_id

    saved = client.patch(
        f"/api/attempts/{final_payload['id']}/draft",
        json={"question_id": first_question["id"], "option_id": correct_option_id(db, first_question["id"])},
    )
    assert saved.status_code == 200 and saved.json()["expired"] is False

    attempt = db.scalar(
        select(StageAttempt).where(
            StageAttempt.run_id == run_id, StageAttempt.stage == "final"
        )
    )
    assert attempt is not None
    attempt.deadline_at = utcnow() - timedelta(seconds=1)
    db.commit()

    expired = client.patch(
        f"/api/attempts/{final_payload['id']}/draft",
        json={"question_id": second_question["id"], "option_id": second_question["options"][0]["id"]},
    )
    assert expired.status_code == 200, expired.text
    body = expired.json()
    assert body["expired"] is True
    result = body["attempt"]
    assert result["status"] == "submitted"
    assert result["timed_out"] is True
    assert result["total_correct"] == 1
    assert result["total_questions"] == 12
    assert result["percent"] == 8
    assert result["passed"] is False

    db.expire_all()
    answers = list(db.scalars(select(AttemptAnswer).where(AttemptAnswer.attempt_id == final_payload["id"])).all())
    assert len(answers) == 12
    assert sum(1 for a in answers if a.selected_option_id is None) == 11
    assert sum(1 for a in answers if a.is_correct) == 1
    assert attempt.timed_out is True

    lines = [
        json.loads(line)
        for line in Path(get_settings().log_file).read_text(encoding="utf-8").splitlines()
    ]
    assert len(lines) == 36
    final_logs = lines[-12:]
    assert sum(1 for entry in final_logs if entry["answered"] is False) == 11
    assert sum(1 for entry in final_logs if entry["correct"] is True) == 1

    state = client.get(f"/api/runs/{run_id}").json()
    assert state["run"]["status"] == "completed"
    second_submit = submit(client, final_payload["id"], [])
    assert second_submit.status_code == 409
    report = client.get(f"/api/runs/{run_id}/results").json()
    assert report["summary"]["final"]["timed_out"] is True
    assert report["summary"]["final"]["percent"] == 8
    assert report["summary"]["final"]["passed"] is False


def test_surrender_and_access_errors(client, db):
    seed_all(db)
    register_student(client, group="ММ-11", number=1)
    state = start_run(client)
    run_id = state["run"]["id"]
    paragraph = state["paragraphs"][0]
    assert client.post(f"/api/runs/{run_id}/surrender").status_code == 409
    attempt = start_paragraph(client, run_id, paragraph["id"])
    result = submit(client, attempt["id"], answers_for(attempt, db, set())).json()
    assert len(result["failed_block_ids"]) == 3
    surrendered = client.post(f"/api/runs/{run_id}/surrender")
    assert surrendered.status_code == 200, surrendered.text
    state = surrendered.json()
    assert state["run"]["current_paragraph_id"] == state["paragraphs"][1]["id"]
    assert state["paragraphs"][0]["status"] == "done"

    # Второй параграф сдать без попытки нельзя.
    assert client.post(f"/api/runs/{run_id}/advance").status_code == 409
    other = TestClient(client.app)
    register_student(other, group="ММ-11", number=2)
    assert other.post(f"/api/runs/{run_id}/surrender").status_code == 404
    assert other.get(f"/api/attempts/{attempt['id']}").status_code == 404
    assert other.get(f"/api/runs/{run_id}/results").status_code == 404
