# Architecture and operational contract

## Authority model

1. Nexus AI authenticates users and authorizes tenant membership.
2. The internal gateway token authenticates Nexus AI to this service; the tenant header is trusted only after that token is checked.
3. PostgreSQL owns workflow metadata, tenant-scoped run projections, and append-only lifecycle event records.
4. TinyD owns execution and scheduling. This service submits an idempotent command and consumes TinyD lifecycle events.
5. HotBlock reads operational projections. It does not write a second ledger or schedule work.

## Transaction boundaries

- Each database operation runs in a transaction with `app.tenant_id` set transaction-locally.
- PostgreSQL RLS is enabled and forced for each tenant-bearing table.
- The runtime role is distinct from the migration role and does not own the tables, have superuser privileges, or bypass RLS.
- Run request and initial event persistence are atomic.
- TinyD submission happens after the database transaction. A transport timeout is ambiguous; clients must retry the same idempotency key. The service does not report an ambiguous delivery as a confirmed failure.
- TinyD webhook event insertion and run projection update are atomic. Duplicate event identifiers are accepted only when their event data matches exactly.

## Run state machine

`dispatch_pending → queued → running → succeeded | failed | cancelled`

A run cannot leave a terminal state. The transition validator is shared by the webhook projection path and unit tests.

## External contract assumptions

TinyD must support `POST /v1/runs`, accept the `Idempotency-Key` header, and deliver authenticated event callbacks with stable event IDs. These assumptions are not certified against a live TinyD deployment by this repository alone.

## Explicit non-goals in this increment

No worker, polling scheduler, alternate event ledger, tenant identity provider, dashboard frontend, Kubernetes deployment, Terraform module, service mesh, or gVisor runtime is included. These require separate specifications and qualification rather than nominal scaffolding.
