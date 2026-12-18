# BYTE technical decisions

The owner approved TD-001 through TD-013. BYTE-M001 establishes the local Python runtime, CLI and test setup. The other decisions guide later work and do not grant any permissions.

| ID | Approved decision | Scope |
| --- | --- | --- |
| TD-001 | Use Python 3.12. | M001 |
| TD-002 | Keep the virtual environment in the project root at `.venv/`. | M001 |
| TD-003 | Use `pyproject.toml` for Python project metadata and tool settings. | M001 |
| TD-004 | Provide a command-line interface. | M001 |
| TD-005 | Use SQLite for persistence. | Future |
| TD-006 | Implement custom synchronous orchestration in Python. | Future |
| TD-007 | Exchange versioned JSON messages and validate them strictly. | Future |
| TD-008 | Store static application configuration in TOML. | Future |
| TD-009 | Use pytest for automated tests. | M001 |
| TD-010 | Centralize permission checks and deny access by default. | Future |
| TD-011 | Require human approval before every protected action. | All milestones |
| TD-012 | Use deterministic simulated agents. | Future |
| TD-013 | Keep BYTE completely separate from OpenClaw. | All milestones |

## BYTE-M002 implementation scope

TD-010 and TD-011 apply to every simulated action. TD-012 uses deterministic
identity labels only. TD-013 remains in force. The owner approved the
[request-specific policy and matrix](architecture.md#10-byte-m002-security-and-permission-foundation).
The engine uses process-local state without persistence, external tools or agents.
