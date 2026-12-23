"""DNS 이중화 화면(/dns.html)에 실제 상태를 전달한다. 조회만 하며 장애 생성은 하지 않는다.

관제 서버의 응답에는 승인 코드와 내부 주소가 들어 있어 그대로 넘기지 않고 화면에 필요한 값만 고른다.
환경 변수 DNS_MONITOR_URL이 없으면 꺼져 있고, 화면은 DEMO로 동작한다.
"""
import json
import os
import threading
import time
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from fastapi import APIRouter, HTTPException, Response

router = APIRouter(prefix="/api/dns", tags=["DNS HA"])

CACHE_SEC = 1.0    # 보는 사람이 많아도 관제에는 1초에 한 번만 묻는다
KEEP_SEC = 5.0     # 다른 요청이 묻는 중이면 이만큼 지난 값까지는 그대로 쓴다
TIMEOUT_SEC = 2
MAX_BYTES = 200_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = build_opener(ProxyHandler({}), NoRedirect())
_lock = threading.Lock()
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
        **pick(raw, "state", "learning", "now"),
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
