# [추가] 사용자 활동 기록. 요청은 막지 않고, 응답이 끝난 뒤 별도 스레드에서 audit_logs에 한 줄 남김
# - 토큰이 있고 유효하면 사용자 UUID, 없거나 틀리면 익명(actor_id 없음). 이름·이메일은 저장하지 않음
# - 조회(GET)와 프로그램용 API, 관리자 API(/api/admin, 따로 기록)는 남기지 않음
import asyncio
import json
import logging
import re

from fastapi.security import HTTPAuthorizationCredentials

from app.services import audit_log


logger = logging.getLogger("uvicorn.error")

WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

# (메서드, 경로 정규식, action). 위에서부터 먼저 맞는 것
ACTIONS = [
    ("POST", r"^/api/measurements/auto-predict$", "measurement.upload"),
    ("POST", r"^/api/measurements/(?P<id>\d+)/retry$", "measurement.retry"),
    ("POST", r"^/api/measurements/(?P<id>\d+)/replay-predict$", "measurement.replay"),
    ("PATCH", r"^/api/monitoring/alerts/(?P<id>\d+)/acknowledge$", "alert.acknowledge"),
    ("PATCH", r"^/api/alerts/(?P<id>\d+)/acknowledge$", "alert.acknowledge"),
    ("POST", r"^/api/monitoring/restart$", "monitoring.restart"),
    ("POST", r"^/api/measurements/iot-batches/reset$", "iot.reset"),  # [추가] IoT 측정 데이터 초기화(관리자 버튼)
]
ACTIONS = [(method, re.compile(pattern), action) for method, pattern, action in ACTIONS]

# 기록하지 않는 경로: 관리자 API(별도 기록), 프로그램용(자체 토큰·내부 호출)
SKIP = re.compile(
    r"^/api/admin/"
    r"|^/api/measurements/datasets/minio-event$"
    r"|^/api/monitoring/(start|pause|reset)$"
    r"|^/api/measurements/\d+/predict$"
    r"|^/api/prediction-auth/"
    r"|^/api/sensors/cutting-segment$"  # [변경] 구간 지정은 화면이 그래프용으로 자동 호출(계산만, 저장 없음) → 기록 안 함
    r"|^/api/measurements/iot-batches(/readiness|/reset-command/ack)?$"  # [변경] IoT 장치가 보내는 요청만 제외. 사람이 누르는 /reset은 기록
)


def classify(method, path):
    """기록할 요청이면 (action, 대상 번호), 아니면 None."""
    if method not in WRITE_METHODS or not path.startswith("/api/") or SKIP.search(path):
        return None
    for rule_method, pattern, action in ACTIONS:
        if rule_method != method:
            continue
        match = pattern.match(path)
        if match:
            return action, match.groupdict().get("id")
    # 그 밖의 사람용 쓰기 API는 "기타"로 경로만 남김(숫자는 {id}로 바꿔 줄 수를 줄임)
    return "api.other", None


def result_of(status):
    if 200 <= status < 400:
        return "success"
    if status in (401, 403, 429):
        return "denied"
    return "failed"


def actor_id_from(authorization):
    """Authorization: Bearer 토큰이 유효하면 사용자 UUID. 검사 실패는 None(익명)."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    from app.core.auth import get_current_user

    try:
        user = get_current_user(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=authorization[7:].strip())
        )
        return user["id"]
    except Exception:
        return None


# [추가] 업로드 기록의 detail: {"http": 201, "image": [이름, 크기], "sensor": [이름, 크기]} (255자 안에 들어가게 이름은 80자까지)
def upload_detail(status, upload):
    def item(value):
        name, size = (list(value or []) + [None, None])[:2]
        return [str(name)[:80] if name else None, size if isinstance(size, int) else None]

    return json.dumps(
        {"http": status, "image": item(upload.get("image")), "sensor": item(upload.get("sensor"))},
        ensure_ascii=False,
    )


def write(method, path, status, authorization, source_ip, upload=None):  # [변경] upload: 업로드 파일 정보·추론 번호
    found = classify(method, path)
    if found is None:
        return
    action, target_id = found
    actor_id = actor_id_from(authorization)
    if action == "api.other" and not actor_id:  # [추가] 로그인 토큰 없는 "기타" 쓰기는 프로그램 요청으로 보고 기록 안 함
        return
    detail = f"http={status}"
    if action == "api.other":
        template = re.sub(r"/\d+", "/{id}", path)
        detail = f"{method} {template} http={status}"
    if action == "measurement.upload" and upload:  # [추가] 업로드는 추론 번호를 대상으로, 파일 이름·크기는 detail에
        target_id = upload.get("measurement_id") or target_id
        detail = upload_detail(status, upload)
    audit_log.record(
        action=action,
        result=result_of(status),
        actor={"id": actor_id} if actor_id else None,
        actor_type="user",
        target_type="measurement" if action.startswith("measurement.") else None,
        target_id=target_id,
        detail=detail,
        source_ip=source_ip,
    )


class ActivityLogMiddleware:
    """ASGI 미들웨어. 본문은 읽지 않고(업로드 영향 없음) 응답 상태만 확인."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or classify(scope["method"], scope["path"]) is None:
            await self.app(scope, receive, send)
            return

        status = {"code": 500}
        state = scope.setdefault("state", {})  # [추가] 라우터가 request.state에 남긴 업로드 정보를 받기 위함

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            forwarded = headers.get("x-forwarded-for", "").split(",")[0].strip()
            source_ip = forwarded or (scope.get("client") or (None,))[0]
            task = asyncio.create_task(asyncio.to_thread(
                _safe_write, scope["method"], scope["path"], status["code"],
                headers.get("authorization"), source_ip,
                state.get("audit_upload") if isinstance(state, dict) else None,  # [추가] 업로드 파일 정보
            ))
            _pending.add(task)
            task.add_done_callback(_pending.discard)


_pending = set()


def _safe_write(*args):
    try:
        write(*args)
    except Exception:
        logger.exception("activity log failed")


# [추가] 보관 기간이 지난 기록 삭제(관리자·사용자 모두). AUDIT_RETENTION_DAYS=0이면 끔
def retention_days():
    import os

    try:
        return int(os.getenv("AUDIT_RETENTION_DAYS", "365"))
    except ValueError:
        return 365


async def run_retention_worker(stop):
    while not stop.is_set():
        days = retention_days()
        if days > 0:
            try:
                deleted = await asyncio.to_thread(audit_log.delete_older_than, days)
                if deleted:
                    logger.info("audit logs deleted: %s rows older than %s days", deleted, days)
            except Exception as exc:
                logger.warning("audit retention failed: %s", type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=86400)
        except asyncio.TimeoutError:
            pass
