# Development and verification

```sh
python -m pip install -e ".[dev]"
ruff check .
pytest -q
pip-audit --skip-editable
docker build --tag engineering-lifecycle-platform:local .
```

The regular CI workflow runs deterministic unit, lint, dependency-audit, and Docker-build gates. Its TinyD integration job is enabled only when the repository Actions variable `TINYD_INTEGRATION_ENABLED` is `true`. It also requires a repository secret `TINYD_REPO_READ_TOKEN` with Contents: Read access to `NoShower1Life-Built/TinyD`; secrets in another repository are not inherited. The integration test exercises real execution submission, task completion, replay, and verification, with no in-memory ledger or mocked TinyD API. If the variable is absent, the job is skipped and is not a qualification pass.
