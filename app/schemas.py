from typing import Any
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

class WorkflowCreate(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    spec: dict[str, Any]

class RunCreate(StrictModel):
    idempotency_key: str = Field(min_length=8, max_length=200)
    inputs: dict[str, Any] = Field(default_factory=dict)

class TinyDEvent(StrictModel):
    event_id: str = Field(min_length=1, max_length=200)
    tenant_id: UUID
    run_id: UUID
    state: str
    occurred_at: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("state")
    @classmethod
    def valid_state(cls, value: str) -> str:
        allowed = {"queued", "running", "succeeded", "failed", "cancelled"}
        if value not in allowed:
            raise ValueError("unsupported run state")
        return value
