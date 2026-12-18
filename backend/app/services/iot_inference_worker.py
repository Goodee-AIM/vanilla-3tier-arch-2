"""Background inference worker for registered IoT batches.

IoT and monitoring inference share the same in-process semaphore and
MySQL advisory lock. Manual inference retains its independent capacity.
"""

import asyncio
import logging
import uuid
from contextlib import contextmanager

from app.core.database import get_connection
from app.services.inference_capacity import (
    monitoring_inference_slots as inference_slots,
)
from app.services.prediction_execution import execute_prediction


logger = logging.getLogger(__name__)

WORKER_ID = uuid.uuid4().hex
BATCH_LEASE_MINUTES = 30
SERVING_LOCK_NAME = "cnc_wp_monitoring_queue"
BATCH_SIZE = 40


def _transaction(operation):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        try:
            result = operation(cursor)
            connection.commit()
            return result
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
    finally:
        connection.close()


@contextmanager
def _serving_gate():
    """Share the monitoring worker's cross-process Serving lock."""
    connection = get_connection()
    acquired = False

    try:
        cursor = connection.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT GET_LOCK(%s, 0) AS acquired",
                (SERVING_LOCK_NAME,),
            )
            row = cursor.fetchone()
            acquired = bool(row and row["acquired"] == 1)
        finally:
            cursor.close()

        yield acquired

    finally:
        if acquired:
            cursor = None
            try:
                cursor = connection.cursor(dictionary=True)
                cursor.execute(
                    "SELECT RELEASE_LOCK(%s) AS released",
                    (SERVING_LOCK_NAME,),
                )
                cursor.fetchone()
            except Exception:
                logger.exception("Unable to release IoT Serving lock")
            finally:
                if cursor is not None:
                    cursor.close()

        connection.close()


def _claim_batch():
    """Claim a ready batch or resume this worker's leased batch."""
    def operation(cursor):
        cursor.execute(
            """
            SELECT id, batch_number
            FROM iot_batches
            WHERE status = 'ready'
               OR (
                    status = 'processing'
                    AND (
                        worker_id = %s
                        OR lease_until IS NULL
                        OR lease_until < NOW(6)
                    )
               )
            ORDER BY id
            LIMIT 1
            FOR UPDATE SKIP LOCKED
            """,
            (WORKER_ID,),
        )
        batch = cursor.fetchone()

        if batch is None:
            return None

        cursor.execute(
            """
            UPDATE iot_batches
            SET status = 'processing',
                worker_id = %s,
                lease_until = DATE_ADD(
                    NOW(6),
                    INTERVAL %s MINUTE
                ),
                started_at = COALESCE(started_at, NOW(6))
            WHERE id = %s
            """,
            (WORKER_ID, BATCH_LEASE_MINUTES, batch["id"]),
        )

        return batch

    return _transaction(operation)


def _renew_batch_lease(cursor, batch_id):
    cursor.execute(
        """
        UPDATE iot_batches
        SET lease_until = DATE_ADD(
            NOW(6),
            INTERVAL %s MINUTE
        )
        WHERE id = %s
          AND status = 'processing'
          AND worker_id = %s
        """,
        (BATCH_LEASE_MINUTES, batch_id, WORKER_ID),
    )

    if cursor.rowcount != 1:
        raise RuntimeError("IoT Batch lease ownership was lost")


def _recover_interrupted_items(cursor, batch_id):
    """Reconcile item claims left behind by an interrupted worker.

    A Measurement in 'predicting' has an unknown Serving outcome and is
    never submitted again automatically.
    """
    cursor.execute(
        """
        SELECT
            i.id AS item_id,
            m.status AS measurement_status
        FROM iot_batch_items i
        JOIN measurements m
          ON m.id = i.measurement_id
        WHERE i.batch_id = %s
          AND i.status = 'processing'
        FOR UPDATE
        """,
        (batch_id,),
    )

    rows = cursor.fetchall()

    for row in rows:
        item_id = row["item_id"]
        measurement_status = row["measurement_status"]

        if measurement_status == "completed":
            cursor.execute(
                """
                UPDATE iot_batch_items
                SET status = 'completed',
                    completed_at = NOW(6),
                    error_message = NULL
                WHERE id = %s
                """,
                (item_id,),
            )

        elif measurement_status == "ready":
            # The previous worker stopped before claiming the Measurement.
            # It is safe to submit this item.
            cursor.execute(
                """
                UPDATE iot_batch_items
                SET status = 'pending',
                    started_at = NULL,
                    error_message = NULL
                WHERE id = %s
                """,
                (item_id,),
            )

        elif measurement_status == "predicting":
            cursor.execute(
                """
                UPDATE iot_batch_items
                SET status = 'failed',
                    completed_at = NOW(6),
                    error_message =
                        'Interrupted while prediction outcome was unknown'
                WHERE id = %s
                """,
                (item_id,),
            )

        else:
            # Includes failed Measurements. Do not automatically retry.
            cursor.execute(
                """
                UPDATE iot_batch_items
                SET status = 'failed',
                    completed_at = NOW(6),
                    error_message = %s
                WHERE id = %s
                """,
                (
                    f"Measurement was not retryable during recovery: "
                    f"{measurement_status}",
                    item_id,
                ),
            )


