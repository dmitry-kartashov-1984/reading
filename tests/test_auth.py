from sqlalchemy import select

from app.models import User
from tests.helpers import (
    ADMIN_PASSWORD,
    STUDENT_PASSWORD,
    login_admin,
    register_student,
    seed_all,
)


def test_register_hashes_password_sets_cookie_and_logout(client, db):
    response = client.post(
        "/api/auth/register",
        json={"group_number": " иу7-21б ", "list_number": 7, "password": "VeryStrongPass1"},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["user"]["login"] == "ИУ7-21Б-7"
    assert payload["user"]["role"] == "student"
    assert payload["token_type"] == "bearer"
    assert "access_token" in payload
    set_cookie = response.headers.get("set-cookie", "")
    assert "HttpOnly" in set_cookie
    assert "spektr_session=" in set_cookie

    user = db.scalar(select(User).where(User.login == "ИУ7-21Б-7"))
    assert user is not None
    assert user.password_hash.startswith("$argon2")
    assert "VeryStrongPass1" not in user.password_hash

    me_response = client.get("/api/auth/me")
    assert me_response.status_code == 200
    assert me_response.json()["login"] == "ИУ7-21Б-7"

    logout_response = client.post("/api/auth/logout")
    assert logout_response.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_duplicate_registration_and_validation(client):
    register_student(client, group="ИУ7-21Б", number=3)
    duplicate = client.post(
        "/api/auth/register",
        json={"group_number": "иу7-21б", "list_number": 3, "password": "another-pass-1"},
    )
    assert duplicate.status_code == 409

    short_password = client.post(
        "/api/auth/register",
        json={"group_number": "ИУ7-22", "list_number": 1, "password": "short"},
    )
    assert short_password.status_code == 422

    bad_group = client.post(
        "/api/auth/register",
        json={"group_number": "!!", "list_number": 1, "password": "long-enough-pass"},
    )
    assert bad_group.status_code == 422


def test_login_errors_and_password_change(client, db):
    register_student(client, group="ПИ-11", number=2, password=STUDENT_PASSWORD)
    client.post("/api/auth/logout")

    wrong = client.post(
        "/api/auth/login",
        json={"group_number": "ПИ-11", "list_number": 2, "password": "wrong-password"},
    )
    assert wrong.status_code == 401

    ok = client.post(
        "/api/auth/login",
        json={"group_number": "пи-11", "list_number": 2, "password": STUDENT_PASSWORD},
    )
    assert ok.status_code == 200
    assert ok.json()["user"]["login"] == "ПИ-11-2"

    wrong_current = client.patch(
        "/api/auth/password",
        json={"current_password": "nope", "new_password": "new-strong-pass"},
    )
    assert wrong_current.status_code == 400

    changed = client.patch(
        "/api/auth/password",
        json={"current_password": STUDENT_PASSWORD, "new_password": "new-strong-pass"},
    )
    assert changed.status_code == 200
    assert client.get("/api/auth/me").status_code == 200

    client.post("/api/auth/logout")
    old_login = client.post(
        "/api/auth/login",
        json={"group_number": "ПИ-11", "list_number": 2, "password": STUDENT_PASSWORD},
    )
    assert old_login.status_code == 401
    new_login = client.post(
        "/api/auth/login",
        json={"group_number": "ПИ-11", "list_number": 2, "password": "new-strong-pass"},
    )
    assert new_login.status_code == 200


def test_admin_user_crud_and_permissions(client, db):
    from fastapi.testclient import TestClient
    from app.main import app

    seed_all(db)
    student_client = TestClient(app)
    register_student(student_client, group="ИС-1", number=1)
    assert student_client.get("/api/admin/users").status_code == 403

    admin_client = TestClient(app)
    admin = login_admin(admin_client)
    assert admin["user"]["role"] == "admin"

    listing = admin_client.get("/api/admin/users", params={"limit": 1, "offset": 0})
    assert listing.status_code == 200
    assert listing.json()["total"] == 2
    assert len(listing.json()["items"]) == 1

    created = admin_client.post(
        "/api/admin/users",
        json={"group_number": "ИС-2", "list_number": 5, "password": "created-pass-1", "role": "student"},
    )
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]
    assert created.json()["login"] == "ИС-2-5"

    duplicate = admin_client.post(
        "/api/admin/users",
        json={"group_number": "ис-2", "list_number": 5, "password": "created-pass-1"},
    )
    assert duplicate.status_code == 409

    patched = admin_client.patch(
        f"/api/admin/users/{user_id}",
        json={"list_number": 6, "role": "admin", "password": "patched-pass-1"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["login"] == "ИС-2-6"
    assert patched.json()["role"] == "admin"

    login_patched = TestClient(app).post(
        "/api/auth/login",
        json={"group_number": "ИС-2", "list_number": 6, "password": "patched-pass-1"},
    )
    assert login_patched.status_code == 200

    admin_id = admin["user"]["id"]
    assert admin_client.patch(f"/api/admin/users/{admin_id}", json={"role": "student"}).status_code == 400
    assert admin_client.delete(f"/api/admin/users/{admin_id}").status_code == 400
    assert admin_client.delete(f"/api/admin/users/{user_id}").status_code == 204
    assert admin_client.get(f"/api/admin/users/{user_id}").status_code == 404


def test_login_works_with_bearer_token(client, db):
    seed_all(db)
    response = client.post(
        "/api/auth/login",
        json={"group_number": "admin", "list_number": 1, "password": ADMIN_PASSWORD},
    )
    token = response.json()["access_token"]
    fresh = client.__class__.__mro__  # noqa: F841
    from fastapi.testclient import TestClient
    from app.main import app

    bearer_client = TestClient(app)
    me = bearer_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["login"] == "ADMIN-1"
