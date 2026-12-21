# [추가] 회원 목록·관리자 메일 수신자 테스트 (실제 Keycloak 없이)
from fastapi.testclient import TestClient

from app.api.routers import admin_users
from app.core.auth import require_admin
from app.main import app
from app.services import mailer, member_list

ADMIN = {"id": "admin-1", "username": "boss", "email": None, "roles": ["aim-admin"]}

GROUPS = {
    "approved-admins": [
        {"id": "a1", "username": "boss", "email": "boss@example.com", "enabled": True, "createdTimestamp": 1},
        {"id": "a2", "username": "off", "email": "off@example.com", "enabled": False, "createdTimestamp": 2},
        {"id": "a3", "username": "noemail", "enabled": True, "createdTimestamp": 3},
    ],
    "approved-users": [
        {"id": "u1", "username": "kim", "email": "kim@example.com", "enabled": True, "createdTimestamp": 5},
        {"id": "a1", "username": "boss", "enabled": True, "createdTimestamp": 1},
        {"id": "s1", "username": "service-account-aim-backend", "enabled": True, "createdTimestamp": 9},
    ],
    "pending-members": [
        {"id": "p1", "username": "new", "email": "new@example.com", "enabled": True, "createdTimestamp": 7},
        {"id": "r1", "username": "nope", "email": "nope@example.com", "enabled": False, "createdTimestamp": 6},
    ],
}


class FakeAdmin:
    pending_group = "pending-members"
    calls = []

    def get_group(self, name):
        return {"id": name, "path": f"/{name}"}

    def api(self, path, method="GET", body=None):
        self.calls.append(path)
        group = path.split("/")[2]
        first = int(path.split("first=")[1].split("&")[0])
        return GROUPS[group][first:first + 100]

    is_human_user = staticmethod(lambda user: not user.get("username", "").startswith("service-account-"))


def test_list_members_roles_status_and_order():
    rows = member_list.list_members(FakeAdmin())
    assert [(r["username"], r["role"], r["status"]) for r in rows] == [
        ("new", "aim-pending", "pending"),
        ("nope", "aim-pending", "rejected"),
        ("kim", "aim-user", "active"),
        ("noemail", "aim-admin", "active"),
        ("off", "aim-admin", "disabled"),
        ("boss", "aim-admin", "active"),
    ]


def test_admin_emails_only_enabled_with_email():
    assert member_list.admin_emails(FakeAdmin) == ["boss@example.com"]


def test_admin_emails_failure_is_empty():
    def broken():
        raise RuntimeError("keycloak down")
    assert member_list.admin_emails(broken) == []


def test_signup_recipients_merge_admins_and_secret(monkeypatch):
    monkeypatch.setenv("ADMIN_NOTIFY_EMAILS", "Boss@example.com, ops@example.com")
    assert mailer.signup_recipients(FakeAdmin) == ["boss@example.com", "ops@example.com"]


def test_members_api(monkeypatch):
    monkeypatch.setattr(admin_users, "KeycloakAdmin", FakeAdmin)
    app.dependency_overrides[require_admin] = lambda: ADMIN
    try:
        response = TestClient(app).get("/api/admin/users")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert len(response.json()["users"]) == 6
    finally:
        app.dependency_overrides.clear()


def test_members_api_requires_admin():
    app.dependency_overrides.clear()
    assert TestClient(app).get("/api/admin/users").status_code in (401, 403, 503)
