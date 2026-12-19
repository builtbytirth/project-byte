import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock

import pytest

from byte import execution_log, planning, security
from byte.execution_log import ExecutionEvent, ExecutionLog, observe
from byte.orchestration import create_runtime
from byte.tasks import Error, Snapshot, Status


YES, NO = security.Decision.APPROVE_ONCE, security.Decision.DENY
SECRET = "PRIVATE-SENTINEL"


def start(runtime, caps=("design", "review")):
    return runtime.submit_task(schema_version=1, objective=SECRET, required_capabilities=caps)


def setup(capacity=256):
    log = ExecutionLog(capacity)
    runtime, owner = observe(*create_runtime(), log)
    return runtime, owner, log


def approve(owner):
    return owner.decide(owner.get_pending_request(), YES)


def test_opt_in_and_authority_separation(monkeypatch):
    raw_runtime, raw_owner = create_runtime()
    log = ExecutionLog()
    start(raw_runtime)
    assert log.read().events == ()
    assert not hasattr(log, "submit_task") and not hasattr(log, "decide")
    assert not hasattr(log, "get_pending_request")
    runtime, owner = observe(raw_runtime, raw_owner, log)
    assert runtime.get_active_task is raw_runtime.get_active_task
    assert owner.get_pending_request is raw_owner.get_pending_request

    simulator = Mock(wraps=security._simulate)
    monkeypatch.setattr(security, "_simulate", simulator)
    pending = owner.get_pending_request()
    for bad in (None, pending._replace(), pending.request_id, SECRET):
        assert owner.decide(bad, YES).code == "INVALID_DECISION"
    assert owner.decide(pending, SECRET).code == "INVALID_DECISION"
    assert owner.get_pending_request() is pending
    simulator.assert_not_called()
    assert all(e.error_code == "INVALID_DECISION" and e.task_id is None
               and e.decision is None for e in log.read().events)


def test_success_projects_one_step_per_decision(monkeypatch):
    runtime, owner, log = setup()
    ticks = iter(range(0, 80, 10))
    monkeypatch.setattr(execution_log, "monotonic_ns", lambda: next(ticks))
    first = start(runtime)
    approve(owner)
    approve(owner)
    assert approve(owner).status == "COMPLETED"
    events = log.read().events
    assert [e.sequence for e in events] == [1, 2, 3, 4]
    assert [e.outcome for e in events] == ["AWAITING_APPROVAL"] * 3 + ["COMPLETED"]
    assert [e.pending_step_id for e in events] == [0, 1, 2, None]
    assert [e.step_id for e in events] == [None, 0, 1, 2]
    assert [e.agent for e in events] == [None, "Ramzy", "Architect", "Reviewer"]
    assert [e.action for e in events] == [None, "simulate.coordinate", "simulate.design", "simulate.review"]
    assert [e.step_status for e in events] == [None] + ["SUCCEEDED"] * 3
    assert [e.decision for e in events] == [None] + ["APPROVE_ONCE"] * 3
    assert all(e.schema_version == 1 and e.task_id == first.task.task_id and e.elapsed_ns == 10
               for e in events)
    assert SECRET not in repr(events) and "Simulated simulate." not in repr(events)
    assert owner.get_pending_request() is runtime.get_active_task() is None


@pytest.mark.parametrize("position", [0, 1, 2])
def test_denial_projects_the_denied_step_only(monkeypatch, position):
    runtime, owner, log = setup()
    simulator = Mock(wraps=security._simulate)
    monkeypatch.setattr(security, "_simulate", simulator)
    start(runtime)
    for _ in range(position):
        approve(owner)
    pending = owner.get_pending_request()
    assert owner.decide(pending, NO).status == "DENIED"
    event = log.read().events[-1]
    assert (event.outcome, event.step_id, event.step_status, event.decision, event.error_code) == (
        "DENIED", position, "DENIED", "DENY", "OWNER_DENIED")
    assert [e.step_id for e in log.read().events if e.step_id is not None] == list(range(position + 1))
    assert owner.decide(pending, YES).code == "INVALID_DECISION"
    assert simulator.call_count == position


