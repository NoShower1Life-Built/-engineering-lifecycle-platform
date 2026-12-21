"""End-to-end test against a real TinyD API, PostgreSQL journal, and TinyD worker."""

import os
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("TINYD_INTEGRATION") != "1",
    reason="requires the pinned TinyD API, PostgreSQL, and worker integration environment",
)


def test_submission_executes_through_tinyd_and_persists_canonical_evidence() -> None:
    tenant_id = os.environ["TINYD_INTEGRATION_TENANT_ID"]
    headers = {
        "Authorization": f"Bearer {os.environ['NEXUS_INTERNAL_TOKEN']}",
        "X-Tenant-ID": tenant_id,
        "X-Principal-Subject": "elp-ci-integration-user",
    }
    task_id = uuid4()
    request_body = {
        "workflow": "engineering-lifecycle-ci",
        "payload": {"source": "engineering-lifecycle-platform", "revision": "ci"},
        "idempotency_key": f"elp-ci-{uuid4()}",
        "tasks": [
            {
                "task_id": str(task_id),
                "dependencies": [],
                "input": {
                    "handler": "json.sha256",
                    "payload": {"value": {"repository": "elp", "gate": "ci"}},
                },
                "max_attempts": 2,
            }
        ],
    }

    with TestClient(app) as client:
        ready = client.get("/health/ready")
        assert ready.status_code == 200, ready.text

        first = client.post("/v1/executions", json=request_body, headers=headers)
        assert first.status_code == 202, first.text
        repeated = client.post("/v1/executions", json=request_body, headers=headers)
        assert repeated.status_code == 202, repeated.text
        assert first.json()["run_id"] == repeated.json()["run_id"]
        assert first.json()["event_id"] == repeated.json()["event_id"]
        run_id = first.json()["run_id"]

        task = None
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            response = client.get(
                f"/v1/executions/{run_id}/tasks/{task_id}", headers=headers
            )
            assert response.status_code == 200, response.text
            task = response.json()
            if task["status"] in {"succeeded", "failed", "cancelled"}:
                break
            time.sleep(0.2)
        assert task is not None and task["status"] == "succeeded", task

        replay = client.get(f"/v1/executions/{run_id}", headers=headers)
        assert replay.status_code == 200, replay.text
        assert replay.json()["projection"]["status"] == "succeeded"

        verification = client.post(f"/v1/executions/{run_id}/verify", headers=headers)
        assert verification.status_code == 200, verification.text
        assert verification.json()["evidence"]["valid"] is True

        evidence = client.get(f"/v1/executions/{run_id}/verification", headers=headers)
        assert evidence.status_code == 200, evidence.text
        assert evidence.json()["evidence"]["valid"] is True
