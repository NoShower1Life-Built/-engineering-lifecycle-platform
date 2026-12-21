import hmac
from uuid import UUID
from fastapi import Header, HTTPException, Request, status
from app.config import get_settings

def require_nexus_identity(
    request: Request,
    authorization: str | None = Header(default=None),
    x_tenant_id: str | None = Header(default=None),
) -> UUID:
    settings = get_settings()
    expected = f"Bearer {settings.nexus_internal_token.get_secret_value()}"
    if authorization is None or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unauthorized")
    try:
        tenant_id = UUID(x_tenant_id or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="valid X-Tenant-ID is required") from exc
    request.state.tenant_id = tenant_id
    return tenant_id

def require_tinyd_webhook(authorization: str | None = Header(default=None)) -> None:
    settings = get_settings()
    expected = f"Bearer {settings.webhook_secret.get_secret_value()}"
    if authorization is None or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unauthorized")
