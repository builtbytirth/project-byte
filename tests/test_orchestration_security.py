from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Thread
from unittest.mock import Mock

import pytest

from byte import security
from byte.orchestration import create_runtime
from byte.tasks import Error


YES, NO = security.Decision.APPROVE_ONCE, security.Decision.DENY


@pytest.fixture
def spy(monkeypatch):
    observer = Mock(wraps=security._simulate)
    monkeypatch.setattr(security, "_simulate", observer)
    return observer


def start(runtime):
    return runtime.submit_task(schema_version=1, objective="scope",
                               required_capabilities=("research", "design", "review"))


def test_binding_and_replay(spy):
    runtime, owner = create_runtime()
    first = start(runtime)
    assert runtime._fields == ("submit_task", "get_active_task")
    request = owner.get_pending_request()
    assert dict(request.parameters) == dict(
        task_id=first.task.task_id, schema_version="1", step_id="0", objective="scope",
        capability="coordinate", required_capabilities='["research","design","review"]')
    foreign, decide = security.create_session()
    equal = foreign.submit(request.agent, request.action, request.parameters)
    assert equal == request
    decide(equal, YES)
    for bad in (equal, None, request.request_id, request._replace(),
                request._replace(parameters=()), request._replace(agent="Developer")):
        assert owner.decide(bad, YES).code == "INVALID_DECISION"
    for bad in (True, None, "Approve Once", "Allow All"):
        assert owner.decide(request, bad).code == "INVALID_DECISION"
    assert runtime.get_active_task() is first
    spy.assert_not_called()
    owner.decide(request, YES)
    current = owner.get_pending_request()
    assert dict(current.parameters)["task_id"] == first.task.task_id
    assert owner.decide(request, YES).code == "INVALID_DECISION"
    assert owner.get_pending_request() is current
    owner.decide(current, NO)
    assert owner.decide(current, YES).code == "INVALID_DECISION"
    second = start(runtime)
    assert owner.get_pending_request().request_id == request.request_id
    assert second.task.task_id != first.task.task_id
    assert owner.decide(request, YES).code == "INVALID_DECISION"
    assert runtime.get_active_task() is second
    spy.assert_called_once_with(request)


@pytest.mark.parametrize("position", range(4))
@pytest.mark.parametrize("mode", ["deny", "exception", "invalid"])
def test_terminal_cleanup(spy, position, mode):
    runtime, owner = create_runtime()
    start(runtime)
    for _ in range(position):
        owner.decide(owner.get_pending_request(), YES)
    request = owner.get_pending_request()
    if mode == "exception":
        spy.side_effect = RuntimeError("secret")
    elif mode == "invalid":
        spy.return_value = "invented result"
    result = owner.decide(request, NO if mode == "deny" else YES)
    assert result.status == ("DENIED" if mode == "deny" else "FAILED")
    assert result.error.step_id == position
    assert "secret" not in repr(result)
    if position:
        assert [r.status for r in result.step_results] == (
            ["SUCCEEDED"] * (position - 1) + [result.status] + ["SKIPPED"] * (3-position))
    assert runtime.get_active_task() is owner.get_pending_request() is None
    assert owner.decide(request, YES).code == "INVALID_DECISION"
    assert start(runtime).status == "AWAITING_APPROVAL"
    assert spy.call_count == position + (mode != "deny")


@pytest.mark.parametrize("decisions", [(YES, YES), (YES, NO)])
def test_competing(spy, decisions):
    runtime, owner = create_runtime()
    start(runtime)
    req = owner.get_pending_request()
    barrier = Barrier(2)

    def vote(decision):
        barrier.wait(timeout=5)
        return owner.decide(req, decision)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(vote, decisions))
    winner, = [r for r in results if not isinstance(r, Error)]
    assert winner.status in ("DENIED", "AWAITING_APPROVAL")
    assert spy.call_count == (winner.status != "DENIED")
    if NO not in decisions:
        assert spy.call_count == 1


def test_reentrant(spy):
    runtime, owner = create_runtime()
    start(runtime)
    outcomes = []

    def callback(request):
        outcomes.extend([start(runtime), owner.decide(request, YES),
                         owner.get_pending_request(), runtime.get_active_task()])
        return "Simulated simulate.coordinate for Ramzy"

    spy.side_effect = callback
    request = owner.get_pending_request()
    thread = Thread(target=owner.decide, args=(request, YES), daemon=True)
    thread.start()
    thread.join(timeout=3)
    assert not thread.is_alive()
    assert [x.code for x in outcomes] == ["TASK_BUSY"] * 4
    assert owner.get_pending_request().agent == "Researcher"
    spy.assert_called_once_with(request)


