# [추가] 작업 기록 상세: 업로드·추론 한 건 조회 (관리자 전용, 읽기만)
# 기존 measurements·predictions 표를 그대로 읽음. 표 구조는 바꾸지 않음
from fastapi import APIRouter, Depends, HTTPException, Path, Response

from app.core.auth import require_admin
from app.core.database import get_connection


router = APIRouter(
    prefix="/api/admin/measurements",
    tags=["Admin Audit"],
    dependencies=[Depends(require_admin)],
)

MAX_PREDICTIONS = 20


def _iso(value):
    return value.isoformat() + "Z" if hasattr(value, "isoformat") else value


def _number(value):
    return float(value) if value is not None else None


@router.get("/{measurement_id}")
def get_measurement_detail(response: Response, measurement_id: int = Path(gt=0)):
    response.headers["Cache-Control"] = "no-store"
    connection = get_connection()
    cursor = None
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, source_type, image_name, sensor_name, status, error_message, "
            "created_at, updated_at FROM measurements WHERE id = %s",
            (measurement_id,),
        )
        rows = cursor.fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="Measurement not found")
        cursor.execute(
            "SELECT predicted_at, predicted_wear_um, predicted_type, status, "
            "model_name, model_version FROM predictions WHERE measurement_id = %s "
            "ORDER BY predicted_at DESC, id DESC LIMIT %s",
            (measurement_id, MAX_PREDICTIONS),
        )
        predictions = cursor.fetchall()
    finally:
        if cursor is not None:
            cursor.close()
        connection.close()

    row = rows[0]
    return {
        "measurement_id": row["id"],
        "source_type": row["source_type"],
        "image_name": row["image_name"],
        "sensor_name": row["sensor_name"],
        "status": row["status"],
        "error_message": row["error_message"],
        "created_at": _iso(row["created_at"]),
        "updated_at": _iso(row["updated_at"]),
        "predictions": [
            {
                "predicted_at": _iso(p["predicted_at"]),
                "predicted_wear_um": _number(p["predicted_wear_um"]),
                "predicted_type": p["predicted_type"],
                "status": p["status"],
                "model_name": p["model_name"],
                "model_version": p["model_version"],
            }
            for p in predictions
        ],
    }