def test_admission_errors_omit_caller_values(monkeypatch):
    runtime, owner, log = setup()
    session = Mock(wraps=security.create_session)
    monkeypatch.setattr(security, "create_session", session)
    assert runtime.submit_task(schema_version=1, objective=[], secret=SECRET).code == "INVALID_TASK"
    assert start(runtime, (SECRET,)).status == "REJECTED"
    assert [(e.outcome, e.error_code) for e in log.read().events] == [
        ("ERROR", "INVALID_TASK"), ("REJECTED", "UNSUPPORTED_CAPABILITY")]
    assert SECRET not in repr(log.read())
    assert all(e.pending_step_id is None and e.step_id is None for e in log.read().events)
    assert owner.get_pending_request() is None
    session.assert_not_called()


@pytest.mark.parametrize("fault, code", [
    ("raise", "WORKFLOW_ERROR"), ("output", "INVALID_RESULT"), ("plan", "INVALID_PLAN"),
    ("next_request", "SECURITY_ERROR"), ("terminal", "RESULT_FAILED"),
])
def test_failures_only_project_supported_evidence(monkeypatch, fault, code):
    runtime, owner, log = setup()
    start(runtime)
    if fault in ("raise", "terminal"):
        monkeypatch.setattr(security, "_simulate", Mock(side_effect=RuntimeError(SECRET)))
    if fault == "output":
        monkeypatch.setattr(security, "_simulate", Mock(return_value=SECRET))
    if fault == "plan":
        monkeypatch.setattr(planning, "plan", lambda *_: ())
    if fault == "next_request":
        monkeypatch.setattr(security, "_POLICY", {"Ramzy": "simulate.coordinate"})
    if fault == "terminal":
        transition = Snapshot.transition

        def fail(self, target, **changes):
            if target is Status.FAILED:
                raise RuntimeError(SECRET)
            return transition(self, target, **changes)

        monkeypatch.setattr(Snapshot, "transition", fail)
    approve(owner)
    event = log.read().events[-1]
    assert event.error_code == code and event.pending_step_id is None
    if fault == "terminal":
        assert (event.outcome, event.step_id, event.task_id) == ("ERROR", None, None)
    else:
        assert (event.outcome, event.step_id, event.agent) == ("FAILED", 0, "Ramzy")
        succeeded = fault in ("plan", "next_request")
        assert event.step_status == ("SUCCEEDED" if succeeded else "FAILED")
        assert event.decision == ("APPROVE_ONCE" if succeeded else None)
    assert SECRET not in repr(log.read())
    assert owner.get_pending_request() is runtime.get_active_task() is None


@pytest.mark.parametrize("capacity", [True, 0, -1, 4097, 1.0, "1", None])
def test_rejects_invalid_capacity(capacity):
    with pytest.raises(ValueError):
        ExecutionLog(capacity)


def test_capacity_eviction_and_immutable_reads():
    runtime, owner, log = setup(2)
    start(runtime)
    old = log.read()
    approve(owner)
    approve(owner)
    approve(owner)
    latest = log.read()
    assert latest.evicted == 2 and [e.sequence for e in latest.events] == [3, 4]
    assert old.evicted == 0 and [e.sequence for e in old.events] == [1]
    with pytest.raises(AttributeError):
        latest.events[0].outcome = "other"
    with pytest.raises(TypeError):
        latest.events[0] = None
    for event in latest.events:
        assert type(event) is ExecutionEvent
        assert all(value is None or type(value) in (str, int) for value in event)


