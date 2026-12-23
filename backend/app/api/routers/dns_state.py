"""DNS 이중화 화면(/dns.html)에 실제 상태를 전달하고, 관리자(aim-admin)의 장애 생성을 관제로 넘긴다.

관제 서버의 응답에는 승인 코드와 내부 주소가 들어 있어 그대로 넘기지 않고 화면에 필요한 값만 고른다.
환경 변수 DNS_MONITOR_URL이 없으면 꺼져 있고, 화면은 DEMO로 동작한다.
장애 생성은 관제에 이미 있는 기능(outage_test, outage_stop)을 그대로 부른다. 관제의 승인 코드는 여기서만 읽어 쓰고 화면에는 보내지 않는다.
"""
import json
import os
import threading
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from fastapi import APIRouter, Depends, HTTPException, Response

from app.core.auth import require_admin

router = APIRouter(prefix="/api/dns", tags=["DNS HA"])

CACHE_SEC = 1.0    # 보는 사람이 많아도 관제에는 1초에 한 번만 묻는다
KEEP_SEC = 5.0     # 다른 요청이 묻는 중이면 이만큼 지난 값까지는 그대로 쓴다
TIMEOUT_SEC = 2
COMMAND_TIMEOUT_SEC = 12    # 관제가 주 DNS에 명령하고 답을 받을 때까지
MAX_BYTES = 200_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = build_opener(ProxyHandler({}), NoRedirect())
_lock = threading.Lock()
_command_lock = threading.Lock()
_cache = {"at": None, "data": None}


def fetch(url):
    with _opener.open(Request(url, headers={"Accept": "application/json"}), timeout=TIMEOUT_SEC) as res:
        return json.loads(res.read(MAX_BYTES))


def pick(source, *keys):
    return {key: source.get(key) for key in keys}


def public_view(raw):
    """화면이 쓰는 값만 남긴다. 새 항목이 관제에 생겨도 여기 적지 않으면 나가지 않는다."""
    outage = raw["outage"]
    if outage is not None:
        outage = {
            **pick(outage, "running", "phase", "left_sec", "cut_sec"),
            "impact": pick(outage.get("impact") or {}, "ha_sec"),
        }
    return {
        "read_only": True,
        **pick(raw, "state", "learning", "now", "primary_down_sec"),
        "last": pick(raw["last"], "t", "probe_ms"),
        "probes": [pick(probe, "ok", "sb_ok") for probe in raw["probes"]],
        "standby": pick(raw.get("standby") or {}, "ok", "probe_ok", "probe_ms"),
        "outage": outage,
    }


def current(url):
    def cached(limit):
        at = _cache["at"]
        return at is not None and time.monotonic() - at < limit

    if cached(CACHE_SEC):
        return _cache["data"]
    if not _lock.acquire(blocking=False):
        return _cache["data"] if cached(KEEP_SEC) else None
    try:
        if not cached(CACHE_SEC):
            try:
                data = public_view(fetch(url))
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                data = None
            _cache.update(at=time.monotonic(), data=data)
        return _cache["data"]
    finally:
        _lock.release()


@router.get("/state", responses={
    404: {"description": "연동이 꺼져 있음 (DNS_MONITOR_URL 없음)"},
    503: {"description": "관제 서버에 연결하지 못함"},
})
def get_dns_state(response: Response):
    response.headers["Cache-Control"] = "no-store"
    url = os.getenv("DNS_MONITOR_URL", "")
    if not url:
        raise HTTPException(404, "DNS 관제 연동이 꺼져 있습니다.")
    data = current(url)
    if data is None:
        raise HTTPException(503, "DNS 관제 상태를 확인하지 못했습니다.")
    return data


def send(url, body):
    request = Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    with _opener.open(request, timeout=COMMAND_TIMEOUT_SEC) as res:
        return json.loads(res.read(MAX_BYTES))


def command(name, user):
    """관제의 단추 하나를 관리자 대신 누른다. 한 번에 하나만 보내고, 누른 사람은 관제 기록에 남는다."""
    url = os.getenv("DNS_MONITOR_URL", "")
    if not url:
        raise HTTPException(404, "DNS 관제 연동이 꺼져 있습니다.")
    if not _command_lock.acquire(blocking=False):
        raise HTTPException(429, "다른 요청을 처리 중입니다. 잠시 뒤 다시 눌러 주세요.")
    try:
        code = fetch(url)["approve_code"]
        result = send(url.rsplit("/", 1)[0] + "/" + name, {"operator": user["username"] or user["id"], "code": code})
        return {"ok": bool(result.get("ok")), "error": result.get("error")}
    except HTTPError as exc:
        raise HTTPException(502, "DNS 관제가 요청을 처리하지 못했습니다.") from exc
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise HTTPException(503, "DNS 관제의 답을 받지 못했습니다. DNS 상태를 먼저 확인해 주세요.") from exc
    finally:
        _command_lock.release()


COMMAND_ERRORS = {
    401: {"description": "로그인하지 않음"},
    403: {"description": "관리자(aim-admin)가 아님"},
    404: {"description": "연동이 꺼져 있음 (DNS_MONITOR_URL 없음)"},
    429: {"description": "다른 요청을 처리 중"},
    502: {"description": "관제가 요청을 처리하지 못함"},
    503: {"description": "관제 서버의 답을 받지 못함"},
}


@router.post("/outage", responses=COMMAND_ERRORS)
def start_dns_outage(user: dict = Depends(require_admin)):
    return command("outage_test", user)


@router.post("/outage/stop", responses=COMMAND_ERRORS)
def stop_dns_outage(user: dict = Depends(require_admin)):
    return command("outage_stop", user)
