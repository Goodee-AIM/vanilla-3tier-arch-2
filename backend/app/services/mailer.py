# [추가] 메일 발송(SMTP). 기본 꺼짐: SMTP_USER/SMTP_PASSWORD가 비어 있으면 아무것도 안 함
import logging
import os
import smtplib
from email.message import EmailMessage


logger = logging.getLogger("uvicorn.error")


def is_configured():
    return bool(os.getenv("SMTP_USER") and os.getenv("SMTP_PASSWORD"))


def admin_recipients():
    raw = os.getenv("ADMIN_NOTIFY_EMAILS", "")
    return [item.strip() for item in raw.split(",") if item.strip()]


def public_url():
    return os.getenv("APP_PUBLIC_URL", "https://aimw.duckdns.org").rstrip("/")


def send_mail(to, subject, body):
    """보내면 True. 설정이 없거나 실패하면 False(예외 없음)."""
    recipients = [to] if isinstance(to, str) else list(to)
    recipients = [item for item in recipients if item]
    if not is_configured() or not recipients:
        return False

    user = os.environ["SMTP_USER"]
    message = EmailMessage()
    message["From"] = os.getenv("SMTP_FROM", user)
    message["To"] = ", ".join(recipients)
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP(
            os.getenv("SMTP_HOST", "smtp.gmail.com"),
            int(os.getenv("SMTP_PORT", "587")),
            timeout=10,
        ) as smtp:
            smtp.starttls()
            smtp.login(user, os.environ["SMTP_PASSWORD"])
            smtp.send_message(message)
        return True
    except Exception:
        # 비밀번호가 로그에 남지 않도록 예외 종류만 기록
        logger.warning("mail send failed", exc_info=False)
        return False


def send_signup_notice(users):
    names = "\n".join(
        f"- {user.get('username')} ({user.get('email') or '-'})" for user in users
    )
    return send_mail(
        admin_recipients(),
        f"[AIM] 가입 승인 대기 {len(users)}명",
        f"새 가입 신청이 있습니다.\n\n{names}\n\n"
        f"승인: {public_url()}/admin (VPN 연결 후)\n",
    )

