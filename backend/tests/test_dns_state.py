import json
import threading

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routers import dns_state

URL = "http://monitor.test/api/state"
RAW = {
    "approve_code": "SECRET-CODE", "banner": "x", "events": [{"src": "client-address"}],
    "state": "NORMAL", "learning": False, "now": 100.0,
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


def test_only_values_for_the_page_are_returned(client, monkeypatch):
    monkeypatch.setattr(dns_state, "fetch", lambda url: RAW)
    res = client.get("/api/dns/state")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"
    assert res.json() == {
        "read_only": True, "state": "NORMAL", "learning": False, "now": 100.0,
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


def test_no_way_to_start_an_outage(client):
    assert client.post("/api/dns/state").status_code == 405
    assert client.post("/api/dns/outage_test", json={"code": "x"}).status_code == 404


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
