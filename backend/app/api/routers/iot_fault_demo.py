"""Administrator controls for the single configured IoT recovery demo."""
from contextlib import closing
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException as HTTPClientError
import json
import os

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.core.auth import require_admin
from app.core.database import get_connection

router = APIRouter(
    prefix="/api/measurements/iot-batches/fault-demo",
    tags=["IoT recovery demo"],
    dependencies=[Depends(require_admin)],
)


def _call_controller(method, payload=None):
    token = os.getenv("IOT_FAULT_CONTROL_TOKEN", "")
    if len(token) < 32:
        raise HTTPException(503, "장애 시연 연동이 비활성화되어 있습니다.")
    conn = HTTPConnection("iot-recovery-controller.cnc-wearpoint.svc", 8000, timeout=35)
    try:
        conn.request(
            method, "/internal/fault-demo",
            body=json.dumps(payload) if payload is not None else None,
            headers={"Content-Type": "application/json", "X-IoT-Fault-Token": token},
        )
        response = conn.getresponse()
        if response.status == 409:
            raise HTTPException(409, "장애 시연 또는 자동 복구가 이미 진행 중입니다.")
        if response.status == 503:
            raise HTTPException(503, "복구 컨트롤러의 시연 연동을 확인해 주세요.")
        if response.status >= 400:
            raise HTTPException(502, "복구 컨트롤러에서 요청을 확인하지 못했습니다.")
        result = json.loads(response.read(16384))
        if not isinstance(result, dict):
            raise ValueError("Invalid controller response")
        return result
    except (OSError, HTTPClientError, ValueError) as exc:
        raise HTTPException(503, "복구 컨트롤러 응답을 확인하지 못했습니다. 상태를 먼저 확인해 주세요.") from exc
    finally:
        conn.close()


def _batch_floor():
    with closing(get_connection()) as db, closing(db.cursor(dictionary=True)) as cursor:
        cursor.execute("SELECT COALESCE(MAX(id), 0) AS last_batch_id FROM iot_batches")
        return int(cursor.fetchone()["last_batch_id"])


def _recovery_batch(floor, active_at, set_number):
    # iot_batches uses the database clock. Compare its local creation time with
    # the elapsed time since the controller confirmed ACTIVE, not UTC labels.
    active_time = datetime.fromisoformat(active_at)
    microseconds = max(0, int((datetime.now(timezone.utc) - active_time).total_seconds() * 1_000_000))
    with closing(get_connection()) as db, closing(db.cursor(dictionary=True)) as cursor:
        cursor.execute(
            """
            SELECT b.id AS batch_id, b.batch_number, b.status AS batch_status,
                   b.registered_count, b.expected_count,
                   MIN(CASE WHEN i.status = 'completed' THEN i.measurement_id END) AS completed_measurement_id
            FROM iot_batches b
            JOIN iot_batch_items i ON i.batch_id = b.id
            JOIN tool_sets t ON t.set_id = i.set_id
            WHERE b.id > %s
              AND b.created_at >= TIMESTAMPADD(MICROSECOND, -%s, NOW(6))
              AND b.registered_count = b.expected_count
              AND t.set_number = %s
            GROUP BY b.id, b.batch_number, b.status, b.registered_count, b.expected_count
            ORDER BY completed_measurement_id IS NOT NULL DESC, b.id ASC
            LIMIT 1
            """,
            (floor, microseconds, set_number),
        )
        return cursor.fetchone()


@router.post("/stop", status_code=202)
def stop_iot_fault_demo(response: Response, set_number: int = Query(ge=4, le=11)):
    response.headers["Cache-Control"] = "no-store"
    current = iot_fault_demo_status(response, set_number)
    if not current["can_stop"]:
        raise HTTPException(409, "현재 장애 시연 또는 복구 검증이 진행 중입니다.")
    result = _call_controller("POST", {"baseline_batch_id": _batch_floor()})
    return {"phase": result.get("phase"), "incident_id": result.get("incident_id")}


@router.get("")
def iot_fault_demo_status(response: Response, set_number: int = Query(ge=4, le=11)):
    response.headers["Cache-Control"] = "no-store"
    result = _call_controller("GET")
    phase = result.get("phase", "idle")
    payload = {
        "phase": phase, "incident_id": result.get("incident_id"), "vm_status": result.get("vm_status"),
        "batch": None, "set_number": set_number, "can_stop": bool(result.get("can_stop")),
    }
    if phase != "vm_active":
        return payload
    batch = _recovery_batch(result["baseline_batch_id"], result["active_at"], set_number)
    payload["batch"] = batch
    if batch and batch["completed_measurement_id"] is not None:
        payload["phase"] = "recovered"
    else:
        payload["can_stop"] = False
    return payload
