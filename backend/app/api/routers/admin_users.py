from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response  # [변경] 작업 기록용, 결과 메일용 import 추가
from pydantic import BaseModel

from app.core.auth import require_admin
from app.services import audit_log, mailer  # [추가] 작업 기록, 결과 메일
from app.services.keycloak_admin import KeycloakAdmin


router = APIRouter(
    prefix="/api/admin/users",
    tags=["Admin Users"],
    dependencies=[Depends(require_admin)],
)


class ApproveUserRequest(BaseModel):
    role: Literal["aim-user", "aim-admin"]


# [추가] 회원 목록(보기만). 관리자·일반·대기·거절됨, 최근 가입 먼저
@router.get("")
def list_members(response: Response):
    from app.services import member_list

    response.headers["Cache-Control"] = "no-store"
    return {"users": member_list.list_members(KeycloakAdmin())}


@router.get("/pending")
def list_pending_users(response: Response):
    response.headers["Cache-Control"] = "no-store"

    keycloak = KeycloakAdmin()

    return {
        "users": keycloak.list_pending_users()
    }


@router.post("/{user_id}/approve")
def approve_user(
    user_id: UUID,
    payload: ApproveUserRequest,
    request: Request,  # [추가] 출발지 IP 기록용
    background: BackgroundTasks,  # [추가] 결과 메일은 응답 뒤에 보냄(승인 속도·결과에 영향 없음)
    admin: dict = Depends(require_admin),
):
    keycloak = KeycloakAdmin()

    # [변경] 결과를 바로 반환하지 않고 기록 후 반환. 실패도 기록
    try:
        result = keycloak.approve_user(
            user_id=str(user_id),
            role_name=payload.role,
            approver_id=admin["id"],
        )
    except HTTPException as exc:
        _record("user.approve", "failed", admin, request, str(user_id), None, f"role={payload.role} http={exc.status_code}")
        raise

    _record("user.approve", "success", admin, request, str(user_id), result.get("username"), f"role={payload.role}")
    background.add_task(mailer.send_signup_result, str(user_id), "approve", payload.role)  # [추가] 가입자에게 승인 메일
    return result

# 승인 대기 회원 가입 거절
@router.post("/{user_id}/reject")
def reject_user(
    user_id: UUID,
    request: Request,  # [추가] 출발지 IP 기록용
    background: BackgroundTasks,  # [추가] 결과 메일은 응답 뒤에 보냄
    admin: dict = Depends(require_admin),
):
    keycloak = KeycloakAdmin()

    # [변경] 결과를 바로 반환하지 않고 기록 후 반환. 실패도 기록
    try:
        result = keycloak.reject_user(
            user_id=str(user_id),
            rejector_id=admin["id"],
        )
    except HTTPException as exc:
        _record("user.reject", "failed", admin, request, str(user_id), None, f"http={exc.status_code}")
        raise

    _record("user.reject", "success", admin, request, str(user_id), result.get("username"), None)
    background.add_task(mailer.send_signup_result, str(user_id), "reject")  # [추가] 가입자에게 거절 메일
    return result


# [추가] 승인·거절 기록 한 줄. 기록 실패는 승인·거절 결과에 영향 없음
def _record(action, result, admin, request, target_id, target_name, detail):
    audit_log.record(
        action=action,
        result=result,
        actor=admin,
        actor_type="admin",
        target_type="user",
        target_id=target_id,
        target_name=None,  # [변경] DB에는 대상 UUID만. 아이디는 작업 기록을 열 때 Keycloak에서 조회
        detail=detail,
        source_ip=audit_log.client_ip(request),
    )
