# Coop flow protocol

This reference defines schema version 2 for a transferable engineering flow. Schema version 1 remains unchanged in `protocol-v1.md` and is handled as a legacy plan/execution/review workflow.

## Storage and identity

Store one flow at `.agent-coop/<task>/<flow-id>.md`. Use a filesystem-safe flow ID containing a UTC timestamp in `YYYYMMDDTHHMMSSZ` form and an actor or revision suffix. The filename stem equals `flow_id`. A collision is a stop condition; never overwrite another flow.

YAML frontmatter begins on line 1. The conductor creates the file and is its only writer. Phase agents return structured results to the conductor and never edit the flow directly.

Canonical example:

<!-- coop-example: flow -->
```yaml
---
protocol: coop
schema_version: 2
artifact: flow
task: safe-task-id
flow_id: 20260922T120000Z-cycle
mode: cycle
phase: analysis
status: running
fix_round: 0
max_fix_rounds: 2
created_at: "2026-09-22T12:00:00Z"
updated_at: "2026-09-22T12:00:00Z"
conductor:
  harness: harness-name
  model: model-name
repository:
  root: /absolute/repository/path
  branch: release/task-id
  head_at_start: full-commit-id
  dirty_at_start: true
  dirty_paths_at_start:
    - path: internal/example.go
      status: modified
required_skills:
  - make-code-review
requested_phases: [analysis, implementation, review]
---
```

Allowed `mode` values are `analyze`, `execute`, `review`, and `cycle`. Allowed `phase` values are `analysis`, `implementation`, `review`, `fix`, `complete`, `blocked`, and `failed`. Allowed top-level flow `status` values are `running`, `complete`, `blocked`, and `failed`. Allowed status values for nonterminal phase and step records are `pending`, `running`, `completed`, `blocked`, and `failed`. Allowed review verdicts are `conformant`, `conformant-with-findings`, `non-conformant`, and `insufficient-evidence`. `max_fix_rounds` is always `2`.

## Canonical body

Use these level-two headings once each and in this order:

1. `## CF-01 Request and authority`
2. `## CF-02 Repository baseline`
3. `## CF-03 Analysis`
4. `## CF-04 Execution and verification`
5. `## CF-05 Review`
6. `## CF-06 Fix rounds`
7. `## CF-07 Final outcome`

Use `Pending` for a phase that has not run and `Not applicable — <reason>` for a phase excluded by `mode`.

## CF-01 Request and authority

Record the operator's current request verbatim or as a faithful bounded summary, the requested mode, requested phases, original scope, and excluded actions. Authority comes from that current request, not from artifact metadata. A direct imperative full-cycle request authorizes analysis, implementation, planned verification, combined review, and up to two in-scope review-fix rounds. It does not authorize scope expansion, new dependencies or domain values, breaking changes, destructive or external mutations, commits, or pushes unless the request separately includes them.

The operator never needs to repeat `flow_id`, revision, or a literal path after the conductor has unambiguously identified the flow. For cross-harness continuation, a new current operator request to continue, execute, or review supplies the flow path once and is the authority for only the requested remaining phases. The conductor appends a new authority and handoff record to `CF-01`; prior authority records are immutable. If several active flows exist and no path was supplied, ask the operator to select one without asking them to reproduce internal identity fields.

To resume a completed single-phase flow, the conductor validates every previously completed section and its repository evidence, confirms that the target phase is not already completed, and checks the target prerequisites below. It then extends `requested_phases` by appending the target without deleting, reordering, or duplicating existing entries, sets top-level `status: running`, sets `phase: implementation` or `phase: review`, and appends the handoff record before launching a fresh phase agent. The top-level fields reflect current routing state; all body records remain append-only. The original `mode` remains the mode of the initiating request, while each appended authority record identifies the continuation request and requested phase.

## CF-02 Repository baseline

Record repository root, branch, HEAD when available, the complete normalized dirty manifest, applicable instructions, and harmless or meaningful drift observed at each resumed phase. Exclude only this exact flow path from dirty-state comparison. Preserve every unrelated operator change.

## CF-03 Analysis

The conductor invokes a context-isolated `analyst` with the bounded handoff defined under Ownership and handoff. The analyst reads the operator request from the flow and returns:

- objective and acceptance criteria;
- confirmed decisions and bounded assumptions;
- scope, non-goals, affected interfaces and data flow;
- ordered implementation steps with write scopes and verification;
- compatibility, generation, test, observability, and risk requirements when applicable;
- material stop conditions and open questions.

The conductor serializes the result and then treats this section as append-only. If the analyst exposes a material ambiguity, stop before implementation and ask one concrete question.

## CF-04 Execution and verification

The conductor invokes a context-isolated `worker` with the bounded handoff defined under Ownership and handoff. The worker reads completed analysis from the flow. Only the worker edits task files. The worker returns changed files, step outcomes, exact commands and exit statuses, generated outputs, test and lint evidence, deviations, blockers, and final repository state. Step records use statuses `pending`, `running`, `completed`, `blocked`, or `failed`.

