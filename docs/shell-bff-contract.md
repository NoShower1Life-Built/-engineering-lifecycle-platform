# ELP Shell ↔ BFF Integration Contract

Status: contract baseline for v4.1 integration. This document records the gateway behavior present on `feature/engineering-lifecycle-v4-1` and defines the required browser-to-gateway trust boundary. It does not claim that a browser-facing Nexus proxy or the dashboard data endpoints already exist.

## 1. Authority and trust boundary

- Nexus AI authenticates users and authorizes tenant access.
- The ELP FastAPI gateway accepts trusted Nexus-to-gateway service requests.
- TinyD owns canonical execution, task state, journal, scheduling, replay, and verification.
- PostgreSQL remains authoritative behind TinyD.
- The browser must not receive `NEXUS_INTERNAL_TOKEN` or `TINYD_NEXUS_SERVICE_SECRET`.
- The browser must not be trusted to assert `X-Tenant-ID` or `X-Principal-Subject`.

Required request path:

```text
Browser
  -> same-origin Nexus session/BFF
  -> authenticated Nexus-to-ELP service request
  -> ELP FastAPI gateway
  -> short-lived nexus-service JWT
  -> TinyD API
  -> PostgreSQL
```

The Nexus-facing proxy is a required integration component unless an existing trusted ingress performs the same authentication, authorization, header-stripping, and identity-injection duties. Do not expose the gateway's internal bearer credential to browser JavaScript.

The proxy must derive tenant and principal identity from the validated server-side Nexus session/token. It must remove client-supplied identity headers before injecting trusted values. State-changing browser requests require the host application's CSRF protection when cookie sessions are used.

## 2. Existing gateway endpoints

The following routes are implemented in `app/main.py` on the v4.1 branch.

| Method | Route | Authentication | Meaning |
|---|---|---|---|
| GET | `/health/live` | None | Process liveness; returns `{ "status": "alive" }`. |
| GET | `/health/ready` | None | TinyD/PostgreSQL readiness; returns 200 only when TinyD reports `status=ok` and `persistence=postgres`; otherwise 503. |
| POST | `/v1/executions` | Nexus service identity | Submit an execution request and task plan; returns 202 after canonical persistence is confirmed. |
| GET | `/v1/executions/{run_id}` | Nexus service identity | Retrieve/replay an execution. |
| GET | `/v1/executions/{run_id}/tasks/{task_id}` | Nexus service identity | Retrieve one task. |
| POST | `/v1/executions/{run_id}/verify` | Nexus service identity | Request execution verification. |
| GET | `/v1/executions/{run_id}/verification` | Nexus service identity | Retrieve verification results. |
| GET | `/v1/events` | Nexus service identity | Retrieve the tenant-scoped event response from TinyD. |

The health routes are excluded from the generated API schema. The authenticated routes require the gateway's internal bearer credential plus trusted `X-Tenant-ID` and optionally `X-Principal-Subject` headers.

## 3. Execution submission request

`POST /v1/executions` accepts a strict JSON object. Unknown fields are rejected.

```json
{
  "workflow": "build-and-verify",
  "payload": {},
  "idempotency_key": "client-generated-stable-key",
  "tasks": [
    {
      "task_id": "00000000-0000-4000-8000-000000000001",
      "dependencies": [],
      "input": {
        "handler": "registered-handler-name",
        "payload": {}
      },
      "max_attempts": 1
    }
  ]
}
```

Constraints enforced by the current schema:

- `workflow`: 1–120 characters; no surrounding whitespace.
- `idempotency_key`: 8–200 characters; no surrounding whitespace.
- `tasks`: 1–500 entries.
- `task_id` and dependency identifiers: UUIDs.
- `dependencies`: at most 500 entries per task.
- `max_attempts`: 1–32; defaults to 1.
- Each task input must contain a non-empty registered `handler` name (maximum 120 characters) and an object-valued `payload`.
- The gateway enforces a configured maximum request size; default is 262,144 bytes.
- Task graph validation is performed before submission.

