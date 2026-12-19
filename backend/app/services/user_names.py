# [추가] 작업 기록 화면용: 사용자 UUID → Keycloak 아이디. DB에는 UUID만 저장하고 화면을 열 때만 조회
# - 같은 요청 안의 중복 UUID는 한 번만, 결과는 5분 캐시(실패·탈퇴도 캐시해 Keycloak에 반복 요청 안 함)
# - Keycloak 설정이 없거나 조회 실패, 탈퇴한 사용자는 None → 화면은 UUID 앞 8자리로 표시
import logging
import threading
import time
import uuid

logger = logging.getLogger("uvicorn.error")

TTL_SECONDS = 300
MAX_LOOKUPS = 50       # 한 번 조회에서 Keycloak에 묻는 최대 사용자 수
MAX_CACHE = 1000

_cache = {}
_lock = threading.Lock()


def _cached(user_id, now):
    entry = _cache.get(user_id)
    if entry and now - entry[1] < TTL_SECONDS:
        return True, entry[0]
    return False, None


def _store(user_id, name, now):
    with _lock:
        if len(_cache) >= MAX_CACHE:
            _cache.clear()
        _cache[user_id] = (name, now)


def _valid(user_id):
    try:
        return str(uuid.UUID(user_id)) == user_id.lower()
    except (ValueError, AttributeError, TypeError):
        return False


def resolve(user_ids, admin_factory=None):
    """{UUID: 아이디 또는 None}. Keycloak 오류는 예외 없이 None."""
    now = time.monotonic()
    result, missing = {}, []
    for user_id in dict.fromkeys(user_ids):
        if not _valid(user_id):
            continue
        hit, name = _cached(user_id, now)
        if hit:
            result[user_id] = name
        elif len(missing) < MAX_LOOKUPS:
            missing.append(user_id)
    if not missing:
        return result

    try:
        if admin_factory is None:
            from app.services.keycloak_admin import KeycloakAdmin
            admin_factory = KeycloakAdmin
        admin = admin_factory()
    except Exception as exc:
        logger.warning("user name lookup unavailable: %s", type(exc).__name__)
        return result

    for user_id in missing:
        try:
            user = admin.api(f"/users/{user_id}") or {}
            name = user.get("username") or None
        except Exception:
            name = None  # 탈퇴(404) 등
        _store(user_id, name, now)
        result[user_id] = name
    return result


# [추가] 처리자와 대상(가입 승인·거절 등 Keycloak 사용자)을 한 번에. Keycloak 조회도 한 번
def fill_names(rows, admin_factory=None):
    """비어 있는 actor_name, target_name(target_type=user)을 아이디로 채움(rows를 직접 바꿈)."""
    actors = [row for row in rows if row.get("actor_id") and not row.get("actor_name")]
    targets = [
        row for row in rows
        if row.get("target_type") == "user" and row.get("target_id") and not row.get("target_name")
    ]
    if not actors and not targets:
        return
    ids = [row["actor_id"] for row in actors] + [row["target_id"] for row in targets]
    names = resolve(ids, admin_factory)
    for row in actors:
        row["actor_name"] = names.get(row["actor_id"])
    for row in targets:
        row["target_name"] = names.get(row["target_id"])


def fill_actor_names(rows, admin_factory=None):
    """actor_name이 비어 있는 사용자 행에 아이디를 채움(rows를 직접 바꿈, 응답에만 쓰고 DB는 그대로)."""
    # [변경] 반환값 없음(Sonar: 항상 같은 값을 반환하는 함수)
    targets = [row for row in rows if row.get("actor_id") and not row.get("actor_name")]
    if targets:
        names = resolve([row["actor_id"] for row in targets], admin_factory)
        for row in targets:
            row["actor_name"] = names.get(row["actor_id"])
