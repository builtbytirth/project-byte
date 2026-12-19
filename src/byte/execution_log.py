"""Opt-in observations of M003 calls for trusted, in-process readers."""
from collections import deque
from collections.abc import Callable
from threading import RLock, local
from time import monotonic_ns
from typing import NamedTuple
from uuid import UUID

from .orchestration import Owner, Runtime
from .registry import DEFAULT
from .tasks import Error, Result, Snapshot, Step, Task


_ACTIONS = {(agent.agent_id, agent.action) for agent in DEFAULT}
_OUTCOMES = {"AWAITING_APPROVAL", "COMPLETED", "DENIED", "FAILED", "REJECTED"}
_STEP_STATUSES = {"SUCCEEDED", "FAILED", "DENIED"}
_OBSERVER_MARKER = object()
_ERROR_CODES = {
    "INVALID_TASK", "UNSUPPORTED_SCHEMA", "ADMISSION_FAILED", "UNSUPPORTED_CAPABILITY",
    "PREFLIGHT_FAILED", "SUBMISSION_FAILED", "INVALID_DECISION", "OWNER_DENIED",
    "INVALID_RESULT", "INVALID_PLAN", "SECURITY_ERROR", "WORKFLOW_ERROR", "RESULT_FAILED",
}


class ExecutionEvent(NamedTuple):
    schema_version: int
    sequence: int
    operation: str
    outcome: str
    elapsed_ns: int | None
    task_id: str | None = None
    step_id: int | None = None
    agent: str | None = None
    action: str | None = None
    step_status: str | None = None
    decision: str | None = None
    pending_step_id: int | None = None
    error_code: str | None = None


class LogSnapshot(NamedTuple):
    events: tuple[ExecutionEvent, ...]
    evicted: int


class ExecutionLog:
    """A caller-owned buffer with a fixed capacity of 1–4096 events."""

    def __init__(self, capacity: int = 256):
        if type(capacity) is not int or not 1 <= capacity <= 4096:
            raise ValueError("Expected an integer log capacity between 1 and 4096.")
        self._events: deque[ExecutionEvent] = deque(maxlen=capacity)
        self._lock = RLock()

    def _locked(self, operation: Callable):
        # Use the CPython ownership check for the same acquisition/release gaps
        # as M003. A reentrant caller must never release the outer call's lock.
        if self._lock._is_owned():
            raise RuntimeError("Reentrant execution log access.")
        try:
            self._lock.acquire()
            result = operation()
            self._lock.release()
        except BaseException:
            if self._lock._is_owned():
                self._lock.release()
            raise
        return result

    def read(self) -> LogSnapshot:
        """Copy the retained events and eviction count in insertion order."""
        def snapshot():
            last = self._events[-1].sequence if self._events else 0
            return LogSnapshot(tuple(self._events), last - len(self._events))

        return self._locked(snapshot)

    def _append(self, event: ExecutionEvent) -> None:
        def insert():
            sequence = self._events[-1].sequence + 1 if self._events else 1
            self._events.append(event._replace(sequence=sequence))

        self._locked(insert)


def _elapsed(start: int | None) -> int | None:
    if start is None:
        return None
    try:
        return max(0, monotonic_ns() - start)
    except Exception:
        return None


def _error_code(error: object) -> str | None:
    if type(error) is Error and type(error.code) is str and error.code in _ERROR_CODES:
        return error.code
    return None


def _step_fields(result: Snapshot, task_id: str, index: int) -> dict:
    record = result.coordination_result if index == 0 else (
        result.step_results[index - 1] if index <= len(result.step_results) else None)
    if (type(record) is not Result or type(record.status) is not str
            or record.status not in _STEP_STATUSES):
        return {}
    step = record.step
    if (type(step) is not Step or type(step.task_id) is not str or step.task_id != task_id
            or type(step.step_id) is not int or step.step_id != index
            or type(step.agent) is not str or type(step.action) is not str
            or (step.agent, step.action) not in _ACTIONS):
        return {}
    return dict(step_id=index, agent=step.agent, action=step.action, step_status=record.status)


