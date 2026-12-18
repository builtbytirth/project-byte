"""Process-local BYTE-M002 simulation. Only trusted setup receives owner access."""

from collections.abc import Callable
from enum import Enum
from threading import Lock
from types import MappingProxyType
from typing import NamedTuple, Protocol


_POLICY = MappingProxyType({
    "Ramzy": "simulate.coordinate",
    "Architect": "simulate.design",
    "Developer": "simulate.implement",
    "Researcher": "simulate.research",
    "Reviewer": "simulate.review",
})


class Decision(Enum):
    APPROVE_ONCE = "Approve Once"
    DENY = "Deny"


class Request(NamedTuple):
    request_id: int
    agent: str
    action: str
    parameters: tuple[tuple[str, str], ...]


def _check_policy(agent: str, action: str) -> None:
    if (type(agent) is not str or type(action) is not str
            or _POLICY.get(agent) != action):
        raise PermissionError("Unauthorized agent or action")


def _simulate(request: Request) -> str:
    return f"Simulated {request.action} for {request.agent}"


class _Engine:
    """Keep policy checks and approval transitions within one session."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._next_id = 1
        self._pending: dict[int, Request] = {}
        self._approved: dict[int, Request] = {}

    def submit(self, agent: str, action: str,
               parameters: tuple[tuple[str, str], ...] = ()) -> Request:
        _check_policy(agent, action)
        if type(parameters) is not tuple or any(
            type(pair) is not tuple or len(pair) != 2
            or type(pair[0]) is not str or not pair[0]
            or type(pair[1]) is not str
            for pair in parameters
        ):
            raise ValueError("Expected immutable string key/value pairs")
        if len(dict(parameters)) != len(parameters):
            raise ValueError("Duplicate parameter name")
        with self._lock:
            request = Request(self._next_id, agent, action, parameters)
            self._next_id += 1
            self._pending[request.request_id] = request
            return request

    @staticmethod
    def _require_exact(records: dict[int, Request], request: Request) -> None:
        # Object identity also rejects copies and matching IDs from other sessions.
        if (type(request) is not Request or type(request.request_id) is not int
                or records.get(request.request_id) is not request):
            raise PermissionError("Request invalid or unavailable")

    def decide(self, request: Request, decision: Decision) -> None:
        with self._lock:
            self._require_exact(self._pending, request)
            if decision is not Decision.APPROVE_ONCE and decision is not Decision.DENY:
                raise PermissionError("Invalid owner decision")
            del self._pending[request.request_id]
            if decision is Decision.APPROVE_ONCE:
                self._approved[request.request_id] = request

    def execute(self, request: Request) -> str:
        with self._lock:
            self._require_exact(self._approved, request)
            _check_policy(request.agent, request.action)
            # Consume before releasing the lock, even if simulation later fails.
            del self._approved[request.request_id]
        return _simulate(request)


class _Submit(Protocol):
    def __call__(self, agent: str, action: str,
                 parameters: tuple[tuple[str, str], ...] = ()) -> Request: ...


class Boundary(NamedTuple):
    submit: _Submit
    execute: Callable[[Request], str]


def create_session() -> tuple[Boundary, Callable[[Request, Decision], None]]:
    """Trusted setup retains the decision function and shares only the boundary."""
    engine = _Engine()
    return Boundary(engine.submit, engine.execute), engine.decide
