# [추가] 메일 문구 3종: 관리자 가입 알림 / 가입 승인 / 가입 거절. 각 함수는 (제목, 본문 텍스트, 본문 HTML)
from datetime import datetime, timedelta, timezone
from html import escape

KST = timezone(timedelta(hours=9))
ROLE_NAMES = {"aim-user": "일반 사용자", "aim-admin": "관리자"}


def _kst(ms):
    try:
        return datetime.fromtimestamp(int(ms) / 1000, KST).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OverflowError, OSError):
        return "-"


def _name(user):
    full = " ".join(part for part in (user.get("lastName"), user.get("firstName")) if part)
    return full or "-"


def _html(title, rows, button_text, button_url, note=""):
    table = "".join(
        f'<tr><td style="padding:6px 16px 6px 0;color:#8190a7;white-space:nowrap">{escape(k)}</td>'
        f'<td style="padding:6px 0;color:#24324a">{escape(v)}</td></tr>'
        for k, v in rows
    )
    note_html = f'<p style="color:#8190a7;font-size:13px;margin:16px 0 0">{escape(note)}</p>' if note else ""
    return (
        '<div style="font-family:Arial,sans-serif;font-size:15px;max-width:520px">'
        f'<h2 style="font-size:18px;color:#24324a;margin:0 0 16px">{escape(title)}</h2>'
        f'<table style="border-collapse:collapse">{table}</table>'
        f'<p style="margin:20px 0 0"><a href="{escape(button_url)}" '
        'style="background:#3a6df0;color:#fff;padding:10px 18px;border-radius:6px;text-decoration:none">'
        f'{escape(button_text)}</a></p>{note_html}'
        '<p style="color:#b0bac9;font-size:12px;margin:24px 0 0">AIM 공구 마모 진단 · 발신 전용 메일입니다.</p>'
        "</div>"
    )


def signup_notice(users, base_url):
    """관리자에게: 새 가입 신청(누가 언제)."""
    subject = f"[AIM] 가입 승인 대기 {len(users)}명"
    lines, blocks = [], []
    for user in users:
        rows = [
            ("아이디", user.get("username") or "-"),
            ("이름", _name(user)),
            ("이메일", user.get("email") or "-"),
            ("신청 시각", _kst(user.get("createdTimestamp"))),
        ]
        lines.append("\n".join(f"  {k}: {v}" for k, v in rows))
        blocks.append(rows)
    url = f"{base_url}/admin"
    text = "새 가입 신청이 있습니다.\n\n" + "\n\n".join(lines) + f"\n\n승인·거절: {url} (VPN 연결 후)\n"
    rows = [row for block in blocks for row in block + [("", "")]][:-1]
    html = _html("새 가입 신청", rows, "가입 승인 화면 열기", url, "관리자 화면은 VPN 연결 후 열립니다.")
    return subject, text, html


def approved(username, role, base_url):
    """가입자에게: 승인됨."""
    role_name = ROLE_NAMES.get(role, role)
    url = f"{base_url}/login"
    subject = "[AIM] 가입이 승인되었습니다"
    text = (
        f"{username} 님, 가입이 승인되었습니다.\n\n"
        f"  권한: {role_name}\n\n"
        f"로그인: {url}\n"
    )
    html = _html("가입이 승인되었습니다", [("아이디", username), ("권한", role_name)], "로그인하기", url)
    return subject, text, html


def rejected(username, base_url):
    """가입자에게: 거절됨."""
    subject = "[AIM] 가입 신청 결과 안내"
    text = (
        f"{username} 님, 가입 신청이 승인되지 않았습니다.\n"
        "문의가 필요하면 관리자에게 연락해 주세요.\n"
    )
    html = _html(
        "가입 신청이 승인되지 않았습니다", [("아이디", username)], "AIM 소개 페이지", base_url,
        "문의가 필요하면 관리자에게 연락해 주세요.",
    )
    return subject, text, html
