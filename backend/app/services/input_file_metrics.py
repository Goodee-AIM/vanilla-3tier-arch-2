"""Metrics for object-storage reads of required input files."""

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, generate_latest

router = APIRouter()
registry = CollectorRegistry()
missing_reads = Counter(
    "aim_input_file_missing_reads_total",
    "Object storage read attempts that failed because the input file was missing.",
    ("asset",),
    registry=registry,
)
for asset in ("image", "sensor"):
    missing_reads.labels(asset=asset)


def record_missing_read(asset: str) -> None:
    missing_reads.labels(asset=asset).inc()


@router.get("/_internal/metrics/input-files", include_in_schema=False)
def input_file_metrics() -> Response:
    return Response(
        generate_latest(registry),
        headers={"Content-Type": CONTENT_TYPE_LATEST},
    )
