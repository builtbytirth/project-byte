# BYTE Architecture

# BYTE Architecture

**Version:** 0.1  
**Status:** Initial Architecture Draft

## 1. Purpose

BYTE is a self-hosted personal AI ecosystem designed for learning, automation, and multi-agent collaboration.

The long-term vision is to build a persistent, modular, intelligent system that assists its owner with research, software development, knowledge management, and daily operations.

BYTE should evolve beyond a traditional chatbot into a coordinated ecosystem of specialized AI agents.

## 2. Core Principles

- Self-hosted infrastructure.
- Human-controlled decision-making.
- Modular and scalable architecture.
- Security and privacy by design.
- Persistent knowledge and memory.
- Controlled agent autonomy.
- Observable and auditable operations.
- Independence from any single AI provider.

## 3. System Architecture

BYTE will consist of seven primary layers:

### 3.1 Interface Layer

The primary interaction point between the owner and BYTE.

Responsibilities:

- Text and voice interaction.
- Task submission.
- Agent monitoring.
- Approval requests.
- System status reporting.

### 3.2 Orchestration Layer

Responsible for coordinating agents and managing workflows.

Responsibilities:

- Task decomposition.
- Agent selection.
- Task delegation.
- Workflow execution.
- Result validation.
- Error handling.

### 3.3 Agent Layer

Specialized agents with clearly defined responsibilities.

Proposed initial roles:

| Agent | Responsibility |
|---|---|
| Ramzy | Primary coordinator |
| Architect | System design and technical planning |
| Developer | Software development and implementation |
| Researcher | Research and information gathering |
| Reviewer | Quality assurance and security review |

Agent names, capabilities, and permissions will be defined individually.

### 3.4 Memory Layer

Responsible for storing and retrieving relevant information.

- Short-term conversation context.
- Long-term knowledge.
- Project history.
- User preferences.
- Agent execution history.

### 3.5 Tools and Integration Layer

Provides controlled access to external capabilities.

- Filesystem operations.
- APIs.
- Web research.
- GitHub.
- Development tools.
- External services.

Every tool must operate within defined permission boundaries.

### 3.6 Security Layer

Responsible for protecting the owner, infrastructure, and data.

- Least-privilege access.
- Secure credential management.
- Human approval for sensitive actions.
- Agent isolation.
- Audit logging.
- Emergency stop mechanisms.

### 3.7 Infrastructure Layer

The underlying environment responsible for running BYTE.

Initial environment:

- Windows host.
- Ubuntu 24.04 through WSL.
- VS Code development environment.
- Private GitHub repository.
- Existing OpenClaw environment.

Additional infrastructure and technologies will be evaluated as development progresses.

## 4. Task Execution Lifecycle

1. Owner submits a request.
2. Ramzy interprets the objective.
3. The orchestration layer creates an execution plan.
4. Appropriate agents receive assigned tasks.
5. Check permissions and obtain explicit owner approval for each protected request.
6. Recheck authorization and consume approval before execution.
7. Review and validate results.
8. Results are delivered to the owner.
9. Relevant information is recorded in memory.

## 5. Engineering Rules

- The main branch must remain stable.
- Development must occur on separate branches.
- Changes must be reviewed and tested before merging.
- Credentials must never be committed to GitHub.
- Agents must not modify production infrastructure without authorization.
- Existing OpenClaw services must remain operational.
- Architecture decisions must be documented.
- Autonomous actions must have defined limits.

## 6. Initial Repository Structure

    project-byte/
    ├── docs/
    ├── src/
    ├── agents/
    ├── config/
    ├── tests/
    ├── scripts/
    ├── README.md
    ├── AGENTS.md
    └── .gitignore

This structure is proposed and will evolve with the system.

## 7. BYTE V1

The first version will focus on establishing a reliable foundation rather than unrestricted autonomy.

Initial objectives:

- Establish the development environment.
- Define agent responsibilities.
- Create a basic task orchestration system.
- Establish structured configuration.
- Implement execution logging.
- Implement human approval boundaries.
- Demonstrate a controlled multi-agent workflow.

## 8. Definition of Success

BYTE V1 is successful when the owner can submit a task, have it delegated to an appropriate agent, monitor its execution, and receive a validated result through a controlled and auditable workflow.

## 9. Development Philosophy

Build small. Test continuously. Document decisions. Expand capabilities only when the underlying foundation is reliable.

BYTE is a long-term engineering project, not a temporary automation script.

## 10. BYTE-M002 security and permission foundation

