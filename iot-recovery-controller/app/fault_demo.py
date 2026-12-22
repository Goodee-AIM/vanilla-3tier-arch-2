"""Cluster-internal, authenticated control for the configured server-iot VM."""
import asyncio
from datetime import datetime, timezone
import time
import hmac
import os
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from app.nhn_client import nhn_client
from app.recovery_manager import recovery_manager

action_lock = asyncio.Lock()
incident = {"phase": "idle"}
vm_status = "UNKNOWN"
vm_sampled_at = float("-inf")


def _require_backend(
    token: str = Header(default="", alias="X-IoT-Fault-Token"),
):
    expected = os.getenv("IOT_FAULT_CONTROL_TOKEN", "")
    if len(expected) < 32:
        raise HTTPException(503, "Fault demo is disabled")
    if not hmac.compare_digest(expected.encode(), token.encode()):
        raise HTTPException(403, "Backend authorization required")


router = APIRouter(prefix="/internal/fault-demo", dependencies=[Depends(_require_backend)])


class FaultRequest(BaseModel):
    baseline_batch_id: int = Field(ge=0)


@router.get("")
async def status():
    global vm_status, vm_sampled_at
    if time.monotonic() - vm_sampled_at >= 10 and not action_lock.locked():
        async with action_lock:
            if time.monotonic() - vm_sampled_at >= 10:
                try:
                    instance = await nhn_client.get_instance()
                    vm_status = instance["status"] if instance["name"] == "server-iot" else "UNKNOWN"
                except Exception:
                    vm_status = "UNKNOWN"
                vm_sampled_at = time.monotonic()
    return {
        **incident,
        "vm_status": vm_status,
        "can_stop": vm_status == "ACTIVE" and incident["phase"] in ("idle", "vm_active")
        and not action_lock.locked()
        and recovery_manager.is_available_for_demo(),
    }


@router.post("", status_code=202)
async def stop(request: FaultRequest):
    global vm_status, vm_sampled_at
    if action_lock.locked():
        raise HTTPException(409, "Recovery operation already in progress")
    async with action_lock:
        if incident["phase"] not in ("idle", "vm_active") or not recovery_manager.is_available_for_demo():
            raise HTTPException(409, "Recovery operation already in progress or cooling down")
        previous = dict(incident)
        incident.clear()
        incident.update(phase="requesting_stop", incident_id=str(uuid4()), baseline_batch_id=request.baseline_batch_id)
        try:
            stopped = await nhn_client.stop_demo_instance()
        except Exception as exc:
            # A timed-out POST can still have reached Compute. Keep the incident
            # visible and let the existing monitoring/recovery path observe it.
            incident["phase"] = "stop_unconfirmed"
            raise HTTPException(502, "Instance stop outcome is unconfirmed") from exc
        if not stopped:
            incident.clear()
            incident.update(previous)
            raise HTTPException(409, "Only the configured ACTIVE server-iot can be stopped")
        vm_status = "UNKNOWN"
        vm_sampled_at = float("-inf")
        incident["phase"] = "stop_requested"
        return dict(incident)


async def recover_instance():
    """Share the actuator lock with the existing Alertmanager handler."""
    global vm_status, vm_sampled_at
    async with action_lock:
        tracking = incident["phase"] in ("stop_requested", "stop_unconfirmed", "recovery_failed")
        if tracking:
            incident["phase"] = "recovering"
        try:
            result = await nhn_client.start_instance()
            vm_status = result.get("status", "UNKNOWN")
            vm_sampled_at = time.monotonic()
            if tracking:
                if result.get("status") == "ACTIVE":
                    incident["phase"] = "vm_active"
                    incident["active_at"] = datetime.now(timezone.utc).isoformat()
                else:
                    incident["phase"] = "recovery_failed"
            return result
        except Exception:
            if tracking:
                incident["phase"] = "recovery_failed"
            raise
