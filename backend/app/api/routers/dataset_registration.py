"""Register already-uploaded Dataset objects as MySQL Measurement records.

The API deliberately requires explicit image/sensor pairs: MATWI image and
sensor filenames do not share a reliable common identifier.
"""
from datetime import datetime
from pathlib import PurePosixPath

from botocore.exceptions import ClientError
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.database import get_connection
from app.services.storage import (
    get_image_path,
    get_object_storage_object,
    list_object_names,
    using_object_storage,
)
from app.api.routers.measurements import validate_sensor_csv

router = APIRouter(
    prefix="/api/measurements/datasets",
    tags=["Dataset 등록"],
)


class DatasetPair(BaseModel):
    image_name: str = Field(min_length=1, max_length=255)
    sensor_name: str = Field(min_length=1, max_length=255)


class DatasetRegistrationRequest(BaseModel):
    set_number: int = Field(ge=4, le=11)
    pairs: list[DatasetPair] = Field(min_length=1, max_length=500)


def _read_sensor_object(key: str) -> bytes:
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


@router.post("/register")
def register_dataset(request: DatasetRegistrationRequest):
    """Register explicit pairs already present in images/setN and sensors/setN.

    Repeating the same request is idempotent because measurements has a
    unique key on (set_id, measurement_key).
    """
    image_prefix = f"images/set{request.set_number}/original"
    sensor_prefix = f"sensors/set{request.set_number}"

    try:
        image_names = set(list_object_names(image_prefix))
        sensor_names = set(list_object_names(sensor_prefix))
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Object Storage 파일 목록을 조회하지 못했습니다.",
        ) from exc

    # Validate all requested pairs before writing any DB rows.
    prepared = []
    seen = set()
    for pair in request.pairs:
        image_name = PurePosixPath(pair.image_name).name
        sensor_name = PurePosixPath(pair.sensor_name).name
        if image_name != pair.image_name or sensor_name != pair.sensor_name:
            raise HTTPException(422, "파일명만 입력할 수 있습니다.")
        if image_name not in image_names:
            raise HTTPException(404, f"Dataset 이미지가 없습니다: {image_name}")
        if sensor_name not in sensor_names:
            raise HTTPException(404, f"Dataset 센서 파일이 없습니다: {sensor_name}")

        pair_identity = (image_name.casefold(), sensor_name.casefold())
        if pair_identity in seen:
            raise HTTPException(422, "요청에 중복된 이미지·센서 쌍이 있습니다.")
        seen.add(pair_identity)

        image_key = f"{image_prefix}/{image_name}"
        sensor_key = f"{sensor_prefix}/{sensor_name}"
        try:
            sensor_data = _read_sensor_object(sensor_key)
            _, sensor_started_at, sensor_ended_at = validate_sensor_csv(sensor_data)
        except HTTPException:
            raise
        except (FileNotFoundError, ClientError) as exc:
            raise HTTPException(404, f"Dataset 센서 파일을 읽을 수 없습니다: {sensor_name}") from exc
        except Exception as exc:
            raise HTTPException(422, f"센서 CSV 검증 실패 ({sensor_name}): {exc}") from exc

        measurement_key = f"set{request.set_number}:{image_name}:{sensor_name}"
        prepared.append({
            "measurement_key": measurement_key,
            "image_name": image_name,
            "image_path": image_key,
            "sensor_name": sensor_name,
            "sensor_path": sensor_key,
            "sensor_started_at": sensor_started_at,
            "sensor_ended_at": sensor_ended_at,
        })

    connection = get_connection()
    created, existing = [], []
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT set_id FROM tool_sets WHERE set_number = %s",
                (request.set_number,),
            )
            tool_set = cursor.fetchone()
            if tool_set is None:
                raise HTTPException(
                    404,
                    f"tool_sets에 Set {request.set_number}가 등록되어 있지 않습니다.",
                )

            for item in prepared:
                cursor.execute(
                    """SELECT id FROM measurements
                       WHERE set_id = %s AND measurement_key = %s""",
                    (tool_set["set_id"], item["measurement_key"]),
                )
                row = cursor.fetchone()
                if row:
                    existing.append({
                        "measurement_id": row["id"],
                        "measurement_key": item["measurement_key"],
                    })
                    continue

                cursor.execute(
                    """INSERT INTO measurements (
                           set_id, source_type, measurement_key,
                           image_name, image_path, sensor_name, sensor_path,
                           sensor_started_at, sensor_ended_at, status
                       ) VALUES (%s, 'dataset', %s, %s, %s, %s, %s, %s, %s, 'ready')""",
                    (
                        tool_set["set_id"], item["measurement_key"],
                        item["image_name"], item["image_path"],
                        item["sensor_name"], item["sensor_path"],
                        item["sensor_started_at"], item["sensor_ended_at"],
                    ),
                )
                created.append({
                    "measurement_id": cursor.lastrowid,
                    "measurement_key": item["measurement_key"],
                })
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
        "set_number": request.set_number,
        "created_count": len(created),
        "existing_count": len(existing),
        "created": created,
        "existing": existing,
    }
