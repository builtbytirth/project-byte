"""Ordinary acceptance scenarios for the M005 simulation."""

import pytest

from byte import note_verification as note
from byte import security

YES, NO = security.Decision.APPROVE_ONCE, security.Decision.DENY


def coordinated():
    owner = note.create_note_workflow()
    first = owner.get_pending_request()
    assert (first.agent, first.action) == ("Ramzy", "simulate.coordinate")
    assert owner.decide(first, YES) is note.Outcome.AWAITING_NOTE
    second = owner.get_pending_request()
    assert (second.agent, second.action) == ("Developer", "simulate.create_note")
    assert dict(second.parameters) == {
        "destination": "sample-note.txt", "contents": "BYTE M005 sample note.\n"}
    return owner, second


def test_fixture_passes_using_two_approvals():
    owner, request = coordinated()
    assert not owner.get_outcome().done
    assert owner.decide(request, YES).done
    assert owner.get_outcome() is note.Outcome.VERIFIED
    assert owner.get_pending_request() is None


def test_worker_status_is_not_proof(monkeypatch):
    def write(workspace, key, text):
        workspace[key] = text
        return "Worker claims failure."

    monkeypatch.setattr(security, "_store_fictional_note", write)
    owner, request = coordinated()
    assert owner.decide(request, YES) is note.Outcome.VERIFIED


@pytest.mark.parametrize("result", ["missing", "wrong-key", "wrong-text", "truncated", "extra"])
def test_bad_results_do_not_pass_even_if_worker_says_done(monkeypatch, result):
    def write(workspace, key, text):
        if result == "wrong-key":
            workspace["other-note.txt"] = text
        if result == "wrong-text":
            workspace[key] = "Wrong note."
        if result == "truncated":
            workspace[key] = text.removesuffix("\n")
        if result == "extra":
            workspace[key] = text
            workspace["other-note.txt"] = text
        return "done"

    monkeypatch.setattr(security, "_store_fictional_note", write)
    owner, request = coordinated()
    assert owner.decide(request, YES) is note.Outcome.FAILED
    assert not owner.get_outcome().done


def test_preexisting_note_never_counts_as_new():
    owner, request = coordinated()
    contents = dict(request.parameters)["contents"]
    existing = {"sample-note.txt": contents}
    assert note._verify_note(request, existing, existing) is note.Outcome.FAILED


@pytest.mark.parametrize("deny_specialist", [False, True])
def test_denial_does_not_write_or_check(monkeypatch, deny_specialist):
    def must_not_run(*args):
        pytest.fail("Denied operations must not write or check.")

    monkeypatch.setattr(security, "_store_fictional_note", must_not_run)
    monkeypatch.setattr(note, "_verify_note", must_not_run)
    if deny_specialist:
        owner, request = coordinated()
    else:
        owner = note.create_note_workflow()
        request = owner.get_pending_request()
    assert owner.decide(request, NO) is note.Outcome.DENIED
    assert not owner.get_outcome().done
    assert owner.get_pending_request() is None


@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt, SystemExit])
def test_interrupted_or_unavailable_checker_leaves_unknown_without_retry(monkeypatch, error):
    attempts = []
    checks = []
    write_note = security._store_fictional_note

    def write(workspace, key, text):
        attempts.append(key)
        return write_note(workspace, key, text)

    def unavailable(request, before, after):
        checks.append((dict(before), dict(after)))
        raise error()

    monkeypatch.setattr(security, "_store_fictional_note", write)
    monkeypatch.setattr(note, "_verify_note", unavailable)
    owner, request = coordinated()
    if error is RuntimeError:
        assert owner.decide(request, YES) is note.Outcome.UNKNOWN
    else:
        with pytest.raises(error):
            owner.decide(request, YES)
    assert owner.get_outcome() is note.Outcome.UNKNOWN
    assert not owner.get_outcome().done
    assert owner.get_pending_request() is None
    assert attempts == ["sample-note.txt"]
    assert checks == [({}, {"sample-note.txt": "BYTE M005 sample note.\n"})]


def test_note_stays_outside_the_default_m002_action_set():
    boundary, _ = security.create_session()
    with pytest.raises(PermissionError):
        boundary.submit("Developer", "simulate.create_note")


def test_checker_receives_an_immutable_snapshot_and_original_request(monkeypatch):
    verify = note._verify_note
    observed = []

    def inspect(actual, before, after):
        observed.append(actual)
        with pytest.raises(TypeError):
            after["should-not-change"] = "not part of the note"
        return verify(actual, before, after)

    monkeypatch.setattr(note, "_verify_note", inspect)
    owner, request = coordinated()
    assert owner.decide(request, YES) is note.Outcome.VERIFIED
    assert len(observed) == 1 and observed[0] is request
