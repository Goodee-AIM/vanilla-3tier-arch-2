# [추가] 작업 기록(audit_logs) 저장·조회. 기록 실패가 본 작업을 막지 않도록 예외를 삼키고 로그만 남김
import logging
import os
from datetime import datetime, timedelta, timezone  # [변경] 보관 기간 삭제용 timedelta

from app.core.database import get_connection


logger = logging.getLogger("uvicorn.error")

MAX_LIMIT = 500


def _clip(value, size):
    if value is None:
        return None
    return str(value)[:size]


def client_ip(request):
    """요청 출발지. 앞단 프록시가 붙인 X-Forwarded-For의 첫 주소, 없으면 직접 연결 주소."""
    forwarded = request.headers.get("x-forwarded-for", "")
    first = forwarded.split(",")[0].strip()
    if first:
        return first
    return request.client.host if request.client else None


def vpn_ips():
    # VPN 사용자는 server-vpn NAT 주소로 들어옴
    raw = os.getenv("AUDIT_VPN_SOURCE_IPS", "10.10.1.77")
    return {ip.strip() for ip in raw.split(",") if ip.strip()}


def record(
    action,
    result,
    actor=None,
    actor_type="admin",
    target_type=None,
    target_id=None,
    target_name=None,
    detail=None,
    source_ip=None,
    event_key=None,
):
    """한 줄 기록. event_key가 이미 있으면 무시. 새로 들어갔으면 True."""
    actor = actor or {}
    try:
        connection = get_connection()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "INSERT IGNORE INTO audit_logs "
                    "(created_at, actor_type, actor_id, actor_name, action, "
                    "target_type, target_id, target_name, result, detail, "
                    "source_ip, event_key) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        datetime.now(timezone.utc).replace(tzinfo=None),
                        _clip(actor_type, 16),
                        _clip(actor.get("id"), 64),
                        _clip(actor.get("username"), 255),
                        _clip(action, 40),
                        _clip(target_type, 32),
                        _clip(target_id, 64),
                        _clip(target_name, 255),
                        _clip(result, 16),
                        _clip(detail, 255),
                        _clip(source_ip, 45),
                        _clip(event_key, 100),
                    ),
                )
                inserted = cursor.rowcount == 1
            finally:
                cursor.close()
            connection.commit()
            return inserted
        finally:
            connection.close()
    except Exception:
        logger.exception("audit log write failed: action=%s", action)
        return False


def _iso(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.isoformat(timespec="seconds") + "Z"


def list_logs(limit=100, action=None, actor_type=None):  # [변경] actor_type(admin/user/system) 필터
    limit = max(1, min(int(limit), MAX_LIMIT))
    sql = (
        "SELECT id, created_at, actor_type, actor_id, actor_name, action, "
        "target_type, target_id, target_name, result, detail, source_ip "
        "FROM audit_logs"
    )
    params = []
    # [추가] 로그인 토큰 없는 "기타" 쓰기(IoT 배치 등 프로그램 요청)는 목록에서 숨김. DB에는 그대로 둠
    where = ["NOT (action = 'api.other' AND actor_id IS NULL)"]
    if action:
        where.append("action = %s")
        params.append(action)
    if actor_type:  # [추가]
        where.append("actor_type = %s")
        params.append(actor_type)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT %s"
    params.append(limit)

    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(sql, tuple(params))
            rows = cursor.fetchall()
        finally:
            cursor.close()
    finally:
        connection.close()

    vpn = vpn_ips()
    return [
        {
            **row,
            "created_at": _iso(row["created_at"]),
            "via_vpn": row.get("source_ip") in vpn,
        }
        for row in rows
    ]


# [추가] 보관 기간(일)이 지난 기록 삭제. 한 번에 5000줄씩 나눠 지워 표 잠금을 짧게
def delete_older_than(days, batch=5000):
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
    total = 0
    while True:
        connection = get_connection()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "DELETE FROM audit_logs WHERE created_at < %s ORDER BY id LIMIT %s",
                    (cutoff, batch),
                )
                count = cursor.rowcount
            finally:
                cursor.close()
            connection.commit()
        finally:
            connection.close()
        total += count
        if count < batch:
            return total
