# Architecture and authority model

Nexus AI owns product identity, user authentication, and tenant authorization. This gateway trusts tenant and principal headers only from the authenticated Nexus-to-gateway service channel. It exchanges that trusted principal for a short-lived `nexus-service` JWT accepted by TinyD.

TinyD owns the canonical journal, execution plans, task state, worker scheduling, replay, and verification. PostgreSQL is the authoritative persistence used by TinyD. The gateway does not create a second run ledger, task store, event journal, worker, or scheduler. HotBlock remains a projection/interface and delegates execution to TinyD.

A submission performs two ordered TinyD calls: append an idempotent workflow execution event, then persist the deterministic task plan. The run UUID is derived from the authenticated tenant ID and idempotency key. If the second call is ambiguous, retry the same request and key; TinyD's journal and plan idempotency are the recovery mechanism.

The gateway signs a short-lived HS256 token with the shared `TINYD_NEXUS_SERVICE_SECRET`. Claims follow TinyD's service-token contract: `iss=sub=nexus-service`, `aud=tinyd-api`, tenant ID, delegated subject, `iat`, `nbf`, `exp` no more than five minutes after issue, and the restricted execution/event scopes.
