# Engineering Lifecycle Platform v4.1

A tenant-scoped lifecycle control plane. It stores workflow definitions and a durable run/event projection in PostgreSQL, delegates execution to TinyD, accepts authenticated TinyD lifecycle events, and exposes a small HTTP API for Nexus AI to call. It intentionally does not implement an execution worker, scheduler, independent ledger, tenant identity provider, or HotBlock runtime.

## Ownership boundaries

- **TinyD:** deterministic execution and run orchestration.
- **PostgreSQL:** authoritative lifecycle metadata, tenant-scoped run projection, and append-only event history.
- **Nexus AI:** user authentication, tenant authorization, and trusted identity forwarding.
- **HotBlock:** operational projection/interface; it does not schedule or execute work.

The API trusts `X-Tenant-ID` only when the caller also presents the private `NEXUS_INTERNAL_TOKEN`. Do not expose this service directly to untrusted clients. The API does not authenticate end users or decide tenant membership.

## Runtime requirements

- Docker Engine and Docker Compose v2
- A reachable TinyD API implementing `POST /v1/runs` with `Idempotency-Key`
- A TinyD event callback configured to call `POST /v1/webhooks/tinyd/events`
- Internal secrets supplied through environment variables

## Start

```sh
cp .env.example .env
# Replace every example secret and set TINYD_BASE_URL/TINYD_TOKEN.
docker compose up --build
```

Use URL-safe hexadecimal secrets for the database passwords because Compose embeds them in PostgreSQL connection URLs. Generate them with `openssl rand -hex 32`. Compose starts PostgreSQL, applies versioned migrations with the administrative database URL, then starts the API using the restricted `elp_runtime` role. The database volume is persistent. For an existing volume, changing `ELP_RUNTIME_PASSWORD` in `.env` does not rotate the database role password; rotate it explicitly with an administrative SQL session and update the application secret together.

API documentation is available at `http://localhost:8080/docs` when the service is running. Liveness is `/health/live`; readiness checks PostgreSQL at `/health/ready`.

## API contract

Every Nexus AI request requires:

```http
Authorization: Bearer <NEXUS_INTERNAL_TOKEN>
X-Tenant-ID: <tenant UUID>
```

- `POST /v1/workflows` — persist a workflow name and JSON specification.
- `POST /v1/workflows/{workflow_id}/runs` — create or recover an idempotent run request and submit it to TinyD.
- `GET /v1/runs/{run_id}` — retrieve the tenant-scoped run projection.
- `POST /v1/webhooks/tinyd/events` — accept an authenticated TinyD state event.

TinyD submission failures return `503` and the run ID. Retry with the same idempotency key and identical workflow/input data. The platform does not claim that a timed-out submission failed: TinyD may have accepted it, so the idempotency key is mandatory for safe retry.

TinyD webhook events use a distinct bearer secret and this JSON shape:

```json
{
  "event_id": "tinyd-event-unique-id",
  "tenant_id": "00000000-0000-0000-0000-000000000001",
  "run_id": "00000000-0000-0000-0000-000000000002",
  "state": "running",
  "occurred_at": "2026-12-21T12:00:00Z",
  "payload": {}
}
```

Supported state progression is `dispatch_pending → queued → running → succeeded|failed|cancelled`. Terminal states cannot transition. Duplicate source event IDs are idempotently ignored; reusing an event ID with different event data is rejected.

## Tenant isolation

The migration enables and forces PostgreSQL row-level security on `workflows`, `runs`, and `run_events`. Every store transaction sets `app.tenant_id` transaction-locally. The runtime role is created as `NOSUPERUSER`, `NOBYPASSRLS`, and is not the table owner. The migration role and runtime role are separate. Never run the API with the migration/admin database credentials.

## Development and verification

```sh
python -m pip install -e ".[dev]"
ruff check .
pytest -q
```

PostgreSQL integration tests run only when `TEST_DATABASE_URL` is set and use a real PostgreSQL database. CI provisions PostgreSQL, creates the restricted runtime role, applies migrations, and runs the isolation/privilege test using that role.

## Scope and qualification limits

- This increment implements the API and persistence core. It does not include the previously discussed Nx/Next.js dashboard, Kubernetes, Terraform, service mesh, or gVisor deployment.
- No worker or polling scheduler is included. TinyD remains the only execution authority.
- The webhook bearer secret is a shared service credential. Deploy behind private networking and rotate it; per-event signatures and key rotation remain follow-on hardening.
- The initial schema migration is forward-only. Schema changes require a new numbered migration; do not edit an already-applied migration.
- No production deployment, external TinyD contract compatibility, or observed PostgreSQL/RLS CI result is claimed until the workflow runs and passes against the real target contracts.
