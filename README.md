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
