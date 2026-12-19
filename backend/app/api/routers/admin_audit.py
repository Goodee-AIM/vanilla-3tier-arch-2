# [추가] 작업 기록 조회 (관리자 전용)
from fastapi import APIRouter, Depends, Query, Response

from app.core.auth import require_admin
from app.services import audit_log, user_names  # [변경] 사용자 UUID → 아이디 표시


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
    actor_type: str | None = Query(None, pattern="^(admin|user|system)$"),  # [추가] 관리자/사용자 나눠 보기
):
    response.headers["Cache-Control"] = "no-store"
    logs = audit_log.list_logs(limit=limit, action=action, actor_type=actor_type)
    # [추가] 사용자 활동은 DB에 UUID만 있으므로 응답할 때 Keycloak 아이디로 바꿔 보여 줌(실패하면 그대로)
    user_names.fill_names(logs)  # [변경] 처리자에 더해 대상(Keycloak 사용자)도 아이디로
    return {"logs": logs}
