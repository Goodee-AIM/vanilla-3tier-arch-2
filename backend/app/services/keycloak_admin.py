import json
import logging
import os
from contextlib import contextmanager
import urllib.error
import urllib.parse
import urllib.request

from fastapi import HTTPException
from app.core.database import get_connection


logger = logging.getLogger("uvicorn.error")

APPROVED_GROUPS = {
    "aim-user": "approved-users",
    "aim-admin": "approved-admins",
}

ALLOWED_ROLES = set(APPROVED_GROUPS)
APPROVAL_LOCK_NAME = "cnc_wp_keycloak_membership_v1"


@contextmanager
def approval_lock():
    connection = None
    cursor = None
    acquired = False

    try:
        try:
            connection = get_connection()
            cursor = connection.cursor()

            cursor.execute(
                "SELECT GET_LOCK(%s, %s)",
                (APPROVAL_LOCK_NAME, 5),
            )

            acquired = cursor.fetchone()[0] == 1

        except Exception as exc:
            logger.warning(
                "Membership lock error: %s",
                type(exc).__name__
            )

            raise HTTPException(
                status_code=503,
                detail="Membership service temporarily unavailable",
            ) from exc

        if not acquired:
            raise HTTPException(
                status_code=503,
                detail="Membership operation busy; retry later",
            )

        yield

    finally:
        if acquired and cursor is not None:
            try:
                cursor.execute(
                    "SELECT RELEASE_LOCK(%s)",
                    (APPROVAL_LOCK_NAME,)
                )
                cursor.fetchone()

            except Exception as exc:
                logger.warning(
                    "Membership lock release error: %s",
                    type(exc).__name__
                )

        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                logger.warning("Membership cursor close failed")

        if connection is not None:
            try:
                connection.close()
            except Exception:
                logger.warning("Membership connection close failed")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = urllib.request.build_opener(NoRedirect())


