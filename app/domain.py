from enum import StrEnum
from typing import Any

class RunState(StrEnum):
    DISPATCH_PENDING = "dispatch_pending"
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"

TRANSITIONS = {
    RunState.DISPATCH_PENDING: {RunState.QUEUED, RunState.RUNNING, RunState.FAILED, RunState.CANCELLED},
    RunState.QUEUED: {RunState.RUNNING, RunState.FAILED, RunState.CANCELLED},
    RunState.RUNNING: {RunState.SUCCEEDED, RunState.FAILED, RunState.CANCELLED},
    RunState.SUCCEEDED: set(),
    RunState.FAILED: set(),
    RunState.CANCELLED: set(),
}

def validate_transition(current: str, requested: str) -> RunState:
    try:
        current_state = RunState(current)
        requested_state = RunState(requested)
    except ValueError as exc:
        raise ValueError("Unknown lifecycle state") from exc
    if requested_state not in TRANSITIONS[current_state]:
        raise ValueError(f"Illegal lifecycle transition: {current_state} -> {requested_state}")
    return requested_state

def validate_spec(spec: dict[str, Any], max_bytes: int) -> dict[str, Any]:
    import json
    if not isinstance(spec, dict) or not spec:
        raise ValueError("spec must be a non-empty JSON object")
    encoded = json.dumps(spec, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(encoded) > max_bytes:
        raise ValueError(f"spec exceeds configured limit of {max_bytes} bytes")
    return spec
