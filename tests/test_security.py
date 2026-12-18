"""Observe the executor directly so a late denial cannot pass a negative test."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from byte import security
from byte.security import Decision, create_session


MATRIX = {
    "Ramzy": "simulate.coordinate",
    "Architect": "simulate.design",
    "Developer": "simulate.implement",
    "Researcher": "simulate.research",
    "Reviewer": "simulate.review",
}


@pytest.fixture
def executor(monkeypatch):
    spy = Mock(wraps=security._simulate)
    monkeypatch.setattr(security, "_simulate", spy)
    return spy


@pytest.mark.parametrize("agent", MATRIX)
@pytest.mark.parametrize("action", MATRIX.values())
def test_matrix(agent, action, executor):
    api, decide = create_session()
    if MATRIX[agent] != action:
        with pytest.raises(PermissionError):
            api.submit(agent, action)
        executor.assert_not_called()
        return

    request = api.submit(agent, action)
    with pytest.raises(PermissionError):
        api.execute(request)
    executor.assert_not_called()
    decide(request, Decision.APPROVE_ONCE)
    assert api.execute(request) == f"Simulated {action} for {agent}"
    with pytest.raises(PermissionError):
        api.execute(request)
    with pytest.raises(PermissionError):
        decide(request, Decision.APPROVE_ONCE)
    executor.assert_called_once_with(request)


@pytest.mark.parametrize("agent,action", [
    ("owner", "simulate.coordinate"), ("unknown", "simulate.review"),
    ("developer", "simulate.implement"), ("Ramzy", "*"),
    ("Developer", "simulate.unknown"), ([], "simulate.review"), ("Ramzy", None),
])
def test_default_deny(agent, action, executor):
    api, _ = create_session()
    with pytest.raises(PermissionError):
        api.submit(agent, action)
    executor.assert_not_called()


@pytest.mark.parametrize("params", [
    {}, [], (["key", "value"],), (("key", []),), (("key",),),
    (("", "value"),), (("key", "1"), ("key", "2")),
])
def test_invalid_parameters(params, executor):
    api, _ = create_session()
    with pytest.raises(ValueError):
        api.submit("Reviewer", "simulate.review", params)
    executor.assert_not_called()


@pytest.mark.parametrize("decision", [
    None, True, "Approve Once", "Always Allow", "Allow for This Task", "Allow All",
])
def test_invalid_decision(decision, executor):
    api, decide = create_session()
    request = api.submit("Reviewer", "simulate.review")
    assert not hasattr(api, "decide")
    with pytest.raises(PermissionError):
        decide(request, decision)
    with pytest.raises(PermissionError):
        api.execute(request)
    executor.assert_not_called()


def test_deny_is_terminal(executor):
    api, decide = create_session()
    request = api.submit("Architect", "simulate.design")
    decide(request, Decision.DENY)
    with pytest.raises(PermissionError):
        decide(request, Decision.APPROVE_ONCE)
    with pytest.raises(PermissionError):
        api.execute(request)
    executor.assert_not_called()


def test_exact_binding_and_session_isolation(executor):
    api, decide = create_session()
    other, other_decide = create_session()
    args = ("Developer", "simulate.implement", (("item", "one"),))
    request = api.submit(*args)
    duplicate = api.submit(*args)
    foreign = other.submit(*args)
    assert foreign == request
    with pytest.raises(TypeError):
        request.parameters[0][1] = "two"
    with pytest.raises(PermissionError):
        other_decide(request, Decision.APPROVE_ONCE)
    decide(request, Decision.APPROVE_ONCE)
    with pytest.raises(PermissionError):
        decide(request, Decision.APPROVE_ONCE)
    for invalid in (
        None, True, duplicate, foreign, request._replace(),
        request._replace(request_id=duplicate.request_id),
        request._replace(agent="Ramzy"), request._replace(action="simulate.design"),
        request._replace(parameters=(("item", "two"),)),
    ):
        with pytest.raises(PermissionError):
            api.execute(invalid)
    with pytest.raises(PermissionError):
        other.execute(request)
    executor.assert_not_called()
    api.execute(request)
    executor.assert_called_once_with(request)


def test_failure_consumes_approval(executor):
    api, decide = create_session()
    request = api.submit("Ramzy", "simulate.coordinate")
    decide(request, Decision.APPROVE_ONCE)
    executor.side_effect = RuntimeError("simulation failed")
    with pytest.raises(RuntimeError, match="simulation failed"):
        api.execute(request)
    with pytest.raises(PermissionError):
        api.execute(request)
    executor.assert_called_once_with(request)


def test_competing_attempts(executor):
    api, decide = create_session()
    request = api.submit("Ramzy", "simulate.coordinate")
    decide(request, Decision.APPROVE_ONCE)

    def attempt():
        try:
            api.execute(request)
        except PermissionError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(attempt) for _ in range(2)]
        assert sum(job.result() for job in attempts) == 1
    executor.assert_called_once_with(request)