@pytest.mark.parametrize("fault", ["append", "event", "clock"])
def test_ordinary_log_failure_preserves_result_and_attempt_count(monkeypatch, fault):
    runtime, owner, log = setup()
    simulator = Mock(wraps=security._simulate)
    monkeypatch.setattr(security, "_simulate", simulator)
    target, name = {"append": (log, "_append"), "event": (execution_log, "_event"),
                    "clock": (execution_log, "monotonic_ns")}[fault]
    with monkeypatch.context() as patch:
        patch.setattr(target, name, Mock(side_effect=RuntimeError(SECRET)))
        first = start(runtime, ("design",))
        assert first is runtime.get_active_task()
        request = owner.get_pending_request()
        after = owner.decide(request, YES)
        assert after is runtime.get_active_task()
        assert owner.decide(request, YES).code == "INVALID_DECISION"
    simulator.assert_called_once_with(request)
    if fault == "clock":
        assert len(log.read().events) == 3 and all(e.elapsed_ns is None for e in log.read().events)
    else:
        assert not log.read().events
    assert approve(owner).status == "COMPLETED"


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("phase", ["before_result", "after_commit"])
def test_interruption_outcome_is_unknown(monkeypatch, interrupt, phase):
    runtime, owner = create_runtime()
    fault = interrupt(SECRET)
    if phase == "before_result":
        monkeypatch.setattr(security, "_simulate", Mock(side_effect=fault))
    else:
        decide = owner.decide

        def lost_result(*args, **kwargs):
            decide(*args, **kwargs)
            raise fault

        owner = owner._replace(decide=lost_result)
    log = ExecutionLog()
    runtime, observed = observe(runtime, owner, log)
    start(runtime)
    stale = observed.get_pending_request()
    with pytest.raises(interrupt) as raised:
        observed.decide(stale, YES)
    assert raised.value is fault
    event = log.read().events[-1]
    assert event.outcome == "OUTCOME_UNKNOWN" and event.operation == "DECIDE"
    assert event.task_id is event.step_id is event.pending_step_id is event.decision is event.error_code is None
    assert SECRET not in repr(log.read())
    pending = observed.get_pending_request()
    if phase == "after_commit":
        assert pending is not None and pending.agent == "Architect"
    else:
        assert pending is None and start(runtime).status == "AWAITING_APPROVAL"


def test_busy_and_reentry_do_not_append(monkeypatch):
    runtime, owner, log = setup()
    start(runtime)
    entered, release = Event(), Event()
    simulate = security._simulate

    def callback(request):
        assert owner.decide(request, YES).code == "TASK_BUSY"
        entered.set()
        assert release.wait(5)
        return simulate(request)

    monkeypatch.setattr(security, "_simulate", callback)
    with ThreadPoolExecutor(1) as pool:
        worker = pool.submit(approve, owner)
        try:
            assert entered.wait(5)
            assert start(runtime).code == "TASK_BUSY"
            assert len(log.read().events) == 1
        finally:
            release.set()
        assert worker.result(timeout=5).status == "AWAITING_APPROVAL"
    assert [e.step_id for e in log.read().events] == [None, 0]


def test_observation_can_follow_a_later_decision_without_holding_runtime_guard(monkeypatch):
    runtime, owner, log = setup()
    start(runtime, ("design",))
    pause, release = Event(), Event()
    append = log._append

    def delayed(event):
        if event.step_id == 0:
            pause.set()
            assert release.wait(5)
        append(event)

    monkeypatch.setattr(log, "_append", delayed)
    with ThreadPoolExecutor(1) as pool:
        worker = pool.submit(approve, owner)
        try:
            assert pause.wait(5)
            assert approve(owner).status == "COMPLETED"
            assert runtime.get_active_task() is None
        finally:
            release.set()
        assert worker.result(timeout=5).status == "AWAITING_APPROVAL"
    events = log.read().events
    assert [e.sequence for e in events] == [1, 2, 3]
    assert [e.step_id for e in events] == [None, 1, 0]


