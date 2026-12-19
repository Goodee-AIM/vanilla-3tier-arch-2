# [추가] 작업 기록 상세(업로드·추론) 관리자 API 테스트 (실제 DB 없이)
from datetime import datetime
from decimal import Decimal

from fastapi.testclient import TestClient

from app.api.routers import admin_measurements
from app.core.auth import require_admin
from app.main import app

ADMIN = {"id": "admin-1", "username": "boss", "email": None, "roles": ["aim-admin"]}


class FakeCursor:
    def __init__(self, measurement, predictions):
        self.measurement, self.predictions, self.result, self.calls = measurement, predictions, [], []

    def execute(self, sql, params=()):
        self.calls.append(params)
        if "FROM measurements" in sql:
            self.result = [self.measurement] if self.measurement else []
        else:
            self.result = self.predictions

    def fetchall(self):
        return self.result

    def close(self):
        pass


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor

    def cursor(self, dictionary=False):
        return self._cursor

    def close(self):
        pass


def use(monkeypatch, measurement, predictions=()):
    cursor = FakeCursor(measurement, list(predictions))
    monkeypatch.setattr(admin_measurements, "get_connection", lambda: FakeConnection(cursor))
    return cursor


def test_requires_admin():
    app.dependency_overrides.clear()
    assert TestClient(app).get("/api/admin/measurements/1").status_code in (401, 403, 503)


def test_detail_with_predictions(monkeypatch):
    app.dependency_overrides[require_admin] = lambda: ADMIN
    try:
        when = datetime(2026, 12, 19, 9, 0, 0)
        cursor = use(monkeypatch, {
            "id": 42, "source_type": "upload", "image_name": "a.png", "sensor_name": "s.csv",
            "status": "completed", "error_message": None, "created_at": when, "updated_at": when,
        }, [{"predicted_at": when, "predicted_wear_um": Decimal("61.25000"), "predicted_type": "flank",
             "status": "warning", "model_name": "m", "model_version": "3"}])
        response = TestClient(app).get("/api/admin/measurements/42")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "completed" and body["created_at"] == "2026-12-19T09:00:00Z"
        assert body["predictions"] == [{"predicted_at": "2026-12-19T09:00:00Z", "predicted_wear_um": 61.25,
                                        "predicted_type": "flank", "status": "warning",
                                        "model_name": "m", "model_version": "3"}]
        assert response.headers["cache-control"] == "no-store"
        assert cursor.calls[1] == (42, admin_measurements.MAX_PREDICTIONS)
    finally:
        app.dependency_overrides.clear()


def test_missing_is_404(monkeypatch):
    app.dependency_overrides[require_admin] = lambda: ADMIN
    try:
        use(monkeypatch, None)
        assert TestClient(app).get("/api/admin/measurements/9").status_code == 404
        assert TestClient(app).get("/api/admin/measurements/0").status_code == 422
    finally:
        app.dependency_overrides.clear()
