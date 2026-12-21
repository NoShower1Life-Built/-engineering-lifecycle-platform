from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExecutionTask(StrictModel):
    task_id: UUID
    dependencies: list[UUID] = Field(default_factory=list, max_length=500)
    input: dict[str, Any]
    max_attempts: int = Field(default=1, ge=1, le=32)


class ExecutionSubmission(StrictModel):
    workflow: str = Field(min_length=1, max_length=120)
    payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str = Field(min_length=8, max_length=200)
    tasks: list[ExecutionTask] = Field(min_length=1, max_length=500)

    @field_validator("workflow", "idempotency_key")
    @classmethod
    def reject_surrounding_whitespace(cls, value: str) -> str:
        if value != value.strip():
            raise ValueError("value must not contain surrounding whitespace")
        return value

    @model_validator(mode="after")
    def validate_task_inputs(self) -> "ExecutionSubmission":
        for task in self.tasks:
            handler = task.input.get("handler")
            payload = task.input.get("payload", {})
            if not isinstance(handler, str) or not handler or len(handler) > 120:
                raise ValueError("each task input must name a registered TinyD handler")
            if not isinstance(payload, dict):
                raise ValueError("each task handler payload must be a JSON object")
        return self
