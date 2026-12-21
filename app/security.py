import hmac
from dataclasses import dataclass

from fastapi import Header, HTTPException, status

from app.config import get_settings


@dataclass(frozen=True)
class NexusPrincipal:
    tenant_id: str
    subject: str


def require_nexus_identity(
    authorization: str | None = Header(default=None),
    x_tenant_id: str | None = Header(default=None),
    x_principal_subject: str | None = Header(default=None),
) -> NexusPrincipal:
    settings = get_settings()
    expected = f"Bearer {settings.nexus_internal_token.get_secret_value()}"
    if authorization is None or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unauthorized")
    tenant_id = x_tenant_id or ""
    if not tenant_id or tenant_id != tenant_id.strip() or len(tenant_id) > 128:
        raise HTTPException(status_code=400, detail="valid X-Tenant-ID is required")
    subject = x_principal_subject or settings.tinyd_delegated_subject
    if not subject or subject != subject.strip() or len(subject) > 256:
        raise HTTPException(status_code=400, detail="valid X-Principal-Subject is required")
    return NexusPrincipal(tenant_id=tenant_id, subject=subject)
