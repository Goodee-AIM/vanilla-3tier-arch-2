"""Admin-only MLOps demo using existing backend, Jenkins and Prometheus."""
import os
import re
import time
import math
import json
import threading
import base64
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.parse import urlencode
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from fastapi import APIRouter, Depends, HTTPException, Response
from app.core.auth import require_admin

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

OPENER = build_opener(ProxyHandler({}), NoRedirect())
def request(url, *, query=None, auth=None, data=None):
    if query: url += "?" + urlencode(query)
    headers = {"Accept":"application/json"}
    if auth:
        headers["Authorization"] = "Basic " + base64.b64encode((":".join(auth)).encode()).decode()
    if data is not None:
        data = urlencode(data).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    return OPENER.open(Request(url, data=data, headers=headers), timeout=4)

METRICS = {
    "version": "aim_model_quality_loaded_version",
    "success": "aim_model_quality_evaluation_success",
    "passed": "aim_model_quality_passed",
    "failures": "aim_model_quality_consecutive_failures",
    "incident": "aim_model_quality_incident",
    "ts": "aim_model_quality_last_evaluation_timestamp_seconds",
    "mae": "aim_model_quality_mae_um",
    "deviation": "aim_model_prediction_deviation_um",
    "threshold": "aim_model_quality_deviation_threshold_um",
    "accuracy": "aim_model_quality_status_accuracy",
}
UI_METRICS = {"mae":"s3_mae", "deviation":"s3_deviation",
              "accuracy":"s3_accuracy", "failures":"s3_failures", "passed":"s3_passed"}

def stamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")

def node(state, label):
    return {"state":state,"label":label}

def params(build):
    return {p["name"]: str(p.get("value", "")).lower()
            for a in build.get("actions",[]) if isinstance(a,dict)
            for p in a.get("parameters",[]) if isinstance(p,dict) and "name" in p}

class Sources:
    def __init__(self):
        self.prom = os.getenv("MLOPS_PROMETHEUS_URL","http://monitoring-kube-prometheus-prometheus.monitoring.svc.cluster.local:9090").rstrip("/")
        self.serving = os.getenv("MLOPS_SERVING_URL",os.getenv("SERVING_URL","http://cnc-wearpoint-serving:8001")).rstrip("/")
        self.jenkins = os.getenv("MLOPS_JENKINS_URL","http://10.10.2.12:8080").rstrip("/")
        self.user = os.getenv("MLOPS_JENKINS_USER","")
        self.token = os.getenv("MLOPS_JENKINS_TOKEN","")
        self.job = "aim-model-deploy"
    @property
    def credentials(self):
        return bool(self.user and self.token)
    def get_json(self,url,**kwargs):
        with request(url,query=kwargs.get("params"),auth=kwargs.get("auth")) as r:
            return json.loads(r.read(2_000_000))
    def health(self):
        h=self.get_json(self.serving+"/health")
        if h.get("status")!="ok" or h.get("model_loaded") is not True:
            raise ValueError("Serving not ready")
        if h.get("model_name") != "cnc-wearpoint-multitask-onnx-test":
            raise ValueError("Unexpected model")
        return int(h["model_version"])
    def quality(self):
        query='{__name__=~"'+ "|".join(METRICS.values()) +'",namespace="cnc-wearpoint",job="monitoring/aim-model-quality-validator"}'
        raw=self.get_json(self.prom+"/api/v1/query",params={"query":query})
        if raw.get("status")!="success" or raw["data"]["resultType"]!="vector":
            raise ValueError("Invalid Prometheus response")
        reverse={v:k for k,v in METRICS.items()}
        out={}
        for series in raw["data"]["result"]:
            key=reverse.get(series["metric"].get("__name__"))
            if key is None: continue
            if key in out: raise ValueError("Ambiguous metric series")
            value=float(series["value"][1])
            if not math.isfinite(value): raise ValueError("Non-finite metric")
            out[key]=value
        if not METRICS.keys() <= out.keys() or not 0<=time.time()-out["ts"]<=35:
            raise ValueError("Missing or stale evaluation")
        return out
    def jobs(self):
        if not self.credentials: raise ValueError("Missing Jenkins credentials")
        auth=(self.user,self.token)
        job_data=self.get_json(self.jenkins+"/job/"+self.job+"/api/json",
            auth=auth, params={"tree":"inQueue,builds[number,queueId,timestamp,duration,building,result,actions[parameters[name,value]]]{0,30}"})
        builds=job_data["builds"]
        queue=self.get_json(self.jenkins+"/queue/api/json",auth=auth,
            params={"tree":"items[id,task[name],actions[parameters[name,value]]]"})["items"]
        queued=[j for j in queue if j.get("task",{}).get("name")==self.job]
        return builds,queued,bool(job_data["inQueue"])
    def trigger(self):
        # Fixed parameters only. No user-provided model, URL or operation.
        with request(self.jenkins+"/job/"+self.job+"/buildWithParameters",
                     auth=(self.user,self.token),
                     data={"OPERATION":"FAULT_TEST","MODEL_ALIAS":"fault-test","APPLY_DEPLOY":"true"}) as r:
            if r.status != 201:
                raise RuntimeError("Unexpected Jenkins response")
            match=re.search(r"/queue/item/(\d+)", r.headers.get("location",""))
            return int(match.group(1)) if match else None

