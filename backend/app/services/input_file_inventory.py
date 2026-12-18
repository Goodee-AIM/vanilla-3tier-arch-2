import logging
from collections import defaultdict
from contextlib import closing
from pathlib import PurePosixPath

from fastapi import Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Gauge, generate_latest

from app.core.database import get_connection
from app.services.storage import IMAGE_EXTENSIONS, list_object_names, normalize_object_key

logger = logging.getLogger(__name__)
ASSETS = ("image", "sensor")


def read_expected_paths():
    with closing(get_connection()) as connection:
        with closing(connection.cursor()) as cursor:
            cursor.execute("""
                SELECT m.image_path, m.sensor_path
                FROM measurements AS m
                JOIN tool_sets AS s ON s.set_id = m.set_id
                WHERE s.set_number BETWEEN 4 AND 11
                  AND m.image_name IS NOT NULL
            """)
            return cursor.fetchall()


def count_missing(rows, list_names):
    expected = defaultdict(set)
    for row in rows:
        for asset, key in zip(ASSETS, row):
            if isinstance(key, str) and key.strip():
                expected[asset].add(PurePosixPath(normalize_object_key(key)))

    listings = {}
    missing = dict.fromkeys(ASSETS, 0)
    for asset in ASSETS:
        for path in expected[asset]:
            prefix = path.parent.as_posix()
            if prefix not in listings:
                listings[prefix] = set(list_names(prefix))

            names = listings[prefix]
            candidates = {path.name}
            if asset == "image" and path.suffix.lower() in IMAGE_EXTENSIONS:
                candidates.update(path.with_suffix(ext).name for ext in IMAGE_EXTENSIONS)

            if candidates.isdisjoint(names):
                missing[asset] += 1
    return missing


def inventory_metrics():
    registry = CollectorRegistry()
    check = Gauge(
        "aim_input_inventory_check_success",
        "Whether the most recent input inventory check completed.",
        registry=registry,
    )

    try:
        missing = count_missing(read_expected_paths(), list_object_names)
    except Exception:
        logger.exception("Input inventory check failed")
        check.set(0)
    else:
        check.set(1)
        gauge = Gauge(
            "aim_input_files_missing",
            "Number of distinct registered input paths currently missing.",
            ("asset",),
            registry=registry,
        )
        for asset, count in missing.items():
            gauge.labels(asset=asset).set(count)

    return Response(
        generate_latest(registry),
        headers={"Content-Type": CONTENT_TYPE_LATEST},
    )
