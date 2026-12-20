# [추가] 작업 기록·가입 알림 테스트 (실제 DB·Keycloak·SMTP 없이)
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.routers import admin_users
from app.core.auth import require_admin
from app.main import app
from app.services import audit_log, mailer, signup_notifier, ntfy

ADMIN = {"id": "admin-1", "username": "boss", "email": None, "roles": ["aim-admin"]}
USER_ID = "11111111-1111-1111-1111-111111111111"
DDL = (Path(__file__).resolve().parents[1] / "migrations" / "20261218_audit_logs.sql").read_text()


def sqlite_ddl():
    sql = "\n".join(line.split("--")[0] for line in DDL.splitlines())
    sql = sql.replace("BIGINT UNSIGNED NOT NULL AUTO_INCREMENT", "INTEGER")
    sql = sql.replace("PRIMARY KEY (id),", "")
    sql = sql.replace("id INTEGER,", "id INTEGER PRIMARY KEY AUTOINCREMENT,")
    import re
    sql = re.sub(r"COMMENT '[^']*'", "", sql)
    sql = re.sub(r"UNIQUE KEY \w+ \((\w+)\)", r"UNIQUE (\1)", sql)
    sql = re.sub(r",\s*KEY \w+ \([^)]*\)", "", sql)
    sql = re.sub(r"\)\s*ENGINE=.*;", ");", sql, flags=re.S)
    return sql


class Cursor:
    def __init__(self, connection, dictionary):
        self.cursor = connection.cursor()
        self.dictionary = dictionary

    def execute(self, sql, params=()):
        sql = sql.replace("INSERT IGNORE", "INSERT OR IGNORE").replace("%s", "?")
        self.cursor.execute(sql, tuple(p.isoformat(sep=" ") if hasattr(p, "isoformat") else p for p in params))

    @property
    def rowcount(self):
        return self.cursor.rowcount

    def fetchall(self):
        return [dict(row) for row in self.cursor.fetchall()]

    def close(self):
        self.cursor.close()


class Connection:
    def __init__(self, path):
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row

    def cursor(self, dictionary=False):
        return Cursor(self.connection, dictionary)

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()


class FakeKeycloak:
    pending = []
    fail = False

    def list_pending_users(self):
        return list(self.pending)

    def approve_user(self, user_id, role_name, approver_id):
        if self.fail:
            raise HTTPException(status_code=409, detail="User is no longer pending")
        return {"id": user_id, "username": "kim", "role": role_name, "status": "approved"}

    def reject_user(self, user_id, rejector_id):
        return {"id": user_id, "username": "lee", "status": "rejected"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    path = tmp_path / "audit.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(sqlite_ddl())
    monkeypatch.setattr(audit_log, "get_connection", lambda: Connection(path))
    monkeypatch.setattr(admin_users, "KeycloakAdmin", FakeKeycloak)
    FakeKeycloak.pending, FakeKeycloak.fail = [], False
    sent = []
    monkeypatch.setattr(mailer, "send_mail", lambda to, subject, body, html=None: sent.append((to, subject)) or True)  # [변경] html 인자
    app.dependency_overrides[require_admin] = lambda: ADMIN
    yield path, sent
    app.dependency_overrides.clear()


def logs(path):
    with sqlite3.connect(path) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute("SELECT * FROM audit_logs ORDER BY id")]


def test_approve_and_reject_are_recorded_with_actor_and_source(env):
    path, sent = env
    client = TestClient(app)
    response = client.post(f"/api/admin/users/{USER_ID}/approve", json={"role": "aim-user"},
                           headers={"X-Forwarded-For": "10.10.1.77, 10.10.1.52"})
    assert response.status_code == 200
    assert sent == []
    assert client.post(f"/api/admin/users/{USER_ID}/reject").status_code == 200

    approve, reject = logs(path)
    assert approve["action"] == "user.approve" and approve["result"] == "success"
    assert approve["actor_id"] == "admin-1" and approve["actor_name"] == "boss"
    assert approve["target_name"] is None and approve["target_id"] == USER_ID  # [변경] DB에는 UUID만
    assert approve["detail"] == "role=aim-user"
    assert approve["source_ip"] == "10.10.1.77"
    assert reject["action"] == "user.reject" and reject["target_name"] is None  # [변경]

    listed = client.get("/api/admin/audit-logs").json()["logs"]
    assert [row["action"] for row in listed] == ["user.reject", "user.approve"]
    assert listed[1]["via_vpn"] is True and listed[0]["via_vpn"] is False
    assert listed[0]["created_at"].endswith("Z")


