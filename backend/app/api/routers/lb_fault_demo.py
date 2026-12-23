import json
import os
from http.client import HTTPConnection, HTTPException as HTTPClientError

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from app.core.auth import require_admin

router = APIRouter(
    prefix="/api/lb",
    tags=["LB failover demo"],
    dependencies=[Depends(require_admin)],
)


def call_controller(method, path, payload=None):
    token = os.getenv("LB_FAULT_CONTROL_TOKEN", "")
    if len(token) < 32:
        raise HTTPException(503, "LB controller is not configured")

    conn = HTTPConnection(
        "lb-dashboard.cnc-wearpoint.svc",
        8081,
        timeout=10,
    )

    try:
        conn.request(
            method,
            path,
            body=json.dumps(payload) if payload is not None else None,
            headers={
                "Content-Type": "application/json",
                "X-AIM-Control-Key": token,
            },
        )
        response = conn.getresponse()

        if response.status == 409:
            raise HTTPException(409, "LB is busy or not ready")

        if response.status >= 400:
            raise HTTPException(503, "LB controller request failed")

        body = response.read(262145)
        if len(body) > 262144:
            raise ValueError("Response too large")

        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError("Invalid response")

        return JSONResponse(
            data,
            status_code=response.status,
            headers={"Cache-Control": "no-store"},
        )

    except (OSError, HTTPClientError, ValueError):
        raise HTTPException(503, "LB controller unavailable")
    finally:
        conn.close()


@router.get("/state")
def lb_state():
    return call_controller("GET", "/api/lb/state")


def command(action, payload):
    if payload != {"scenarioId": "s4", "faultId": "lb-down"}:
        raise HTTPException(400, "Invalid LB scenario")
    return call_controller("POST", "/api/lb/" + action, payload)


@router.post("/inject")
def lb_inject(payload: dict):
    return command("inject", payload)


@router.post("/failback")
def lb_failback(payload: dict):
    return command("failback", payload)
