# Engineering Lifecycle Platform

Repository bootstrap for the v4.1 implementation.

## Target branch

`feature/engineering-lifecycle-v4-1`

## Architecture boundary

- TinyD is the deterministic execution authority.
- PostgreSQL is the authoritative persistence and event ledger.
- Nexus AI owns product, user, and tenant authentication and control.
- HotBlock is an operational projection/interface that delegates to TinyD.
- This repository does not introduce a competing scheduler or ledger.

## Engineering policy

Implementation follows Spec → Plan → Code → Verify. Repository state, build results,
tests, security scans, and deployment status must be evidenced rather than inferred.
