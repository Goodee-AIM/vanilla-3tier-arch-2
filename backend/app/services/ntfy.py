# [추가] 휴대폰 알림(자체 구축 ntfy). 클러스터 내부 주소로 보내기만 함. NTFY_URL/NTFY_TOPIC이 비면 아무것도 안 함
import json
import logging
import os
import urllib.request


logger = logging.getLogger("uvicorn.error")


def is_configured():
    return bool(os.getenv("NTFY_URL", "").strip() and os.getenv("NTFY_TOPIC", "").strip())


def send(title, message, tags=None):
    """보내면 True. 설정이 없거나 실패하면 False(예외 없음)."""
    if not is_configured():
        return False
    # JSON 방식: 제목에 한글을 써도 됨(HTTP 헤더 방식은 한글 불가)
    body = {"topic": os.environ["NTFY_TOPIC"].strip(), "title": title, "message": message}
    if tags:
        body["tags"] = tags
    headers = {"Content-Type": "application/json"}
    token = os.getenv("NTFY_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        os.environ["NTFY_URL"].strip().rstrip("/") + "/",
        method="POST",
        data=json.dumps(body).encode(),
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return 200 <= response.status < 300
    except Exception as exc:
        # 토큰이 로그에 남지 않도록 예외 종류만 기록
        logger.warning("ntfy send failed: %s", type(exc).__name__)
        return False


def send_signup_notice(new_count, pending_count):
    # 개인정보(아이디·이메일) 없이 숫자만
    return send(
        "AIM 가입 승인 대기",
        f"새 가입 신청 {new_count}명 · 승인 대기 총 {pending_count}명",
        tags=["bust_in_silhouette"],
    )