def test_m002_rechecks_policy(spy, monkeypatch):
    runtime, owner = create_runtime()
    start(runtime)
    owner.decide(owner.get_pending_request(), YES)
    monkeypatch.setattr(security, "_POLICY", {})
    result = owner.decide(owner.get_pending_request(), YES)
    assert result.error.code == "SECURITY_ERROR"
    assert runtime.get_active_task() is owner.get_pending_request() is None
    assert spy.call_count == 1


def test_m002_rejects_bad_submission(spy, monkeypatch):
    runtime, owner = create_runtime()
    monkeypatch.setattr(security, "_POLICY", {"Ramzy": "simulate.coordinate"})
    start(runtime)
    result = owner.decide(owner.get_pending_request(), YES)
    assert result.error.code == "SECURITY_ERROR"
    assert result.step_results[0].status == "FAILED"
    assert spy.call_count == 1
    assert start(runtime).status == "AWAITING_APPROVAL"


def test_invalid_plan(spy, monkeypatch):
    from byte import planning

    runtime, owner = create_runtime()
    start(runtime)
    monkeypatch.setattr(planning, "plan", lambda *_: ())
    result = owner.decide(owner.get_pending_request(), YES)
    assert result.error.code == "INVALID_PLAN"
    assert result.coordination_result.status == "SUCCEEDED"
    assert runtime.get_active_task() is owner.get_pending_request() is None
    assert spy.call_count == 1


@pytest.mark.parametrize("position", [0, 2])
@pytest.mark.parametrize("field", ["task_id", "agent", "capability", "action",
                                   "truncated", "extended"])
def test_malformed_plan_rejected_before_specialist(spy, monkeypatch, position, field):
    from byte import planning, registry
    from byte.tasks import Step

    class MutableText(str):
        pass

    boundary, decide = security.create_session()
    submit = Mock(wraps=boundary.submit)
    runtime, owner = create_runtime()
    with monkeypatch.context() as patch:
        patch.setattr(security, "create_session",
                      lambda: (boundary._replace(submit=submit), decide))
        task = start(runtime).task
        request = owner.get_pending_request()
        steps = list(planning.plan(task, registry.DEFAULT))
        step = steps[position]
        # Bypass the named tuple constructor to exercise malformed record lengths.
        if field == "truncated":
            steps[position] = tuple.__new__(Step, step[:-1])
        elif field == "extended":
            steps[position] = tuple.__new__(Step, (*step, []))
        else:
            value = MutableText(getattr(step, field))
            value.annotation = []
            steps[position] = step._replace(**{field: value})
        patch.setattr(planning, "plan", lambda *_: tuple(steps))
        result = owner.decide(request, YES)

    assert result.status == "FAILED"
    assert result.error == Error("INVALID_PLAN", "Protected workflow failed.", 0, "Ramzy")
    assert result.plan == result.step_results == ()
    assert result.coordination_result.status == "SUCCEEDED"
    submit.assert_called_once()
    spy.assert_called_once_with(request)
    assert runtime.get_active_task() is owner.get_pending_request() is None
    assert owner.decide(request, YES).code == "INVALID_DECISION"
    assert start(runtime).status == "AWAITING_APPROVAL"


def test_initial_security_failure(spy, monkeypatch):
    runtime, owner = create_runtime()
    with monkeypatch.context() as patch:
        patch.setattr(security, "_POLICY", {})
        assert start(runtime).status == "FAILED"
    assert owner.get_pending_request() is runtime.get_active_task() is None
    assert start(runtime).status == "AWAITING_APPROVAL"
    spy.assert_not_called()


