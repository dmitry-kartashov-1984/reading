from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.deps import CurrentUser, DbSession
from app.models import User, UserSession
from app.schemas import (
    AuthResponse,
    LoginRequest,
    PasswordChangeRequest,
    RegisterRequest,
    UserOut,
)
from app.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.services.content import make_login
from app.timeutils import utcnow

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def _auth_response(db: DbSession, user: User, response: Response, status_code: int) -> AuthResponse:
    settings = get_settings()
    token = generate_session_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_session_token(token),
            expires_at=utcnow() + timedelta(hours=settings.session_ttl_hours),
        )
    )
    db.commit()
    db.refresh(user)
    response.status_code = status_code
    _set_cookie(response, token)
    return AuthResponse(user=UserOut.model_validate(user), access_token=token)


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, response: Response, db: DbSession) -> AuthResponse:
    login = make_login(payload.group_number, payload.list_number)
    existing = db.scalar(
        select(User.id).where(
            (User.login == login)
            | ((User.group_number == payload.group_number) & (User.list_number == payload.list_number))
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="Пользователь с такими группой и номером уже существует")

    user = User(
        group_number=payload.group_number,
        list_number=payload.list_number,
        login=login,
        password_hash=hash_password(payload.password),
        role="student",
        is_active=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Пользователь с такими группой и номером уже существует"
        ) from None
    return _auth_response(db, user, response, status.HTTP_201_CREATED)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, response: Response, db: DbSession) -> AuthResponse:
    login_value = make_login(payload.group_number, payload.list_number)
    user = db.scalar(select(User).where(User.login == login_value))
    if user is None or not verify_password(user.password_hash, payload.password):
        raise HTTPException(status_code=401, detail="Неверный номер группы, номер в списке или пароль")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Учётная запись отключена администратором")
    return _auth_response(db, user, response, status.HTTP_200_OK)


@router.post("/logout")
def logout(
    request: Request, response: Response, db: DbSession, current: CurrentUser
) -> dict:
    session = getattr(request.state, "session", None)
    if session is not None:
        session.revoked_at = utcnow()
        db.commit()
    response.delete_cookie(key=get_settings().session_cookie_name, path="/")
    return {"detail": "Вы вышли из системы"}


@router.get("/me", response_model=UserOut)
def me(current: CurrentUser) -> User:
    return current


@router.patch("/password")
def change_password(
    payload: PasswordChangeRequest,
    request: Request,
    db: DbSession,
    current: CurrentUser,
) -> dict:
    if not verify_password(current.password_hash, payload.current_password):
        raise HTTPException(status_code=400, detail="Текущий пароль указан неверно")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="Новый пароль должен отличаться от текущего")
    current.password_hash = hash_password(payload.new_password)
    session = getattr(request.state, "session", None)
    stmt = update(UserSession).where(
        UserSession.user_id == current.id,
        UserSession.revoked_at.is_(None),
    )
    if session is not None:
        stmt = stmt.where(UserSession.id != session.id)
    db.execute(stmt.values(revoked_at=utcnow()))
    db.commit()
    return {"detail": "Пароль изменён, остальные сессии завершены"}
