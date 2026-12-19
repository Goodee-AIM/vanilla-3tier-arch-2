"""IoT batch registration API.

A batch is created only after all 40 measurements have been registered
through the existing MinIO dataset-registration flow.
"""

import hmac
import os
from pathlib import PurePosixPath

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.core.database import get_connection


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
                and measurement["status"] == "ready"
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

        # Serialize Batch creation so concurrent retries remain idempotent.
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

        # Idempotency: an identical request returns the existing Batch.
        cursor.execute(
            """
            SELECT
                id,
                batch_number,
                request_key,
                status,
                expected_count,
                registered_count,
                completed_count,
                failed_count
            FROM iot_batches
            WHERE request_key = %s
            FOR UPDATE
            """,
            (request_key,),
        )
        existing = cursor.fetchone()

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
            raise HTTPException(
                409,
                "이미 사용 중인 batch_number입니다.",
            )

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
                    m.source_type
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

            if measurement is None:
                missing.append(
                    f"Set{item.set_number}:{item.image_name}"
                )
                continue

            if (
                measurement["source_type"] != "dataset"
                or measurement["status"] != "ready"
            ):
                invalid_status.append(
                    f"Set{item.set_number}:{item.image_name}"
                    f"({measurement['status']})"
                )
                continue

            resolved_items.append({
                "measurement_id": measurement["measurement_id"],
                "set_id": measurement["set_id"],
                "set_number": item.set_number,
                "position": item.position,
            })

        if missing:
            preview = ", ".join(missing[:10])
            raise HTTPException(
                409,
                f"아직 Measurement 등록이 완료되지 않았습니다: {preview}",
            )

        if invalid_status:
            preview = ", ".join(invalid_status[:10])
            raise HTTPException(
                409,
                f"Batch에 포함할 수 없는 Measurement 상태입니다: {preview}",
            )

        if len(resolved_items) != BATCH_SIZE:
            raise HTTPException(
                409,
                "40개 Measurement를 모두 확인하지 못했습니다.",
            )

        cursor.execute(
            """
            INSERT INTO iot_batches (
                batch_number,
                request_key,
                status,
                expected_count,
                registered_count
            )
            VALUES (%s, %s, 'ready', %s, %s)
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

        connection.commit()

        return {
            "created": True,
            "batch_id": batch_id,
            "batch_number": request.batch_number,
            "request_key": request_key,
            "status": "ready",
            "expected_count": BATCH_SIZE,
            "registered_count": BATCH_SIZE,
            "completed_count": 0,
            "failed_count": 0,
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