The [technical decisions](technical-decisions.md) and the owner's M002
clarification govern this simulation. The owner alone decides requests.
Approval cannot extend the policy. Ramzy has no administrative privileges.

| Simulated identity | Only permitted request |
| --- | --- |
| Ramzy | `simulate.coordinate` |
| Architect | `simulate.design` |
| Developer | `simulate.implement` |
| Researcher | `simulate.research` |
| Reviewer | `simulate.review` |

### Trust and execution flow

1. Trusted setup calls `byte.security.create_session()`. It retains the owner
   decision function and gives simulated callers only `submit` and `execute`.
   Trusted setup is responsible for the identity label. Python code in this
   process is trusted. Labels are case-sensitive and unauthenticated.
2. Submission checks the closed matrix. Parameters are an ordered tuple of
   immutable string pairs with unique nonempty keys. Values are inert data.
   The engine issues a session-local ID and retains the exact immutable request.
3. The owner reviews the entire request. Only `Decision.APPROVE_ONCE` and
   `Decision.DENY` transition a pending request. Deny discards it permanently.
   Invalid decisions grant nothing. Silence leaves the request pending.
   The first valid decision is final. There is no later revocation or timeout.
4. Execution requires the original approved object. Copies, changed fields,
   new submissions and requests from another session cannot inherit approval.
   Under one lock the engine checks approval, rechecks policy and consumes
   approval before calling the private simulator. It returns text only.
   Even after failure, retry requires a new submission and owner decision.
5. Discarding the session loses all state. IDs can repeat across sessions.
   Outstanding requests remain in memory until resolved or the session ends.

### Required isolation before any future real execution

M002 provides neither authentication nor OS sandboxing. A caller with arbitrary
Python access could claim another label, inspect bound methods, modify internals
or call private code. Never load untrusted code in this process. A future system
must authenticate principals and owner decisions across an isolated control
boundary and mediate every operation outside the agent process.

Run any future worker unprivileged in a separate sandbox with explicit resource
limits, an isolated workspace and default-denied network and host access.
Exclude OpenClaw, host sockets, home directories, inherited secrets and credential
files. Keep credentials outside the repository, worker environment, requests,
memory records and logs. A separately authorized broker would need to mediate
any narrowly scoped credential use. No such worker or broker exists here.

“Allow for This Task” and narrowly scoped “Always Allow” are future possibilities
requiring separate design and approval. Global “Allow All” is excluded.

### Acceptance criteria

Run `.venv/bin/python -m pytest -q`. The CLI must retain startup, help and
argument errors. All 25 matrix combinations must enforce the table. Missing,
invalid, denied, altered, foreign and replayed requests must yield zero extra
executor calls. A valid approval must permit exactly one attempt, including
when the simulator fails or callers compete. See `tests/test_security.py`.

## 11. BYTE-M003 orchestration

M003 is a **trusted-process simulation**. It provides no production security
boundary. Section 10's trust assumptions and isolation requirements still
apply. Trusted setup constructs one runtime for the application and keeps
the owner interface private. Separate runtimes or processes can run independently.
Python code with arbitrary process access could inspect closures or bypass
interfaces. Never load untrusted code or include secrets in tasks.

### Admission and routing

`byte.tasks` accepts keyword fields through `runtime.submit_task`. Supply
integer schema version 1, a nonblank objective of at most 4,096 characters
without control, format, surrogate or line/paragraph separator characters,
and a tuple of one to four distinct specialist capabilities. Unknown fields
and malformed values return an Error before allocation. Each valid task
receives a UUID4. The objective is opaque text with no effect on routing.

`byte.registry` validates the fixed five immutable definitions against
the approved roster. Ramzy alone coordinates. Specialist capabilities
research, design, implement and review correspond to the four specialist
actions in section 10. Registry order is irrelevant. `byte.planning`
checks every requirement before session creation. Unknown, reserved or
case-mismatched requirements reject the entire task. No partial work occurs.
After coordination succeeds, the planner constructs a tuple of specialist
steps numbered from 1 in the requested order. No dependencies are inferred.

### Lifecycle and owner controls

`byte.orchestration.create_runtime()` returns a submitter/observer interface
and a separate owner interface. The workflow receives only the M002 boundary.
The trusted controller retains the fresh session's decision function.

- CREATED moves to REJECTED or AWAITING_APPROVAL for Ramzy at step 0.
- Approval moves through COORDINATING and PLANNING to AWAITING_APPROVAL
  for the first specialist.
- Each specialist approval moves through EXECUTING to AWAITING_APPROVAL
  for the next step or COMPLETED after the last success.
