# BYTE-M004 acceptance criteria

| ID | Acceptance criterion |
| --- | --- |
| M004-AC-001 | Establish the 255-test M003 baseline at main commit `94f2f79`. |
| M004-AC-002 | Implement on `feature/byte-m004-execution-logging`. |
| M004-AC-003 | Produce versioned, immutable events only when the caller opts in. |
| M004-AC-004 | Enforce bounded caller-owned retention. Reads provide immutable events and an accurate eviction count. |
| M004-AC-005 | Preserve M002 and M003 interfaces, policies, execution behavior and CLI behavior. |
| M004-AC-006 | Access to the log grants no execution or authorization authority. |
| M004-AC-007 | Exclude objectives, credentials, raw requests, outputs and exception messages from events. |
| M004-AC-008 | Project only supported outcomes from the current observed result. Exclude cumulative step duplicates and unsupported execution claims. |
| M004-AC-009 | Measure call duration using a monotonic clock. |
| M004-AC-010 | Propagate interruptions and distinguish an unobserved outcome from a reported failure or denial. |
| M004-AC-011 | Ordinary observation failures preserve the original operation result without retry or permission changes. |
| M004-AC-012 | Keep log locks outside the orchestration guard and verify concurrency and observation ordering. Omit TASK_BUSY events, as explicitly accepted by the owner, to preserve nonblocking behavior and avoid logging while a reentrant caller owns the guard. |
| M004-AC-013 | Document the schema, retention, privacy, failure behavior and interruption limitations. |
| M004-AC-014 | Record the M004 technical decisions and numbered acceptance criteria. |
| M004-AC-015 | Preserve the 255 baseline tests and add targeted M004 regressions. |
| M004-AC-016 | Independently verify all 64 capability orderings and 260 denial cases with logging enabled. |
| M004-AC-017 | Stay within V1 scope. Exclude persistence, external APIs, real agents, autonomous execution, background workers, OpenClaw integration and new dependencies. Preserve `m002-report.txt`. |