def test_exact_boundary_sequence_and_completed_task_isolation(spy, monkeypatch):
    original = security.create_session
    sessions = []

    def observe_session():
        boundary, decide = original()
        observed = security.Boundary(Mock(wraps=boundary.submit), Mock(wraps=boundary.execute))
        vote = Mock(wraps=decide)
        sessions.append((observed, vote))
        return observed, vote

    monkeypatch.setattr(security, "create_session", observe_session)
    runtime, owner = create_runtime()
    start(runtime)
    boundary, vote = sessions[0]
    for index in range(4):
        req = owner.get_pending_request()
        assert boundary.submit.call_count == index + 1
        assert boundary.execute.call_count == vote.call_count == index
        result = owner.decide(req, YES)
        assert vote.call_args.args[0] is req
        assert vote.call_args.args[1] is YES
        assert boundary.execute.call_args.args[0] is req
        assert spy.call_args.args[0] is req
    assert result.status == "COMPLETED"
    assert boundary.execute.call_count == vote.call_count == spy.call_count == 4
    start(runtime)
    assert len(sessions) == 2
    assert owner.decide(req, YES).code == "INVALID_DECISION"
    sessions[1][1].assert_not_called()
    assert spy.call_count == 4


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("phase", ["coordination", "planning", "specialist", "submission"])
def test_interrupt_discards_session(spy, monkeypatch, interrupt, phase):
    from byte import planning

    runtime, owner = create_runtime()
    start(runtime)
    if phase == "specialist":
        owner.decide(owner.get_pending_request(), YES)
    stale = owner.get_pending_request()

    def abort(*args):
        raise interrupt()

    with monkeypatch.context() as patch:
        if phase == "planning":
            patch.setattr(planning, "plan", abort)
        elif phase == "submission":
            patch.setattr(security, "_check_policy", Mock(side_effect=[None, interrupt()]))
        else:
            spy.side_effect = abort
        with pytest.raises(interrupt):
            owner.decide(stale, YES)
    spy.side_effect = None
    expected = 2 if phase == "specialist" else 1
    assert spy.call_count == expected
    assert runtime.get_active_task() is owner.get_pending_request() is None
    assert owner.decide(stale, YES).code == "INVALID_DECISION"
    assert start(runtime).status == "AWAITING_APPROVAL"
    fresh = owner.get_pending_request()
    assert owner.decide(stale, YES).code == "INVALID_DECISION"
    assert owner.get_pending_request() is fresh
    assert spy.call_count == expected
    assert owner.decide(fresh, YES).status == "AWAITING_APPROVAL"
    assert spy.call_count == expected + 1


@pytest.mark.parametrize("secondary", [False, True])
def test_terminal_construction_failure(monkeypatch, spy, secondary):
    from byte.tasks import Snapshot, Status

    runtime, owner = create_runtime()
    start(runtime)
    original = Snapshot.transition

    def fail_terminal(self, target, **changes):
        if target is (Status.FAILED if secondary else Status.COMPLETED):
            raise RuntimeError("private result diagnostic")
        return original(self, target, **changes)

    monkeypatch.setattr(Snapshot, "transition", fail_terminal)
    if secondary:
        spy.side_effect = RuntimeError("private simulation diagnostic")
    else:
        for _ in range(3):
            owner.decide(owner.get_pending_request(), YES)
    stale = owner.get_pending_request()
    result = owner.decide(stale, YES)
    if secondary:
        assert result.code == "RESULT_FAILED"
    else:
        assert result.status == "FAILED"
        assert len(result.step_results) == 3
    assert "private" not in repr(result)
    assert runtime.get_active_task() is owner.get_pending_request() is None
    assert start(runtime).status == "AWAITING_APPROVAL"
    assert owner.decide(stale, YES).code == "INVALID_DECISION"
    assert spy.call_count == (1 if secondary else 4)


@pytest.mark.parametrize("source", ["byte.tasks.uuid4", "byte.orchestration.admit"])
def test_admission_fault(monkeypatch, spy, source):
    runtime, owner = create_runtime()
    with monkeypatch.context() as patch:
        patch.setattr(source, Mock(side_effect=OSError("private diagnostic")))
        patch.setattr(security, "create_session", lambda: pytest.fail("unexpected session"))
        error = start(runtime)
        assert error.code == "ADMISSION_FAILED"
        assert "private" not in repr(error)
        assert runtime.get_active_task() is owner.get_pending_request() is None
    assert start(runtime).status == "AWAITING_APPROVAL"
    spy.assert_not_called()


def test_no_private_security_interfaces():
    import ast
    from pathlib import Path

    root = Path(security.__file__).parent
    for name in ("orchestration", "planning", "registry", "tasks"):
        path = root / f"{name}.py"
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[-1] == "security":
                assert all(a.name != "*" and not a.name.startswith("_")
                           for a in node.names), (name, node.lineno)
            if isinstance(node, ast.Attribute):
                assert node.attr not in {"_simulate", "_Engine", "_check_policy",
                                         "_POLICY", "_approved", "_pending"}, (name, node.lineno)


@pytest.mark.parametrize("fault", [KeyboardInterrupt, SystemExit, RuntimeError])
def test_initial_request_transition_failure(spy, monkeypatch, fault):
    from byte.tasks import Snapshot

    runtime, owner = create_runtime()
    with monkeypatch.context() as patch:
        patch.setattr(Snapshot, "transition", Mock(side_effect=fault("private")))
        if fault is RuntimeError:
            result = start(runtime)
            assert result.code == "SUBMISSION_FAILED"
            assert "private" not in repr(result)
        else:
            with pytest.raises(fault):
                start(runtime)
    assert runtime.get_active_task() is owner.get_pending_request() is None
    assert start(runtime).status == "AWAITING_APPROVAL"
    spy.assert_not_called()
