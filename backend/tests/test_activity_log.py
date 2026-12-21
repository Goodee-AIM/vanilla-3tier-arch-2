# [추가] 사용자 활동 기록 테스트 (실제 DB·Keycloak 없이)
import sqlite3
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI, File, UploadFile
from fastapi.testclient import TestClient

from app.services import activity_log, audit_log
from test_admin_audit import Connection, sqlite_ddl

USER = "22222222-2222-2222-2222-222222222222"


class DeleteConnection(Connection):
    """sqlite는 DELETE ... ORDER BY ... LIMIT 를 지원하지 않아 테스트에서만 바꿈"""

    def cursor(self, dictionary=False):
        cursor = super().cursor(dictionary)
        original = cursor.execute

        def execute(sql, params=()):
            if sql.startswith("DELETE"):
                sql = sql.replace(" ORDER BY id LIMIT %s", "")
                params = params[:1]
            original(sql, params)
        cursor.execute = execute
        return cursor


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "audit.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(sqlite_ddl())
    monkeypatch.setattr(audit_log, "get_connection", lambda: DeleteConnection(path))
    return path


def rows(path, wait=True):
    for _ in range(50):
        with sqlite3.connect(path) as connection:
            connection.row_factory = sqlite3.Row
            found = [dict(row) for row in connection.execute("SELECT * FROM audit_logs ORDER BY id")]
        if found or not wait:
            return found
        time.sleep(0.02)
    return []


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setattr(activity_log, "actor_id_from", lambda auth: USER if auth == "Bearer good" else None)
    app = FastAPI()
    app.add_middleware(activity_log.ActivityLogMiddleware)

    @app.post("/api/measurements/auto-predict")
    async def upload(file: UploadFile = File(...)):
        return {"size": len(await file.read())}

    @app.post("/api/measurements/{mid}/retry")
    def retry(mid: int):
        return {"id": mid}

    @app.patch("/api/monitoring/alerts/{rid}/acknowledge")
    def ack(rid: int):
        from fastapi import HTTPException
        raise HTTPException(status_code=429)

    @app.get("/api/sets")
    def sets():
        return []

    @app.post("/api/monitoring/start")
    def start():
        return {}

    @app.post("/api/admin/users/x/approve")
    def admin():
        return {}

    @app.post("/api/alerts")
    def other():
        return {}

    with TestClient(app) as test_client:
        yield test_client


def test_upload_is_recorded_with_user_uuid_and_body_still_arrives(client, db):
    response = client.post("/api/measurements/auto-predict", files={"file": ("a.csv", b"12345")},
                           headers={"Authorization": "Bearer good", "X-Forwarded-For": "10.10.1.77, 10.10.1.52"})
    assert response.json() == {"size": 5}
    [row] = rows(db)
    assert row["actor_type"] == "user" and row["actor_id"] == USER and row["actor_name"] is None
    assert row["action"] == "measurement.upload" and row["result"] == "success"
    assert row["source_ip"] == "10.10.1.77"


def test_anonymous_and_target_id(client, db):
    client.post("/api/measurements/7/retry")
    [row] = rows(db)
    assert row["actor_id"] is None and row["target_id"] == "7" and row["target_type"] == "measurement"


def test_denied_is_recorded_but_response_unchanged(client, db):
    assert client.patch("/api/monitoring/alerts/3/acknowledge").status_code == 429
    [row] = rows(db)
    assert row["action"] == "alert.acknowledge" and row["result"] == "denied" and row["detail"] == "http=429"


def test_reads_program_and_admin_calls_are_not_recorded(client, db):
    client.get("/api/sets")
    client.post("/api/monitoring/start")
    client.post("/api/admin/users/x/approve")
    time.sleep(0.2)
    assert rows(db, wait=False) == []


def test_other_writes_keep_path_only(client, db):
    client.post("/api/alerts", headers={"Authorization": "Bearer good"})  # [변경] 기타는 로그인 사용자만 기록
    [row] = rows(db)
    assert row["action"] == "api.other" and row["detail"] == "POST /api/alerts http=200"


def test_classify_rules():
    assert activity_log.classify("POST", "/api/measurements/12/replay-predict") == ("measurement.replay", "12")
    assert activity_log.classify("POST", "/api/monitoring/restart") == ("monitoring.restart", None)
    assert activity_log.classify("POST", "/api/sensors/cutting-segment") is None  # [변경] 구간 지정은 기록 안 함
    assert activity_log.classify("POST", "/api/measurements/12/predict") is None
    assert activity_log.classify("POST", "/api/measurements/datasets/minio-event") is None
    assert activity_log.classify("POST", "/api/prediction-auth/login") is None
    assert activity_log.classify("GET", "/api/measurements/12") is None
    assert activity_log.classify("POST", "/health") is None


