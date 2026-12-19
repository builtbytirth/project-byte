"""Push-to-talk presentation for the offline M005 demonstration only."""

import argparse
from collections.abc import Callable
from pathlib import Path
import os
import subprocess

from .note_verification import Outcome, create_note_workflow
from .security import Decision

PHRASE = "sample note"
_MESSAGES = {
    Outcome.VERIFIED: "Verified. The fictional note matches exactly.",
    Outcome.FAILED: "Failed. The fictional note could not be verified.",
    Outcome.DENIED: "Denied. No note was written.",
    Outcome.UNKNOWN: "Unknown. Do not retry automatically.",
}


def run_pilot(read=input, display=print, *, listen: Callable[[], str] | None = None,
              speak: Callable[[Outcome], None] | None = None,
              workflow_factory=create_note_workflow) -> Outcome | None:
    """Explicitly capture once, preview, then require two typed decisions."""
    interrupted = False
    try:
        if listen is None:
            transcript = read(f"Type the demo phrase ({PHRASE}), or press Enter to cancel: ")
        else:
            selection = read(f"Press Enter to listen once for '{PHRASE}', or Q to cancel: ")
            if selection.strip():
                display("Canceled. Microphone not started.")
                return None
            try:
                transcript = listen()
            except (OSError, ValueError, subprocess.SubprocessError):
                display("Speech unavailable. No action started. Use --text to try without audio.")
                return None

        display(f"Heard: {ascii(transcript[:160])}")
        normalized = " ".join(transcript.casefold().split()).rstrip(".!?")
        if normalized not in (PHRASE, "ramzy " + PHRASE,
                              "run the sample note check", "ramzy run the sample note check"):
            display("Phrase not recognized. No action started.")
            return None

        owner = workflow_factory()
        outcome = owner.get_outcome()
        for stage in ("1. Ramzy coordination", "2. Developer simulated note"):
            request = owner.get_pending_request()
            if request is None:
                break
            display(f"{stage}: {request.agent} / {request.action}")
            for key, value in request.parameters:
                display(f"  {key}: {value!r}")
            answer = read("Type APPROVE to approve this exact simulated request; Enter denies: ")
            decision = Decision.APPROVE_ONCE if answer.strip() == "APPROVE" else Decision.DENY
            try:
                outcome = owner.decide(request, decision)
            except KeyboardInterrupt:
                interrupted = True
                outcome = owner.get_outcome()
                break
            if outcome in _MESSAGES:
                break
    except (EOFError, KeyboardInterrupt):
        display("Canceled. No further approval was submitted. No automatic retry.")
        return None

    if outcome not in _MESSAGES:
        outcome = Outcome.UNKNOWN
    display(_MESSAGES[outcome])
    if speak is not None and not interrupted:
        try:
            speak(outcome)
        except KeyboardInterrupt:
            display("Speech canceled; the result above is unchanged.")
        except (OSError, ValueError, subprocess.SubprocessError):
            display("Voice output unavailable; the result above is unchanged.")
    return outcome


class WindowsSpeech:
    """One local Windows helper per listen or fixed spoken receipt; no background listener."""

    def __init__(self, executable: str | None):
        if not executable:
            raise ValueError("Set BYTE_VOICE_HELPER to the locally built ByteLocalVoice.exe.")
        path = Path(executable)
        if not path.is_absolute() or path.name.casefold() != "bytelocalvoice.exe":
            raise ValueError("Expected the absolute path to ByteLocalVoice.exe.")
        self.executable = str(path.resolve(strict=True))
        if not Path(self.executable).is_file():
            raise ValueError("The Windows speech helper is not a file.")

    def _call(self, *args: str) -> str:
        # Leave stderr visible for the listening cue; stdout is phrase text only.
        result = subprocess.run(
            [self.executable, *args], stdout=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", check=True, timeout=24)
        return result.stdout.strip()

    def listen(self) -> str:
        return self._call("listen")

    def speak(self, outcome: Outcome) -> None:
        self._call("speak", outcome.value)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", action="store_true", help="No microphone or spoken output")
    args = parser.parse_args()
    if args.text:
        run_pilot()
        return 0
    try:
        speech = WindowsSpeech(os.environ.get("BYTE_VOICE_HELPER"))
    except (OSError, ValueError, subprocess.SubprocessError):
        print("Set BYTE_VOICE_HELPER to the locally built ByteLocalVoice.exe, or use --text.")
        return 1
    run_pilot(listen=speech.listen, speak=speech.speak)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