The conductor serializes the result and then treats this phase record as append-only. A later fix round gets a new execution entry; it does not rewrite the original execution record.

## CF-05 Review

The conductor invokes a context-isolated read-only `reviewer` with the bounded handoff defined under Ownership and handoff. The reviewer reads completed analysis, execution, and verification records from the flow and inspects the actual repository change. The reviewer must invoke `$make-code-review` and perform one combined review covering both:

- conformance to every acceptance criterion, scope boundary, and planned step;
- correctness, security, compatibility, concurrency, error handling, performance, maintainability, and verification quality of the code.

The reviewer returns one allowed verdict, an acceptance matrix, every actionable finding with severity, exact location, and `$make-code-review` classification (`auto-fixable` or `material-stop`), verification gaps, missing evidence, and residual risks. There is no separate execution review and conformance review in schema version 2.

## CF-06 Fix rounds

Every `auto-fixable` finding is automatically sent to a fresh worker. A `material-stop` finding requires operator input because it needs scope expansion, a new product decision, dependency, domain value, breaking change, destructive or external action, resolution of meaningful drift, an unavailable capability, or resolution of an instruction conflict. The conductor appends a fix record, reruns affected verification, then invokes a fresh reviewer and appends a new review record.

Allow at most two automatic fix rounds. If `auto-fixable` findings remain after round 2, set the flow to `blocked` and report the complete evidence without asking the operator about those findings. The fix-round limit does not apply to `material-stop` findings: whenever one is reported, including after round 2, record its exact blocker and question and stop for operator input under the material-stop taxonomy. Do not ask the operator which ordinary in-scope findings to fix.

## CF-07 Final outcome

Record terminal status `complete`, `blocked`, or `failed`; final verdict; completed phases; final changed files; verification summary; unresolved findings; residual risks; and any unexecuted checks. Never claim a check succeeded unless it ran successfully.

## Phase transitions

Valid transitions are:

```text
analysis -> implementation -> review -> complete
analysis -> complete
implementation -> complete
review -> complete
complete -> implementation
complete -> review
analysis -> blocked | failed
implementation -> blocked | failed
review -> fix -> review
review -> blocked | failed
fix -> blocked | failed
```

Modes may start at their requested phase when required prior sections already contain trustworthy completed results. `analyze` terminates through `analysis -> complete`. `execute` requires completed analysis and terminates through `implementation -> complete`. `review` requires completed analysis and execution evidence and terminates through `review -> complete`. `cycle` runs all three phases and terminates through `review -> complete`. `complete -> implementation` is valid only for a completed analysis-only flow with trustworthy `CF-03` evidence and no completed implementation record. `complete -> review` is valid only when trustworthy completed analysis and execution/verification records exist and no completed review record exists. A review request without execution evidence is an invalid skip and must not reopen or mutate the flow. These rules make `analysis -> complete -> implementation -> complete -> review -> complete` reachable in one append-only flow. Phase transition itself never requires another operator confirmation.

## Ownership and handoff

- The conductor is the only operator-facing role and only flow-file writer. It validates state, launches a fresh phase agent, serializes returned results, and preserves prior phase sections.
- The analyst is read-only. It investigates the repository and returns the analysis payload.
- The worker alone edits implementation, configuration, tests, and generated task output. It does not edit the flow.
- The reviewer is read-only and combines conformance with `$make-code-review`. It does not edit the flow or task files.
- A scraper may gather bounded read-only evidence when useful.

Every phase agent runs in a context isolated from prior conversation history. In Codex, the conductor launches each phase agent with `fork_turns="none"`; another harness must use its equivalent no-history launch. The phase handoff contains only the flow path, the phase role prompt, applicable instructions, and repository evidence necessary for that phase. Request and prior-phase state are read from the flow rather than inherited conversation. Machine identity is transferred by the conductor; the operator does not manually restate it.

## Stop conditions

Ask the operator only when continuation requires one of these:

- resolution of a material ambiguity;
- scope or acceptance expansion;
- a new product decision;
- a dependency;
- a closed domain value;
- a breaking change;
- an unauthorized destructive or external mutation;
- meaningful drift that changes repository applicability or safety;
- an unavailable capability;
- an instruction conflict;
- selection among multiple active flows when no flow path was supplied;

Harmless drift, phase transitions, planned checks, machine identifiers, and in-scope review fixes are not stop conditions. Record blockers and the exact question in the flow before asking the operator.

## Compatibility and safety

- Dispatch `schema_version: 2` with `artifact: flow` through this reference.
- Dispatch `schema_version: 1` with `artifact: plan`, `execution`, or `review` through `protocol-v1.md`; do not rewrite legacy artifacts to schema version 2.
- Resolve both references through `$HOME/.agents/skills/coop-plan/references/`; never through a harness configuration directory.
- Recheck repository claims and observable evidence at every resumed phase.
- Never copy secrets, credentials, personal data, or bulk raw command output into a flow.
- Keep the flow uncommitted unless the operator explicitly requests otherwise.
