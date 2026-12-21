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


def send_mail(to, subject, body, html=None):  # [변경] html: HTML 본문(있으면 텍스트와 함께 보냄)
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
    if html:  # [추가] HTML을 못 보는 메일 앱은 텍스트 본문을 보여 줌
        message.add_alternative(html, subtype="html")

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


# [변경] 문구는 mail_templates.py로. 이름·이메일·신청 시각은 메일 본문에만 들어가고 DB에는 저장하지 않음
def send_signup_notice(users):
    from app.services import mail_templates

    subject, text, html = mail_templates.signup_notice(users, public_url())
    return send_mail(signup_recipients(), subject, text, html)  # [변경] 관리자 전원 + Secret 주소


# [추가] 가입 알림 받는 사람: Keycloak 관리자 그룹 전원의 이메일 + ADMIN_NOTIFY_EMAILS(중복 제거)
def signup_recipients(admin_factory=None):
    from app.services import member_list

    emails = member_list.admin_emails(admin_factory) + admin_recipients()
    seen, result = set(), []
    for email in emails:
        if email.lower() not in seen:
            seen.add(email.lower())
            result.append(email)
    return result


# [추가] 가입자에게 승인·거절 결과 메일. SIGNUP_RESULT_MAIL=0이면 끔
def result_mail_enabled():
    return os.getenv("SIGNUP_RESULT_MAIL", "1") != "0" and is_configured()


def send_signup_result(user_id, action, role=None, admin_factory=None):
    """승인·거절된 사용자의 이메일을 Keycloak에서 조회해 결과 메일 발송. 이메일은 저장하지 않음."""
    if not result_mail_enabled():
        return False
    from app.services import mail_templates

    try:
        if admin_factory is None:
            from app.services.keycloak_admin import KeycloakAdmin
            admin_factory = KeycloakAdmin
        user = admin_factory().api(f"/users/{user_id}") or {}
    except Exception as exc:
        logger.warning("result mail lookup failed: %s", type(exc).__name__)
        return False

    email, username = user.get("email"), user.get("username") or "-"
    if not email:
        return False
    if action == "approve":
        subject, text, html = mail_templates.approved(username, role, public_url())
    else:
        subject, text, html = mail_templates.rejected(username, public_url())
    sent = send_mail(email, subject, text, html)
    logger.info("result mail %s: action=%s user=%s", "sent" if sent else "failed", action, user_id)
    return sent
