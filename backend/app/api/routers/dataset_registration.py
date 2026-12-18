"""Dataset registration from the canonical MATWI labels.csv.

The labels file is the single source of truth for image/sensor pairing and
ground-truth wear labels. MinIO can invoke /minio-event when labels.csv is
uploaded; the same registration routine is also available through an
administrative HTTP endpoint.
"""
import csv
import io
import logging
import os
from pathlib import PurePosixPath
from urllib.parse import unquote_plus

from botocore.exceptions import ClientError
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.core.database import get_connection
from app.services.storage import (
    get_image_path,
    get_object_storage_object,
    list_object_names,
    using_object_storage,
)
from app.api.routers.measurements import validate_sensor_csv

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/measurements/datasets",
    tags=["Dataset 등록"],
)

DEFAULT_LABELS_KEY = "labels/labels.csv"
REQUIRED_LABEL_COLUMNS = {
    "Set", "ImageName", "SensorName", "ImageID", "SensorID", "wear", "type",
}


class DatasetPair(BaseModel):
    image_name: str = Field(min_length=1, max_length=255)
    sensor_name: str = Field(min_length=1, max_length=255)


class DatasetRegistrationRequest(BaseModel):
    set_number: int = Field(ge=4, le=11)
    pairs: list[DatasetPair] = Field(min_length=1, max_length=500)


class LabelsRegistrationRequest(BaseModel):
    set_number: int = Field(ge=4, le=11)
    labels_key: str = Field(default=DEFAULT_LABELS_KEY, min_length=1, max_length=1024)


def _read_object(key: str) -> bytes:
    if not using_object_storage():
        path = get_image_path(key)
        if not path.is_file():
            raise FileNotFoundError(key)
        return path.read_bytes()

    response = get_object_storage_object(key)
    body = response["Body"]
    try:
        return body.read()
    finally:
        body.close()


def _safe_key(value: str) -> str:
    key = value.replace("\\", "/")
    path = PurePosixPath(key)
    if not key or path.is_absolute() or ".." in path.parts:
        raise HTTPException(422, "유효하지 않은 Object Storage 경로입니다.")
    return path.as_posix()


def _parse_set(value: str) -> int | None:
    value = (value or "").strip()
    if value.lower().startswith("set"):
        value = value[3:].strip()
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None
    return number


def _parse_int(value: str, column: str, line: int) -> int | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        raise HTTPException(422, f"labels.csv {line}행의 {column} 값이 정수가 아닙니다.")
    return number


def _load_labels(labels_key: str, set_number: int) -> list[dict]:
    try:
        raw = _read_object(labels_key)
    except (FileNotFoundError, ClientError) as exc:
        raise HTTPException(404, f"labels.csv를 찾을 수 없습니다: {labels_key}") from exc
    except Exception as exc:
        raise HTTPException(502, "Object Storage에서 labels.csv를 읽지 못했습니다.") from exc

    try:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))

        columns = set(reader.fieldnames or [])
        missing = REQUIRED_LABEL_COLUMNS - columns
        if missing:
            raise HTTPException(422, f"labels.csv 필수 컬럼 누락: {sorted(missing)}")

        selected = []
        seen = set()
        skipped = 0

        for line, row in enumerate(reader, start=2):
            row_set = _parse_set(row.get("Set", ""))

            if row_set != set_number:
                continue

            image_name = (row.get("ImageName") or "").strip()
            sensor_name = (row.get("SensorName") or "").strip()
            image_id_text = (row.get("ImageID") or "").strip()
            sensor_id_text = (row.get("SensorID") or "").strip()
            wear_text = (row.get("wear") or "").strip()
            wear_type = (row.get("type") or "").strip()

            # 필수 데이터가 하나라도 비어 있으면 해당 행만 제외
            required_values = {
                "ImageName": image_name,
                "SensorName": sensor_name,
                "ImageID": image_id_text,
                "SensorID": sensor_id_text,
                "wear": wear_text,
                "type": wear_type,
            }

            empty_columns = [
                name for name, value in required_values.items()
                if not value
            ]

            if empty_columns:
                logging.warning(
                    "Skipping incomplete labels row: line=%s, set=%s, empty=%s",
                    line, set_number, empty_columns,
                )
                skipped += 1
                continue

            # 파일명에 경로가 포함된 행 제외
            if (
                PurePosixPath(image_name).name != image_name
                or "/" in image_name
                or "\\" in image_name
                or PurePosixPath(sensor_name).name != sensor_name
                or "/" in sensor_name
                or "\\" in sensor_name
            ):
                logging.warning(
                    "Skipping invalid filename: line=%s, set=%s",
                    line, set_number,
                )
                skipped += 1
                continue

            # 숫자 데이터 검증
            try:
                image_id = _parse_int(image_id_text, "ImageID", line)
                sensor_id = _parse_int(sensor_id_text, "SensorID", line)
                wear = float(wear_text)

                if image_id is None or sensor_id is None:
                    raise ValueError("ImageID or SensorID is empty")

                if not __import__("math").isfinite(wear) or wear < 0:
                    raise ValueError("Invalid wear value")

            except (ValueError, TypeError, HTTPException) as exc:
                logging.warning(
                    "Skipping invalid numeric row: line=%s, set=%s, reason=%s",
                    line, set_number, exc,
                )
                skipped += 1
                continue

            # 중복 매핑도 해당 행만 제외
            identity = (
                image_name.casefold(),
                sensor_name.casefold(),
            )

            if identity in seen:
                logging.warning(
                    "Skipping duplicate pair: line=%s, set=%s",
                    line, set_number,
                )
                skipped += 1
                continue

            seen.add(identity)

            selected.append({
                "image_name": image_name,
                "sensor_name": sensor_name,
                "image_id": image_id,
                "sensor_id": sensor_id,
                "wear": wear,
                "type": wear_type,
            })

    except UnicodeDecodeError as exc:
        raise HTTPException(
            422, "labels.csv는 UTF-8 또는 UTF-8 BOM 인코딩이어야 합니다."
        ) from exc
    except csv.Error as exc:
        raise HTTPException(
            422, f"labels.csv 형식이 올바르지 않습니다: {exc}"
        ) from exc

    logging.info(
        "Loaded labels: set=%s, valid=%s, skipped=%s",
        set_number, len(selected), skipped,
    )

    if not selected:
        raise HTTPException(404, f"labels.csv에 유효한 Set {set_number} 데이터가 없습니다.")

    return selected


