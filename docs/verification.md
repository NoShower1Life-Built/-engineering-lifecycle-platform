# Verification matrix

| Gate | Automated evidence | Scope |
|---|---|---|
| Static analysis | `ruff check .` | Python source lint |
| Unit tests | `pytest -q tests/test_domain.py tests/test_tinyd.py` | Run-ID determinism, task DAG validation, service-token signature and claims |
| Dependency audit | `pip-audit --skip-editable` | Installed third-party Python dependencies |
| Container build | `docker build` | Image build only; does not prove runtime connectivity |
| TinyD integration | Conditional CI job when `TINYD_INTEGRATION_ENABLED=true` and `TINYD_REPO_READ_TOKEN` is configured | Pinned TinyD commit, real PostgreSQL/RLS, API, worker, task execution, replay, and verification |
| Production qualification | Separate deployment and operational evidence required | Live Nexus identity forwarding, real secrets, target networking, worker policy, migration/RLS posture, recovery and observability |

A skipped or unavailable integration job is not a pass. A passing pinned TinyD integration run does not certify a different TinyD revision or a production deployment.