def test_failed_approve_is_recorded_and_error_passes_through(env):
    path, sent = env
    FakeKeycloak.fail = True
    response = TestClient(app).post(f"/api/admin/users/{USER_ID}/approve", json={"role": "aim-admin"})
    assert response.status_code == 409
    assert sent == []
    [row] = logs(path)
    assert row["result"] == "failed" and row["detail"] == "role=aim-admin http=409"


def test_audit_write_failure_does_not_block_approval(env, monkeypatch):
    def broken():
        raise RuntimeError("db down")
    monkeypatch.setattr(audit_log, "get_connection", broken)
    response = TestClient(app).post(f"/api/admin/users/{USER_ID}/approve", json={"role": "aim-user"})
    assert response.status_code == 200


def test_audit_list_requires_admin(env):
    app.dependency_overrides.clear()
    assert TestClient(app).get("/api/admin/audit-logs").status_code in (401, 503)


def test_signup_notice_sent_once_per_user(env, monkeypatch):
    path, sent = env
    monkeypatch.setattr("app.services.keycloak_admin.KeycloakAdmin", FakeKeycloak)
    monkeypatch.setenv("ADMIN_NOTIFY_EMAILS", "a@example.com, b@example.com")
    monkeypatch.setenv("SMTP_USER", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "dummy")
    FakeKeycloak.pending = [{"id": "u1", "username": "kim", "email": "kim@example.com"}]
    assert signup_notifier.check_once() == 1
    assert signup_notifier.check_once() == 0
    FakeKeycloak.pending.append({"id": "u2", "username": "park", "email": None})
    assert signup_notifier.check_once() == 1
    assert [to for to, _ in sent] == [["a@example.com", "b@example.com"]] * 2
    assert [row["event_key"] for row in logs(path)] == ["signup:u1", "signup:u2"]


def test_mail_is_skipped_without_smtp_settings(monkeypatch):
    for name in ("SMTP_USER", "SMTP_PASSWORD", "ADMIN_NOTIFY_EMAILS"):
        monkeypatch.delenv(name, raising=False)
    assert mailer.is_configured() is False
    assert mailer.send_mail("x@example.com", "s", "b") is False
    assert signup_notifier.is_enabled() is False


def test_mail_failure_returns_false(monkeypatch):
    monkeypatch.setenv("SMTP_USER", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "dummy")

    class Broken:
        def __init__(self, *args, **kwargs):
            raise OSError("network")
    monkeypatch.setattr(mailer.smtplib, "SMTP", Broken)
    assert mailer.send_mail("x@example.com", "s", "b") is False



def test_signup_ntfy_sends_counts_only(env, monkeypatch):
    path, sent = env
    posted = []
    monkeypatch.setattr("app.services.keycloak_admin.KeycloakAdmin", FakeKeycloak)
    monkeypatch.setattr(ntfy, "send", lambda title, message, tags=None: posted.append(message) or True)
    monkeypatch.delenv("ADMIN_NOTIFY_EMAILS", raising=False)
    FakeKeycloak.pending = [{"id": "u1", "username": "kim", "email": "kim@example.com"}]
    assert signup_notifier.check_once() == 1
    assert signup_notifier.check_once() == 0
    assert posted == ["새 가입 신청 1명 · 승인 대기 총 1명"]
    assert sent == []


