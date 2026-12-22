import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config import settings
from app.schemas import AlertmanagerWebhook
from app.recovery_manager import recovery_manager
from app.fault_demo import recover_instance, router as fault_demo_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s"
)

logger = logging.getLogger(__name__)

app = FastAPI(title=settings.APP_NAME)
app.include_router(fault_demo_router)


@app.get("/healthz")
async def health():
    return {
        "status": "ok",
        "service": settings.APP_NAME
    }


@app.post("/alerts")
async def receive_alert(payload: AlertmanagerWebhook):
    logger.info(
        "Alertmanager webhook received: status=%s, alerts=%d",
        payload.status,
        len(payload.alerts)
    )

    results = []
    has_failure = False

    for alert in payload.alerts:
        alertname = alert.labels.get("alertname")

        if alertname != "IoTVMDown":
            results.append({
                "alertname": alertname,
                "processed": False,
                "reason": "unsupported_alert"
            })
            continue

        if alert.labels.get("iot_vm") != "server-iot":
            results.append({
                "alertname": alertname,
                "processed": False,
                "reason": "unknown_iot_vm"
            })
            continue

        if alert.status == "resolved":
            recovery_manager.release(alert)

            results.append({
                "alertname": alertname,
                "processed": True,
                "reason": "resolved_fingerprint_released"
            })
            continue

        should_process, reason = recovery_manager.should_process(alert)

        if not should_process:
            logger.info(
                "Alert ignored: alertname=%s, reason=%s",
                alertname,
                reason
            )

            results.append({
                "alertname": alertname,
                "processed": False,
                "reason": reason
            })
            continue

        try:
            logger.warning(
                "Recovery started: alertname=%s, iot_vm=%s",
                alertname,
                alert.labels.get("iot_vm")
            )

            result = await recover_instance()

            if result.get("action") == "not_started":
                raise RuntimeError(
                    f"Instance was not started: {result.get('reason')}"
                )

            recovery_manager.complete(alert, success=True)

            logger.warning(
                "Recovery operation completed: instance=%s action=%s reason=%s",
                result.get("name"),
                result.get("action"),
                result.get("reason", "none")
            )

            results.append({
                "alertname": alertname,
                "processed": True,
                "recovery": result
            })

        except Exception as exc:
            recovery_manager.complete(alert, success=False)
            has_failure = True

            logger.exception(
                "Recovery failed for alertname=%s",
                alertname
            )

            results.append({
                "alertname": alertname,
                "processed": False,
                "reason": "recovery_failed",
                "error": type(exc).__name__
            })

    return JSONResponse(
        status_code=502 if has_failure else 200,
        content={
            "status": "partial_failure" if has_failure else "received",
            "results": results
        }
    )
