# project-byte
A self-hosted personal AI ecosystem for learning, automation, and multi-agent collaboration.

## Local development

BYTE-M001 provides a startup check and command-line help. Both exit immediately.
See the [approved technical decisions](docs/technical-decisions.md) for scope.

Use Python 3.12 on Linux and run commands from the repository root. The existing
`.venv` contains pytest and its dependencies. For a fresh checkout without
a virtual environment, create one with `python3.12 -m venv .venv`. The CLI
uses only the standard library. Tests require the packages pinned in
`requirements-dev.txt` to be provisioned in that environment.

Run the CLI directly from the source tree without installing the project.

```bash
PYTHONPATH=src .venv/bin/python -m byte
PYTHONPATH=src .venv/bin/python -m byte --help
```

With no arguments, the CLI prints `BYTE CLI started.` and exits with status 0.
Help also exits with status 0. Unsupported arguments produce an error on
standard error and exit with status 2.

Check the environment and run the test suite offline.

```bash
.venv/bin/python -m pip --disable-pip-version-check check
.venv/bin/python -m pytest -q
```

BYTE-M002 adds an in-memory [permission simulation](docs/architecture.md#10-byte-m002-security-and-permission-foundation)
with request-specific owner decisions. The CLI remains unchanged. The offline
pytest command above covers both milestones.

## BYTE-M003 orchestration

M003 adds a synchronous Python interface for one active task per runtime.
This is a trusted-process simulation. It provides no production security
boundary, authenticated identities, real specialist work or persistent records.
The CLI and offline validation commands above still apply.

Trusted setup keeps the owner interface private. For example, submit a task
and inspect the first request in a local Python session with PYTHONPATH=src.

```python
from byte.orchestration import create_runtime
from byte.security import Decision

runtime, owner = create_runtime()
snapshot = runtime.submit_task(
    schema_version=1,
    objective="Simulate design and review",
    required_capabilities=("design", "review"),
)
request = owner.get_pending_request()
print(request)
```

After reviewing the entire request, the owner can explicitly call
`owner.decide(request, Decision.APPROVE_ONCE)` or
`owner.decide(request, Decision.DENY)`. Each approval attempts exactly
one action. Inspect the next request separately after each successful step.
Keep the returned terminal snapshot if needed. Public status values are plain
strings. Check for a structured Error when admission or result construction
fails.

On CPython 3.12, a single KeyboardInterrupt or SystemExit during guarded
processing propagates and discards work started by that call, provided
exception cleanup can run. An untouched pending request stays pending.
Releasing the runtime lock commits the operation. An interruption after
release can prevent delivery of the result even though the operation took
effect. Inspect the active task and pending request before proceeding.
Never assume an interrupted action did not run. A discarded workflow
requires a new task and fresh approvals.
See the [M003 lifecycle](docs/architecture.md#11-byte-m003-orchestration)
for task fields, errors and limitations.

## BYTE-M004 execution logging

Trusted setup can opt in to bounded, in-memory logging for submissions and
owner decisions. Give readers only the log, and keep the owner interface private.

```python
from byte.execution_log import ExecutionLog, observe
from byte.orchestration import create_runtime

log = ExecutionLog(capacity=256)
runtime, owner = observe(*create_runtime(), log)
runtime.submit_task(schema_version=1, objective="Simulate review",
                    required_capabilities=("review",))
observations = log.read()
print(observations.events, observations.evicted)
```

Read the [M004 event schema and limits](docs/architecture.md#12-byte-m004-execution-logging)
before interpreting events. Operation outcomes can be unknown after an
interruption. Sequence numbers reflect insertion order.

## BYTE voice pilot (one fictional note)

This optional pilot presents the M005 simulation on a Windows PC. It uses a
locally built native helper, not a PowerShell script, and does not need an
execution-policy change. See [Windows helper build](docs/voice-pilot.md).
From the Windows-connected Ubuntu/WSL terminal in the repository root:

    BYTE_VOICE_HELPER=/absolute/path/to/ByteLocalVoice.exe PYTHONPATH=src .venv/bin/python -m byte.voice_pilot

Press Enter to listen once, wait for **Listening now**, then say **sample note**.
A Medium or High exact phrase match can display a proposal, never approve it.
A Low match or timeout starts no attempt. Read the two on-screen requests and
type APPROVE separately at each step, or press Enter to deny it. Ramzy speaks the
independent verifier's outcome, not a worker's status.

For a no-audio preview use PYTHONPATH=src .venv/bin/python -m byte.voice_pilot --text.
No raw audio is saved by BYTE. No cloud speech, real note files, startup service,
or changes to approval rules are part of this pilot.