def _prepare_rows(set_number: int, labels_key: str) -> list[dict]:
    rows = _load_labels(_safe_key(labels_key), set_number)
    image_prefix = f"images/set{set_number}/original"
    sensor_prefix = f"sensors/set{set_number}"

    try:
        image_names = set(list_object_names(image_prefix))
        sensor_names = set(list_object_names(sensor_prefix))
    except Exception as exc:
        raise HTTPException(502, "Object Storage 파일 목록을 조회하지 못했습니다.") from exc

    prepared = []
    missing = []
    for row in rows:
        image_name, sensor_name = row["image_name"], row["sensor_name"]
        if image_name not in image_names:
            missing.append(f"이미지 없음: {image_name}")
            continue
        if sensor_name not in sensor_names:
            missing.append(f"센서 파일 없음: {sensor_name}")
            continue

        image_key = f"{image_prefix}/{image_name}"
        sensor_key = f"{sensor_prefix}/{sensor_name}"
        try:
            sensor_data = _read_object(sensor_key)
            _, sensor_started_at, sensor_ended_at = validate_sensor_csv(sensor_data)
        except Exception as exc:
            missing.append(f"센서 CSV 검증 실패: {sensor_name} ({exc})")
            continue

        row.update({
            "measurement_key": f"set{set_number}:{image_name}:{sensor_name}",
            "image_path": image_key,
            "sensor_path": sensor_key,
            "sensor_started_at": sensor_started_at,
            "sensor_ended_at": sensor_ended_at,
        })
        prepared.append(row)

    if missing:
        # Fail closed: do not partially register an incomplete Set.
        preview = "; ".join(missing[:10])
        suffix = f" 외 {len(missing) - 10}건" if len(missing) > 10 else ""
        raise HTTPException(422, f"Set {set_number} 파일 검증 실패. DB 등록은 수행하지 않았습니다: {preview}{suffix}")
    return prepared


