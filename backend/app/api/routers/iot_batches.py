"""IoT batch registration API.

A batch is created only after all 40 measurements have been registered
through the existing MinIO dataset-registration flow.
"""

import hmac
import os
import re
from datetime import timezone
from uuid import uuid4
from pathlib import PurePosixPath

from fastapi import APIRouter, Header, HTTPException, Depends
from pydantic import BaseModel, Field

from app.core.database import get_connection
from app.core.auth import require_admin
from app.services.monitoring_playback_gate import (
    gate_enabled,
    initialize_gates,
)


router = APIRouter(
    prefix="/api/measurements/iot-batches",
    tags=["IoT Batch"],
)

BATCH_SIZE = 40
SET_NUMBERS = tuple(range(4, 12))
PER_SET_BATCH = 5
BATCH_CREATE_LOCK = "cnc_wp_iot_batch_create"


class IoTBatchItem(BaseModel):
    set_number: int = Field(ge=4, le=11)
    position: int = Field(ge=1, le=5)
    image_name: str = Field(min_length=1, max_length=255)
    sensor_name: str = Field(min_length=1, max_length=255)


class IoTBatchRequest(BaseModel):
    batch_number: int = Field(ge=1)
    request_key: str = Field(min_length=1, max_length=100)
    items: list[IoTBatchItem] = Field(
        min_length=BATCH_SIZE,
        max_length=BATCH_SIZE,
    )


def _validate_items(items: list[IoTBatchItem]) -> None:
    identities = set()
    positions = set()
    counts = {set_number: 0 for set_number in SET_NUMBERS}

    for item in items:
        for name in (item.image_name, item.sensor_name):
            if (
                name in ("", ".", "..")
                or PurePosixPath(name).name != name
                or "/" in name
                or "\\" in name
            ):
                raise HTTPException(
                    422,
                    "파일명만 입력할 수 있습니다.",
                )

        identity = (
            item.set_number,
            item.image_name,
            item.sensor_name,
        )
        position_identity = (item.set_number, item.position)

        if identity in identities:
            raise HTTPException(
                422,
                "Batch에 중복된 이미지·센서 쌍이 있습니다.",
            )

        if position_identity in positions:
            raise HTTPException(
                422,
                "Set 내 position이 중복되었습니다.",
            )

        identities.add(identity)
        positions.add(position_identity)
        counts[item.set_number] += 1

    if any(counts[number] != PER_SET_BATCH for number in SET_NUMBERS):
        raise HTTPException(
            422,
            "Set4~Set11은 각각 정확히 5개 항목이어야 합니다.",
        )

    expected_positions = {
        (set_number, position)
        for set_number in SET_NUMBERS
        for position in range(1, PER_SET_BATCH + 1)
    }

    if positions != expected_positions:
        raise HTTPException(
            422,
            "각 Set의 position은 1~5를 모두 포함해야 합니다.",
        )


def _payload_identity(items: list[IoTBatchItem]) -> set[tuple]:
    return {
        (
            item.set_number,
            item.position,
            item.image_name,
            item.sensor_name,
        )
        for item in items
    }


def _existing_batch(cursor, batch_id: int) -> dict:
    cursor.execute(
        """
        SELECT
            ts.set_number,
            i.position,
            m.image_name,
            m.sensor_name
        FROM iot_batch_items i
        JOIN measurements m
          ON m.id = i.measurement_id
        JOIN tool_sets ts
          ON ts.set_id = i.set_id
        WHERE i.batch_id = %s
        """,
        (batch_id,),
    )

    rows = cursor.fetchall()

    return {
        (
            row["set_number"],
            row["position"],
            row["image_name"],
            row["sensor_name"],
        )
        for row in rows
    }


