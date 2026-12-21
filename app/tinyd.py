from typing import Any
import httpx

class TinyDUnavailable(RuntimeError):
    pass

class TinyDClient:
    def __init__(self, base_url: str, token: str, timeout: float = 10.0) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(timeout),
            headers={"Authorization": f"Bearer {token}"},
        )

    async def submit_run(self, payload: dict[str, Any], idempotency_key: str) -> dict[str, Any]:
        try:
            response = await self._client.post(
                "/v1/runs", json=payload, headers={"Idempotency-Key": idempotency_key}
            )
            response.raise_for_status()
            result = response.json() if response.content else {}
            if not isinstance(result, dict):
                raise ValueError("TinyD response must be a JSON object")
            return result
        except (httpx.HTTPError, ValueError) as exc:
            raise TinyDUnavailable("TinyD did not confirm run submission") from exc

    async def close(self) -> None:
        await self._client.aclose()
