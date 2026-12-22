import logging
import time
from threading import Lock

from app.config import settings
from app.schemas import Alert

logger = logging.getLogger(__name__)


class RecoveryManager:
    def __init__(self):
        self._lock = Lock()
        self._last_recovery_time = 0.0
        self._processed_fingerprints: set[str] = set()
        self._inflight_fingerprints: set[str] = set()

    def _get_key(self, alert: Alert) -> str:
        return (
            alert.fingerprint
            or f"{alert.labels.get('alertname')}:{alert.labels.get('iot_vm')}:{alert.startsAt}"
        )

    def should_process(self, alert: Alert) -> tuple[bool, str]:
        labels = alert.labels

        if labels.get("alertname") != "IoTVMDown":
            return False, "unsupported_alert"

        if alert.status != "firing":
            return False, "alert_not_firing"

        if labels.get("iot_vm") != "server-iot":
            return False, "unknown_iot_vm"

        key = self._get_key(alert)

        with self._lock:
            if key in self._processed_fingerprints:
                return False, "duplicate_alert"

            if key in self._inflight_fingerprints:
                return False, "already_processing"

            elapsed = time.time() - self._last_recovery_time

            if elapsed < settings.RECOVERY_COOLDOWN_SECONDS:
                return False, "cooldown_active"

            self._inflight_fingerprints.add(key)

        return True, "accepted"

    def complete(self, alert: Alert, success: bool):
        key = self._get_key(alert)

        with self._lock:
            self._inflight_fingerprints.discard(key)

            if success:
                self._processed_fingerprints.add(key)
                self._last_recovery_time = time.time()

    def is_available_for_demo(self):
        with self._lock:
            return not self._inflight_fingerprints and (
                time.time() - self._last_recovery_time >= settings.RECOVERY_COOLDOWN_SECONDS
            )

    def release(self, alert: Alert):
        key = self._get_key(alert)

        with self._lock:
            self._processed_fingerprints.discard(key)
            self._inflight_fingerprints.discard(key)

        logger.info(
            "Resolved alert fingerprint released: %s",
            key,
        )


recovery_manager = RecoveryManager()