def test_ntfy_publish_format_and_skip(monkeypatch):
    monkeypatch.delenv("NTFY_URL", raising=False)
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    assert ntfy.send("t", "m") is False

    captured = []

    class Response:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout):
        captured.append((request.full_url, request.get_header("Authorization"), json.loads(request.data)))
        return Response()
    monkeypatch.setenv("NTFY_URL", "http://ntfy.cnc-wearpoint.svc.cluster.local")
    monkeypatch.setenv("NTFY_TOPIC", "aim-admin-alerts")
    monkeypatch.setenv("NTFY_TOKEN", "tk_test")
    monkeypatch.setattr(ntfy.urllib.request, "urlopen", fake_urlopen)
    assert ntfy.send("제목", "본문") is True
    url, auth, body = captured[0]
    assert url == "http://ntfy.cnc-wearpoint.svc.cluster.local/"
    assert auth == "Bearer tk_test"
    assert body == {"topic": "aim-admin-alerts", "title": "제목", "message": "본문"}

    def broken(request, timeout):
        raise OSError("down")
    monkeypatch.setattr(ntfy.urllib.request, "urlopen", broken)
    assert ntfy.send("t", "m") is False


def test_notifier_enabled_with_ntfy_only(monkeypatch):
    for name in ("SMTP_USER", "SMTP_PASSWORD", "ADMIN_NOTIFY_EMAILS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NTFY_URL", "http://ntfy")
    monkeypatch.setenv("NTFY_TOPIC", "aim-admin-alerts")
    monkeypatch.setenv("KEYCLOAK_INTERNAL_URL", "https://keycloak:8443/keycloak")
    monkeypatch.setenv("KEYCLOAK_CLIENT_SECRET", "dummy")
    assert signup_notifier.is_enabled() is True


# [추가] 메일 문구 3종, 승인·거절 결과 메일
from app.services import mail_templates


class FakeUserLookup:
    user = {"id": USER_ID, "username": "kim", "email": "kim@example.com"}

    def api(self, path, method="GET", body=None):
        assert path == f"/users/{USER_ID}"
        return dict(self.user)


def test_templates_escape_and_show_kst():
    subject, text, html = mail_templates.signup_notice(
        [{"username": "<b>kim</b>", "email": "k@example.com", "lastName": "김", "firstName": "민준",
          "createdTimestamp": 1766134800000}], "https://example.test")
    assert subject == "[AIM] 가입 승인 대기 1명"
    assert "2025-12-19 18:00" in text and "김 민준" in text and "https://example.test/admin" in text
    assert "<b>kim</b>" not in html and "&lt;b&gt;kim&lt;/b&gt;" in html
    assert mail_templates.approved("kim", "aim-admin", "https://example.test")[1].count("관리자") == 1
    assert "승인되지 않았습니다" in mail_templates.rejected("kim", "https://example.test")[1]


def test_result_mail_goes_to_user_after_approve_and_reject(env, monkeypatch):
    path, sent = env
    monkeypatch.setenv("SMTP_USER", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "dummy")
    monkeypatch.setattr("app.services.keycloak_admin.KeycloakAdmin", FakeUserLookup)
    client = TestClient(app)
    assert client.post(f"/api/admin/users/{USER_ID}/approve", json={"role": "aim-user"}).status_code == 200
    assert client.post(f"/api/admin/users/{USER_ID}/reject").status_code == 200
    assert sent == [("kim@example.com", "[AIM] 가입이 승인되었습니다"), ("kim@example.com", "[AIM] 가입 신청 결과 안내")]
    assert all("example.com" not in str(row) for row in logs(path))  # 이메일은 기록에 없음


def test_result_mail_skipped_without_email_or_switch(env, monkeypatch):
    path, sent = env
    monkeypatch.setenv("SMTP_USER", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "dummy")
    monkeypatch.setattr(FakeUserLookup, "user", {"id": USER_ID, "username": "kim"})
    assert mailer.send_signup_result(USER_ID, "approve", "aim-user", admin_factory=FakeUserLookup) is False
    monkeypatch.setenv("SIGNUP_RESULT_MAIL", "0")
    assert mailer.result_mail_enabled() is False
    assert sent == []


def test_result_mail_failure_does_not_break_approval(env, monkeypatch):
    monkeypatch.setenv("SMTP_USER", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "dummy")

    def broken():
        raise RuntimeError("keycloak down")
    monkeypatch.setattr("app.services.keycloak_admin.KeycloakAdmin", broken)
    response = TestClient(app).post(f"/api/admin/users/{USER_ID}/approve", json={"role": "aim-user"})
    assert response.status_code == 200