@router.post("/readiness")
def check_iot_batch_readiness(
    request: IoTBatchRequest,
    authorization: str | None = Header(default=None),
):
    """Check whether all requested Measurements are registered and ready."""

    expected_token = os.getenv("IOT_BATCH_API_TOKEN", "").strip()

    if not expected_token:
        raise HTTPException(
            503,
            "IOT_BATCH_API_TOKEN이 설정되지 않았습니다.",
        )

    supplied_token = ""
    if authorization and authorization.startswith("Bearer "):
        supplied_token = authorization[7:].strip()

    if not supplied_token or not hmac.compare_digest(
        supplied_token,
        expected_token,
    ):
        raise HTTPException(401, "유효하지 않은 IoT Batch API 토큰입니다.")

    _validate_items(request.items)

    connection = get_connection()
    cursor = None

    registered_count = 0
    ready_count = 0
    missing = []
    not_ready = []

    try:
        cursor = connection.cursor(dictionary=True)

        for item in request.items:
            measurement_key = (
                f"set{item.set_number}:"
                f"{item.image_name}:"
                f"{item.sensor_name}"
            )

            cursor.execute(
                """
                SELECT
                    m.id,
                    m.status,
                    m.source_type
                FROM measurements m
                JOIN tool_sets ts
                  ON ts.set_id = m.set_id
                WHERE ts.set_number = %s
                  AND m.measurement_key = %s
                  AND m.image_name = %s
                  AND m.sensor_name = %s
                """,
                (
                    item.set_number,
                    measurement_key,
                    item.image_name,
                    item.sensor_name,
                ),
            )

            measurement = cursor.fetchone()
            label = f"Set{item.set_number}:{item.image_name}"

            if measurement is None:
                missing.append(label)
                continue

            registered_count += 1

            if (
                measurement["source_type"] == "dataset"
                and measurement["status"] in ("ready", "completed")
            ):
                ready_count += 1
            else:
                not_ready.append(
                    f"{label}({measurement['status']})"
                )

        return {
            "expected_count": BATCH_SIZE,
            "registered_count": registered_count,
            "ready_count": ready_count,
            "missing_count": len(missing),
            "not_ready_count": len(not_ready),
            "missing": missing[:10],
            "not_ready": not_ready[:10],
            "ready": (
                registered_count == BATCH_SIZE
                and ready_count == BATCH_SIZE
            ),
        }

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def _build_iot_monitoring_schedule(resolved_items):
    """Batch에 포함된 정확한 40개 Measurement만 재생 일정으로 변환한다."""
    schedule = []
    positions = {number: 0 for number in SET_NUMBERS}
    start_times = {number: 0 for number in SET_NUMBERS}

    for item in sorted(
        resolved_items,
        key=lambda row: (row["set_number"], row["position"]),
    ):
        set_number = int(item["set_number"])
        image_name = item["image_name"]
        sensor_name = item["sensor_name"]
        image_path = item["image_path"]
        sensor_path = item["sensor_path"]

        image_pattern = (
            rf"images/set{set_number}/original/"
            rf"[A-Za-z0-9_.-]+\.(?:png|jpe?g)"
        )
        sensor_pattern = (
            rf"sensors/set{set_number}/"
            rf"[A-Za-z0-9_.-]+\.csv"
        )

        if not isinstance(image_path, str) or not re.fullmatch(
            image_pattern, image_path, re.I
        ):
            raise HTTPException(
                409,
                f"유효하지 않은 이미지 Object Storage 경로입니다: "
                f"Set{set_number}/{image_name}",
            )

        if not isinstance(sensor_path, str) or not re.fullmatch(
            sensor_pattern, sensor_path, re.I
        ):
            raise HTTPException(
                409,
                f"유효하지 않은 센서 Object Storage 경로입니다: "
                f"Set{set_number}/{sensor_name}",
            )

        # Measurement 등록 시 저장한 시간 정보를 사용한다.
        # 기존 monitoring.py와 동일하게 밀리초 정밀도로 절삭하고
        # UTC 기준 Unix timestamp 차이를 계산한다.
        sensor_started_at = item["sensor_started_at"]
        sensor_ended_at = item["sensor_ended_at"]

        if sensor_started_at is None or sensor_ended_at is None:
            raise HTTPException(
                409,
                f"센서 측정 시간 정보가 없습니다: "
                f"Set{set_number}/{sensor_name}",
            )

        try:
            start = sensor_started_at.replace(
                microsecond=(sensor_started_at.microsecond // 1000) * 1000,
                tzinfo=timezone.utc,
            )
            end = sensor_ended_at.replace(
                microsecond=(sensor_ended_at.microsecond // 1000) * 1000,
                tzinfo=timezone.utc,
            )

            duration_ms = (
                round(end.timestamp() * 1000)
                - round(start.timestamp() * 1000)
            )
        except (AttributeError, TypeError, ValueError, OverflowError) as exc:
            raise HTTPException(
                409,
                f"센서 측정 시간 정보를 처리할 수 없습니다: "
                f"Set{set_number}/{sensor_name}",
            ) from exc

        if duration_ms <= 0:
            raise HTTPException(
                409,
                f"센서 재생 시간이 0 이하입니다: Set{set_number}/{sensor_name}",
            )

        position = positions[set_number]

        schedule.append({
            "set_number": set_number,
            "position": position,
            "measurement_id": item["measurement_id"],
            "image_name": image_name,
            "sensor_name": sensor_name,
            "start_ms": start_times[set_number],
            "duration_ms": duration_ms,
            "playback_mode": "sensor",
            "message": None,
        })

        positions[set_number] += 1
        start_times[set_number] += duration_ms

    if len(schedule) != BATCH_SIZE:
        raise HTTPException(409, "Monitoring 일정은 정확히 40개여야 합니다.")

    if any(positions[number] != PER_SET_BATCH for number in SET_NUMBERS):
        raise HTTPException(409, "Set별 Monitoring 일정 개수가 올바르지 않습니다.")

    return schedule


@router.post("")
def create_iot_batch(
    request: IoTBatchRequest,
    authorization: str | None = Header(default=None),
):
    expected_token = os.getenv("IOT_BATCH_API_TOKEN", "").strip()

    if not expected_token:
        raise HTTPException(
            503,
            "IOT_BATCH_API_TOKEN이 설정되지 않았습니다.",
        )

    supplied_token = ""
    if authorization and authorization.startswith("Bearer "):
        supplied_token = authorization[7:].strip()

    if not supplied_token or not hmac.compare_digest(
        supplied_token,
        expected_token,
    ):
        raise HTTPException(401, "유효하지 않은 IoT Batch API 토큰입니다.")

    request_key = request.request_key.strip()
    if not request_key:
        raise HTTPException(422, "request_key가 비어 있습니다.")

    _validate_items(request.items)

    connection = get_connection()
    cursor = None
    lock_acquired = False

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT GET_LOCK(%s, 5) AS acquired",
            (BATCH_CREATE_LOCK,),
        )
        lock_row = cursor.fetchone()

        if not lock_row or lock_row["acquired"] != 1:
            raise HTTPException(
                503,
                "Batch 생성 잠금을 획득하지 못했습니다. 재시도해 주세요.",
            )

        lock_acquired = True

        # 멱등성 확인. 이전 버전에서 생성한 ready Batch는
        # 아직 Monitoring 세션이 없으므로 아래에서 세션을 연결한다.
        cursor.execute(
            """
            SELECT
                id, batch_number, request_key, status,
                expected_count, registered_count,
                completed_count, failed_count
            FROM iot_batches
            WHERE request_key = %s
            FOR UPDATE
            """,
            (request_key,),
        )
        existing = cursor.fetchone()

        existing_batch_id = None

        if existing:
            if existing["batch_number"] != request.batch_number:
                raise HTTPException(
                    409,
                    "같은 request_key에 다른 batch_number가 사용되었습니다.",
                )

            saved_identity = _existing_batch(cursor, existing["id"])
            requested_identity = _payload_identity(request.items)

            if saved_identity != requested_identity:
                raise HTTPException(
                    409,
                    "같은 request_key에 다른 Batch 항목이 전달되었습니다.",
                )

            if existing["status"] != "ready":
                connection.commit()
                return {
                    "created": False,
                    "batch_id": existing["id"],
                    "batch_number": existing["batch_number"],
                    "request_key": existing["request_key"],
                    "status": existing["status"],
                    "expected_count": existing["expected_count"],
                    "registered_count": existing["registered_count"],
                    "completed_count": existing["completed_count"],
                    "failed_count": existing["failed_count"],
                }

            existing_batch_id = existing["id"]

        else:
            cursor.execute(
                """
                SELECT id
                FROM iot_batches
                WHERE batch_number = %s
                FOR UPDATE
                """,
                (request.batch_number,),
            )
            if cursor.fetchone():
                raise HTTPException(409, "이미 사용 중인 batch_number입니다.")

        # Measurement를 요청에 지정된 Set/파일명으로 정확히 조회한다.
        resolved_items = []
        missing = []
        invalid_status = []

        for item in request.items:
            measurement_key = (
                f"set{item.set_number}:"
                f"{item.image_name}:"
                f"{item.sensor_name}"
            )

            cursor.execute(
                """
                SELECT
                    m.id AS measurement_id,
                    m.set_id,
                    m.status,
                    m.source_type,
                    m.image_name,
                    m.sensor_name,
                    m.image_path,
                    m.sensor_path,
                    m.sensor_started_at,
                    m.sensor_ended_at
                FROM measurements m
                JOIN tool_sets ts
                  ON ts.set_id = m.set_id
                WHERE ts.set_number = %s
                  AND m.measurement_key = %s
                  AND m.image_name = %s
                  AND m.sensor_name = %s
                FOR UPDATE
                """,
                (
                    item.set_number,
                    measurement_key,
                    item.image_name,
                    item.sensor_name,
                ),
            )

            measurement = cursor.fetchone()
            label = f"Set{item.set_number}:{item.image_name}"

            if measurement is None:
                missing.append(label)
                continue

            is_ready = measurement["status"] == "ready"

            is_completed_dataset = (
                measurement["source_type"] == "dataset"
                and measurement["status"] == "completed"
            )

            if not (is_ready or is_completed_dataset):
                invalid_status.append(
                    f"{label}({measurement['status']})"
                )
                continue

            resolved_items.append({
                "measurement_id": measurement["measurement_id"],
                "set_id": measurement["set_id"],
                "set_number": item.set_number,
                "position": item.position,
                "image_name": measurement["image_name"],
                "sensor_name": measurement["sensor_name"],
                "image_path": measurement["image_path"],
                "sensor_path": measurement["sensor_path"],
                "sensor_started_at": measurement["sensor_started_at"],
                "sensor_ended_at": measurement["sensor_ended_at"],
                "source_type": measurement["source_type"],
                "status": measurement["status"],
            })

        if missing:
            raise HTTPException(
                409,
                "아직 Measurement 등록이 완료되지 않았습니다: "
                + ", ".join(missing[:10]),
            )

        if invalid_status:
            raise HTTPException(
                409,
                "Batch에 포함할 수 없는 Measurement 상태입니다: "
                + ", ".join(invalid_status[:10]),
            )

        if len(resolved_items) != BATCH_SIZE:
            raise HTTPException(409, "40개 Measurement를 모두 확인하지 못했습니다.")

        # Monitoring 상태 행을 잠근다. 기존 세션을 덮어쓰지 않는다.
        cursor.execute(
            """
            INSERT INTO monitoring_state (id)
            VALUES (1)
            ON DUPLICATE KEY UPDATE id = 1
            """
        )
        cursor.execute(
            """
            SELECT *
            FROM monitoring_state
            WHERE id = 1
            FOR UPDATE
            """
        )
        monitoring_state = cursor.fetchone()

        if not monitoring_state:
            raise HTTPException(500, "Monitoring 상태를 읽을 수 없습니다.")

        if monitoring_state["status"] not in ("idle", "completed"):
            raise HTTPException(
                409,
                "기존 Monitoring 세션이 실행 중이거나 일시정지 상태입니다. "
                "기존 세션을 종료한 뒤 Batch를 생성하세요.",
            )

        # 기존 Queue가 사용하는 동일한 Object Storage 경로와 CSV 검증을 사용한다.
        schedule = _build_iot_monitoring_schedule(resolved_items)

        # 이번 Batch의 Dataset Measurement만 재추론 가능 상태로 변경한다.
        # Monitoring idle 확인 및 일정 검증 이후 실행한다.
        cursor.executemany(
            """
            UPDATE measurements
            SET status = 'ready',
                error_message = NULL
            WHERE id = %s
              AND source_type = 'dataset'
              AND status = 'completed'
            """,
            [
                (item["measurement_id"],)
                for item in resolved_items
            ],
        )

        if existing_batch_id is None:
            cursor.execute(
                """
                INSERT INTO iot_batches (
                    batch_number,
                    request_key,
                    status,
                    expected_count,
                    registered_count,
                    started_at
                )
                VALUES (%s, %s, 'processing', %s, %s, NOW(6))
                """,
                (
                    request.batch_number,
                    request_key,
                    BATCH_SIZE,
                    BATCH_SIZE,
                ),
            )
            batch_id = cursor.lastrowid

            cursor.executemany(
                """
                INSERT INTO iot_batch_items (
                    batch_id,
                    measurement_id,
                    set_id,
                    position,
                    status
                )
                VALUES (%s, %s, %s, %s, 'pending')
                """,
                [
                    (
                        batch_id,
                        item["measurement_id"],
                        item["set_id"],
                        item["position"],
                    )
                    for item in resolved_items
                ],
            )
        else:
            batch_id = existing_batch_id
            cursor.execute(
                """
                UPDATE iot_batches
                SET status = 'processing',
                    started_at = COALESCE(started_at, NOW(6)),
                    completed_at = NULL,
                    error_message = NULL
                WHERE id = %s AND status = 'ready'
                """,
                (batch_id,),
            )

            if cursor.rowcount != 1:
                raise HTTPException(
                    409,
                    "기존 Batch 상태가 변경되었습니다. 다시 확인해 주세요.",
                )

        # 기존 Monitoring 일정을 Batch의 정확한 40개로 교체한다.
        cursor.execute("DELETE FROM monitoring_items")
        cursor.executemany(
            """
            INSERT INTO monitoring_items (
                set_number,
                position,
                measurement_id,
                image_name,
                sensor_name,
                start_ms,
                duration_ms,
                playback_mode,
                message
            )
            VALUES (
                %(set_number)s,
                %(position)s,
                %(measurement_id)s,
                %(image_name)s,
                %(sensor_name)s,
                %(start_ms)s,
                %(duration_ms)s,
                %(playback_mode)s,
                %(message)s
            )
            """,
            schedule,
        )

        cursor.execute("SELECT UTC_TIMESTAMP(6) AS now")
        now = cursor.fetchone()["now"]

        session_id = str(uuid4())
        generation = 0

        new_state = {
            "session_id": session_id,
            "playback_generation": generation,
        }

        if gate_enabled():
            initialize_gates(cursor, new_state, schedule, now)

        cursor.execute(
            """
            UPDATE monitoring_state
            SET session_id = %s,
                status = 'running',
                elapsed_ms = 0,
                resumed_at = %s,
                revision = revision + 1,
                playback_generation = 0
            WHERE id = 1
            """,
            (session_id, now),
        )

        # 현재 Monitoring session과 IoT Batch를 연결한다.
        cursor.execute(
            """
            UPDATE iot_batches
            SET monitoring_session_id = %s
            WHERE id = %s
            """,
            (session_id, batch_id),
        )

        if cursor.rowcount != 1:
            raise RuntimeError(
                f"Failed to associate Monitoring session with Batch {batch_id}"
            )

        connection.commit()

        return {
            "created": existing_batch_id is None,
            "batch_id": batch_id,
            "batch_number": request.batch_number,
            "request_key": request_key,
            "status": "processing",
            "expected_count": BATCH_SIZE,
            "registered_count": BATCH_SIZE,
            "completed_count": 0,
            "failed_count": 0,
            "monitoring_session_id": session_id,
            "monitoring_status": "running",
            "monitoring_items": len(schedule),
        }

    except HTTPException:
        connection.rollback()
        raise

    except Exception:
        connection.rollback()
        raise

    finally:
        if cursor is not None:
            if lock_acquired:
                try:
                    cursor.execute(
                        "SELECT RELEASE_LOCK(%s)",
                        (BATCH_CREATE_LOCK,),
                    )
                    cursor.fetchone()
                except Exception:
                    pass

            cursor.close()

        connection.close()


def _verify_iot_agent(authorization: str | None):
    expected = os.getenv("IOT_BATCH_API_TOKEN", "").strip()
    supplied = ""

    if authorization and authorization.startswith("Bearer "):
        supplied = authorization[7:].strip()

    if not expected:
        raise HTTPException(503, "IOT_BATCH_API_TOKEN이 설정되지 않았습니다.")

    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(401, "유효하지 않은 IoT Agent 토큰입니다.")


class IoTResetAck(BaseModel):
    command_id: int
    worker_id: str = Field(min_length=1, max_length=128)
    success: bool
    error_message: str | None = Field(default=None, max_length=500)


@router.post("/reset", dependencies=[Depends(require_admin)])
def reset_iot_demo():
    """Monitoring을 정지하고 IoT 데모 초기화 명령을 생성한다."""
    connection = get_connection()
    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        # Monitoring 제어와 초기화 요청을 직렬화한다.
        cursor.execute(
            "SELECT * FROM monitoring_state WHERE id = 1 FOR UPDATE"
        )
        state = cursor.fetchone()

        if state is None:
            raise HTTPException(503, "Monitoring 상태가 초기화되지 않았습니다.")

        cursor.execute(
            """
            SELECT id, status FROM iot_demo_reset_commands
            WHERE status IN ('pending', 'processing')
            ORDER BY id DESC LIMIT 1 FOR UPDATE
            """
        )
        existing = cursor.fetchone()
        if existing:
            raise HTTPException(
                409,
                f"이미 초기화 명령이 진행 중입니다. command_id={existing['id']}",
            )

        # 초기화 요청과 동시에 Monitoring을 정지하고 이전 실행을 무효화한다.
        cursor.execute(
            """
            UPDATE monitoring_state
            SET elapsed_ms = elapsed_ms + CASE
                    WHEN status = 'running' AND resumed_at IS NOT NULL
                    THEN TIMESTAMPDIFF(
                        MICROSECOND, resumed_at, UTC_TIMESTAMP(6)
                    ) DIV 1000
                    ELSE 0
                END,
                status = 'paused',
                resumed_at = NULL,
                revision = revision + 1,
                playback_generation = playback_generation + 1
            WHERE id = 1
            """
        )

        cursor.execute(
            """
            INSERT INTO iot_demo_reset_commands (status, requested_by)
            VALUES ('pending', %s)
            """,
            ("aim-admin",),
        )
        command_id = cursor.lastrowid
        connection.commit()

        return {
            "status": "pending",
            "command_id": command_id,
            "message": "Monitoring 정지 완료. IoT VM 초기화를 기다리고 있습니다.",
        }

    except HTTPException:
        connection.rollback()
        raise
    except Exception:
        connection.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


@router.get("/reset/{command_id}", dependencies=[Depends(require_admin)])
def get_iot_reset_status(command_id: int):
    """관리자가 IoT 데모 초기화 명령의 처리 상태를 조회한다."""
    connection = get_connection()
    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, status, error_message, worker_id,
                   created_at, started_at, completed_at
            FROM iot_demo_reset_commands
            WHERE id = %s
            """,
            (command_id,),
        )
        command = cursor.fetchone()

        if command is None:
            raise HTTPException(404, "초기화 명령을 찾을 수 없습니다.")

        return {
            "command_id": command["id"],
            "status": command["status"],
            "error_message": command["error_message"],
            "worker_id": command["worker_id"],
        }

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


@router.get("/reset-command")
def poll_iot_reset_command(
    authorization: str | None = Header(default=None),
    worker_id: str = "server-iot",
):
    """IoT VM Agent가 초기화 명령을 가져간다."""
    _verify_iot_agent(authorization)

    connection = get_connection()
    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id
            FROM iot_demo_reset_commands
            WHERE status = 'pending'
               OR (status = 'processing' AND lease_until < UTC_TIMESTAMP(6))
            ORDER BY id
            LIMIT 1
            FOR UPDATE
            """
        )
        command = cursor.fetchone()

        if command is None:
            connection.commit()
            return {"command": None}

        cursor.execute(
            """
            UPDATE iot_demo_reset_commands
            SET status = 'processing',
                worker_id = %s,
                started_at = COALESCE(started_at, UTC_TIMESTAMP(6)),
                lease_until = DATE_ADD(UTC_TIMESTAMP(6), INTERVAL 5 MINUTE)
            WHERE id = %s
            """,
            (worker_id, command["id"]),
        )
        connection.commit()

        return {
            "command": {
                "id": command["id"],
                "action": "reset_iot_demo",
            }
        }

    except Exception:
        connection.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


