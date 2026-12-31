from fastapi import APIRouter, Query

from app.deps import AdminUser
from app.services.audit_log import read_audit_entries

router = APIRouter(prefix="/api/admin/audit-log", tags=["admin-audit"])


@router.get("")
def list_audit_log(
    _admin: AdminUser,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    username: str | None = Query(None, max_length=80),
    correct: bool | None = Query(None),
) -> dict:
    items, total = read_audit_entries(
        limit=limit, offset=offset, username=username, correct=correct
    )
    return {"items": items, "total": total, "limit": limit, "offset": offset}
