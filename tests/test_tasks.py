from uuid import UUID

import pytest

from byte.tasks import Error, Snapshot, Status, admit


def task(**changes):
    fields = dict(schema_version=1, objective="test", required_capabilities=("design",))
    return admit(**(fields | changes))


def test_identity_and_immutability():
    first = task()
    assert UUID(first.task_id).version == 4
    assert first.task_id != task().task_id
    assert len(task(objective="x" * 4096).objective) == 4096
    with pytest.raises(AttributeError):
        first.objective = ""
    with pytest.raises(TypeError):
        first.required_capabilities[0] = "review"


@pytest.mark.parametrize("fields", [
    {"task_id": "forged"}, {"agent": "Ramzy"}, {"action": "simulate.review"},
    {"schema_version": True}, {"schema_version": 2}, {"schema_version": "1"},
    *({"objective": v} for v in ("", "  ", None, "x" * 4097, "a\x1b", "a\u202e")),
    *({"required_capabilities": v} for v in (
        None, "review", [], (), ("",), ([],), ("review", "review"), tuple("abcde"))),
])
def test_invalid(fields):
    assert isinstance(task(**fields), Error)


def test_state_machine():
    s = Status
    valid = {
        s.CREATED: {s.AWAITING_APPROVAL, s.REJECTED, s.FAILED},
        s.AWAITING_APPROVAL: {s.COORDINATING, s.EXECUTING, s.DENIED, s.FAILED},
        s.COORDINATING: {s.PLANNING, s.FAILED},
        s.PLANNING: {s.AWAITING_APPROVAL, s.FAILED},
        s.EXECUTING: {s.AWAITING_APPROVAL, s.COMPLETED, s.FAILED},
    }
    for source in Status:
        snapshot = Snapshot(task(), (source,))
        for target in Status:
            if target in valid.get(source, set()):
                assert snapshot.transition(target).history == (source, target)
            else:
                with pytest.raises(ValueError):
                    snapshot.transition(target)
