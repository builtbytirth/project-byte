"""Immutable M003 contracts. Only trusted admission allocates task IDs."""
from enum import StrEnum
from typing import NamedTuple
from unicodedata import category
from uuid import uuid4


class Status(StrEnum):
    CREATED = "CREATED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    COORDINATING = "COORDINATING"
    PLANNING = "PLANNING"
    EXECUTING = "EXECUTING"
    COMPLETED = "COMPLETED"
    DENIED = "DENIED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class StepStatus(StrEnum):
    SUCCEEDED = "SUCCEEDED"
    DENIED = "DENIED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class Task(NamedTuple):
    schema_version: int
    task_id: str
    objective: str
    required_capabilities: tuple[str, ...]


class Step(NamedTuple):
    task_id: str
    step_id: int
    capability: str
    agent: str
    action: str


class Result(NamedTuple):
    step: Step
    status: str
    output: str | None = None


class Error(NamedTuple):
    code: str
    message: str
    step_id: int | None = None
    agent: str | None = None


class Snapshot(NamedTuple):
    task: Task
    history: tuple[str, ...] = (Status.CREATED.value,)
    plan: tuple[Step, ...] = ()
    coordination_result: Result | None = None
    step_results: tuple[Result, ...] = ()
    error: Error | None = None

    @property
    def status(self) -> str:
        return self.history[-1]

    def transition(self, target: Status, **changes):
        s = Status
        allowed = {
            s.CREATED: (s.REJECTED, s.AWAITING_APPROVAL),
            s.AWAITING_APPROVAL: (s.DENIED, s.COORDINATING, s.EXECUTING),
            s.COORDINATING: (s.PLANNING,),
            s.PLANNING: (s.AWAITING_APPROVAL,),
            s.EXECUTING: (s.AWAITING_APPROVAL, s.COMPLETED),
        }
        if (type(target) is not Status or self.status not in allowed
                or target not in (*allowed[self.status], s.FAILED)):
            raise ValueError("Illegal task transition")
        return self._replace(history=self.history + (target.value,), **changes)


def admit(*, schema_version=None, objective=None, required_capabilities=None,
          **unknown) -> Task | Error:
    invalid = Error("INVALID_TASK", "Invalid task fields or requirements.")
    if unknown:
        return invalid
    if type(schema_version) is not int or schema_version != 1:
        return Error("UNSUPPORTED_SCHEMA", "Expected schema version 1.")
    if (type(objective) is not str or not 1 <= len(objective) <= 4096
            or not objective.strip()
            or any(category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in objective)):
        return invalid
    caps = required_capabilities
    if (type(caps) is not tuple or not 1 <= len(caps) <= 4
            or any(type(c) is not str or not c.strip() for c in caps)
            or len(set(caps)) != len(caps)):
        return invalid
    return Task(1, str(uuid4()), objective, caps)