def _event(operation: str, result: object, elapsed: int | None) -> ExecutionEvent | None:
    if type(result) is Error:
        code = _error_code(result)
        # TASK_BUSY can be a same-thread reentrant return while M003 owns its guard.
        if code is None:
            return None
        return ExecutionEvent(1, 0, operation, "ERROR", elapsed, error_code=code)
    if type(result) is not Snapshot or type(result.task) is not Task:
        return None

    outcome, task_id = result.status, result.task.task_id
    if (type(outcome) is not str or outcome not in _OUTCOMES
            or type(task_id) is not str or len(task_id) != 36 or str(UUID(task_id, version=4)) != task_id
            or type(result.history) is not tuple or any(type(s) is not str for s in result.history)):
        return None

    # Each AWAITING_APPROVAL marks a published step, starting with Ramzy.
    # A new pending step after decide belongs to the following call, even
    # when the current snapshot includes results from all earlier decisions.
    pending = outcome == "AWAITING_APPROVAL"
    last_requested = result.history.count("AWAITING_APPROVAL") - 1
    if not -1 <= last_requested <= 4 or (pending and last_requested < 0):
        return None
    decided = last_requested - 1 if pending else last_requested
    fields = {}
    if operation == "DECIDE" and decided >= 0:
        fields = _step_fields(result, task_id, decided)
    code = _error_code(result.error)
    decision = None
    if fields.get("step_status") == "SUCCEEDED":
        decision = "APPROVE_ONCE"
    elif fields.get("step_status") == "DENIED" and outcome == "DENIED" and code == "OWNER_DENIED":
        decision = "DENY"
    return ExecutionEvent(1, 0, operation, outcome, elapsed, task_id,
                          decision=decision, pending_step_id=last_requested if pending else None,
                          error_code=code, **fields)


def observe(runtime: Runtime, owner: Owner, log: ExecutionLog) -> tuple[Runtime, Owner]:
    """Wrap an existing trusted pair. The log itself holds no runtime callables."""
    if type(log) is not ExecutionLog:
        raise TypeError("Expected an ExecutionLog.")
    for name, call in (("Runtime", runtime.submit_task), ("Owner", owner.decide)):
        if getattr(call, "_byte_observer_marker", None) is _OBSERVER_MARKER:
            raise ValueError(f"{name} already has an execution log observer.")
    guard_owned = getattr(runtime.get_active_task, "_byte_guard_owned", None)
    if not callable(guard_owned):
        raise ValueError("Expected the original get_active_task from create_runtime().")
    in_call = local()

    def wrap(operation: str, invoke: Callable):
        def call(*args, **kwargs):
            # Nested invocation should see M003's normal reentry behavior.
            if getattr(in_call, "active", False) or guard_owned():
                return invoke(*args, **kwargs)
            try:
                in_call.active = True
                try:
                    start = monotonic_ns()
                except Exception:
                    start = None
                try:
                    result = invoke(*args, **kwargs)
                except (KeyboardInterrupt, SystemExit):
                    try:
                        log._append(ExecutionEvent(1, 0, operation, "OUTCOME_UNKNOWN", _elapsed(start)))
                    except Exception:
                        pass
                    raise
                try:
                    event = _event(operation, result, _elapsed(start))
                    if event is not None:
                        log._append(event)
                except Exception:
                    # Reporting is best effort and never re-invokes the operation.
                    pass
                return result
            finally:
                in_call.active = False
        # Mark the callable, not the Runtime tuple. Check both interfaces
        # because trusted setup can retain and mix original and wrapped pairs.
        call._byte_observer_marker = _OBSERVER_MARKER
        return call

    return (runtime._replace(submit_task=wrap("SUBMIT", runtime.submit_task)),
            owner._replace(decide=wrap("DECIDE", owner.decide)))
