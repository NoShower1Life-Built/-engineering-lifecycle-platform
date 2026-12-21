from contextlib import asynccontextmanager
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.domain import deterministic_run_id, validate_submission_size, validate_task_graph
from app.schemas import ExecutionSubmission
from app.security import NexusPrincipal, require_nexus_identity
from app.tinyd import TinyDClient, TinyDResponseError, TinyDUnavailable


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    client = TinyDClient(settings.tinyd_base_url, settings.tinyd_timeout_seconds)
    app.state.tinyd = client
    try:
        yield
    finally:
        await client.close()


app = FastAPI(
    title="Engineering Lifecycle Platform",
    version="4.1.0",
    description="Nexus-authenticated engineering lifecycle gateway delegating canonical execution to TinyD.",
    lifespan=lifespan,
)
Principal = Annotated[NexusPrincipal, Depends(require_nexus_identity)]


def _raise_tinyd_error(exc: TinyDResponseError) -> None:
    code = exc.status_code if exc.status_code < 500 else 502
    raise HTTPException(status_code=code, detail=exc.detail) from exc


@app.get("/health/live", include_in_schema=False)
def live() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/health/ready", include_in_schema=False)
async def ready(request: Request) -> JSONResponse:
    try:
        health = await request.app.state.tinyd.health()
    except (TinyDUnavailable, TinyDResponseError):
        return JSONResponse(status_code=503, content={"status": "not_ready", "dependency": "tinyd"})
    if health.get("status") != "ok" or health.get("persistence") != "postgres":
        return JSONResponse(status_code=503, content={"status": "not_ready", "dependency": "tinyd"})
    return JSONResponse(content={"status": "ready", "execution_authority": "tinyd"})


@app.post("/v1/executions", status_code=status.HTTP_202_ACCEPTED)
async def submit_execution(
    body: ExecutionSubmission,
    request: Request,
    principal: Principal,
) -> dict[str, Any]:
    try:
        validate_task_graph(body)
        validate_submission_size(body, get_settings().max_request_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    run_id = deterministic_run_id(principal.tenant_id, body.idempotency_key)
    payload = {"request_payload": body.payload}
    try:
        journal_receipt = await request.app.state.tinyd.submit_execution(
            principal, body.workflow, payload, body.idempotency_key
        )
    except TinyDResponseError as exc:
        _raise_tinyd_error(exc)
    except TinyDUnavailable as exc:
        raise HTTPException(status_code=503, detail="TinyD is unavailable") from exc

    try:
        plan_receipt = await request.app.state.tinyd.submit_plan(
            principal,
            str(run_id),
            body.workflow,
            [task.model_dump(mode="json") for task in body.tasks],
        )
    except TinyDResponseError as exc:
        raise HTTPException(
            status_code=exc.status_code if exc.status_code < 500 else 502,
            detail={
                "message": "TinyD journaled the execution request but did not accept the task plan",
                "run_id": str(run_id),
                "event_id": journal_receipt.get("event_id"),
                "retry_with_same_idempotency_key": True,
                "tinyd_detail": exc.detail,
            },
        ) from exc
    except TinyDUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "TinyD plan submission was not confirmed; retry with the same idempotency key",
                "run_id": str(run_id),
                "event_id": journal_receipt.get("event_id"),
            },
            headers={"Retry-After": "2"},
        ) from exc

    if journal_receipt.get("persistence") != "canonical_journal":
        raise HTTPException(status_code=503, detail="TinyD did not confirm canonical PostgreSQL journal persistence")
    if plan_receipt.get("persistence") != "postgres_task_store":
        raise HTTPException(status_code=503, detail="TinyD did not confirm PostgreSQL task-store persistence")
    return {
        "status": "accepted",
        "tenant_id": principal.tenant_id,
        "run_id": str(run_id),
        "event_id": journal_receipt.get("event_id"),
        "idempotent": journal_receipt.get("idempotent", False),
        "task_count": plan_receipt.get("task_count"),
        "task_order": plan_receipt.get("task_order", []),
        "persistence": "tinyd_canonical_journal_and_postgres_task_store",
    }


@app.get("/v1/executions/{run_id}")
async def get_execution(run_id: UUID, request: Request, principal: Principal) -> dict[str, Any]:
    try:
        return await request.app.state.tinyd.replay(principal, str(run_id))
    except TinyDResponseError as exc:
        _raise_tinyd_error(exc)
    except TinyDUnavailable as exc:
        raise HTTPException(status_code=503, detail="TinyD is unavailable") from exc


@app.get("/v1/executions/{run_id}/tasks/{task_id}")
async def get_execution_task(
    run_id: UUID, task_id: UUID, request: Request, principal: Principal
) -> dict[str, Any]:
    try:
        return await request.app.state.tinyd.get_task(principal, str(run_id), str(task_id))
    except TinyDResponseError as exc:
        _raise_tinyd_error(exc)
    except TinyDUnavailable as exc:
        raise HTTPException(status_code=503, detail="TinyD is unavailable") from exc


@app.post("/v1/executions/{run_id}/verify")
async def verify_execution(run_id: UUID, request: Request, principal: Principal) -> dict[str, Any]:
    try:
        return await request.app.state.tinyd.verify(principal, str(run_id))
    except TinyDResponseError as exc:
        _raise_tinyd_error(exc)
    except TinyDUnavailable as exc:
        raise HTTPException(status_code=503, detail="TinyD is unavailable") from exc


@app.get("/v1/executions/{run_id}/verification")
async def get_execution_verification(
    run_id: UUID, request: Request, principal: Principal
) -> dict[str, Any]:
    try:
        return await request.app.state.tinyd.verification(principal, str(run_id))
    except TinyDResponseError as exc:
        _raise_tinyd_error(exc)
    except TinyDUnavailable as exc:
        raise HTTPException(status_code=503, detail="TinyD is unavailable") from exc


@app.get("/v1/events")
async def get_events(request: Request, principal: Principal) -> dict[str, Any]:
    try:
        return await request.app.state.tinyd.events(principal)
    except TinyDResponseError as exc:
        _raise_tinyd_error(exc)
    except TinyDUnavailable as exc:
        raise HTTPException(status_code=503, detail="TinyD is unavailable") from exc


@app.exception_handler(Exception)
async def unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": "internal server error"})
