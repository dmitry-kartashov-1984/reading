from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.deps import AdminUser, DbSession
from app.models import User
from app.schemas import AdminUserCreate, AdminUserUpdate, UserOut
from app.security import hash_password
from app.services.content import make_login

router = APIRouter(prefix="/api/admin/users", tags=["admin-users"])


@router.get("")
def list_users(
    db: DbSession,
    _admin: AdminUser,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    role: str | None = Query(None, pattern="^(student|admin)$"),
    q: str | None = Query(None, max_length=80),
) -> dict:
    filters = []
    if role:
        filters.append(User.role == role)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        filters.append(or_(User.login.ilike(needle), User.group_number.ilike(needle)))

    total = db.scalar(select(func.count()).select_from(User).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(User)
            .where(*filters)
            .order_by(User.created_at.desc(), User.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return {
        "items": [UserOut.model_validate(user).model_dump(mode="json") for user in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: DbSession, _admin: AdminUser) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    return user


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(payload: AdminUserCreate, db: DbSession, _admin: AdminUser) -> User:
    login_value = make_login(payload.group_number, payload.list_number)
    existing = db.scalar(
        select(User.id).where(
            (User.login == login_value)
            | ((User.group_number == payload.group_number) & (User.list_number == payload.list_number))
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="Пользователь с такими группой и номером уже существует")
    user = User(
        group_number=payload.group_number,
        list_number=payload.list_number,
        login=login_value,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Пользователь с такими группой и номером уже существует"
        ) from None
    db.refresh(user)
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int, payload: AdminUserUpdate, db: DbSession, admin: AdminUser
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    changes = payload.model_dump(exclude_unset=True)
    if user.id == admin.id:
        if changes.get("role") == "student":
            raise HTTPException(status_code=400, detail="Нельзя снять роль администратора с себя")
        if changes.get("is_active") is False:
            raise HTTPException(status_code=400, detail="Нельзя отключить собственную учётную запись")

    new_group = changes.get("group_number", user.group_number)
    new_list = changes.get("list_number", user.list_number)
    if "group_number" in changes or "list_number" in changes:
        new_login = make_login(new_group, new_list)
        conflict = db.scalar(
            select(User.id).where(
                User.id != user.id,
                (User.login == new_login)
                | ((User.group_number == new_group) & (User.list_number == new_list)),
            )
        )
        if conflict is not None:
            raise HTTPException(
                status_code=409, detail="Пользователь с такими группой и номером уже существует"
            )
        user.group_number = new_group
        user.list_number = new_list
        user.login = new_login

    if changes.get("password"):
        user.password_hash = hash_password(changes["password"])
    if "role" in changes and changes["role"] is not None:
        user.role = changes["role"]
    if "is_active" in changes and changes["is_active"] is not None:
        user.is_active = changes["is_active"]

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Пользователь с такими группой и номером уже существует"
        ) from None
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, db: DbSession, admin: AdminUser) -> Response:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Нельзя удалить собственную учётную запись")
    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
