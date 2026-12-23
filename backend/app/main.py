from app.api.routers.admin_users import router as admin_users_router
from app.api.routers.auth import router as auth_router
from app.api.routers.admin_audit import router as admin_audit_router  # [추가] 작업 기록 조회
from app.api.routers.admin_measurements import router as admin_measurements_router  # [추가] 작업 기록 상세(업로드·추론)
from app.services.signup_notifier import is_enabled as signup_notifier_enabled, run_signup_notifier  # [추가] 가입 알림
from app.services.activity_log import ActivityLogMiddleware, run_retention_worker  # [추가] 사용자 활동 기록, 1년 지난 기록 삭제
import asyncio
import os
from contextlib import asynccontextmanager

from app.api.routers.monitoring_alerts import router as monitoring_alerts_router
from app.api.routers.historical_reinfer import router as historical_reinfer_router
from app.services.monitoring_alerts import run_alert_worker
from app.services.wear_alert_mail import run_wear_alert_mail_worker
from app.api.routers.monitoring import router as monitoring_router
from app.api.routers.monitoring_inference import router as monitoring_inference_router
from app.services.monitoring_inference_queue import run_inference_worker
from app.api.routers.alerts import router as alerts_router
from app.api.routers.sets import router as sets_router
from app.api.routers.sensors import router as sensors_router

from app.api.routers.measurements import router as measurements_router
from app.api.routers.dataset_registration import router as dataset_registration_router
from app.api.routers.iot_batches import router as iot_batches_router
from app.api.routers.iot_fault_demo import router as iot_fault_demo_router
from app.api.routers.lb_fault_demo import router as lb_fault_demo_router
from app.api.routers.auto_prediction import router as auto_prediction_router
from app.api.routers.predictions import (
    router as predictions_router,
    auth_router as prediction_auth_router,
)

from app.api.routers.mlops_fault_demo import router as mlops_fault_demo_router
from app.api.routers.dns_state import router as dns_state_router

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers.health import router as health_router
from app.api.routers.images import router as images_router

from app.api.routers.manual_inputs import router as manual_inputs_router
from app.core.config import get_cors_origins


@asynccontextmanager
async def lifespan(app):
    if (os.getenv('MONITORING_INFERENCE_ENABLED', '0') == '1'
            and os.getenv('MONITORING_ALERT_WORKER_ENABLED', '1') == '1'):
        raise RuntimeError('Gated replay requires disabling the legacy global-clock alert worker until occurrence-aware alerts are integrated.')
    stop = asyncio.Event()
    worker = None
    inference_worker = None
    signup_notifier = None  # [추가] 가입 알림(메일 설정이 있을 때만)
    if os.getenv("MONITORING_INFERENCE_ENABLED", "0") == "1":
        inference_worker = asyncio.create_task(run_inference_worker(stop))
    if os.getenv("MONITORING_ALERT_WORKER_ENABLED", "1") == "1":
        worker = asyncio.create_task(run_alert_worker(stop))
    retention_worker = asyncio.create_task(run_retention_worker(stop))  # [추가] 하루 한 번 오래된 기록 삭제
    if signup_notifier_enabled():  # [추가] SMTP·관리자 메일·Keycloak 설정이 모두 있을 때만 실행
        signup_notifier = asyncio.create_task(run_signup_notifier(stop))
    mail_host = os.getenv("WEAR_ALERT_MAIL_HOST", "").strip()
    wear_alert_mail = asyncio.create_task(run_wear_alert_mail_worker(stop, mail_host)) if mail_host else None
    try:
        yield
    finally:
        stop.set()
        if wear_alert_mail is not None:
            await wear_alert_mail
        await retention_worker  # [추가]
        if signup_notifier is not None:  # [추가]
            await signup_notifier
        if worker is not None:
            await worker
        if inference_worker is not None:
            await inference_worker


from app.services.input_file_metrics import router as input_file_metrics_router
from app.services.input_file_inventory import inventory_metrics

app = FastAPI(title="CNC WearPoint API", lifespan=lifespan)

app.include_router(input_file_metrics_router)
app.add_api_route(
    "/_internal/metrics/input-inventory",
    inventory_metrics,
    methods=["GET"],
    include_in_schema=False,
)

app.add_middleware(ActivityLogMiddleware)  # [추가] 사용자 활동 기록(요청은 막지 않음)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "Authorization", "X-Monitoring-Control-Token"],
    allow_credentials=False,
)

app.include_router(health_router)
app.include_router(images_router)
app.include_router(sets_router)
app.include_router(sensors_router)
app.include_router(alerts_router)

app.include_router(monitoring_router)
app.include_router(monitoring_inference_router)

app.include_router(monitoring_alerts_router)
app.include_router(historical_reinfer_router)

app.include_router(manual_inputs_router)

app.include_router(measurements_router)
app.include_router(dataset_registration_router)
app.include_router(iot_batches_router)
app.include_router(iot_fault_demo_router)
app.include_router(lb_fault_demo_router)
app.include_router(mlops_fault_demo_router)
app.include_router(dns_state_router)
app.include_router(auto_prediction_router)
app.include_router(prediction_auth_router)
app.include_router(predictions_router)

app.include_router(auth_router)

app.include_router(admin_users_router)

app.include_router(admin_audit_router)  # [추가] 작업 기록 조회
app.include_router(admin_measurements_router)  # [추가] 작업 기록 상세(업로드·추론)
