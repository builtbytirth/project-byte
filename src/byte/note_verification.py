"""M005: verify one fixed fictional note without touching the real filesystem."""

from collections.abc import Callable, Mapping
from enum import Enum
from threading import RLock
from typing import NamedTuple

from . import security


class Outcome(Enum):
    AWAITING_COORDINATION = "awaiting_coordination"
    AWAITING_NOTE = "awaiting_note"
    VERIFIED = "verified"
    FAILED = "failed"
    DENIED = "denied"
    UNKNOWN = "unknown"

    @property
    def done(self) -> bool:
        return self is Outcome.VERIFIED


class NoteOwner(NamedTuple):
    get_pending_request: Callable[[], security.Request | None]
    decide: Callable[[security.Request, security.Decision], Outcome]
    get_outcome: Callable[[], Outcome]


def _verify_note(request: security.Request, before: Mapping[str, str],
                 after: Mapping[str, str]) -> Outcome:
    expected = dict(request.parameters)
    destination, contents = expected["destination"], expected["contents"]
    if before or dict(after) != {destination: contents}:
        return Outcome.FAILED
    return Outcome.VERIFIED


def create_note_workflow() -> NoteOwner:
    """Trusted setup obtains owner access to this one synchronous attempt."""
    boundary, owner_decide, read_snapshot = security._create_note_session()
    guard = RLock()
    pending = boundary.submit("Ramzy", "simulate.coordinate",
                              (("workflow", "m005.verify_fictional_note"),))
    outcome = Outcome.AWAITING_COORDINATION

    def get_pending_request() -> security.Request | None:
        with guard:
            if outcome in (Outcome.AWAITING_COORDINATION, Outcome.AWAITING_NOTE):
                return pending
            return None

    def get_outcome() -> Outcome:
        with guard:
            return outcome

    def decide(request: security.Request, decision: security.Decision) -> Outcome:
        nonlocal pending, outcome
        with guard:
            if (outcome not in (Outcome.AWAITING_COORDINATION, Outcome.AWAITING_NOTE)
                    or request is not pending
                    or (decision is not security.Decision.APPROVE_ONCE
                        and decision is not security.Decision.DENY)):
                raise PermissionError("Expected the current request and a valid decision.")

            coordinating = outcome is Outcome.AWAITING_COORDINATION
            # Do not advertise a live pending approval after execution starts.
            # If BaseException propagates, callers can still read UNKNOWN.
            outcome = Outcome.UNKNOWN
            pending = None
            try:
                owner_decide(request, decision)
                if decision is security.Decision.DENY:
                    outcome = Outcome.DENIED
                    return outcome

                if coordinating:
                    if boundary.execute(request) != "Simulated simulate.coordinate for Ramzy":
                        outcome = Outcome.FAILED
                        return outcome
                    pending = boundary.submit("Developer", security._NOTE_ACTION,
                                              security._NOTE_PARAMETERS)
                    outcome = Outcome.AWAITING_NOTE
                    return outcome

                before = read_snapshot()
                boundary.execute(request)  # The worker's status is not evidence.
                verdict = _verify_note(request, before, read_snapshot())
                if verdict is Outcome.VERIFIED or verdict is Outcome.FAILED:
                    outcome = verdict
            except Exception:
                # Includes an unavailable checker; never rerun a worker here.
                return outcome
            return outcome

    return NoteOwner(get_pending_request, decide, get_outcome)