class KeycloakAdmin:
    def __init__(self):
        self.base_url = os.getenv(
            "KEYCLOAK_INTERNAL_URL", ""
        ).rstrip("/")

        self.realm = os.getenv("KEYCLOAK_REALM", "aim")

        self.client_id = os.getenv(
            "KEYCLOAK_CLIENT_ID", "aim-backend"
        )

        self.client_secret = os.getenv(
            "KEYCLOAK_CLIENT_SECRET", ""
        )

        self.pending_group = os.getenv(
            "KEYCLOAK_PENDING_GROUP", "pending-members"
        )

        if not self.base_url or not self.client_secret:
            raise HTTPException(
                status_code=503,
                detail="Keycloak integration is not configured",
            )

        self.token = self.get_service_token()

    def _send(self, request):
        try:
            with opener.open(request, timeout=10) as response:
                result = response.read()
                return json.loads(result) if result else None

        except urllib.error.HTTPError as exc:
            logger.warning(
                "Keycloak API failed: method=%s status=%s",
                request.get_method(),
                exc.code,
            )
            raise HTTPException(
                status_code=502,
                detail=f"Keycloak API failed (HTTP {exc.code})",
            ) from exc

        except (urllib.error.URLError, TimeoutError) as exc:
            raise HTTPException(
                status_code=503,
                detail="Keycloak service unavailable",
            ) from exc

    def get_service_token(self):
        body = urllib.parse.urlencode({
            "grant_type": "client_credentials",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }).encode()

        request = urllib.request.Request(
            f"{self.base_url}/realms/{self.realm}"
            "/protocol/openid-connect/token",
            method="POST",
            data=body,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )

        result = self._send(request)
        return result["access_token"]

    def api(self, path, method="GET", body=None):
        request = urllib.request.Request(
            f"{self.base_url}/admin/realms/{self.realm}{path}",
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
            data=json.dumps(body).encode()
            if body is not None else None,
        )

        return self._send(request)

    def get_group(self, group_name):
        query = urllib.parse.urlencode({
            "search": group_name,
            "exact": "true",
        })

        groups = self.api(f"/groups?{query}")

        for group in groups:
            if group.get("path") == f"/{group_name}":
                return group

        raise HTTPException(
            status_code=503,
            detail=f"Required group not found: {group_name}",
        )

    def get_pending_group(self):
        return self.get_group(self.pending_group)

    def get_user_group_ids(self, user_id):
        group_ids = set()
        first = 0
        page_size = 100

        while True:
            page = self.api(
                f"/users/{user_id}/groups"
                f"?first={first}&max={page_size}"
            )

            if not page:
                break

            group_ids.update(group["id"] for group in page)
            first += len(page)

            if len(page) < page_size:
                break

        return group_ids

    @staticmethod
    def is_human_user(user):
        return (
            not user.get("serviceAccountClientId")
            and not user.get("username", "").startswith(
                "service-account-"
            )
        )

    def get_pending_members(self, group_id):
        members = []
        first = 0
        page_size = 100

        while True:
            page = self.api(
                f"/groups/{group_id}/members"
                f"?first={first}&max={page_size}"
            )

            if not page:
                break

            members.extend(page)
            first += len(page)

        # 활성화된 일반 회원만 승인 대기 목록에 포함
        return [
            member for member in members
            if self.is_human_user(member)
            and member.get("enabled", False) is True
        ]

    def list_pending_users(self):
        group = self.get_pending_group()
        members = self.get_pending_members(group["id"])

        return [
            {
                "id": member["id"],
                "username": member.get("username"),
                "email": member.get("email"),
                "firstName": member.get("firstName"),
                "lastName": member.get("lastName"),
                "createdTimestamp": member.get("createdTimestamp"),
                "status": "pending",
            }
            for member in members
        ]

    def approve_user(self, user_id, role_name, approver_id):
        if role_name not in ALLOWED_ROLES:
            raise HTTPException(
                status_code=400,
                detail="Invalid role",
            )

        if user_id == approver_id:
            raise HTTPException(
                status_code=403,
                detail="Self approval is not allowed",
            )

        with approval_lock():
            group = self.get_pending_group()
            group_id = group["id"]

            members = self.get_pending_members(group_id)

            user = next(
                (member for member in members
                 if member["id"] == user_id),
                None,
            )

            if user is None or not user.get("enabled", False):
                raise HTTPException(
                    status_code=409,
                    detail="User is not eligible for approval",
                )

            approved_groups = {
                role: self.get_group(group_name)
                for role, group_name in APPROVED_GROUPS.items()
            }

            target_group_id = approved_groups[role_name]["id"]

            other_group_ids = {
                group["id"]
                for role, group in approved_groups.items()
                if role != role_name
            }

            # 현재 그룹 소속 확인
            memberships = self.get_user_group_ids(user_id)

            if group_id not in memberships:
                raise HTTPException(
                    status_code=409,
                    detail="User is no longer pending",
                )

            if memberships.intersection(other_group_ids):
                raise HTTPException(
                    status_code=409,
                    detail="Conflicting approved group",
                )

            # 재시도 시 동일 승인 그룹 중복 추가 방지
            if target_group_id not in memberships:
                self.api(
                    f"/users/{user_id}/groups/{target_group_id}",
                    method="PUT",
                )

            # 대기 그룹 제거 전 승인 그룹 소속 검증
            memberships = self.get_user_group_ids(user_id)

            if target_group_id not in memberships:
                raise HTTPException(
                    status_code=502,
                    detail="Group assignment verification failed",
                )

            if memberships.intersection(other_group_ids):
                raise HTTPException(
                    status_code=409,
                    detail="Conflicting approved groups",
                )

            if group_id not in memberships:
                raise HTTPException(
                    status_code=409,
                    detail="User is no longer pending",
                )

            # 승인 그룹 추가 검증 후 대기 그룹 제거
            self.api(
                f"/users/{user_id}/groups/{group_id}",
                method="DELETE",
            )

            logger.info(
                "Membership approved: approver=%s user=%s role=%s",
                approver_id,
                user_id,
                role_name,
            )

            return {
                "id": user_id,
                "username": user.get("username"),
                "role": role_name,
                "status": "approved",
            }

    def reject_user(self, user_id, rejector_id):
        """승인 대기 회원의 가입을 거절합니다."""

        # 자신의 계정에 대한 가입 거절 요청 차단
        if user_id == rejector_id:
            raise HTTPException(
                status_code=403,
                detail="Self rejection is not allowed",
            )

        # Backend Pod 간 승인 및 거절 요청의 동시 실행 방지
        with approval_lock():
            # 승인 대기 그룹 조회
            pending_group = self.get_pending_group()
            pending_group_id = pending_group["id"]

            # 활성화된 승인 대기 회원 조회
            members = self.get_pending_members(
                pending_group_id
            )

            user = next(
                (
                    member for member in members
                    if member["id"] == user_id
                ),
                None,
            )

            # 승인 대기 상태가 아닌 회원의 거절 요청 차단
            if user is None:
                raise HTTPException(
                    status_code=409,
                    detail="User is not eligible for rejection",
                )

            # 승인 완료 그룹 목록 조회
            approved_group_ids = {
                self.get_group(group_name)["id"]
                for group_name in APPROVED_GROUPS.values()
            }

            # 대상 회원의 현재 그룹 소속 확인
            memberships = self.get_user_group_ids(user_id)

            if pending_group_id not in memberships:
                raise HTTPException(
                    status_code=409,
                    detail="User is no longer pending",
                )

            # 이미 승인된 회원의 계정 비활성화 차단
            if memberships.intersection(approved_group_ids):
                raise HTTPException(
                    status_code=409,
                    detail="Approved user cannot be rejected",
                )

            # 계정 비활성화를 통한 가입 거절 처리
            self.api(
                f"/users/{user_id}",
                method="PUT",
                body={
                    "enabled": False,
                },
            )

            # 계정 비활성화 여부 확인
            updated_user = self.api(
                f"/users/{user_id}"
            )

            if updated_user.get("enabled") is not False:
                raise HTTPException(
                    status_code=502,
                    detail="User rejection verification failed",
                )

            # 가입 거절 처리 로그 기록
            logger.info(
                "Membership rejected: rejector=%s user=%s",
                rejector_id,
                user_id,
            )

            return {
                "id": user_id,
                "username": user.get("username"),
                "status": "rejected",
            }