def _insert_prepared(set_number: int, prepared: list[dict]) -> dict:
    connection = get_connection()
    created, existing, labels_created = [], [], 0
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute("SELECT set_id FROM tool_sets WHERE set_number = %s", (set_number,))
            tool_set = cursor.fetchone()
            if tool_set is None:
                raise HTTPException(404, f"tool_sets에 Set {set_number}가 등록되어 있지 않습니다.")

            for item in prepared:
                cursor.execute(
                    """SELECT id FROM measurements
                       WHERE set_id = %s AND measurement_key = %s""",
                    (tool_set["set_id"], item["measurement_key"]),
                )
                found = cursor.fetchone()
                if found:
                    measurement_id = found["id"]
                    existing.append({"measurement_id": measurement_id, "measurement_key": item["measurement_key"]})
                else:
                    cursor.execute(
                        """INSERT INTO measurements (
                               set_id, source_type, measurement_key,
                               image_name, image_path, sensor_name, sensor_path,
                               image_id, sensor_id, sensor_started_at, sensor_ended_at, status
                           ) VALUES (%s, 'dataset', %s, %s, %s, %s, %s, %s, %s, %s, %s, 'ready')""",
                        (
                            tool_set["set_id"], item["measurement_key"],
                            item["image_name"], item["image_path"],
                            item["sensor_name"], item["sensor_path"],
                            item["image_id"], item["sensor_id"],
                            item["sensor_started_at"], item["sensor_ended_at"],
                        ),
                    )
                    measurement_id = cursor.lastrowid
                    created.append({"measurement_id": measurement_id, "measurement_key": item["measurement_key"]})

                # Existing labels are never overwritten. The legacy explicit-pair
                # endpoint has no ground-truth values, so it must not create an
                # empty wear_labels row.
                if item.get("wear") is not None and item.get("type"):
                    cursor.execute("SELECT id FROM wear_labels WHERE measurement_id = %s", (measurement_id,))
                    if cursor.fetchone() is None:
                        cursor.execute(
                            """INSERT INTO wear_labels (measurement_id, original_wear_um, original_type)
                               VALUES (%s, %s, %s)""",
                            (measurement_id, item["wear"], item["type"]),
                        )
                        labels_created += 1

            connection.commit()
        except HTTPException:
            connection.rollback()
            raise
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
    finally:
        connection.close()

    return {
        "set_number": set_number,
        "total_rows": len(prepared),
        "created_count": len(created),
        "existing_count": len(existing),
        "wear_labels_created": labels_created,
        "created": created,
        "existing": existing,
    }


@router.post("/register")
def register_dataset(request: DatasetRegistrationRequest):
    """Backward-compatible explicit-pair registration endpoint."""
    image_prefix = f"images/set{request.set_number}/original"
    sensor_prefix = f"sensors/set{request.set_number}"
    try:
        image_names = set(list_object_names(image_prefix))
        sensor_names = set(list_object_names(sensor_prefix))
    except Exception as exc:
        raise HTTPException(502, "Object Storage 파일 목록을 조회하지 못했습니다.") from exc

    prepared = []
    seen = set()
    for pair in request.pairs:
        image_name, sensor_name = pair.image_name, pair.sensor_name
        if PurePosixPath(image_name).name != image_name or PurePosixPath(sensor_name).name != sensor_name:
            raise HTTPException(422, "파일명만 입력할 수 있습니다.")
        if image_name not in image_names:
            raise HTTPException(404, f"Dataset 이미지가 없습니다: {image_name}")
        if sensor_name not in sensor_names:
            raise HTTPException(404, f"Dataset 센서 파일이 없습니다: {sensor_name}")
        identity = (image_name.casefold(), sensor_name.casefold())
        if identity in seen:
            raise HTTPException(422, "요청에 중복된 이미지·센서 쌍이 있습니다.")
        seen.add(identity)
        sensor_key = f"{sensor_prefix}/{sensor_name}"
        try:
            _, started, ended = validate_sensor_csv(_read_object(sensor_key))
        except Exception as exc:
            raise HTTPException(422, f"센서 CSV 검증 실패 ({sensor_name}): {exc}") from exc
        prepared.append({
            "image_name": image_name, "sensor_name": sensor_name,
            "measurement_key": f"set{request.set_number}:{image_name}:{sensor_name}",
            "image_path": f"{image_prefix}/{image_name}", "sensor_path": sensor_key,
            "sensor_started_at": started, "sensor_ended_at": ended,
            "image_id": None, "sensor_id": None, "wear": None, "type": None,
        })
    return _insert_prepared(request.set_number, prepared)


@router.post("/register-from-labels")
def register_from_labels(request: LabelsRegistrationRequest):
    """Register every row for one Set using the canonical labels.csv mapping."""
    prepared = _prepare_rows(request.set_number, request.labels_key)
    return _insert_prepared(request.set_number, prepared)


