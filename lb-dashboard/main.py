"""Local LB monitoring and explicitly armed operator-only demo controller."""
import math
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Lock
from urllib.parse import urlencode
from urllib.request import urlopen

import json
from fastapi import FastAPI, HTTPException, Request, Header
from control import internal_access
from control import RunManager, ControlError, enabled, authorize, ready, presentation_mode, local_page, PRESENTATION_KEY
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse

PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://127.0.0.1:19090").rstrip("/")
SERVICE_INSTANCE = "https://aimw.duckdns.org/api/monitoring/state"
SERVICE_SELECT = '{job="aim-lb-cnc-service",instance="' + SERVICE_INSTANCE + '"}'
QUERIES = {
    "up": 'up{job="aim-lb-node"}',
    "vip": 'lb_vip_present{job="aim-lb-node",vip="10.10.1.200"}',
    "probe": 'probe_success{job=~"aim-lb-edge|aim-lb-cnc-service"}',
    "duration": "probe_duration_seconds" + SERVICE_SELECT,
    "success_rate": "100 * avg_over_time(probe_success" + SERVICE_SELECT + "[5m])",
}
LB = {
    "lb": ("server-lb", "10.10.1.52:443", "A"),
    "lb-b": ("server-lb-b", "10.10.1.105:443", "B"),
}
VIP_INSTANCE = "10.10.1.200:443"
HTML = Path(__file__).resolve().parent / "frontend" / "aim-it-infrastructure.html"
app = FastAPI(title="AIM LB Monitoring (local demo controller)")
_lock = Lock()
_last_signature = None
_events = []
_event_seq = 0


def query_prometheus(expr):
    url = PROMETHEUS_URL + "/api/v1/query?" + urlencode({"query": expr})
    with urlopen(url, timeout=3) as response:
        body = json.load(response)
    if body.get("status") != "success" or body.get("data", {}).get("resultType") != "vector":
        raise RuntimeError("Prometheus query failed")
    rows = body["data"]["result"]
    if not isinstance(rows, list):
        raise RuntimeError("Invalid Prometheus response")
    return rows


def value(rows, **labels):
    """Only accept exactly one matched finite numeric sample. Missing is None."""
    matches = [r for r in rows if all(r.get("metric", {}).get(k) == v for k, v in labels.items())]
    if len(matches) != 1:
        return None
    try:
        v = float(matches[0]["value"][1])
        return v if math.isfinite(v) else None
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def binary(v):
    return v if v in (0, 1) else None


def build_snapshot(data):
    observed = {}
    for node_id, (name, instance, az) in LB.items():
        up = binary(value(data["up"], lb=name))
        # If the exporter is unreachable, its previous VIP value is not evidence.
        vip = binary(value(data["vip"], lb=name)) if up == 1 else None
        tcp = binary(value(data["probe"], job="aim-lb-edge", instance=instance))
        observed[node_id] = {"up": up, "vip": vip, "tcp": tcp, "az": az}
    vip_probe = binary(value(data["probe"], job="aim-lb-edge", instance=VIP_INSTANCE))
    service_probe = binary(value(data["probe"], job="aim-lb-cnc-service", instance=SERVICE_INSTANCE))
    owners = [node_id for node_id, v in observed.items() if v["vip"] == 1]
    conflict = len(owners) > 1

    nodes = {}
    edges = {}
    for node_id, v in observed.items():
        up, vip, tcp = v["up"], v["vip"], v["tcp"]
        if conflict:
            state, label = "fault", "VIP 중복 감지"
        elif up == 0 and tcp == 0:
            state, label = "fault", "응답 없음"
        elif up != 1:
            state, label = "unknown", "Exporter 미수집" if tcp != 1 else "TCP 정상 · VIP 미확인"
        elif tcp == 0:
            state, label = "fault", "TCP 443 실패" + (" · VIP 보유" if vip == 1 else "")
        elif vip is None:
            state, label = "unknown", "VIP 미수집"
        elif vip == 1:
            state, label = ("ok", "Active") if tcp == 1 else ("impact", "VIP 보유 · TCP 미확인")
        else:
            state, label = ("standby", "Standby") if tcp == 1 else ("unknown", "VIP 없음 · TCP 미확인")
        nodes[node_id] = {"state": state, "label": label}

        # The lines represent observed logical entry paths, not individual Pod health.
        if conflict:
            edge = "fault"
        elif vip == 0:
            edge = "standby"
        elif up == 0 and tcp == 0:
            edge = "fault"
        elif vip == 1:
            if tcp == 0 or vip_probe == 0 or service_probe == 0:
                edge = "fault"
            elif tcp == 1 and vip_probe == 1 and service_probe == 1:
                edge = "active"
            else:
                edge = "unknown"
        else:
            edge = "unknown"
        edges["user>" + node_id] = edge
        edges[node_id + ">envoy"] = edge

    # The HTTPS probe verifies end-to-end availability but not each individual Pod.
    nodes["monitor"] = {"state": "ok", "label": "Prometheus 조회 정상"}
    if conflict:
        owner_label = "VIP 중복 확인 · 수동 점검 필요"
    elif len(owners) == 1:
        other = next(k for k in LB if k != owners[0])
        owner_label = f"VIP 보유 관측: LB {observed[owners[0]]['az']}"
        if observed[other]["vip"] is None:
            owner_label += f" · LB {observed[other]['az']} VIP 미수집"
    elif all(v["vip"] == 0 for v in observed.values()):
        owner_label = "VIP 보유 서버 없음"
    else:
        owner_label = "VIP 보유 서버 미확인"
    status = {0: "실패", 1: "성공", None: "미수집"}
    banner = f"{owner_label} | VIP TCP Probe {status[vip_probe]} | 서비스 HTTPS Probe {status[service_probe]}"

    metrics = {}
    duration = value(data["duration"], instance=SERVICE_INSTANCE)
    rate = value(data["success_rate"], instance=SERVICE_INSTANCE)
    if duration is not None and duration >= 0:
        metrics["latency"] = duration * 1000
    if rate is not None and 0 <= rate <= 100:
        metrics["s4_http"] = rate
    # rps, pods, nodes and failover duration deliberately remain missing.
    return {
        "nodes": nodes, "edges": edges, "metrics": metrics, "run": None,
        "banner": banner, "observed": observed,
        "probes": {"vip_tcp": vip_probe, "service_https": service_probe},
        "events": [],
    }