def test_invalid_token_is_anonymous(monkeypatch):
    monkeypatch.delenv("KEYCLOAK_ISSUER", raising=False)
    assert activity_log.actor_id_from("Bearer not-a-jwt") is None
    assert activity_log.actor_id_from(None) is None
    assert activity_log.actor_id_from("Basic abc") is None


def test_write_failure_never_raises(monkeypatch):
    def broken():
        raise RuntimeError("db down")
    monkeypatch.setattr(audit_log, "get_connection", broken)
    activity_log._safe_write("POST", "/api/monitoring/restart", 200, None, "1.2.3.4")


def test_retention_deletes_only_old_rows(db):
    old = (datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=400)).isoformat(sep=" ")
    new = (datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=10)).isoformat(sep=" ")
    with sqlite3.connect(db) as connection:
        connection.execute("INSERT INTO audit_logs (created_at, actor_type, action, result) VALUES (?, 'user', 'a', 'success')", (old,))
        connection.execute("INSERT INTO audit_logs (created_at, actor_type, action, result) VALUES (?, 'admin', 'b', 'success')", (new,))
    assert audit_log.delete_older_than(365) == 1
    assert [row["action"] for row in rows(db, wait=False)] == ["b"]


def test_list_filter_by_actor_type(db):
    audit_log.record(action="user.approve", result="success", actor={"id": "a", "username": "boss"})
    audit_log.record(action="alert.acknowledge", result="success", actor={"id": USER}, actor_type="user")
    assert [row["action"] for row in audit_log.list_logs(actor_type="user")] == ["alert.acknowledge"]
    assert len(audit_log.list_logs()) == 2


# [추가] 업로드 기록에 추론 번호·파일 이름·크기 (실제 auto-predict 라우터, 저장·추론은 가짜)
@pytest.fixture
def upload_client(db, monkeypatch):
    from app.api.routers import auto_prediction

    async def fake_create(image, sensor_csv):
        await image.read()
        await sensor_csv.read()
        return {"measurement_id": 42}

    monkeypatch.setattr(activity_log, "actor_id_from", lambda auth: None)
    monkeypatch.setattr(auto_prediction, "_authorize_auto_prediction", lambda request: None)
    monkeypatch.setattr(auto_prediction, "_retry_signing_key", lambda: b"k" * 32)
    monkeypatch.setattr(auto_prediction, "_replay_signing_key", lambda: b"k" * 32)
    monkeypatch.setattr(auto_prediction, "create_measurement", fake_create)
    monkeypatch.setattr(auto_prediction, "execute_prediction", lambda mid: {"status": "normal"})
    app = FastAPI()
    app.add_middleware(activity_log.ActivityLogMiddleware)
    app.include_router(auto_prediction.router)
    with TestClient(app) as test_client:
        yield test_client


def test_upload_records_measurement_id_and_files(upload_client, db):
    import json

    response = upload_client.post(
        "/api/measurements/auto-predict",
        files={"image": ("tool 1.png", b"x" * 10), "sensor_csv": ("s.csv", b"y" * 3)},
    )
    assert response.status_code == 201
    [row] = rows(db)
    assert row["target_type"] == "measurement" and row["target_id"] == "42"
    assert json.loads(row["detail"]) == {"http": 201, "image": ["tool 1.png", 10], "sensor": ["s.csv", 3]}


def test_upload_detail_fits_column():
    detail = activity_log.upload_detail(201, {"image": ["가" * 300, 1], "sensor": [None, "x"]})
    assert len(detail) <= 255
    assert '"sensor": [null, null]' in detail


# [추가] 프로그램 요청(토큰 없는 기타 쓰기, IoT 배치)은 기록 안 함
def test_anonymous_other_writes_and_iot_batches_are_not_recorded(client, db):
    client.post("/api/alerts")
    time.sleep(0.2)
    assert rows(db, wait=False) == []
    assert activity_log.classify("POST", "/api/measurements/iot-batches") is None
    assert activity_log.classify("POST", "/api/measurements/iot-batches/readiness") is None
    assert activity_log.classify("POST", "/api/measurements/iot-batches/reset-command/ack") is None
    assert activity_log.classify("POST", "/api/measurements/iot-batches/reset") == ("iot.reset", None)  # [추가] 사람이 누르는 초기화
    assert activity_log.classify("POST", "/api/measurements/auto-predict") == ("measurement.upload", None)


# [추가] 예전에 쌓인 익명 "기타" 기록은 DB에 두고 목록에서만 숨김
def test_anonymous_other_rows_hidden_from_list_but_kept(db):
    audit_log.record(action="api.other", result="success", actor_type="user",
                     detail="POST /api/measurements/iot-batches http=200")
    audit_log.record(action="api.other", result="success", actor={"id": USER}, actor_type="user",
                     detail="POST /api/alerts http=200")
    audit_log.record(action="measurement.upload", result="success", actor_type="user")
    assert [row["action"] for row in audit_log.list_logs()] == ["measurement.upload", "api.other"]
    assert len(rows(db, wait=False)) == 3
