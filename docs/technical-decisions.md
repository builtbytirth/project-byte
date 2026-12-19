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

## BYTE-M003 approved decisions

The owner approved TD-014 through TD-030 for the in-memory orchestration
foundation. TD-006, TD-010 through TD-013 and the existing M002 policy apply.

| ID | Approved decision |
| --- | --- |
| TD-014 | Generate UUID4 task identifiers internally. |
| TD-015 | Accept an inert objective and explicit ordered specialist capabilities. |
| TD-016 | Use a static immutable Python registry. |
| TD-017 | Resolve unique capability matches in owner-specified order. |
| TD-018 | Reject ambiguous registrations. |
| TD-019 | Reject repeated capabilities within a task. |
| TD-020 | Require one independently approved Ramzy coordination step per supported task. |
| TD-021 | Reject unsupported tasks at preflight before coordination. |
| TD-022 | Create a fresh M002 security session per supported task. |
| TD-023 | Advance one protected action per explicit owner approval. |
| TD-024 | Stop on failure or denial. Require a new task for another attempt. |
| TD-025 | Permit one active task per trusted runtime. |
| TD-026 | Aggregate existing results mechanically without another simulation. |
| TD-027 | Limit objectives to 4,096 characters and requirements to four distinct specialists. |
| TD-028 | Expose a Python interface and retain the existing CLI. |
| TD-029 | Use strictly validated versioned internal records. Defer TD-007 JSON transport. |
| TD-030 | Keep only active state in memory and return terminal results to the caller. |

## BYTE-M004 approved decisions

These decisions record the owner-approved structured execution logging
scope. SQLite, JSON transport and TOML configuration remain deferred.

| ID | Decision |
| --- | --- |
| TD-031 | Observe M003 through opt-in wrappers around its public submission and owner-decision calls. Preserve their existing authority and behavior. |
| TD-032 | Use immutable, versioned events with an explicit field allowlist and monotonic call timing. Project only the step addressed by the current decision from the observed result. |
| TD-033 | Keep events in a caller-owned bounded in-memory buffer with a visible eviction count and separate reader access. |
| TD-034 | Keep log synchronization outside orchestration. Define ordering by buffer insertion. The owner explicitly accepts omission of TASK_BUSY events because reporting them safely cannot be guaranteed when a call is reentrant or the logging lock is contended. |
| TD-035 | Treat observation as best effort. Ordinary logging failures preserve operation results. An interrupted call propagates with an unknown observed outcome and no replay or retry. |

## BYTE-M005 decisions

- Reuse the M002 approval mechanism with two separate owner decisions: Ramzy
  coordination, then one fixed fictional in-memory note. The ordinary M002
  session does not acquire the note action.
- Keep execution and verification separate. Derive the verifier's expected
  state from the exact approved request, not a worker status or M004 event.
- Treat an indeterminate result as unknown. Retain no durable workspace or
  result and do not retry without a new owner-reviewed attempt.
