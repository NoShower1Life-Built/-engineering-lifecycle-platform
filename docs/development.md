# Development and quality gates

Install the project and development tools in a Python 3.12 virtual environment:

```sh
python -m pip install -e ".[dev]"
ruff check .
pytest -q
pip-audit --skip-editable
docker build --tag engineering-lifecycle-platform:local .
```

The PostgreSQL integration test is skipped locally unless `TEST_DATABASE_URL` points to a migrated PostgreSQL database accessed as the restricted runtime role. The CI workflow provisions PostgreSQL, creates that role, applies the migration, and runs the isolation and event immutability checks with the runtime credentials.

A successful lint or unit-test run is not a production qualification. TinyD API compatibility, live Nexus AI identity forwarding, deployment networking, secret rotation, and deployment qualification remain external integration checks.