def test_forged_return_values_are_not_copied():
    runtime, owner = create_runtime()
    snapshot = start(runtime)
    log = ExecutionLog()
    forged = [Error(SECRET, SECRET), snapshot._replace(history=(SECRET,)),
              snapshot._replace(task=snapshot.task._replace(task_id=SECRET))]
    for result in forged:
        observed, _ = observe(runtime._replace(submit_task=lambda: result), owner, log)
        assert observed.submit_task() is result
    assert not log.read().events


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt, SystemExit])
def test_interrupt_before_wrapper_body_does_not_disable_future_logging(interrupt):
    runtime, owner, log = setup()
    start(runtime)
    pending = owner.get_pending_request()

    def inject(frame, event, arg):
        if frame.f_code.co_name == "call" and frame.f_code.co_filename.endswith("execution_log.py"):
            raise interrupt()

    previous = sys.gettrace()
    try:
        sys.settrace(inject)
        with pytest.raises(interrupt):
            start(runtime)
    finally:
        sys.settrace(previous)
    assert owner.get_pending_request() is pending
    busy = start(runtime)
    assert type(busy) is Error and busy.code == "TASK_BUSY"
    assert len(log.read().events) == 1
    assert owner.decide(pending, YES).status == "AWAITING_APPROVAL"
    events = log.read().events
    assert [(e.sequence, e.operation) for e in events] == [(1, "SUBMIT"), (2, "DECIDE")]


def test_mixed_original_and_observed_reentry_skips_log_lock(monkeypatch):
    runtime, owner, log = setup()
    start(runtime)
    original_owner = create_runtime()[1]
    # Use the original owner belonging to this runtime, retained before wrapping.
    raw, raw_owner = create_runtime()
    observed, wrapped_owner = observe(raw, raw_owner, log)
    start(observed)
    append = Mock(side_effect=AssertionError("log lock entered from reentry"))
    monkeypatch.setattr(log, "_append", append)
    simulator = security._simulate

    def nested(request):
        assert raw_owner.decide(request, YES).code == "TASK_BUSY"
        assert wrapped_owner.decide(request, YES).code == "TASK_BUSY"
        raise KeyboardInterrupt()

    monkeypatch.setattr(security, "_simulate", nested)
    with pytest.raises(KeyboardInterrupt):
        raw_owner.decide(wrapped_owner.get_pending_request(), YES)
    append.assert_not_called()


def test_duplicate_observer_attachment_is_rejected():
    raw, owner = create_runtime()
    log = ExecutionLog()
    observed, wrapped = observe(raw, owner, log)
    with pytest.raises(ValueError):
        observe(observed, wrapped, log)


@pytest.mark.parametrize("fault", [RuntimeError, KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("point", [("c_return", "acquire"), ("c_call", "release")])
def test_log_lock_recovers_on_interruption_and_observer_failure(fault, point):
    runtime, owner, log = setup()

    def inject(frame, event, arg):
        if frame.f_code is log._locked.__code__ and (event, getattr(arg, "__name__", None)) == point:
            raise fault(SECRET)

    previous = sys.getprofile()
    try:
        sys.setprofile(inject)
        if fault is RuntimeError:
            assert start(runtime).status == "AWAITING_APPROVAL"
        else:
            with pytest.raises(fault):
                start(runtime)
    finally:
        sys.setprofile(previous)
    initial = runtime.get_active_task()
    assert initial.status == "AWAITING_APPROVAL"
    with ThreadPoolExecutor(1) as pool:
        reader = pool.submit(log.read)
        try:
            assert reader.result(timeout=5).evicted == 0
        finally:
            # Prevent a test regression from keeping the worker blocked.
            if log._lock._is_owned():
                log._lock.release()
    assert approve(owner).status == "AWAITING_APPROVAL"


def test_concurrent_readers_and_writers_share_one_bounded_buffer():
    log = ExecutionLog(8)

    def write_and_read(_):
        runtime, owner = observe(*create_runtime(), log)
        start(runtime)
        assert owner.decide(owner.get_pending_request(), NO).status == "DENIED"
        snap = log.read()
        sequences = [event.sequence for event in snap.events]
        assert sequences == list(range(snap.evicted + 1, snap.evicted + len(sequences) + 1))

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(write_and_read, range(40)))
    final = log.read()
    assert final.evicted == 72 and [e.sequence for e in final.events] == list(range(73, 81))
