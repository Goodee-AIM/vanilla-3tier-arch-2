# [추가] 관리자 화면 회원 목록, 관리자 메일 수신자. Keycloak 그룹 멤버를 읽기만 함(저장·변경 없음)
# 그룹 → 상태: approved-admins=관리자, approved-users=일반, pending-members=대기(비활성이면 거절됨)
import logging

from app.services.keycloak_admin import APPROVED_GROUPS

logger = logging.getLogger("uvicorn.error")

PAGE_SIZE = 100
MAX_MEMBERS = 2000  # 그룹당 최대(무한 반복 방지)


def group_members(admin, group_name):
    """그룹의 사람 회원 전체(비활성 포함). 서비스 계정은 제외."""
    group = admin.get_group(group_name)
    members, first = [], 0
    while first < MAX_MEMBERS:
        page = admin.api(f"/groups/{group['id']}/members?first={first}&max={PAGE_SIZE}") or []
        members.extend(page)
        if len(page) < PAGE_SIZE:
            break
        first += len(page)
    return [member for member in members if admin.is_human_user(member)]


def list_members(admin):
    """[{id, username, email, firstName, lastName, role, status, createdTimestamp}], 최근 가입 먼저."""
    groups = [
        (APPROVED_GROUPS["aim-admin"], "aim-admin"),
        (APPROVED_GROUPS["aim-user"], "aim-user"),
        (admin.pending_group, "aim-pending"),
    ]
    found = {}
    for group_name, role in groups:  # 같은 사람이 여러 그룹이면 위쪽(관리자 > 일반 > 대기) 우선
        for member in group_members(admin, group_name):
            if member["id"] in found:
                continue
            enabled = member.get("enabled", False) is True
            if role == "aim-pending":
                status = "pending" if enabled else "rejected"
            else:
                status = "active" if enabled else "disabled"
            found[member["id"]] = {
                "id": member["id"],
                "username": member.get("username"),
                "email": member.get("email"),
                "firstName": member.get("firstName"),
                "lastName": member.get("lastName"),
                "role": role,
                "status": status,
                "createdTimestamp": member.get("createdTimestamp"),
            }
    return sorted(found.values(), key=lambda row: row.get("createdTimestamp") or 0, reverse=True)


def admin_emails(admin_factory=None):
    """관리자 그룹(approved-admins)의 활성 회원 이메일. 실패하면 빈 목록."""
    try:
        if admin_factory is None:
            from app.services.keycloak_admin import KeycloakAdmin
            admin_factory = KeycloakAdmin
        members = group_members(admin_factory(), APPROVED_GROUPS["aim-admin"])
    except Exception as exc:
        logger.warning("admin email lookup failed: %s", type(exc).__name__)
        return []
    return [m["email"] for m in members if m.get("enabled", False) is True and m.get("email")]