- Denial while awaiting approval ends in DENIED. Ordinary security, planning
  or execution failures normally return FAILED. There is no automatic retry or timeout.

The owner reviews the exact pending M002 object, including agent, action,
schema version, task and step IDs, objective, capability and complete ordered
requirements encoded as a JSON array string. Only the owner interface can
forward a valid decision. A numeric ID, matching copy, foreign object or
stale request cannot advance the task. Invalid decisions return INVALID_DECISION
without disturbing pending work. Silence holds the active slot until a decision
or runtime disposal. Approval synchronously attempts only the reviewed action.
The next request is prepared only after successful output validation.

A nonblocking lock serializes public operations. Concurrent or reentrant
calls during a transition return TASK_BUSY immediately, including reads.
While awaiting a decision another submission also returns TASK_BUSY.
No queue, worker, autonomous loop, external tool or persistence is involved.

### Results and retention

`runtime.get_active_task()` returns an immutable snapshot or None when idle.
The snapshot contains the versioned task, state history, plan, coordination
result, ordered specialist results and optional sanitized error. The current
pending step follows the completed specialist results and is identified in
the owner request. M002 simulation text must match the expected agent and
action. Aggregation only collects records. It performs no agent action.
Unreached planned steps are SKIPPED after denial or failure. Before planning
there are no specialist results. Runtime snapshots contain tuples and
immutable primitive fields. History and result statuses are plain strings.
Internal enums govern transitions.

### Failure and interruption handling

Unexpected admission errors, including UUID allocation failures, return
ADMISSION_FAILED without opening a security session. Ordinary terminal
outcomes return snapshots. If a terminal snapshot cannot be constructed,
the runtime can return a sanitized Error without history or step results.
Admission retains its error code. A secondary failure while reporting a
decision outcome returns RESULT_FAILED.

The runtime uses CPython 3.12's RLock ownership check (`_is_owned()`) to
reject same-thread reentry and identify who must release the lock if
acquisition is interrupted. Other threads attempt nonblocking acquisition.
The ownership check is a private implementation detail. Revalidate it
before changing Python implementations or versions.

The following rules cover one KeyboardInterrupt or SystemExit with normal
exception unwinding and uninterrupted recovery. The exception propagates.

- Before a call changes the workflow, the existing request stays pending.
  This includes interrupted acquisition, reads, busy submissions and
  invalid decisions. A caller that did not acquire the lock cannot release
  another caller's lock.
- A valid decision takes responsibility for its workflow by detaching the
  session before forwarding the decision to M002. Only a fully prepared
  pending request can publish a new session tuple, including when advancing
  the same task. While the lock is held this publication is provisional.
- An interruption during processing, terminal result construction or
  before release discards the detached or newly published session. The
  guard releases its lock even if the normal release was interrupted before
  it ran. The runtime cannot resume discarded work or accept its requests.
  A protected attempt may already have occurred. There is no automatic retry.
- Successful lock release commits the operation. Terminal outcomes free
  the slot. If interruption follows release, another call may already have
  advanced the runtime. The caller can miss the return value. Inspect the
  active task and owner request before acting again.

Python cannot guarantee recovery at every asynchronous exception boundary,
including repeated interruptions during recovery, interpreter failure or
abrupt process termination. There is no durable recovery record. Caller-held
snapshots remain in memory while retained. Another attempt after discard
or termination requires a new task and fresh approvals.

## 12. BYTE-M004 execution logging

Trusted setup can wrap an existing matching M003 runtime and owner pair
with `byte.execution_log.observe(runtime, owner, log)`. The returned pair
has the same methods, arguments, results and authority as the original.
The observer calls the underlying operation once and uses its returned
record. A submission or decision callable that is already observed cannot
be wrapped again, even if it is paired with an original, unwrapped
counterpart. Keep owner functions private and give readers only the
`ExecutionLog` or its snapshots. The log holds no runtime callable,
request, approval object or session handle. Observations cannot authorize
an action.

### Event schema v1

Each observed submission or decision can produce one immutable
`ExecutionEvent`. A read returns an immutable `LogSnapshot`.