# No database is created. Reconstruct the scenario from observed Jenkins
# queue/build records and fresh model quality. The existing controller owns rollback.
POST_LOCK = threading.Lock()
PENDING = None  # process-local fail-closed latch for an unconfirmed Jenkins POST

def enabled():
    return os.getenv("ENABLE_MLOPS_FAULT_TEST", "false").lower() == "true"

def operation(item, op, alias):
    p = params(item)
    return (p.get("OPERATION") == op and p.get("MODEL_ALIAS") == alias
            and p.get("APPLY_DEPLOY") == "true")

def poll(sources):
    def safe(name):
        try:
            return getattr(sources, name)()
        except Exception:
            return None
    with ThreadPoolExecutor(max_workers=3) as pool:
        return tuple(pool.map(safe, ("health", "quality", "jobs")))

def healthy(h, q):
    return bool(h == 1 and q and 0 <= time.time()-q["ts"] <= 35
                and q["version"] == 1 and q["success"] == 1
                and q["passed"] == 1 and q["incident"] == 0
                and q["failures"] == 0 and q["threshold"] == 50)

def build_time(build):
    return float(build.get("timestamp", 0))/1000

def observed_events(h, q, j):
    nodes, edges, metrics, events = {}, {}, {}, []
    run = None
    notice = "실시간 상태 확인 · 장애 테스트 대기"

    def phase(p, step, message):
        nonlocal run, notice
        run = dict(scenarioId="s3", faultId="bad-model", phase=p, step=step)
        notice = message

    def event(b, key, title, detail, level="info"):
        events.append(dict(id=f"build-{b['number']}-{key}",
            time=datetime.fromtimestamp(build_time(b)).astimezone().isoformat(timespec="seconds"),
            title=title, detail=detail, level=level))

    if h is not None:
        nodes["serving"] = node("ok", f"V{h} Ready")
        metrics["s3_version"] = h
    if q:
        nodes["monitor"] = node("ok", "품질 지표 수집")
        edges["evaluator>monitor"] = "active"
        if q["success"] == 1:
            for key, ui in UI_METRICS.items():
                metrics[ui] = q[key] * (100 if key == "accuracy" else 1)
            s = "fault" if q["incident"] else "ok" if q["passed"] else "impact"
            label = "PASS" if q["passed"] else f"FAIL {q['failures']:.0f}회"
            if q["incident"]:
                label = "INCIDENT"
            nodes["evaluator"] = node(s, f"V{q['version']:.0f} · {label}")
            if h == q["version"]:
                edges["serving>evaluator"] = "active"
                if q["passed"] == 0:
                    nodes["serving"] = node("impact", f"V{h} Ready · 품질 저하")
        else:
            nodes["evaluator"] = node("unknown", "평가 실행 실패")

    busy = True
    if j is not None:
        builds, queued, in_queue = j
        builds = sorted(builds, key=lambda b: b["number"], reverse=True)
        busy = bool(queued or in_queue or any(b.get("building") for b in builds))
        nodes["jenkins"] = node("ok", "API 응답 정상")
        nodes["modeldeploy"] = node("recover" if busy else "standby",
                                     "빌드 진행/대기" if busy else "Job 대기")
        fault = next((b for b in builds if operation(b, "fault_test", "fault-test")), None)
        fault_queue = next((b for b in queued if operation(b, "fault_test", "fault-test")), None)
        if fault_queue is not None:
            phase("inject", 1, "FAULT_TEST 대기열 확인 · V2 배포 대기")
            edges["backend>modeldeploy"] = "recover"
        elif fault is not None:
            start = build_time(fault)
            rb = next((b for b in builds if b["number"] > fault["number"]
                      and operation(b, "rollback", "champion")), None)
            event(fault, "fault", "FAULT_TEST 빌드 확인",
                  f"Build #{fault['number']} · {fault.get('result') or 'RUNNING'}")
            phase("inject", 1, "FAULT_TEST 빌드 확인 · V2 로딩 대기")
            if h == 2:
                phase("inject", 2, "V2 Ready · Golden Dataset 평가 진행")
                nodes["modelwatch"] = node("standby", "V2 테스트 중 자동 배포 차단")
            if q and q["success"] == 1 and q["version"] == 2 and q["ts"] >= start:
                if q["passed"] == 0:
                    phase("inject", 2, f"V2 평가 실패 {q['failures']:.0f}회 · 편차 {q['deviation']:.1f} µm")
                    event(fault, "quality", "V2 품질 저하 관측",
                          f"편차 {q['deviation']:.1f} µm", "warn")
                if q["incident"] == 1 and q["failures"] >= 2:
                    phase("recover", 3, "Incident 확정 · Controller의 ROLLBACK 요청 대기")
                    event(fault, "incident", "품질 장애 확정", "Prometheus incident=1", "err")
            if rb is not None:
                event(rb, "rollback", "Jenkins ROLLBACK 빌드 관측",
                      f"Build #{rb['number']} · {rb.get('result') or 'RUNNING'}")
                phase("recover", 3, "ROLLBACK 빌드 관측 · V1 배포 대기")
                nodes["rollback"] = node("recover", "ROLLBACK 빌드 관측")
                edges["rollback>modeldeploy"] = "recover"
                if h == 1:
                    phase("recover", 4, "V1 Ready · 새 품질 평가 대기")
                if not rb.get("building") and rb.get("result") not in ("SUCCESS", None):
                    phase("wait", 3, "ROLLBACK 빌드 실패 · 수동 점검 필요")
                # Actual PASS must be fresh and timestamped after the rollback build began.
                # Do not call a build observation proof of the controller's direct action.
                if rb.get("result") == "SUCCESS" and healthy(h, q) and q["ts"] >= build_time(rb):
                    phase("done", 4, "복구 완료 · Jenkins ROLLBACK 성공 및 V1 품질 PASS")
                    nodes["rollback"] = node("ok", "롤백 결과 검증 완료")
                    edges["rollback>modeldeploy"] = "standby"
                    event(rb, "recovered", "V1 복구 검증 완료", "Serving V1 · 최신 평가 PASS", "ok")
            elif (not fault.get("building") and fault.get("result") not in ("SUCCESS", None)
                  and h != 2):
                phase("wait", 1, "FAULT_TEST 빌드 실패 · Jenkins 점검 필요")
            if run["phase"] != "done" and time.time() - start > 300:
                phase("wait", run["step"], "5분 초과 · Jenkins/Controller 점검 필요")
    if not healthy(h, q) and run is not None and run["phase"] == "done":
        phase("wait", 4, "복구 상태 재확인 필요")
    if h is None or q is None:
        notice = "Serving 또는 품질 메트릭 미수집 · " + notice
    if j is None:
        notice = "Jenkins 상태 미확인 · " + notice
    ready = (enabled() and healthy(h, q) and not busy
             and (run is None or run["phase"] == "done"))
    return dict(nodes=nodes, edges=edges, metrics=metrics, run=run,
                events=events, banner=notice, canInject=ready)

