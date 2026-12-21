import pytest

from app.domain import RunState, validate_spec, validate_transition


def test_happy_path_transitions() -> None:
    assert validate_transition("dispatch_pending", "queued") is RunState.QUEUED
    assert validate_transition("queued", "running") is RunState.RUNNING
    assert validate_transition("running", "succeeded") is RunState.SUCCEEDED


@pytest.mark.parametrize(
    ("current", "requested"),
    [
        ("succeeded", "running"),
        ("failed", "queued"),
        ("cancelled", "succeeded"),
        ("queued", "succeeded"),
        ("dispatch_pending", "unknown"),
    ],
)
def test_illegal_transitions_are_rejected(current: str, requested: str) -> None:
    with pytest.raises(ValueError):
        validate_transition(current, requested)


def test_spec_must_be_nonempty_object() -> None:
    with pytest.raises(ValueError):
        validate_spec({}, 1000)


def test_spec_size_limit_is_enforced() -> None:
    with pytest.raises(ValueError, match="exceeds configured limit"):
        validate_spec({"payload": "x" * 100}, 20)


def test_spec_within_limit_is_preserved() -> None:
    value = {"steps": [{"kind": "test", "command": "pytest -q"}]}
    assert validate_spec(value, 4096) == value
