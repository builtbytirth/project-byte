"""Synchronous trusted-process simulation. Only setup holds M002 owner access."""
from collections.abc import Callable
from json import dumps
from threading import RLock
from typing import NamedTuple

from . import planning, security
from .registry import DEFAULT, Agent, validate
from .tasks import Error, Result, Snapshot, Status, Step, StepStatus, admit


class Runtime(NamedTuple):
    submit_task: Callable[..., Snapshot | Error]
    get_active_task: Callable[[], Snapshot | Error | None]


class Owner(NamedTuple):
    get_pending_request: Callable[[], security.Request | Error | None]
    decide: Callable[[security.Request, security.Decision], Snapshot | Error]


_BUSY = Error("TASK_BUSY", "Runtime occupied.")
_INVALID = Error("INVALID_DECISION", "Expected the current request and a valid decision.")


class _Workflow:
    def __init__(self, snapshot: Snapshot, registry: tuple[Agent, ...],
                 boundary: security.Boundary):
        self.snapshot = snapshot
        self.registry = registry
        self.boundary = boundary
        coordinator = next(a for a in registry if a.role == "coordinator")
        self.step = Step(snapshot.task.task_id, 0, coordinator.capability,
                         coordinator.agent_id, coordinator.action)
        self.pending = None

    def request(self) -> Snapshot:
        task, step = self.snapshot.task, self.step
        parameters = (
            ("schema_version", str(task.schema_version)),
            ("task_id", task.task_id),
            ("step_id", str(step.step_id)),
            ("objective", task.objective),
            ("capability", step.capability),
            ("required_capabilities", dumps(task.required_capabilities, separators=(",", ":"))),
        )
        self.pending = self.boundary.submit(step.agent, step.action, parameters)
        self.snapshot = self.snapshot.transition(Status.AWAITING_APPROVAL)
        return self.snapshot

    def record(self, result: Result) -> None:
        if result.step.step_id == 0:
            self.snapshot = self.snapshot._replace(coordination_result=result)
        else:
            self.snapshot = self.snapshot._replace(
                step_results=self.snapshot.step_results + (result,))

    def stop(self, code: str) -> Snapshot:
        denied = code == "OWNER_DENIED"
        step = self.step
        # A failed completion transition must not duplicate a successful step.
        if (self.snapshot.coordination_result is None
                or step.step_id > len(self.snapshot.step_results)):
            self.record(Result(step, (StepStatus.DENIED if denied else StepStatus.FAILED).value))
        snap = self.snapshot
        skipped = tuple(Result(s, StepStatus.SKIPPED.value)
                        for s in snap.plan[len(snap.step_results):])
        message = "Owner denied the action." if denied else "Protected workflow failed."
        return snap.transition(Status.DENIED if denied else Status.FAILED,
                               error=Error(code, message, step.step_id, step.agent),
                               step_results=snap.step_results + skipped)

    def execute(self) -> Snapshot:
        coordinating = self.step.step_id == 0
        self.snapshot = self.snapshot.transition(
            Status.COORDINATING if coordinating else Status.EXECUTING)
        output = self.boundary.execute(self.pending)
        self.pending = None
        if (type(output) is not str
                or output != f"Simulated {self.step.action} for {self.step.agent}"):
            return self.stop("INVALID_RESULT")
        self.record(Result(self.step, StepStatus.SUCCEEDED.value, output))
        if coordinating:
            self.snapshot = self.snapshot.transition(Status.PLANNING)
            steps = planning.plan(self.snapshot.task, self.registry)
            if not planning.valid_plan(self.snapshot.task, self.registry, steps):
                return self.stop("INVALID_PLAN")
            self.snapshot = self.snapshot._replace(plan=steps)
        index = len(self.snapshot.step_results)
        if index == len(self.snapshot.plan):
            return self.snapshot.transition(Status.COMPLETED)
        self.step = self.snapshot.plan[index]
        return self.request()


def create_runtime(registry: tuple[Agent, ...] = DEFAULT) -> tuple[Runtime, Owner]:
    """Keep the decision function in trusted setup, outside the workflow."""
    validate(registry)
    # CPython's RLock exposes current-thread ownership even if acquire()
    # is interrupted before its return value can be saved.
    guard = RLock()
    unobserved = object()
    active = None

    def guarded(operation):
        # Never wait on a simulator calling back into the same runtime.
        def call(*args, **kwargs):
            nonlocal active
            if guard._is_owned():
                return _BUSY
            previous = unobserved
            try:
                if not guard.acquire(blocking=False):
                    return _BUSY
                previous = active
                result = operation(*args, **kwargs)
                # Release commits the operation. Another caller may now own it.
                guard.release()
            except BaseException:
                if guard._is_owned():
                    # Only a publication replaces the session tuple. Reads,
                    # invalid decisions and busy submissions leave it intact.
                    if previous is not unobserved and active is not previous:
                        active = None
                    guard.release()
                raise
            return result
        return call

    def admission_result(snapshot, status, code, message):
        try:
            return snapshot.transition(status, error=Error(code, message))
        except Exception:
            return Error(code, message)

    @guarded
    def submit_task(**fields):
        nonlocal active
        if active is not None:
            return _BUSY
        try:
            task = admit(**fields)
            if isinstance(task, Error):
                return task
            snapshot = Snapshot(task)
        except Exception:
            return Error("ADMISSION_FAILED", "Could not allocate task.")
        try:
            planning.preflight(task, registry)
        except LookupError:
            return admission_result(snapshot, Status.REJECTED,
                "UNSUPPORTED_CAPABILITY", "No unique specialist for every requirement.")
        except Exception:
            return admission_result(snapshot, Status.FAILED,
                "PREFLIGHT_FAILED", "Could not verify task requirements.")
        try:
            boundary, owner_decide = security.create_session()
            workflow = _Workflow(snapshot, registry, boundary)
            result = workflow.request()
        except Exception:
            return admission_result(snapshot, Status.FAILED,
                "SUBMISSION_FAILED", "Could not prepare coordination.")
        # Publish only a fully prepared pending session.
        active = workflow, owner_decide
        return result

    @guarded
    def decide(request, decision):
        nonlocal active
        if (active is None or request is not active[0].pending
                or (decision is not security.Decision.APPROVE_ONCE
                    and decision is not security.Decision.DENY)):
            return _INVALID

        # Detach before calling M002. Only a successful next request can
        # restore this session, even if constructing a failure result raises.
        workflow, owner_decide = active
        active = None
        try:
            try:
                owner_decide(request, decision)
                if decision is security.Decision.APPROVE_ONCE:
                    result = workflow.execute()
            except PermissionError:
                return workflow.stop("SECURITY_ERROR")
            except Exception:
                return workflow.stop("WORKFLOW_ERROR")
            if decision is security.Decision.DENY:
                return workflow.stop("OWNER_DENIED")
            if result.status == Status.AWAITING_APPROVAL:
                active = workflow, owner_decide
            return result
        except Exception:
            return Error("RESULT_FAILED", "Could not construct task result.")
        finally:
            if active is None:
                workflow.pending = None

    def guard_owned() -> bool:
        return guard._is_owned()

    get_active_task = guarded(lambda: active[0].snapshot if active else None)
    # Trusted observers can check this thread's ownership without acquiring
    # the guard, exposing the lock itself, or changing Runtime's fields.
    get_active_task._byte_guard_owned = guard_owned
    return (Runtime(submit_task, get_active_task),
            Owner(guarded(lambda: active[0].pending if active else None), decide))
