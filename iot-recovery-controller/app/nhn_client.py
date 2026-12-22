import asyncio
import logging
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class NHNCloudClient:
    def __init__(self):
        self.token = None
        self.tenant_id = None
        self.compute_url = None
        self.token_expires_at = None

    def _validate_config(self):
        required = {
            "NHN_ACCESS_KEY_ID": settings.NHN_ACCESS_KEY_ID,
            "NHN_SECRET_ACCESS_KEY": settings.NHN_SECRET_ACCESS_KEY,
            "NHN_INSTANCE_APPKEY": settings.NHN_INSTANCE_APPKEY,
            "NHN_INSTANCE_ID": settings.NHN_INSTANCE_ID,
        }

        missing = [key for key, value in required.items() if not value]

        if missing:
            raise RuntimeError(
                f"Missing NHN Cloud configuration: {', '.join(missing)}"
            )

    async def authenticate(self):
        self._validate_config()

        url = (
            f"{settings.NHN_AUTH_URL.rstrip('/')}"
            "/iaas-tokens/v3/auth/tokens"
        )

        payload = {
            "auth": {
                "identity": {
                    "methods": ["password"],
                    "password": {
                        "user": {
                            "id": settings.NHN_ACCESS_KEY_ID,
                            "password": settings.NHN_SECRET_ACCESS_KEY,
                        }
                    },
                },
                "scope": {
                    "project": {
                        "id": settings.NHN_INSTANCE_APPKEY
                    }
                },
            }
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json"},
            )

        if response.status_code != 201:
            logger.error(
                "NHN authentication failed: status=%s body=%s",
                response.status_code,
                response.text[:500],
            )
            response.raise_for_status()

        self.token = response.headers.get("X-Subject-Token")

        if not self.token:
            raise RuntimeError("X-Subject-Token missing in response")

        token_data = response.json().get("token", {})

        self.tenant_id = token_data.get("project", {}).get("id")

        if not self.tenant_id:
            raise RuntimeError("Tenant ID missing in token response")

        # Compute service catalog URL includes /v2/{tenant_id}.
        # API v2.1 uses /v2.1 directly under the endpoint host.
        catalog_url = None

        for service in token_data.get("catalog", []):
            if service.get("type") != "compute":
                continue

            for endpoint in service.get("endpoints", []):
                if (
                    endpoint.get("region") == "KR1"
                    and endpoint.get("interface") == "public"
                ):
                    catalog_url = endpoint.get("url")
                    break

            if catalog_url:
                break

        if not catalog_url:
            catalog_url = settings.NHN_COMPUTE_ENDPOINT

        parsed = urlsplit(catalog_url)

        if not parsed.scheme or not parsed.netloc:
            raise RuntimeError("Invalid NHN Compute endpoint")

        self.compute_url = f"{parsed.scheme}://{parsed.netloc}"

        expires_at = token_data.get("expires_at")
        self.token_expires_at = None

        if expires_at:
            try:
                self.token_expires_at = datetime.fromisoformat(
                    expires_at.replace("Z", "+00:00")
                )
            except ValueError:
                logger.warning("Could not parse NHN token expiration time")

        logger.info(
            "NHN authentication successful. Compute endpoint resolved."
        )

    def _token_is_expired(self):
        if not self.token or not self.token_expires_at:
            return not self.token

        now = datetime.now(timezone.utc)

        return now >= self.token_expires_at.replace(
            tzinfo=timezone.utc
        ) if self.token_expires_at.tzinfo is None else (
            now >= self.token_expires_at
        )

    async def _request(self, method, path, json_body=None):
        if self._token_is_expired() or not self.compute_url:
            await self.authenticate()

        url = f"{self.compute_url}{path}"

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.request(
                method,
                url,
                json=json_body,
                headers={"X-Auth-Token": self.token},
            )

            if response.status_code == 401:
                logger.warning("NHN token rejected. Re-authenticating.")
                self.token = None
                await self.authenticate()

                response = await client.request(
                    method,
                    url,
                    json=json_body,
                    headers={"X-Auth-Token": self.token},
                )

        response.raise_for_status()
        return response

    async def get_instance(self):
        response = await self._request(
            "GET",
            f"/v2.1/servers/{settings.NHN_INSTANCE_ID}",
        )

        server = response.json().get("server", {})

        result = {
            "id": server.get("id"),
            "name": server.get("name"),
            "status": server.get("status"),
        }

        logger.info(
            "NHN instance status: name=%s status=%s",
            result["name"],
            result["status"],
        )

        return result

    async def stop_demo_instance(self):
        instance = await self.get_instance()
        if instance["name"] != "server-iot" or instance["status"] != "ACTIVE":
            return False

        await self._request(
            "POST",
            f"/v2.1/servers/{settings.NHN_INSTANCE_ID}/action",
            json_body={"os-stop": None},
        )
        return True

    async def start_instance(self):
        instance = await self.get_instance()
        status = instance["status"]

        if status == "ACTIVE":
            logger.info("Instance is already ACTIVE. Start skipped.")
            return {
                **instance,
                "action": "skipped",
                "reason": "already_active",
            }

        if status != "SHUTOFF":
            logger.warning(
                "Instance cannot be started in current state: %s",
                status,
            )
            return {
                **instance,
                "action": "not_started",
                "reason": f"unsupported_state:{status}",
            }

        response = await self._request(
            "POST",
            f"/v2.1/servers/{settings.NHN_INSTANCE_ID}/action",
            json_body={"os-start": None},
        )

        logger.warning(
            "NHN instance start request accepted: instance_id=%s",
            settings.NHN_INSTANCE_ID,
        )

        # The start API has no response body.
        # Verify the actual instance state by polling.
        timeout_seconds = 120
        interval_seconds = 5
        elapsed = 0

        while elapsed < timeout_seconds:
            await asyncio.sleep(interval_seconds)
            elapsed += interval_seconds

            current = await self.get_instance()
            current_status = current["status"]

            logger.info(
                "Waiting for instance startup: status=%s elapsed=%ss",
                current_status,
                elapsed,
            )

            if current_status == "ACTIVE":
                logger.warning(
                    "Instance recovery successful: instance_id=%s",
                    settings.NHN_INSTANCE_ID,
                )
                return {
                    **current,
                    "action": "started",
                    "reason": "instance_active",
                    "elapsed_seconds": elapsed,
                    "http_status": response.status_code,
                }

            if current_status == "ERROR":
                raise RuntimeError(
                    "Instance entered ERROR state during startup"
                )

        raise TimeoutError(
            f"Instance did not reach ACTIVE within {timeout_seconds} seconds"
        )


nhn_client = NHNCloudClient()