def add_events(snapshot):
    global _last_signature, _event_seq
    signature = (
        tuple((k, v["up"], v["vip"], v["tcp"]) for k, v in snapshot["observed"].items()),
        snapshot["probes"]["vip_tcp"], snapshot["probes"]["service_https"],
    )
    with _lock:
        if signature != _last_signature:
            _event_seq += 1
            has_fault = any(v["state"] == "fault" for v in snapshot["nodes"].values())
            _events.append({
                "id": f"lb-{_event_seq}-{datetime.now().timestamp()}",
                "time": datetime.now().strftime("%H:%M:%S"),
                "title": "LB 상태 변경 관측" if _last_signature is not None else "LB 실시간 조회 시작",
                "detail": snapshot["banner"] + " | " + " / ".join(
                    f"LB {snapshot['observed'][k]['az']}: {snapshot['nodes'][k]['label']}" for k in LB
                ),
                "level": "err" if has_fault or snapshot["probes"]["service_https"] == 0 else "info",
            })
            del _events[:-50]
            _last_signature = signature
        snapshot["events"] = list(_events)
    return snapshot


def collect_snapshot():
    with ThreadPoolExecutor(max_workers=len(QUERIES)) as pool:
        futures = {key: pool.submit(query_prometheus, expr) for key, expr in QUERIES.items()}
        data = {key: future.result() for key, future in futures.items()}
    return add_events(build_snapshot(data))


controller = RunManager(collect_snapshot)


@app.get("/api/lb/state")
def lb_state(x_aim_control_key: str = Header(default="")):
    if not internal_access(x_aim_control_key):
        raise HTTPException(403, "Internal authorization required")
    try:
        return JSONResponse(controller.state(collect_snapshot(), enabled()), headers={"Cache-Control": "no-store"})
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Prometheus 조회 실패: SSH 터널/VPN 및 Prometheus 확인") from exc


def command(action, request, payload, control_key):
    if not authorize(request, control_key):
        raise HTTPException(status_code=403, detail="로컬 제어 권한 또는 키 확인 필요")
    if payload != {"scenarioId": "s4", "faultId": "lb-down"}:
        raise HTTPException(status_code=400, detail="허용되지 않은 시나리오")
    try:
        # Re-read actual observed role before accepting any control request.
        owner = "A" if action == "inject" else "B"
        if not ready(collect_snapshot(), owner):
            raise ControlError("요청 가능한 VIP/서비스 상태가 아님")
        controller.launch(action)
    except ControlError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except Exception:
        raise HTTPException(status_code=503, detail="상태 조회 실패") from None
    return JSONResponse({"accepted": True}, status_code=202)


@app.post("/api/lb/inject")
def lb_inject(request: Request, payload: dict, x_aim_control_key: str = Header(default="")):
    return command("inject", request, payload, x_aim_control_key)


@app.post("/api/lb/failback")
def lb_failback(request: Request, payload: dict, x_aim_control_key: str = Header(default="")):
    return command("failback", request, payload, x_aim_control_key)


@app.get("/")
@app.get("/lb")
@app.get("/aim-it-infrastructure.html")
def page(request: Request):
    if presentation_mode() and enabled() and local_page(request):
        html = HTML.read_text(encoding="utf-8").replace(
            '<meta name="aim-presentation-key" content="">',
            f'<meta name="aim-presentation-key" content="{PRESENTATION_KEY}">',
            1
        )
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})
    return FileResponse(HTML, headers={"Cache-Control": "no-store"})
