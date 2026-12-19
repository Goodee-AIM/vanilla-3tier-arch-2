# [추가] 작업 기록 화면의 사용자 아이디 표시
import pytest
from fastapi import HTTPException

from app.services import user_names

A = "11111111-1111-1111-1111-111111111111"
B = "22222222-2222-2222-2222-222222222222"


class FakeAdmin:
    calls = []
    created = 0

    def __init__(self):
        FakeAdmin.created += 1

    def api(self, path):
        FakeAdmin.calls.append(path)
        if path.endswith(B):
            raise HTTPException(status_code=502, detail="Keycloak API failed (HTTP 404)")
        return {"id": A, "username": "aim-admin01"}


@pytest.fixture(autouse=True)
def reset():
    user_names._cache.clear()
    FakeAdmin.calls, FakeAdmin.created = [], 0


def test_names_filled_once_per_uuid_and_cached():
    rows = [
        {"actor_id": A, "actor_name": None},
        {"actor_id": A, "actor_name": None},
        {"actor_id": B, "actor_name": None},
        {"actor_id": "x", "actor_name": "boss"},
        {"actor_id": None, "actor_name": None},
    ]
    user_names.fill_actor_names(rows, FakeAdmin)
    assert [row["actor_name"] for row in rows] == ["aim-admin01", "aim-admin01", None, "boss", None]
    assert FakeAdmin.calls == [f"/users/{A}", f"/users/{B}"]

    user_names.fill_actor_names([{"actor_id": A, "actor_name": None}, {"actor_id": B, "actor_name": None}], FakeAdmin)
    assert len(FakeAdmin.calls) == 2 and FakeAdmin.created == 1  # 캐시(실패도)


def test_keycloak_unavailable_keeps_uuid():
    def broken():
        raise HTTPException(status_code=503, detail="Keycloak integration is not configured")
    rows = [{"actor_id": A, "actor_name": None}]
    user_names.fill_actor_names(rows, broken)
    assert rows[0]["actor_name"] is None


def test_non_uuid_is_never_sent_to_keycloak():
    rows = [{"actor_id": "../../users", "actor_name": None}]
    user_names.fill_actor_names(rows, FakeAdmin)
    assert FakeAdmin.calls == [] and rows[0]["actor_name"] is None


def test_cache_expires(monkeypatch):
    user_names.resolve([A], FakeAdmin)
    monkeypatch.setattr(user_names, "TTL_SECONDS", 0)
    user_names.resolve([A], FakeAdmin)
    assert len(FakeAdmin.calls) == 2


# [추가] 대상(가입 승인·거절된 사용자)도 아이디로
def test_targets_filled_with_one_keycloak_session():
    rows = [
        {"actor_id": A, "actor_name": None, "target_type": "user", "target_id": A, "target_name": None},
        {"actor_id": "x", "actor_name": "boss", "target_type": "user", "target_id": B, "target_name": None},
        {"actor_id": None, "actor_name": None, "target_type": "measurement", "target_id": "12", "target_name": None},
        {"actor_id": None, "actor_name": None, "target_type": "user", "target_id": A, "target_name": "old-name"},
    ]
    user_names.fill_names(rows, FakeAdmin)
    assert [row["target_name"] for row in rows] == ["aim-admin01", None, None, "old-name"]
    assert rows[0]["actor_name"] == "aim-admin01"
    assert FakeAdmin.created == 1 and FakeAdmin.calls == [f"/users/{A}", f"/users/{B}"]
