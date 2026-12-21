# Engineering Lifecycle Platform v4.1

A thin, tenant-aware engineering lifecycle gateway between Nexus AI and TinyD. It accepts a trusted Nexus principal, mints the short-lived `nexus-service` JWT required by TinyD, writes execution intent to TinyD's canonical journal, and submits a validated task DAG to TinyD's PostgreSQL task store. Reads, replay, and verification are delegated back to TinyD.

This service deliberately owns **no execution scheduler, worker, run ledger, task store, event journal, or second PostgreSQL database**. TinyD remains the only execution authority and canonical event/task persistence owner.

## Authority boundaries

- **Nexus AI:** user authentication, tenant authorization, and trusted principal forwarding.
- **Engineering Lifecycle Platform:** validates the incoming request, derives a stable run ID from tenant plus idempotency key, and delegates through TinyD's supported service-token contract.
- **TinyD:** canonical event journal, execution plans, task state, workers, replay, and verification.
- **PostgreSQL:** the authoritative persistence used by TinyD.
- **HotBlock:** an operational projection/interface; it does not schedule or execute work.

The gateway trusts `X-Tenant-ID` and `X-Principal-Subject` only when the caller also presents the private `NEXUS_INTERNAL_TOKEN`. It does not authenticate end users or decide tenant membership. Do not expose this service directly to untrusted clients.

## TinyD compatibility contract

The gateway uses the actual TinyD API contract:

- `POST /v1/executions` to append an idempotent workflow request to the canonical journal.
- `POST /v1/execution-plans` to persist the task DAG in the canonical task store.
- `GET /v1/execution-plans/{run_id}/replay` for the current projection.
- `GET /v1/execution-plans/{run_id}/tasks/{task_id}` for task state.
- `POST /v1/execution-plans/{run_id}/verify` and `GET /v1/execution-plans/{run_id}/verification` for verification evidence.
- `GET /v1/events` for tenant-scoped journal events.

The gateway signs a short-lived HS256 service JWT with `TINYD_NEXUS_SERVICE_SECRET`: issuer and subject `nexus-service`, audience `tinyd-api`, verified tenant ID, delegated subject, and the `events:read`, `executions:read`, and `executions:write` scopes. The service secret must match TinyD's `TINYD_NEXUS_SERVICE_SECRET` and remain distinct from both the Nexus-to-gateway token and TinyD's user-auth signing secret.

## Start

Requirements: Docker Engine, Docker Compose v2, and a reachable TinyD API running with `TINYD_ENV=production`, PostgreSQL persistence, tenant RLS qualification, and a configured `TINYD_NEXUS_SERVICE_SECRET`.

```sh
cp .env.example .env
# Set distinct random secrets and the reachable TinyD API URL.
docker compose up --build
```

For local Docker Desktop, `host.docker.internal` normally resolves to the host. On Linux, connect the API container to the Docker network containing TinyD and set `TINYD_BASE_URL` to the TinyD service name. This Compose file starts only the gateway; it does not create another database or TinyD worker.

## Gateway API

Nexus AI must send:

```http
Authorization: Bearer <NEXUS_INTERNAL_TOKEN>
X-Tenant-ID: <logical tenant ID>
X-Principal-Subject: <verified principal subject>
```

- `POST /v1/executions` — submit a workflow request and task DAG. Requires `workflow`, `idempotency_key`, `tasks`, and optional `payload`.
- `GET /v1/executions/{run_id}` — retrieve TinyD's replay projection.
- `GET /v1/executions/{run_id}/tasks/{task_id}` — retrieve task state.
- `POST /v1/executions/{run_id}/verify` — create/retrieve verification evidence.
- `GET /v1/executions/{run_id}/verification` — retrieve persisted evidence.
- `GET /v1/events` — retrieve tenant-scoped canonical journal events.

Each task input must identify a registered TinyD handler, for example:

```json
{
  "workflow": "repository-validation",
  "idempotency_key": "repo-validation-2026-001",
  "payload": {"repository": "owner/repository", "revision": "<commit-sha>"},
  "tasks": [
    {
      "task_id": "00000000-0000-0000-0000-000000000001",
      "dependencies": [],
      "input": {"handler": "json.sha256", "payload": {"value": {"revision": "<commit-sha>"}}},
      "max_attempts": 3
    }
  ]
}
```

The gateway derives a deterministic run UUID from the authenticated tenant and idempotency key. If the journal append succeeds but plan submission is ambiguous, the response includes the run ID and event ID; retry with the same idempotency key and identical request. TinyD's journal and plan idempotency prevent duplicate execution plans.

## Health and qualification

- `/health/live` reports that the gateway process is alive.
- `/health/ready` calls TinyD `/health` and returns ready only when TinyD reports PostgreSQL persistence.

Unit tests verify deterministic run identity, task-DAG validation, and the exact TinyD service-JWT signing contract. The regular CI workflow runs lint, unit tests, dependency audit, and Docker build. The real TinyD integration job is conditionally enabled by the repository variable `TINYD_INTEGRATION_ENABLED=true`. It checks out a pinned TinyD commit, starts a real PostgreSQL database, applies TinyD's schema/RLS migrations, starts the real TinyD API and worker under the restricted runtime role, and verifies an actual task execution, replay, and evidence round-trip.

Because TinyD is private, add a repository secret named `TINYD_REPO_READ_TOKEN` to this repository. It must be a fine-grained token with **Contents: Read** access to `NoShower1Life-Built/TinyD`. Secrets configured only in the Nexus AI repository are not automatically available to this repository's workflows. Then set the repository Actions variable `TINYD_INTEGRATION_ENABLED` to `true`. Without that variable the integration job is skipped, not passed. A passing run qualifies the pinned TinyD commit, not an arbitrary future revision or production deployment.

## Explicit scope limits

This increment is the executable API gateway and integration contract. It does not include a frontend dashboard, Kubernetes/Terraform deployment, service mesh, or gVisor session provisioning. Those require separate specifications and release gates. It does not duplicate TinyD's scheduler, ledger, or task store.
