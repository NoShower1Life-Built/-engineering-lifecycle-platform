# Development and verification

```sh
python -m pip install -e ".[dev]"
ruff check .
pytest -q
pip-audit --skip-editable
docker build --tag engineering-lifecycle-platform:local .
```

The TinyD integration test is enabled only in an environment that supplies `TINYD_INTEGRATION=1`, a reachable production-mode TinyD API backed by PostgreSQL, a running TinyD worker, and matching Nexus service credentials. It exercises real execution submission, task completion, replay, and verification. It does not substitute an in-memory ledger or mocked TinyD API.
