from contextlib import asynccontextmanager
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.domain import validate_spec
from app.schemas import RunCreate, TinyDEvent, WorkflowCreate
from app.security import require_nexus_identity, require_tinyd_webhook
from app.store import Store
from app.tinyd import TinyDClient, TinyDUnavailable


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    store = Store(
        settings.database_url,
        settings.database_pool_min_size,
        settings.database_pool_max_size,
    )
    store.open()
    client = TinyDClient(
        settings.tinyd_base_url,
        settings.tinyd_token.get_secret_value(),
        settings.tinyd_timeout_seconds,
    )
    app.state.store = store
    app.state.tinyd = client
    try:
        yield
    finally:
        await client.close()
        store.close()


app = FastAPI(
    title="Engineering Lifecycle Platform",
    version="4.1.0",
    description="Tenant-scoped lifecycle control plane; execution is delegated to TinyD.",
    lifespan=lifespan,
)
Tenant = Annotated[UUID, Depends(require_nexus_identity)]


@app.get("/health/live", include_in_schema=False)
def live() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/health/ready", include_in_schema=False)
def ready(request: Request) -> JSONResponse:
    try:
        request.app.state.store.ready()
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not_ready"})
    return JSONResponse(content={"status": "ready"})


@app.post("/v1/workflows", status_code=status.HTTP_201_CREATED)
def create_workflow(body: WorkflowCreate, request: Request, tenant: Tenant) -> dict[str, Any]:
    try:
        spec = validate_spec(body.spec, get_settings().max_spec_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return request.app.state.store.create_workflow(tenant, body.name, spec)


@app.post("/v1/workflows/{workflow_id}/runs", status_code=status.HTTP_202_ACCEPTED)
async def create_run(
    workflow_id: UUID,
    body: RunCreate,
    request: Request,
    tenant: Tenant,
) -> dict[str, Any]:
    try:
        validate_spec(body.inputs or {"_": None}, get_settings().max_spec_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        run, created, workflow_spec = await run_in_threadpool(
            request.app.state.store.create_or_get_run,
            tenant,
            workflow_id,
            body.idempotency_key,
            body.inputs,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="workflow not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    payload = {
        "run_id": str(run["id"]),
        "tenant_id": str(tenant),
        "workflow_id": str(workflow_id),
        "spec": workflow_spec,
        "inputs": body.inputs,
        "idempotency_key": body.idempotency_key,
    }
    try:
        receipt = await request.app.state.tinyd.submit_run(payload, body.idempotency_key)
    except TinyDUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "TinyD submission was not confirmed; retry with the same idempotency key",
                "run_id": str(run["id"]),
            },
            headers={"Retry-After": "2"},
        ) from exc
    return {"run": run, "created": created, "tinyd_receipt": receipt}


@app.get("/v1/runs/{run_id}")
def get_run(run_id: UUID, request: Request, tenant: Tenant) -> dict[str, Any]:
    run = request.app.state.store.get_run(tenant, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    return run


@app.post("/v1/webhooks/tinyd/events", status_code=status.HTTP_202_ACCEPTED)
def receive_tinyd_event(
    body: TinyDEvent,
    request: Request,
    _authorized: Annotated[None, Depends(require_tinyd_webhook)],
) -> Response:
    try:
        inserted = request.app.state.store.append_tinyd_event(
            body.tenant_id,
            {
                "event_id": body.event_id,
                "run_id": str(body.run_id),
                "state": body.state,
                "occurred_at": body.occurred_at,
                "payload": body.payload,
            },
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="run not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return JSONResponse(status_code=202, content={"accepted": True, "duplicate": not inserted})


@app.exception_handler(Exception)
async def unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": "internal server error"})
