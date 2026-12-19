"""Process-local BYTE-M002 simulation. Only trusted setup receives owner access."""

from collections.abc import Callable, Mapping
from enum import Enum
from threading import Lock
from types import MappingProxyType
from typing import NamedTuple, Protocol


# The M005 session alone can approve this fixed, fictional in-memory action.
_NOTE_ACTION = "simulate.create_note"
_NOTE_KEY = "sample-note.txt"
_NOTE_TEXT = "BYTE M005 sample note.\n"
_NOTE_PARAMETERS = (("destination", _NOTE_KEY), ("contents", _NOTE_TEXT))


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

    def _check_action(self, agent: str, action: str) -> None:
        _check_policy(agent, action)

    def _check_payload(self, action: str, parameters: tuple[tuple[str, str], ...]) -> None:
        # Ordinary M002 simulation does not interpret immutable request parameters.
        pass

    def _run(self, request: Request) -> str:
        return _simulate(request)

    def submit(self, agent: str, action: str,
               parameters: tuple[tuple[str, str], ...] = ()) -> Request:
        self._check_action(agent, action)
        if type(parameters) is not tuple or any(
            type(pair) is not tuple or len(pair) != 2
            or type(pair[0]) is not str or not pair[0]
            or type(pair[1]) is not str
            for pair in parameters
        ):
            raise ValueError("Expected immutable string key/value pairs")
        if len(dict(parameters)) != len(parameters):
            raise ValueError("Duplicate parameter name")
        self._check_payload(action, parameters)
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
            self._check_action(request.agent, request.action)
            self._check_payload(request.action, request.parameters)
            # Consume before releasing the lock, even if simulation later fails.
            del self._approved[request.request_id]
        return self._run(request)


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



def _store_fictional_note(workspace: dict[str, str], destination: str, contents: str) -> str:
    """Trusted in-memory fixture only; never overwrite an existing note."""
    if destination not in workspace:
        workspace[destination] = contents
    return "Simulation finished."


class _NoteEngine(_Engine):
    def __init__(self) -> None:
        super().__init__()
        self._workspace: dict[str, str] = {}

    def _check_action(self, agent: str, action: str) -> None:
        if (type(agent) is not str or type(action) is not str
                or (agent, action) not in (("Ramzy", "simulate.coordinate"),
                                           ("Developer", _NOTE_ACTION))):
            raise PermissionError("Unauthorized note action")

    def _check_payload(self, action: str, parameters: tuple[tuple[str, str], ...]) -> None:
        if action == _NOTE_ACTION and parameters != _NOTE_PARAMETERS:
            raise ValueError("Expected the fixed fictional note")

    def _run(self, request: Request) -> str:
        if request.action != _NOTE_ACTION:
            return super()._run(request)
        expected = dict(request.parameters)
        return _store_fictional_note(self._workspace, expected["destination"],
                                     expected["contents"])

    def snapshot(self) -> Mapping[str, str]:
        return MappingProxyType(self._workspace.copy())


def _create_note_session() -> tuple[Boundary, Callable[[Request, Decision], None],
                                    Callable[[], Mapping[str, str]]]:
    """Trusted M005 setup. No caller-supplied executor, workspace, or verifier."""
    engine = _NoteEngine()
    return Boundary(engine.submit, engine.execute), engine.decide, engine.snapshot
