.PHONY: install lint test run
install:
	python -m pip install -e ".[dev]"
lint:
	ruff check .
test:
	pytest -q
run:
	uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
