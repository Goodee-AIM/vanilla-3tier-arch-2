from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from app.core.auth import require_admin
from app.services.keycloak_admin import KeycloakAdmin


router = APIRouter(
    prefix="/api/admin/users",
    tags=["Admin Users"],
    dependencies=[Depends(require_admin)],
)


class ApproveUserRequest(BaseModel):
    role: Literal["aim-user", "aim-admin"]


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
    admin: dict = Depends(require_admin),
):
    keycloak = KeycloakAdmin()

    return keycloak.approve_user(
        user_id=str(user_id),
        role_name=payload.role,
        approver_id=admin["id"],
    )

# 승인 대기 회원 가입 거절
@router.post("/{user_id}/reject")
def reject_user(
    user_id: UUID,
    admin: dict = Depends(require_admin),
):
    keycloak = KeycloakAdmin()

    return keycloak.reject_user(
        user_id=str(user_id),
        rejector_id=admin["id"],
    )
