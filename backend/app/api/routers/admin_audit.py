# [추가] 작업 기록 조회 (관리자 전용)
from fastapi import APIRouter, Depends, Query, Response

from app.core.auth import require_admin
from app.services import audit_log


router = APIRouter(
    prefix="/api/admin/audit-logs",
    tags=["Admin Audit"],
    dependencies=[Depends(require_admin)],
)


@router.get("")
def list_audit_logs(
    response: Response,
    limit: int = Query(100, ge=1, le=audit_log.MAX_LIMIT),
    action: str | None = Query(None, max_length=40),
):
    response.headers["Cache-Control"] = "no-store"
    return {"logs": audit_log.list_logs(limit=limit, action=action)}
