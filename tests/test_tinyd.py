import base64
import hashlib
import hmac
import json

from app.config import get_settings
from app.security import NexusPrincipal
from app.tinyd import build_service_token


def decode_part(value: str) -> dict:
    padded = value + "=" * (-len(value) % 4)
    return json.loads(base64.urlsafe_b64decode(padded))


def test_service_token_matches_tinyd_nexus_service_contract(monkeypatch) -> None:
    monkeypatch.setenv("NEXUS_INTERNAL_TOKEN", "nexus-internal-secret-at-least-32-bytes")
    monkeypatch.setenv("TINYD_NEXUS_SERVICE_SECRET", "tinyd-nexus-service-secret-at-least-32-bytes")
    monkeypatch.setenv("TINYD_BASE_URL", "http://127.0.0.1:8000")
    get_settings.cache_clear()
    try:
        principal = NexusPrincipal(tenant_id="tenant-123", subject="nexus-user-456")
        token = build_service_token(principal, now=1_800_000_000)
        encoded_header, encoded_claims, encoded_signature = token.split(".")
        header = decode_part(encoded_header)
        claims = decode_part(encoded_claims)
        signing_input = f"{encoded_header}.{encoded_claims}".encode("ascii")
        expected = hmac.new(
            b"tinyd-nexus-service-secret-at-least-32-bytes", signing_input, hashlib.sha256
        ).digest()
        actual = base64.urlsafe_b64decode(encoded_signature + "=" * (-len(encoded_signature) % 4))
        assert hmac.compare_digest(actual, expected)
        assert header == {"alg": "HS256", "typ": "JWT"}
        assert claims["iss"] == claims["sub"] == "nexus-service"
        assert claims["aud"] == "tinyd-api"
        assert claims["tenant_id"] == "tenant-123"
        assert claims["delegated_sub"] == "nexus-user-456"
        assert claims["exp"] - claims["iat"] == 240
        assert set(claims["scope"].split()) == {
            "events:read", "executions:read", "executions:write"
        }
    finally:
        get_settings.cache_clear()