def snapshot(h, q, j):
    global PENDING
    result = observed_events(h, q, j)
    p = PENDING
    if p is not None:
        # Only a correlated build can release the local request latch.
        if j is not None and p.get("queue_id") is not None and any(
            b.get("queueId") == p["queue_id"] and operation(b, "fault_test", "fault-test")
            for b in j[0]
        ):
            if PENDING is p:
                PENDING = None
        else:
            result["canInject"] = False
            result["run"] = dict(scenarioId="s3", faultId="bad-model",
                                 phase="wait" if p.get("uncertain") else "inject", step=1)
            result["banner"] = ("Jenkins 요청 결과 미확인 · 재요청 금지 / 관리자 확인"
                                if p.get("uncertain") else "Jenkins 요청 수락 · 빌드 관측 대기")
    return result

router = APIRouter(prefix="/api/ops/mlops", tags=["MLOps"],
                   dependencies=[Depends(require_admin)])

@router.get("/state")
def get_mlops_state(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return snapshot(*poll(Sources()))

@router.post("/fault-test", status_code=202)
def fault_test(response: Response):
    global PENDING
    response.headers["Cache-Control"] = "no-store"
    if not enabled():
        raise HTTPException(503, "장애 테스트가 비활성화되어 있습니다.")
    if not POST_LOCK.acquire(blocking=False):
        raise HTTPException(409, "다른 장애 요청이 진행 중입니다.")
    try:
        sources = Sources()
        h, q, j = poll(sources)
        if not sources.credentials or not snapshot(h, q, j)["canInject"]:
            raise HTTPException(409, "V1 정상/최신 평가/Jenkins 유휴 조건 미충족")
        # Never retry uncertain submission automatically. No secret leaves the backend.
        PENDING = {"queue_id": None, "uncertain": True}
        try:
            queue_id = sources.trigger()
            PENDING = {"queue_id": queue_id, "uncertain": queue_id is None}
        except Exception:
            raise HTTPException(502, "Jenkins 요청 결과 미확인. 재시도 전 대기열과 빌드를 확인하세요.") from None
        return snapshot(h, q, j)
    finally:
        POST_LOCK.release()
