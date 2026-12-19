"""Single-interruption tests at the controller's operation boundaries."""
import sys
from unittest.mock import Mock

import pytest

from byte import security
from byte.orchestration import create_runtime


YES, NO = security.Decision.APPROVE_ONCE, security.Decision.DENY


def start(runtime):
    return runtime.submit_task(schema_version=1, objective="scope",
                               required_capabilities=("design",))


def interrupt_call(runtime, operation, point, interrupt):
    # Match actual lock calls and inner operation returns, independent of line numbers.
    def inject(frame, event, arg):
        if frame.f_code is runtime.submit_task.__code__:
            if (event, getattr(arg, "__name__", None)) == point:
                raise interrupt()
        elif (event == "return" and frame.f_back is not None
              and frame.f_back.f_code is runtime.submit_task.__code__
              and (event, frame.f_code.co_name) == point):
            raise interrupt()

    previous = sys.getprofile()
    try:
        with pytest.raises(interrupt):
            sys.setprofile(inject)
            operation()
    finally:
        sys.setprofile(previous)


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("phase", ["submit", "advance", "complete", "deny"])
@pytest.mark.parametrize("boundary", ["operation_return", "before_release"])
def test_interrupted_publication_and_cleanup(monkeypatch, interrupt, phase, boundary):
    simulator = Mock(wraps=security._simulate)
    monkeypatch.setattr(security, "_simulate", simulator)
    requests = []
    original = security.create_session

    def observe():
        api, decide = original()

        def submit(*args):
            request = api.submit(*args)
            requests.append(request)
            return request

        return api._replace(submit=submit), decide

    monkeypatch.setattr(security, "create_session", observe)
    runtime, owner = create_runtime()
    if phase != "submit":
        start(runtime)
        if phase in ("complete", "deny"):
            owner.decide(owner.get_pending_request(), YES)
    pending = owner.get_pending_request()

    def operation():
        if phase == "submit":
            return start(runtime)
        return owner.decide(pending, NO if phase == "deny" else YES)

    point = ("return", "submit_task" if phase == "submit" else "decide")
    if boundary == "before_release":
        point = ("c_call", "release")
    interrupt_call(runtime, operation, point, interrupt)
    assert runtime.get_active_task() is owner.get_pending_request() is None
    stale = tuple(requests)
    assert len(stale) == (1 if phase == "submit" else 2)
    assert start(runtime).status == "AWAITING_APPROVAL"
    fresh = owner.get_pending_request()
    for request in stale:
        assert owner.decide(request, YES).code == "INVALID_DECISION"
    assert owner.get_pending_request() is fresh
    assert simulator.call_count == {"submit": 0, "advance": 1, "complete": 2, "deny": 1}[phase]
    assert owner.decide(fresh, YES).status == "AWAITING_APPROVAL"
    assert owner.decide(owner.get_pending_request(), YES).status == "COMPLETED"


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("point", [
    ("c_call", "acquire"), ("c_return", "acquire"), ("c_call", "release"),
])
@pytest.mark.parametrize("operation", ["read", "pending", "busy", "invalid"])
def test_interrupted_unrelated_call_preserves_task(interrupt, point, operation):
    runtime, owner = create_runtime()
    initial = start(runtime)
    pending = owner.get_pending_request()
    calls = dict(read=runtime.get_active_task, pending=owner.get_pending_request,
                 busy=lambda: start(runtime), invalid=lambda: owner.decide(pending._replace(), YES))
    interrupt_call(runtime, calls[operation], point, interrupt)
    assert runtime.get_active_task() is initial
    assert owner.get_pending_request() is pending
    assert owner.decide(pending, NO).status == "DENIED"


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt, SystemExit])
def test_interrupted_after_release_preserves_committed_task(interrupt):
    runtime, owner = create_runtime()
    interrupt_call(runtime, lambda: start(runtime), ("c_return", "release"), interrupt)
    assert runtime.get_active_task().status == "AWAITING_APPROVAL"
    assert owner.decide(owner.get_pending_request(), NO).status == "DENIED"
