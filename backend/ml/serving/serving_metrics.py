from time import perf_counter

from fastapi import Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Histogram,
    generate_latest,
)


BUCKETS = (0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 180)

PREDICTION_REQUESTS = Counter(
    "aim_prediction_requests_total",
    "완료된 추론 요청 수",
    ["outcome"],
)

REQUEST_DURATION = Histogram(
    "aim_prediction_request_duration_seconds",
    "Serving 추론 요청 처리 시간",
    ["outcome"],
    buckets=BUCKETS,
)

MODEL_DURATION = Histogram(
    "aim_model_predict_duration_seconds",
    "모델 실행 시간. 실패한 실행도 포함",
    buckets=BUCKETS,
)

for outcome in ("success", "rejected", "error"):
    PREDICTION_REQUESTS.labels(outcome=outcome)
    REQUEST_DURATION.labels(outcome=outcome)


def install_metrics(app):
    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(
            content=generate_latest(),
            headers={"Content-Type": CONTENT_TYPE_LATEST},
        )

    @app.middleware("http")
    async def record_prediction_metrics(request, call_next):
        if request.method != "POST" or request.url.path != "/predictions":
            return await call_next(request)

        started = perf_counter()
        outcome = "error"

        try:
            response = await call_next(request)

            if 200 <= response.status_code < 300:
                outcome = "success"
            elif 400 <= response.status_code < 500:
                outcome = "rejected"

            return response
        finally:
            PREDICTION_REQUESTS.labels(outcome=outcome).inc()
            REQUEST_DURATION.labels(outcome=outcome).observe(
                perf_counter() - started
            )