| Field | Meaning |
| --- | --- |
| `schema_version` | Integer `1`. |
| `sequence` | One-based insertion order within this buffer. |
| `operation` | `SUBMIT` or `DECIDE`. |
| `outcome` | Reported M003 snapshot status (`AWAITING_APPROVAL`, `COMPLETED`, `DENIED`, `FAILED`, `REJECTED`), `ERROR` for an observed standalone error, or `OUTCOME_UNKNOWN` for an interrupted delegated call. |
| `elapsed_ns` | Nonnegative monotonic time across the observed call, or `None` if timing failed. It excludes event projection and storage and does not measure simulator time separately. |
| `task_id` | Canonical task UUID4 from an observed snapshot, or `None`. |
| `step_id`, `agent`, `action`, `step_status` | An observed result for the step addressed by this decision, or `None`. The agent and action pair must be registered. `FAILED` does not establish that the simulator was entered. |
| `decision` | `APPROVE_ONCE` when the addressed step reported success, `DENY` when a denial is confirmed, or `None` when no such conclusion is supported. |
| `pending_step_id` | Next pending step from a returned `AWAITING_APPROVAL` snapshot, or `None`. Step 0 is Ramzy. |
| `error_code` | Allowlisted M003 error code, or `None`. A standalone `RESULT_FAILED` leaves the action outcome unknown. |

The observer uses the count of approval waits in the returned lifecycle
history to locate a decision's step. It excludes cumulative results for
earlier steps and skipped results for later steps. If a completed step is
followed by a failure preparing the next request, the event can report
step success alongside workflow failure. The error code describes the
operation or workflow and may refer to a different step.

### Retention, failure and privacy

- An `ExecutionLog` keeps 1–4096 events, with a default of 256. When full,
  each insert evicts the oldest event. `read()` returns a tuple of the
  retained events and the exact cumulative eviction count. It does not
  drain the buffer. Logs can be shared by trusted callers. A caller can
  keep old snapshots at its own discretion.
- Only allowlisted primitive fields enter events. Objectives, credentials,
  request parameters, caller-supplied rejected fields, simulator outputs
  and exception messages are excluded. Task IDs, labels and operation
  timing are still workflow metadata. Share them only with intended readers.
- Read-only runtime and owner methods, calls through the original pair,
  `TASK_BUSY` returns and same-thread nested calls through the wrapper
  are omitted. The owner accepted this omission because a busy response
  does not reveal whether the caller owns the orchestration guard or whether
  another thread is running. Recording it could block on the log lock while
  a reentrant caller owns the guard. Projection and insertion follow the
  delegate's return or unwinding. A separate log lock protects only
  insertion and reading. Concurrent calls can insert events in a different
  order from workflow commits.
- Ordinary projection or insertion failures can drop an event. Timing
  failure leaves timing absent. The wrapper returns the original result
  without retrying the operation. The eviction count excludes omitted
  events. An unexpected exception from execution propagates.
- A delegated `KeyboardInterrupt` or `SystemExit` propagates and the
  observer attempts to record `OUTCOME_UNKNOWN` without task, step or
  decision attribution. The M003 guard may already have committed the
  operation. Interruption during logging itself can make delivery or
  recording incomplete. Log lock recovery uses the same CPython ownership
  check and single-interruption assumptions as M003. A missing event cannot
  establish that an action never ran.

The buffer is optional and process-local. It provides a diagnostic record
within the trusted process. Persistent retention, authenticated audit
records, external sinks and recovery after abrupt termination are outside
M004. The M002 policy and M003 runtime state model continue to apply.
See the [M004 acceptance criteria](m004-acceptance.md).

## BYTE-M005: Verify one fictional note

M005 is a separate synchronous workflow under trusted setup, not a new M003
capability or an extension of the public M002 session. It reuses M002's exact
request, closed policy, default denial, and consume-before-execute state
transitions. The owner approves Ramzy coordination first, then a single
`Developer / simulate.create_note` action that binds `sample-note.txt` and the
exact fictional note text. The specialized session has its own fresh in-memory
workspace and accepts no injected executor, external destination, or live data.

After the second approval, only the trusted fixture may attempt the write. The
verifier receives the same approved request and immutable before/after snapshots.
It confirms that the workspace started empty and ends with exactly the approved
destination and exact text, including the final newline. Worker messages and
M004 observations are not evidence of the resulting state.

The only outcome that permits “done” is `VERIFIED`. A confirmed mismatch is
`FAILED`; either owner denial is `DENIED` without a write. An unavailable verifier
or interrupted write/check leaves `UNKNOWN`; interrupts propagate and status reads
never rerun the worker. Another attempt needs a new workflow and new approvals.
The workspace and outcome are process-local. A retained `NoteOwner` handle
keeps them in memory after a terminal outcome; neither is persisted. This is a
trusted-process simulation, not an OS sandbox, desktop capability, or durable
audit trail. Existing M003 and M004 paths are unchanged.
