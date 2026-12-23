import json
import threading
from urllib.error import HTTPError

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routers import dns_state
from app.core.auth import get_current_user

URL = "http://monitor.test/api/state"
RAW = {
    "approve_code": "SECRET-CODE", "banner": "x", "events": [{"src": "client-address"}],
    "state": "NORMAL", "learning": False, "now": 100.0, "primary_down_sec": 42,
    "last": {"t": 99.0, "probe_ms": 1.2, "shares": {"client-address": 1.0}},
    "probes": [{"name": "gitea.example.internal", "ok": True, "sb_ok": False}],
    "standby": {"ip": "standby-address", "ok": True, "probe_ok": "1/1", "probe_ms": 0.6},
    "outage": {"running": True, "phase": "cut", "left_sec": 9, "cut_sec": 15, "dropped": 3,
               "impact": {"single_sec": 12.0, "ha_sec": 0.0}},
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DNS_MONITOR_URL", URL)
    monkeypatch.setattr(dns_state, "_cache", {"at": None, "data": None})
    app = FastAPI()
    app.include_router(dns_state.router)
    return TestClient(app)


def sign_in(client, *roles, username="admin.demo"):
    user = {"id": "user-id", "username": username, "email": None, "roles": list(roles)}
    client.app.dependency_overrides[get_current_user] = lambda: user


@pytest.fixture
def admin(client):
    sign_in(client, "aim-admin")
    return client


def test_only_values_for_the_page_are_returned(client, monkeypatch):
    monkeypatch.setattr(dns_state, "fetch", lambda url: RAW)
    res = client.get("/api/dns/state")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"
    assert res.json() == {
        "read_only": True, "state": "NORMAL", "learning": False, "now": 100.0, "primary_down_sec": 42,
        "last": {"t": 99.0, "probe_ms": 1.2},
        "probes": [{"ok": True, "sb_ok": False}],
        "standby": {"ok": True, "probe_ok": "1/1", "probe_ms": 0.6},
        "outage": {"running": True, "phase": "cut", "left_sec": 9, "cut_sec": 15, "impact": {"ha_sec": 0.0}},
    }
    for hidden in ("SECRET-CODE", "address", "example.internal"):
        assert hidden not in res.text


def test_outage_feature_turned_off(client, monkeypatch):
    monkeypatch.setattr(dns_state, "fetch", lambda url: {**RAW, "outage": None, "standby": None})
    body = client.get("/api/dns/state").json()
    assert body["outage"] is None
    assert body["standby"] == {"ok": None, "probe_ok": None, "probe_ms": None}


PATHS = ["/api/dns/outage", "/api/dns/outage/stop"]


@pytest.mark.parametrize("path, name", list(zip(PATHS, ["outage_test", "outage_stop"])))
@pytest.mark.parametrize("username, operator", [("admin.demo", "admin.demo"), (None, "user-id")])
def test_admin_button_is_passed_to_the_monitor(client, monkeypatch, path, name, username, operator):
    sent = []
    sign_in(client, "aim-admin", username=username)
    monkeypatch.setattr(dns_state, "fetch", lambda url: RAW)
    monkeypatch.setattr(dns_state, "send", lambda url, body: sent.append((url, body)) or {"ok": True, "extra": "x"})
    res = client.post(path)
    assert res.status_code == 200
    assert res.json() == {"ok": True, "error": None}
    assert sent == [(f"http://monitor.test/api/{name}", {"operator": operator, "code": "SECRET-CODE"})]


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("roles, status", [(None, 401), ([], 403), (["aim-user"], 403), (["aim-pending", "aim-admin"], 403)])
def test_only_admins_can_press_the_button(client, monkeypatch, path, roles, status):
    monkeypatch.setattr(dns_state, "fetch", lambda url: pytest.fail("must not call the monitor"))
    monkeypatch.setattr(dns_state, "send", lambda url, body: pytest.fail("must not call the monitor"))
    if roles is not None:
        sign_in(client, *roles)
    assert client.post(path, json={"code": "SECRET-CODE"}).status_code == status


def test_reason_of_a_refusal_is_shown(admin, monkeypatch):
    monkeypatch.setattr(dns_state, "fetch", lambda url: RAW)
    monkeypatch.setattr(dns_state, "send", lambda url, body: {"ok": False, "error": "이미 진행 중"})
    assert admin.post("/api/dns/outage").json() == {"ok": False, "error": "이미 진행 중"}


@pytest.mark.parametrize("error, status", [
    (HTTPError("http://monitor.test", 403, "no", {}, None), 502),
    (HTTPError("http://monitor.test", 500, "no", {}, None), 502),
    (OSError("monitor.test refused"), 503),
    (json.JSONDecodeError("bad", "", 0), 503),
])
def test_command_problem_without_details(admin, monkeypatch, error, status):
    def send(url, body):
        raise error
    monkeypatch.setattr(dns_state, "fetch", lambda url: RAW)
    monkeypatch.setattr(dns_state, "send", send)
    for _ in range(2):      # 실패한 뒤에도 다음 요청을 받는다
        res = admin.post("/api/dns/outage")
        assert res.status_code == status
        assert "monitor.test" not in res.text and "SECRET-CODE" not in res.text


def test_nothing_is_sent_when_the_monitor_gives_no_code(admin, monkeypatch):
    monkeypatch.setattr(dns_state, "fetch", lambda url: {})
    monkeypatch.setattr(dns_state, "send", lambda url, body: pytest.fail("must not call the monitor"))
    assert admin.post("/api/dns/outage").status_code == 503


def test_command_is_off_without_address(admin, monkeypatch):
    monkeypatch.delenv("DNS_MONITOR_URL")
    monkeypatch.setattr(dns_state, "fetch", lambda url: pytest.fail("must not call the monitor"))
    assert admin.post("/api/dns/outage").status_code == 404


def test_one_command_at_a_time(admin, monkeypatch):
    busy = threading.Lock()
    busy.acquire()
    monkeypatch.setattr(dns_state, "_command_lock", busy)
    monkeypatch.setattr(dns_state, "fetch", lambda url: pytest.fail("must not call the monitor"))
    assert admin.post("/api/dns/outage").status_code == 429


def test_disabled_without_address(client, monkeypatch):
    monkeypatch.delenv("DNS_MONITOR_URL")
    monkeypatch.setattr(dns_state, "fetch", lambda url: pytest.fail("must not call the monitor"))
    assert client.get("/api/dns/state").status_code == 404


@pytest.mark.parametrize("answer", [OSError("refused"), json.JSONDecodeError("bad", "", 0), [], {}, {**RAW, "last": None}])
def test_monitor_problem_is_503_without_details(client, monkeypatch, answer):
    def fetch(url):
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(dns_state, "fetch", fetch)
    res = client.get("/api/dns/state")
    assert res.status_code == 503
    assert "monitor.test" not in res.text


def test_many_viewers_share_one_request_and_expire(client, monkeypatch):
    calls, clock = [], [1000.0]
    monkeypatch.setattr(dns_state.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(dns_state, "fetch", lambda url: calls.append(url) or RAW)
    for _ in range(5):
        assert client.get("/api/dns/state").status_code == 200
    assert calls == [URL]
    clock[0] += 1.1
    client.get("/api/dns/state")
    assert len(calls) == 2


def test_waiting_viewers_do_not_queue_behind_a_slow_monitor(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(dns_state.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(dns_state, "_cache", {"at": 1000.0, "data": {"old": True}})
    monkeypatch.setattr(dns_state, "fetch", lambda url: pytest.fail("already being fetched"))
    busy = threading.Lock()
    busy.acquire()
    monkeypatch.setattr(dns_state, "_lock", busy)
    clock[0] += 3
    assert dns_state.current(URL) == {"old": True}
    clock[0] += 3
    assert dns_state.current(URL) is None
