# [추가] 새 가입자 알림(휴대폰 ntfy 또는 메일). Keycloak은 가입을 백엔드에 알려 주지 않으므로 주기적으로 승인 대기 목록을 확인.
# 이미 알린 사용자는 audit_logs의 event_key(signup:<id>)로 걸러서 한 번만 알림.
import asyncio
import logging
import os

from app.services import audit_log, mailer, ntfy


logger = logging.getLogger("uvicorn.error")


def is_enabled():
    # 휴대폰 알림(ntfy) 또는 메일 중 하나라도 설정돼 있으면 동작
    notify = ntfy.is_configured() or (
        mailer.is_configured() and bool(mailer.admin_recipients())
    )
    return (
        notify
        and bool(os.getenv("KEYCLOAK_INTERNAL_URL"))
        and bool(os.getenv("KEYCLOAK_CLIENT_SECRET"))
        and interval_seconds() > 0
    )


def interval_seconds():
    try:
        return int(os.getenv("SIGNUP_CHECK_SECONDS", "300"))
    except ValueError:
        return 300


def check_once():
    """승인 대기 목록에서 처음 보는 사용자만 기록하고 관리자에게 알림. 새로 알린 수를 반환."""
    from app.services.keycloak_admin import KeycloakAdmin

    users = KeycloakAdmin().list_pending_users()
    new_users = [
        user for user in users
        if audit_log.record(
            action="user.signup",
            result="success",
            actor_type="system",
            target_type="user",
            target_id=user["id"],
            target_name=user.get("username"),
            detail=user.get("email"),
            event_key=f"signup:{user['id']}",
        )
    ]
    if new_users:
        ntfy.send_signup_notice(len(new_users), len(users))  # 휴대폰 알림(숫자만)
        if mailer.is_configured() and mailer.admin_recipients():
            mailer.send_signup_notice(new_users)
    return len(new_users)


async def run_signup_notifier(stop):
    while not stop.is_set():
        try:
            await asyncio.to_thread(check_once)
        except Exception as exc:
            # Keycloak·DB 일시 장애는 다음 주기에 다시 시도
            logger.warning("signup check failed: %s", getattr(exc, "detail", type(exc).__name__))
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds())
        except asyncio.TimeoutError:
            pass
