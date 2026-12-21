import json
from collections import deque
from uuid import NAMESPACE_URL, UUID, uuid5

from app.schemas import ExecutionSubmission


def deterministic_run_id(tenant_id: str, idempotency_key: str) -> UUID:
    """Derive a stable TinyD run UUID from the authenticated tenant and request key."""
    return uuid5(NAMESPACE_URL, f"elp:tinyd-run:{tenant_id}:{idempotency_key}")


def validate_submission_size(submission: ExecutionSubmission, max_bytes: int) -> None:
    encoded = json.dumps(
        submission.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    if len(encoded) > max_bytes:
        raise ValueError(f"execution request exceeds configured limit of {max_bytes} bytes")


def validate_task_graph(submission: ExecutionSubmission) -> None:
    task_ids = [task.task_id for task in submission.tasks]
    task_set = set(task_ids)
    if len(task_ids) != len(task_set):
        raise ValueError("task IDs must be unique within an execution")
    indegree = {task_id: 0 for task_id in task_ids}
    dependents = {task_id: [] for task_id in task_ids}
    for task in submission.tasks:
        if task.task_id in task.dependencies:
            raise ValueError("a task cannot depend on itself")
        if len(task.dependencies) != len(set(task.dependencies)):
            raise ValueError("task dependencies must be unique")
        unknown = set(task.dependencies) - task_set
        if unknown:
            raise ValueError("task dependencies must reference tasks in this execution")
        indegree[task.task_id] = len(task.dependencies)
        for dependency in task.dependencies:
            dependents[dependency].append(task.task_id)
    ready = deque(task_id for task_id, degree in indegree.items() if degree == 0)
    visited = 0
    while ready:
        current = ready.popleft()
        visited += 1
        for dependent in dependents[current]:
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                ready.append(dependent)
    if visited != len(task_ids):
        raise ValueError("task dependencies must form an acyclic graph")
