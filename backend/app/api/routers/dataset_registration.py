
@router.post("/minio-event")
async def minio_event(
    payload: dict,
    authorization: str | None = Header(default=None),
):
    """MinIO webhook receiver. Configure the target to send Bearer token."""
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
    processed_sets = []
    failed_sets = []
    ignored_records = 0

    for record in records:
        event_name = str(record.get("eventName", ""))
        obj = record.get("s3", {}).get("object", {})
        key = unquote_plus(str(obj.get("key", "")))

        if (
            not event_name.startswith("s3:ObjectCreated:")
            or not key.lower().endswith("/labels.csv")
        ):
            ignored_records += 1
            continue

        if not key.startswith("labels/"):
            logger.warning(
                "Ignoring labels.csv outside labels/: %s",
                key,
            )
            ignored_records += 1
            continue

        # 통합 labels.csv를 기준으로 Set별 독립 등록
        for set_number in range(4, 12):
            try:
                prepared = _prepare_rows(set_number, key)
                result = _insert_prepared(set_number, prepared)

                processed_sets.append(result)

            except HTTPException as exc:
                if exc.status_code == 404:
                    logger.info(
                        "Skipping Set %s: no labels or tool_set",
                        set_number,
                    )
                    continue

                if exc.status_code == 422:
                    logger.warning(
                        "Skipping incomplete/invalid Set %s: %s",
                        set_number,
                        exc.detail,
                    )
                    failed_sets.append({
                        "set_number": set_number,
                        "status_code": exc.status_code,
                        "reason": str(exc.detail),
                    })
                    continue

                # 인증, DB 연결 등 예상하지 못한 시스템 오류는 전달
                raise

            except Exception:
                logger.exception(
                    "Unexpected registration error for Set %s",
                    set_number,
                )
                raise

    return {
        "processed_sets": processed_sets,
        "failed_sets": failed_sets,
        "ignored_records": ignored_records,
        "event_records": len(records),
    }
