from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.domain import RunState, validate_transition


class Store:
    def __init__(self, database_url: str, min_size: int, max_size: int) -> None:
        self.pool = ConnectionPool(
            conninfo=database_url,
            min_size=min_size,
            max_size=max_size,
            kwargs={"row_factory": dict_row},
            open=False,
        )

    def open(self) -> None:
        self.pool.open(wait=True)

    def close(self) -> None:
        self.pool.close()

    def ready(self) -> bool:
        with self.pool.connection() as conn:
            conn.execute("SELECT 1")
        return True

    @contextmanager
    def tenant_transaction(self, tenant_id: UUID) -> Iterator[Any]:
        with self.pool.connection() as conn:
            with conn.transaction():
                conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
                yield conn

    def create_workflow(self, tenant_id: UUID, name: str, spec: dict[str, Any]) -> dict[str, Any]:
        with self.tenant_transaction(tenant_id) as conn:
            return conn.execute(
                """INSERT INTO workflows (tenant_id, name, spec)
                   VALUES (%s, %s, %s) RETURNING id, tenant_id, name, spec, created_at""",
                (tenant_id, name, Jsonb(spec)),
            ).fetchone()

    def create_or_get_run(
        self, tenant_id: UUID, workflow_id: UUID, idempotency_key: str, inputs: dict[str, Any]
    ) -> tuple[dict[str, Any], bool, dict[str, Any]]:
        with self.tenant_transaction(tenant_id) as conn:
            workflow = conn.execute(
                "SELECT id, spec FROM workflows WHERE id = %s", (workflow_id,)
            ).fetchone()
            if workflow is None:
                raise LookupError("workflow not found")
            row = conn.execute(
                """INSERT INTO runs (tenant_id, workflow_id, idempotency_key, state, inputs)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (tenant_id, idempotency_key) DO NOTHING
                   RETURNING id, tenant_id, workflow_id, idempotency_key, state, inputs, created_at""",
                (tenant_id, workflow_id, idempotency_key, RunState.DISPATCH_PENDING.value, Jsonb(inputs)),
            ).fetchone()
            created = row is not None
            if row is None:
                row = conn.execute(
                    """SELECT id, tenant_id, workflow_id, idempotency_key, state, inputs, created_at
                       FROM runs WHERE idempotency_key = %s""",
                    (idempotency_key,),
                ).fetchone()
                if row is None or row["workflow_id"] != workflow_id or row["inputs"] != inputs:
                    raise ValueError("idempotency key was already used with different run data")
            if created:
                conn.execute(
                    """INSERT INTO run_events (tenant_id, run_id, source_event_id, event_type, payload)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (tenant_id, row["id"], f"request:{row['id']}", "run.requested",
                     Jsonb({"inputs": inputs})),
                )
            return row, created, workflow["spec"]

    def get_run(self, tenant_id: UUID, run_id: UUID) -> dict[str, Any] | None:
        with self.tenant_transaction(tenant_id) as conn:
            return conn.execute(
                """SELECT id, tenant_id, workflow_id, state, inputs, result, error, created_at, updated_at
                   FROM runs WHERE id = %s""",
                (run_id,),
            ).fetchone()

    def append_tinyd_event(self, tenant_id: UUID, event: dict[str, Any]) -> bool:
        with self.tenant_transaction(tenant_id) as conn:
            run = conn.execute(
                "SELECT id, state FROM runs WHERE id = %s FOR UPDATE", (event["run_id"],)
            ).fetchone()
            if run is None:
                raise LookupError("run not found")
            inserted = conn.execute(
                """INSERT INTO run_events (tenant_id, run_id, source_event_id, event_type, payload)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (tenant_id, source_event_id) DO NOTHING RETURNING id""",
                (tenant_id, event["run_id"], event["event_id"], "tinyd.state_changed", Jsonb(event)),
            ).fetchone()
            if inserted is None:
                existing = conn.execute(
                    """SELECT run_id, event_type, payload FROM run_events
                       WHERE tenant_id = %s AND source_event_id = %s""",
                    (tenant_id, event["event_id"]),
                ).fetchone()
                if (
                    existing is None
                    or str(existing["run_id"]) != str(event["run_id"])
                    or existing["event_type"] != "tinyd.state_changed"
                    or existing["payload"] != event
                ):
                    raise ValueError("TinyD event ID was reused with different event data")
                return False
            new_state = validate_transition(run["state"], event["state"])
            conn.execute(
                """UPDATE runs SET state = %s, result = %s, error = %s, updated_at = now()
                   WHERE id = %s""",
                (
                    new_state.value,
                    Jsonb(event["payload"]["result"]) if "result" in event["payload"] else None,
                    Jsonb(event["payload"]["error"]) if "error" in event["payload"] else None,
                    event["run_id"],
                ),
            )
            return True
