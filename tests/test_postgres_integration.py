"""Real PostgreSQL integration tests; never replaced with an in-memory database."""

import os
from uuid import uuid4

import pytest

DATABASE_URL = os.getenv("TEST_DATABASE_URL")
try:
    import psycopg
except ImportError:  # The local unit-test environment may omit the database driver.
    psycopg = None
pytestmark = pytest.mark.skipif(
    not DATABASE_URL or psycopg is None, reason="PostgreSQL integration dependencies are unavailable"
)


def test_runtime_role_enforces_tenant_isolation_and_restricted_privileges() -> None:
    tenant_a, tenant_b = uuid4(), uuid4()
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_a),))
            role = conn.execute(
                "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
            ).fetchone()
            assert role == (False, False)
            workflow_id = conn.execute(
                """INSERT INTO workflows (tenant_id, name, spec)
                   VALUES (%s, %s, %s::jsonb) RETURNING id""",
                (tenant_a, "tenant-a-workflow", '{"steps":[]}'),
            ).fetchone()[0]
            run_id = conn.execute(
                """INSERT INTO runs (tenant_id, workflow_id, idempotency_key, state)
                   VALUES (%s, %s, %s, 'dispatch_pending') RETURNING id""",
                (tenant_a, workflow_id, f"integration-{uuid4()}"),
            ).fetchone()[0]
            conn.execute(
                """INSERT INTO run_events (tenant_id, run_id, source_event_id, event_type, payload)
                   VALUES (%s, %s, %s, 'test.created', '{}'::jsonb)""",
                (tenant_a, run_id, f"integration-event-{uuid4()}"),
            )
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_b),))
            assert conn.execute("SELECT id FROM workflows").fetchall() == []
            assert conn.execute("SELECT id FROM runs").fetchall() == []
            assert conn.execute("SELECT id FROM run_events").fetchall() == []
    with psycopg.connect(DATABASE_URL) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_a),))
                conn.execute("UPDATE run_events SET event_type = 'tampered'")
