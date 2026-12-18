"""Metrics for object-storage reads of required input files."""

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, generate_latest


router = APIRouter()
registry = CollectorRegistry()
missing_reads = Counter(
    "aim_input_file_missing_reads_total",
    "Input file reads that failed because no object was found, grouped by image or sensor.",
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