@router.post("/reset-command/ack")
def acknowledge_iot_reset(
    request: IoTResetAck,
    authorization: str | None = Header(default=None),
):
    """IoT VM 초기화 완료 후 진행 중인 추론을 정리하고 Backend 상태를 초기화한다."""
    _verify_iot_agent(authorization)

    # 실패 ACK는 Serving Lock을 기다릴 필요가 없다.
    if not request.success:
        connection = get_connection()
        cursor = None
        try:
            cursor = connection.cursor(dictionary=True)
            cursor.execute(
                """
                SELECT * FROM iot_demo_reset_commands
                WHERE id = %s FOR UPDATE
                """,
                (request.command_id,),
            )
            command = cursor.fetchone()

            if command is None:
                raise HTTPException(404, "초기화 명령을 찾을 수 없습니다.")

            if command["status"] == "completed":
                connection.commit()
                return {
                    "status": "completed",
                    "command_id": request.command_id,
                }

            if (
                command["status"] != "processing"
                or command["worker_id"] != request.worker_id
            ):
                raise HTTPException(409, "초기화 명령 소유권이 일치하지 않습니다.")

            cursor.execute(
                """
                UPDATE iot_demo_reset_commands
                SET status = 'failed',
                    error_message = %s,
                    lease_until = NULL,
                    completed_at = UTC_TIMESTAMP(6)
                WHERE id = %s
                """,
                (
                    request.error_message or "IoT VM reset failed",
                    request.command_id,
                ),
            )
            connection.commit()
            return {
                "status": "failed",
                "command_id": request.command_id,
            }
        except HTTPException:
            connection.rollback()
            raise
        except Exception:
            connection.rollback()
            raise
        finally:
            if cursor is not None:
                cursor.close()
            connection.close()

    # 명령 소유권을 먼저 확인한다. 이 단계에서는 행 잠금을 유지하지 않는다.
    check_connection = get_connection()
    check_cursor = None
    try:
        check_cursor = check_connection.cursor(dictionary=True)
        check_cursor.execute(
            """
            SELECT status, worker_id
            FROM iot_demo_reset_commands
            WHERE id = %s
            """,
            (request.command_id,),
        )
        command = check_cursor.fetchone()

        if command is None:
            raise HTTPException(404, "초기화 명령을 찾을 수 없습니다.")

        if command["status"] == "completed":
            if command["worker_id"] != request.worker_id:
                raise HTTPException(409, "초기화 명령 소유권이 일치하지 않습니다.")
            return {
                "status": "completed",
                "command_id": request.command_id,
                "monitoring_status": "idle",
            }

        if (
            command["status"] != "processing"
            or command["worker_id"] != request.worker_id
        ):
            raise HTTPException(409, "초기화 명령 소유권이 일치하지 않습니다.")
    finally:
        if check_cursor is not None:
            check_cursor.close()
        check_connection.close()

    # 기존 Serving 호출이 끝날 때까지 대기한다.
    lock_connection = get_connection()
    lock_cursor = None
    lock_acquired = False

    try:
        lock_cursor = lock_connection.cursor(dictionary=True)
        lock_cursor.execute(
            "SELECT GET_LOCK(%s, 240) AS acquired",
            ("cnc_wp_monitoring_queue",),
        )
        lock_acquired = lock_cursor.fetchone()["acquired"] == 1

        if not lock_acquired:
            raise HTTPException(
                409,
                "추론 작업 종료를 기다리는 시간이 초과됐습니다. 초기화 명령은 유지됩니다.",
            )

        # Advisory Lock을 획득한 상태에서 실제 DB 초기화를 수행한다.
        connection = get_connection()
        cursor = None

        try:
            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT * FROM iot_demo_reset_commands
                WHERE id = %s FOR UPDATE
                """,
                (request.command_id,),
            )
            command = cursor.fetchone()

            if command is None:
                raise HTTPException(404, "초기화 명령을 찾을 수 없습니다.")

            if command["status"] == "completed":
                if command["worker_id"] != request.worker_id:
                    raise HTTPException(409, "초기화 명령 소유권이 일치하지 않습니다.")
                connection.commit()
                return {
                    "status": "completed",
                    "command_id": request.command_id,
                    "monitoring_status": "idle",
                }

            if (
                command["status"] != "processing"
                or command["worker_id"] != request.worker_id
            ):
                raise HTTPException(409, "초기화 명령 소유권이 일치하지 않습니다.")

            cursor.execute(
                "SELECT * FROM monitoring_state WHERE id = 1 FOR UPDATE"
            )
            state = cursor.fetchone()

            if state is None:
                raise HTTPException(503, "Monitoring 상태가 없습니다.")

            session_id = state["session_id"]

            if session_id:
                # Advisory Lock을 획득했으므로 정상 Worker의 Serving 호출은
                # 종료된 상태다. 남아 있는 queued/running 작업을 취소한다.
                cursor.execute(
                    """
                    UPDATE monitoring_inference_runs
                    SET status = 'cancelled',
                        error_code = 'DEMO_RESET',
                        finished_at = UTC_TIMESTAMP(6)
                    WHERE session_id = %s
                      AND status IN ('queued', 'running')
                    """,
                    (session_id,),
                )

            cursor.execute("DELETE FROM iot_batch_items")
            cursor.execute("DELETE FROM iot_batches")
            cursor.execute("DELETE FROM monitoring_items")

            cursor.execute(
                """
                UPDATE monitoring_state
                SET session_id = NULL,
                    status = 'idle',
                    elapsed_ms = 0,
                    resumed_at = NULL,
                    revision = revision + 1,
                    playback_generation = playback_generation + 1
                WHERE id = 1
                """
            )

            cursor.execute(
                """
                UPDATE iot_demo_reset_commands
                SET status = 'completed',
                    lease_until = NULL,
                    error_message = NULL,
                    completed_at = UTC_TIMESTAMP(6)
                WHERE id = %s
                """,
                (request.command_id,),
            )

            connection.commit()

            return {
                "status": "completed",
                "command_id": request.command_id,
                "monitoring_status": "idle",
            }

        except HTTPException:
            connection.rollback()
            raise
        except Exception:
            connection.rollback()
            raise
        finally:
            if cursor is not None:
                cursor.close()
            connection.close()

    finally:
        if lock_cursor is not None:
            lock_cursor.close()
        if lock_acquired:
            try:
                release_cursor = lock_connection.cursor()
                release_cursor.execute(
                    "SELECT RELEASE_LOCK(%s)",
                    ("cnc_wp_monitoring_queue",),
                )
                release_cursor.fetchone()
                release_cursor.close()
            finally:
                lock_connection.close()
        else:
            lock_connection.close()
