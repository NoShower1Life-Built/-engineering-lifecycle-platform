import base64
import hashlib
import hmac
import json
import time
from typing import Any

import httpx

from app.config import get_settings
from app.security import NexusPrincipal


class TinyDUnavailable(RuntimeError):
    pass


class TinyDResponseError(RuntimeError):
    def __init__(self, status_code: int, detail: Any) -> None:
        super().__init__(str(detail))
        self.status_code = status_code
        self.detail = detail


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def build_service_token(principal: NexusPrincipal, *, now: int | None = None) -> str:
    """Mint the short-lived nexus-service JWT accepted by TinyD's production auth."""
    settings = get_settings()
    issued_at = int(time.time()) if now is None else now
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = {
        "iss": "nexus-service",
        "sub": "nexus-service",
        "aud": "tinyd-api",
        "tenant_id": principal.tenant_id,
        "delegated_sub": principal.subject,
        "iat": issued_at,
        "nbf": issued_at - 1,
        "exp": issued_at + 240,
        "scope": "events:read executions:read executions:write",
    }
    payload = _b64url(json.dumps(claims, separators=(",", ":"), allow_nan=False).encode())
    signing_input = f"{header}.{payload}"
    signature = hmac.new(
        settings.tinyd_nexus_service_secret.get_secret_value().encode("utf-8"),
        signing_input.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{signing_input}.{_b64url(signature)}"


class TinyDClient:
    def __init__(self, base_url: str, timeout: float = 10.0) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(timeout),
            headers={"Accept": "application/json"},
        )

    async def _request(
        self,
        method: str,
        path: str,
        principal: NexusPrincipal | None = None,
        *,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        headers = {}
        if principal is not None:
            headers["Authorization"] = f"Bearer {build_service_token(principal)}"
        try:
            response = await self._client.request(method, path, json=json_body, headers=headers)
            if response.is_error:
                try:
                    body = response.json()
                    detail = body.get("detail", body) if isinstance(body, dict) else body
                except ValueError:
                    detail = response.text[:1000]
                raise TinyDResponseError(response.status_code, detail)
            if not response.content:
                return {}
            result = response.json()
            if not isinstance(result, dict):
                raise TinyDUnavailable("TinyD returned a non-object JSON response")
            return result
        except TinyDResponseError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise TinyDUnavailable("TinyD did not return a valid response") from exc

    async def health(self) -> dict[str, Any]:
        return await self._request("GET", "/health")

    async def submit_execution(
        self, principal: NexusPrincipal, workflow: str, payload: dict[str, Any], idempotency_key: str
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/v1/executions",
            principal,
            json_body={"workflow": workflow, "payload": payload, "idempotency_key": idempotency_key},
        )

    async def submit_plan(
        self, principal: NexusPrincipal, run_id: str, name: str, tasks: list[dict[str, Any]]
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/v1/execution-plans",
            principal,
            json_body={"run_id": run_id, "name": name, "tasks": tasks},
        )

    async def replay(self, principal: NexusPrincipal, run_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/v1/execution-plans/{run_id}/replay", principal)

    async def get_task(self, principal: NexusPrincipal, run_id: str, task_id: str) -> dict[str, Any]:
        return await self._request(
            "GET", f"/v1/execution-plans/{run_id}/tasks/{task_id}", principal
        )

    async def verify(self, principal: NexusPrincipal, run_id: str) -> dict[str, Any]:
        return await self._request(
            "POST", f"/v1/execution-plans/{run_id}/verify", principal, json_body={}
        )

    async def verification(self, principal: NexusPrincipal, run_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/v1/execution-plans/{run_id}/verification", principal)

    async def events(self, principal: NexusPrincipal) -> dict[str, Any]:
        return await self._request("GET", "/v1/events", principal)

    async def close(self) -> None:
        await self._client.aclose()
