from unittest.mock import Mock

import pytest

from byte import note_verification as note
from byte import security, voice_pilot as pilot


def run(answers, *, transcript=pilot.PHRASE):
    received = iter(answers)
    output = []
    listen = Mock(return_value=transcript)
    speak = Mock()
    create = Mock(wraps=note.create_note_workflow)
    result = pilot.run_pilot(lambda _: next(received), output.append,
                             listen=listen, speak=speak, workflow_factory=create)
    return result, output, listen, speak, create


def test_cancel_before_listening():
    result, _, listen, speak, create = run(["q"])
    assert result is None
    listen.assert_not_called()
    create.assert_not_called()
    speak.assert_not_called()


@pytest.mark.parametrize("transcript", ["", "approve", "run the sample note check and send email"])
def test_unrecognized_speech_never_creates_an_attempt(transcript):
    result, _, listen, speak, create = run([""], transcript=transcript)
    assert result is None
    listen.assert_called_once_with()
    create.assert_not_called()
    speak.assert_not_called()


def test_two_typed_approvals_are_required_after_speech():
    result, output, listen, speak, create = run(["", "APPROVE", "APPROVE"])
    assert result is note.Outcome.VERIFIED
    assert any("Heard:" in item for item in output)
    assert any("sample-note.txt" in item for item in output)
    assert any("BYTE M005 sample note." in item for item in output)
    listen.assert_called_once_with()
    create.assert_called_once_with()
    speak.assert_called_once_with(note.Outcome.VERIFIED)


@pytest.mark.parametrize("answers", [["", ""], ["", "APPROVE", "yes"]])
def test_declining_either_approval_never_calls_the_writer(monkeypatch, answers):
    write = Mock()
    monkeypatch.setattr(security, "_store_fictional_note", write)
    result, _, _, speak, _ = run(answers)
    assert result is note.Outcome.DENIED
    write.assert_not_called()
    speak.assert_called_once_with(note.Outcome.DENIED)


def test_worker_claim_cannot_make_the_pilot_say_verified(monkeypatch):
    monkeypatch.setattr(security, "_store_fictional_note", Mock(return_value="done"))
    result, _, _, speak, _ = run(["", "APPROVE", "APPROVE"])
    assert result is note.Outcome.FAILED
    speak.assert_called_once_with(note.Outcome.FAILED)


def test_unavailable_verifier_is_spoken_as_unknown_without_retry(monkeypatch):
    worker = Mock(wraps=security._store_fictional_note)
    monkeypatch.setattr(security, "_store_fictional_note", worker)
    monkeypatch.setattr(note, "_verify_note", Mock(side_effect=RuntimeError))
    result, _, _, speak, _ = run(["", "APPROVE", "APPROVE"])
    assert result is note.Outcome.UNKNOWN
    assert worker.call_count == 1
    speak.assert_called_once_with(note.Outcome.UNKNOWN)


def test_text_mode_does_not_invoke_audio():
    answers = iter([pilot.PHRASE, "APPROVE", "APPROVE"])
    assert pilot.run_pilot(lambda _: next(answers), lambda _: None) is note.Outcome.VERIFIED


def test_native_adapter_invokes_only_fixed_arguments_and_keeps_cue_visible(tmp_path, monkeypatch):
    native = tmp_path / "ByteLocalVoice.exe"
    native.touch()
    run_process = Mock(return_value=Mock(stdout="sample note\n"))
    monkeypatch.setattr(pilot.subprocess, "run", run_process)
    adapter = pilot.WindowsSpeech(str(native))
    assert adapter.listen() == "sample note"
    adapter.speak(note.Outcome.VERIFIED)
    assert [call.args[0] for call in run_process.call_args_list] == [
        [str(native), "listen"], [str(native), "speak", "verified"]]
    assert all("stderr" not in call.kwargs for call in run_process.call_args_list)


@pytest.mark.parametrize("path", [None, "ByteLocalVoice.exe", "/tmp/unrelated.exe"])
def test_missing_or_unexpected_native_helper_is_not_launched(path):
    with pytest.raises(ValueError):
        pilot.WindowsSpeech(path)


@pytest.mark.parametrize("error", [EOFError, KeyboardInterrupt])
def test_cancel_at_second_prompt_reports_no_further_approval(monkeypatch, error):
    write = Mock()
    monkeypatch.setattr(security, "_store_fictional_note", write)
    read = Mock(side_effect=["", "APPROVE", error()])
    output, speak = [], Mock()
    assert pilot.run_pilot(read, output.append, listen=lambda: pilot.PHRASE,
                           speak=speak) is None
    assert "Canceled. No further approval was submitted." in output[-1]
    assert read.call_count == 3
    write.assert_not_called()
    speak.assert_not_called()


def test_interrupt_at_coordination_publication_stops_before_second_prompt(monkeypatch):
    write = Mock()
    monkeypatch.setattr(security, "_store_fictional_note", write)
    owner = note.create_note_workflow()

    def interrupted_decision(request, decision):
        assert owner.decide(request, decision) is note.Outcome.AWAITING_NOTE
        raise KeyboardInterrupt

    read = Mock(side_effect=["", "APPROVE"])
    output, speak = [], Mock()
    proxy = owner._replace(decide=interrupted_decision)
    outcome = pilot.run_pilot(read, output.append, listen=lambda: pilot.PHRASE,
                             speak=speak, workflow_factory=lambda: proxy)
    assert outcome is note.Outcome.UNKNOWN
    assert read.call_count == 2
    assert output[-1] == "Unknown. Do not retry automatically."
    write.assert_not_called()
    speak.assert_not_called()


def test_canceling_speech_preserves_the_verified_result():
    read = Mock(side_effect=["", "APPROVE", "APPROVE"])
    output = []
    speak = Mock(side_effect=KeyboardInterrupt)
    assert pilot.run_pilot(read, output.append, listen=lambda: pilot.PHRASE,
                           speak=speak) is note.Outcome.VERIFIED
    assert output[-2:] == [
        "Verified. The fictional note matches exactly.",
        "Speech canceled; the result above is unchanged.",
    ]


def test_native_helper_timeout_does_not_open_an_approval():
    read = Mock(return_value="")
    output, speak, create = [], Mock(), Mock()
    listen = Mock(side_effect=pilot.subprocess.TimeoutExpired("ByteLocalVoice.exe", 24))
    assert pilot.run_pilot(read, output.append, listen=listen, speak=speak,
                           workflow_factory=create) is None
    read.assert_called_once()
    listen.assert_called_once()
    create.assert_not_called()
    speak.assert_not_called()