@router.post("/minio-event")
async def minio_event(
    payload: dict,
    authorization: str | None = Header(default=None),
):
    """
    MinIO ObjectCreated webhook.

    Supported object keys:
      - images/setN/original/<filename>
      - sensors/setN/<filename>

    labels/labels.csv is used only as the canonical pair mapping.
    A measurement is registered only after both objects exist.
    """
    expected = os.getenv("MINIO_WEBHOOK_TOKEN", "").strip()

    if not expected:
        raise HTTPException(
            503,
            "MINIO_WEBHOOK_TOKEN이 설정되지 않았습니다.",
        )

    if authorization != f"Bearer {expected}":
        raise HTTPException(
            401,
            "Webhook 인증에 실패했습니다.",
        )

    records = payload.get("Records", [])

    registered = []
    pending = []
    ignored = []
    failed = []

    # 동일한 webhook payload 안에서 중복 처리 방지
    processed_keys = set()

    for record in records:
        event_name = str(record.get("eventName", ""))
        obj = record.get("s3", {}).get("object", {})
        key = unquote_plus(str(obj.get("key", "")))

        if not event_name.startswith("s3:ObjectCreated:"):
            ignored.append({
                "key": key,
                "reason": "unsupported_event",
            })
            continue

        key = _safe_key(key)
        parts = PurePosixPath(key).parts

        # 이미지 업로드 이벤트
        if (
            len(parts) == 4
            and parts[0] == "images"
            and parts[1].startswith("set")
            and parts[2] == "original"
        ):
            set_number = _parse_set(parts[1])
            event_type = "image"
            event_filename = parts[3]

        # 센서 CSV 업로드 이벤트
        elif (
            len(parts) == 3
            and parts[0] == "sensors"
            and parts[1].startswith("set")
            and parts[2].lower().endswith(".csv")
        ):
            set_number = _parse_set(parts[1])
            event_type = "sensor"
            event_filename = parts[2]

        else:
            ignored.append({
                "key": key,
                "reason": "unsupported_object_path",
            })
            continue

        if set_number is None or not 4 <= set_number <= 11:
            ignored.append({
                "key": key,
                "reason": "unsupported_set",
            })
            continue

        if not event_filename:
            ignored.append({
                "key": key,
                "reason": "empty_filename",
            })
            continue

        if key in processed_keys:
            continue
        processed_keys.add(key)

        try:
            # labels.csv에서 해당 Set의 이미지-센서 매핑 조회
            label_rows = _load_labels(
                DEFAULT_LABELS_KEY,
                set_number,
            )

            # 이벤트 파일과 매핑되는 행만 선택
            if event_type == "image":
                matched_rows = [
                    row for row in label_rows
                    if row["image_name"] == event_filename
                ]
            else:
                matched_rows = [
                    row for row in label_rows
                    if row["sensor_name"] == event_filename
                ]

            if not matched_rows:
                ignored.append({
                    "key": key,
                    "reason": "not_found_in_labels",
                })
                continue

            image_prefix = f"images/set{set_number}/original"
            sensor_prefix = f"sensors/set{set_number}"

            # Object Storage에 실제 파일이 존재하는지 확인
            image_names = set(list_object_names(image_prefix))
            sensor_names = set(list_object_names(sensor_prefix))

            for row in matched_rows:
                image_name = row["image_name"]
                sensor_name = row["sensor_name"]

                image_key = f"{image_prefix}/{image_name}"
                sensor_key = f"{sensor_prefix}/{sensor_name}"

                # 이미지와 센서 파일이 모두 올라올 때까지 대기
                if (
                    image_name not in image_names
                    or sensor_name not in sensor_names
                ):
                    pending.append({
                        "set_number": set_number,
                        "image_name": image_name,
                        "sensor_name": sensor_name,
                        "missing": [
                            name
                            for name, exists in (
                                (image_name, image_name in image_names),
                                (sensor_name, sensor_name in sensor_names),
                            )
                            if not exists
                        ],
                        "status": "waiting_for_pair",
                    })
                    continue

                measurement_key = (
                    f"set{set_number}:{image_name}:{sensor_name}"
                )

                # 같은 payload에서 동일 pair가 중복 처리되지 않도록 방지
                if any(
                    item["measurement_key"] == measurement_key
                    for item in registered
                ):
                    continue

                # 센서 CSV 검증 및 시간 정보 추출
                try:
                    sensor_data = _read_object(sensor_key)
                    _, started_at, ended_at = validate_sensor_csv(
                        sensor_data
                    )
                except Exception as exc:
                    failed.append({
                        "set_number": set_number,
                        "measurement_key": measurement_key,
                        "reason": f"sensor_validation_failed: {exc}",
                    })
                    continue

                prepared = {
                    "image_name": image_name,
                    "sensor_name": sensor_name,
                    "measurement_key": measurement_key,
                    "image_path": image_key,
                    "sensor_path": sensor_key,
                    "sensor_started_at": started_at,
                    "sensor_ended_at": ended_at,
                    "image_id": row["image_id"],
                    "sensor_id": row["sensor_id"],
                    "wear": row["wear"],
                    "type": row["type"],
                }

                # 기존 등록 로직을 재사용
                result = _insert_prepared(
                    set_number,
                    [prepared],
                )

                registered.append({
                    "set_number": set_number,
                    "measurement_key": measurement_key,
                    "result": result,
                })

        except HTTPException:
            raise
        except Exception as exc:
            logger.exception(
                "MinIO event processing failed: key=%s",
                key,
            )
            failed.append({
                "key": key,
                "reason": str(exc),
            })

    return {
        "status": "accepted",
        "event_records": len(records),
        "registered_count": len(registered),
        "pending_count": len(pending),
        "ignored_count": len(ignored),
        "failed_count": len(failed),
        "registered": registered,
        "pending": pending,
        "ignored": ignored,
        "failed": failed,
    }
