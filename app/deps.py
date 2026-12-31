from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User, UserSession
from app.security import hash_session_token
from app.timeutils import as_utc, utcnow

bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def _unauthorized(detail: str = "Требуется вход в систему") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def resolve_token(request: Request, credentials: HTTPAuthorizationCredentials | None) -> str | None:
    if credentials is not None and credentials.scheme.lower() == "bearer":
        return credentials.credentials
    return request.cookies.get(get_settings().session_cookie_name)


def get_current_user(
    request: Request,
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> User:
    token = resolve_token(request, credentials)
    if not token:
        raise _unauthorized()

    session = db.scalar(
        select(UserSession).where(UserSession.token_hash == hash_session_token(token))
    )
    if session is None or session.revoked_at is not None:
        raise _unauthorized("Сессия недействительна")
    if as_utc(session.expires_at) <= utcnow():
        raise _unauthorized("Срок действия сессии истёк")

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise _unauthorized("Учётная запись недоступна")
    request.state.session = session
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недостаточно прав: нужна роль администратора",
        )
    return user


AdminUser = Annotated[User, Depends(require_admin)]
