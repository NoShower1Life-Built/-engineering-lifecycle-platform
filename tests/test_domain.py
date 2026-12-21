from uuid import UUID, uuid4

import pytest

from app.domain import deterministic_run_id, validate_task_graph
from app.schemas import ExecutionSubmission


def test_run_identity_is_stable_and_tenant_scoped() -> None:
    first = deterministic_run_id("tenant-a", "request-123456")
    repeated = deterministic_run_id("tenant-a", "request-123456")
    other_tenant = deterministic_run_id("tenant-b", "request-123456")
    other_key = deterministic_run_id("tenant-a", "request-654321")
    assert first == repeated
    assert first != other_tenant
    assert first != other_key
    assert isinstance(first, UUID)


def make_submission(tasks: list[dict]) -> ExecutionSubmission:
    return ExecutionSubmission(
        workflow="unit-test",
        payload={"source": "test"},
        idempotency_key="unit-test-key-123",
        tasks=tasks,
    )


def test_valid_dag_is_accepted() -> None:
    first, second = uuid4(), uuid4()
    submission = make_submission([
        {"task_id": first, "input": {"handler": "json.sha256", "payload": {"value": 1}}},
        {
            "task_id": second,
            "dependencies": [first],
            "input": {"handler": "json.canonicalize", "payload": {"value": 2}},
        },
    ])
    validate_task_graph(submission)


def test_cycle_is_rejected_before_tinyd_submission() -> None:
    first, second = uuid4(), uuid4()
    submission = make_submission([
        {"task_id": first, "dependencies": [second], "input": {"handler": "json.sha256", "payload": {}}},
        {"task_id": second, "dependencies": [first], "input": {"handler": "json.sha256", "payload": {}}},
    ])
    with pytest.raises(ValueError, match="acyclic"):
        validate_task_graph(submission)


def test_unknown_dependency_is_rejected() -> None:
    task_id, missing = uuid4(), uuid4()
    submission = make_submission([
        {"task_id": task_id, "dependencies": [missing], "input": {"handler": "json.sha256", "payload": {}}},
    ])
    with pytest.raises(ValueError, match="reference tasks"):
        validate_task_graph(submission)


def test_task_without_registered_handler_name_is_rejected() -> None:
    with pytest.raises(ValueError, match="registered TinyD handler"):
        make_submission([{"task_id": uuid4(), "input": {"payload": {}}}])