The `idempotency_key` must be retained unchanged across retries. The gateway derives the run UUID from the authenticated tenant ID and this key. A timeout after journal append is an ambiguous outcome, not proof of failure; retry the same logical request with the same key.

A successful response has this shape:

```json
{
  "status": "accepted",
  "tenant_id": "tenant-from-trusted-nexus-identity",
  "run_id": "00000000-0000-4000-8000-000000000002",
  "event_id": "tinyd-event-id",
  "idempotent": false,
  "task_count": 1,
  "task_order": [],
  "persistence": "tinyd_canonical_journal_and_postgres_task_store"
}
```

Values above are illustrative schema examples, not live execution evidence. The gateway only returns success after TinyD confirms both canonical journal persistence and PostgreSQL task-store persistence.

## 4. Error semantics

| HTTP status | Meaning for the shell |
|---|---|
| 202 | Submission accepted; show the returned run ID and poll the run detail endpoint. |
| 400 | Invalid trusted tenant/principal context; treat as an integration/configuration failure, not a user-editable tenant field. |
| 401 | Nexus-to-gateway authentication failed; require session renewal or surface an authentication error. |
| 422 | Request schema, size, or task graph validation failed; show field-level validation where the response supports it. |
| 502 | TinyD returned an upstream server error; show a retryable dependency error without claiming execution failed. |
| 503 | TinyD unavailable or persistence not confirmed; preserve the idempotency key and retry only with the same logical request. |
| 500 | Unexpected gateway error; show a generic failure and correlate using server logs. |

Do not convert transport failures into a fabricated terminal execution state. Use the execution detail/replay endpoint to determine persisted state.

## 5. Dashboard view mapping and current capability gaps

| Shell view | Current supported source | Boundary |
|---|---|---|
| Overview | `GET /health/ready` | Can report gateway/TinyD readiness only. It is not a full platform health summary. |
| Governance | None | No policy, approval, evidence, or compliance read endpoints are present in the current gateway. Display an explicit unavailable/not-integrated state. |
| Workloads | Submit, retrieve, and verify execution endpoints | There is no execution collection/list endpoint in the current gateway. Do not fabricate a workload table or counts. |
| Observability | `GET /v1/events` | Event retrieval exists; no metrics, traces, dashboards, or pagination contract is established here. Do not label event data as OpenTelemetry metrics. |

No dashboard aggregate endpoint is currently defined. Add one only after its data sources, tenant filtering, freshness semantics, and failure behavior are specified and tested.

## 6. Browser integration requirements

1. Use same-origin browser requests to the Nexus session/BFF layer.
2. Never embed internal service secrets in HTML, JavaScript, local storage, or browser-readable configuration.
3. Never accept tenant identity from a form field, query parameter, or browser-controlled header.
4. Keep the service-to-service gateway private to the trusted network or authenticated ingress.
5. Apply CSRF protection to cookie-authenticated state-changing requests.
6. Treat readiness as a dependency signal; distinguish liveness, readiness, and user-visible feature availability.
7. Render unavailable capability states instead of sample counts, fake events, or fabricated status badges.
8. Keep retry behavior idempotent. Do not generate a new idempotency key after an ambiguous submission.
9. Do not infer that a 202 response means a task completed; retrieve execution state from TinyD through the gateway.
10. Do not make the Governance, Workloads list, or Observability metrics views appear integrated until their backing contracts exist.

## 7. Required follow-up work

- Implement or identify the trusted same-origin Nexus proxy and document its route, session validation, CSRF, and header-injection behavior.
- Add an authenticated browser-to-proxy integration test proving a user cannot select another tenant by modifying request headers.
- Add an execution collection endpoint only if TinyD exposes an authoritative tenant-scoped query suitable for it; do not create a second ledger in ELP.
- Define governance and observability read models from authoritative sources before wiring those views.
- Add browser tests for navigation, loading/error/empty states, keyboard operation, and responsive layouts.
- Keep live TinyD/PostgreSQL integration and production qualification as separate gates. A skipped integration job is not a pass.
