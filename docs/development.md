# Development and verification

```sh
python -m pip install -e ".[dev]"
ruff check .
pytest -q
pip-audit --skip-editable
docker build --tag engineering-lifecycle-platform:local .
```

The regular CI workflow runs the deterministic unit, lint, dependency-audit, and Docker-build gates. The separate manual TinyD Integration Qualification workflow checks out the pinned private TinyD repository and runs the end-to-end test against a real PostgreSQL-backed API and worker. It requires a repository secret `TINYD_REPO_READ_TOKEN` with Contents: Read access to `NoShower1Life-Built/TinyD`; secrets in another repository are not inherited. The integration test exercises real execution submission, task completion, replay, and verification, with no in-memory ledger or mocked TinyD API.