def _claim_item(batch_id):
    """Claim one pending item after obtaining the Serving gate."""
    def operation(cursor):
        _renew_batch_lease(cursor, batch_id)
        _recover_interrupted_items(cursor, batch_id)

        cursor.execute(
            """
            SELECT
                i.id AS item_id,
                i.measurement_id,
                i.set_id,
                i.position
            FROM iot_batch_items i
            WHERE i.batch_id = %s
              AND i.status = 'pending'
            ORDER BY i.set_id, i.position
            LIMIT 1
            FOR UPDATE SKIP LOCKED
            """,
            (batch_id,),
        )
        item = cursor.fetchone()

        if item is None:
            return None

        cursor.execute(
            """
            UPDATE iot_batch_items
            SET status = 'processing',
                attempt_count = attempt_count + 1,
                started_at = NOW(6),
                completed_at = NULL,
                error_message = NULL
            WHERE id = %s
              AND status = 'pending'
            """,
            (item["item_id"],),
        )

        if cursor.rowcount != 1:
            return None

        return item

    return _transaction(operation)


def _finish_item(item_id, status, error_message=None):
    def operation(cursor):
        cursor.execute(
            """
            UPDATE iot_batch_items
            SET status = %s,
                completed_at = NOW(6),
                error_message = %s
            WHERE id = %s
              AND status = 'processing'
            """,
            (
                status,
                error_message[:2000] if error_message else None,
                item_id,
            ),
        )

        if cursor.rowcount != 1:
            raise RuntimeError(
                f"IoT Batch item ownership changed: {item_id}"
            )

    _transaction(operation)


def _update_batch_summary(batch_id):
    def operation(cursor):
        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_count,
                SUM(status = 'completed') AS completed_count,
                SUM(status = 'failed') AS failed_count,
                SUM(status IN ('pending', 'processing')) AS active_count
            FROM iot_batch_items
            WHERE batch_id = %s
            """,
            (batch_id,),
        )
        counts = cursor.fetchone()

        completed = int(counts["completed_count"] or 0)
        failed = int(counts["failed_count"] or 0)
        active = int(counts["active_count"] or 0)
        total = int(counts["total_count"] or 0)

        if total != BATCH_SIZE:
            raise RuntimeError(
                f"IoT Batch item count mismatch: {total}"
            )

        terminal = active == 0

        if terminal:
            batch_status = "failed" if failed else "completed"
        else:
            batch_status = "processing"

        error_message = (
            f"{failed} of {BATCH_SIZE} inference items failed"
            if terminal and failed
            else None
        )

        cursor.execute(
            """
            UPDATE iot_batches
            SET status = %s,
                completed_count = %s,
                failed_count = %s,
                worker_id = %s,
                lease_until = CASE
                    WHEN %s THEN NULL
                    ELSE DATE_ADD(NOW(6), INTERVAL %s MINUTE)
                END,
                completed_at = CASE
                    WHEN %s THEN NOW(6)
                    ELSE NULL
                END,
                error_message = %s
            WHERE id = %s
              AND worker_id = %s
            """,
            (
                batch_status,
                completed,
                failed,
                None if terminal else WORKER_ID,
                terminal,
                BATCH_LEASE_MINUTES,
                terminal,
                error_message,
                batch_id,
                WORKER_ID,
            ),
        )

        if cursor.rowcount != 1:
            raise RuntimeError(
                f"IoT Batch ownership changed: {batch_id}"
            )

        return {
            "status": batch_status,
            "completed_count": completed,
            "failed_count": failed,
            "active_count": active,
        }

    return _transaction(operation)


def process_one():
    """Process at most one IoT Measurement."""
    batch = _claim_batch()

    if batch is None:
        return False

    if not inference_slots.acquire(blocking=False):
        return False

    try:
        with _serving_gate() as allowed:
            if not allowed:
                return False

            item = _claim_item(batch["id"])

            if item is None:
                summary = _update_batch_summary(batch["id"])
                return summary["active_count"] == 0

            try:
                execute_prediction(item["measurement_id"])
            except Exception as exc:
                logger.exception(
                    "IoT inference failed: batch=%s item=%s measurement=%s",
                    batch["batch_number"],
                    item["item_id"],
                    item["measurement_id"],
                )
                _finish_item(
                    item["item_id"],
                    "failed",
                    str(exc),
                )
            else:
                _finish_item(item["item_id"], "completed")

            summary = _update_batch_summary(batch["id"])

            logger.info(
                "IoT batch=%s status=%s completed=%s failed=%s active=%s",
                batch["batch_number"],
                summary["status"],
                summary["completed_count"],
                summary["failed_count"],
                summary["active_count"],
            )

            return True

    finally:
        inference_slots.release()


async def _sleep_or_stop(stop, seconds):
    try:
        await asyncio.wait_for(stop.wait(), timeout=seconds)
    except TimeoutError:
        pass


async def run_iot_inference_worker(stop):
    """Opt-in IoT batch worker."""
    logger.info("IoT inference worker started: worker_id=%s", WORKER_ID)

    while not stop.is_set():
        processed = False

        try:
            processed = await asyncio.to_thread(process_one)
        except Exception:
            logger.exception("IoT inference worker failure")

        await _sleep_or_stop(stop, 0 if processed else 1)

    logger.info("IoT inference worker stopped")
