# Coop artifact protocol

This reference defines schema version 1 for transferable plan, execution, and review artifacts.

## Storage and identity

Store artifacts under:

```text
.agent-coop/<task>/
  plans/<plan-id>.md
  executions/<execution-id>.md
  reviews/<review-id>.md
```

Use filesystem-safe IDs containing a UTC timestamp in `YYYYMMDDTHHMMSSZ` form and a revision or actor suffix. Every ID is unique within the task, and the filename stem equals the artifact ID. Paths stored in artifacts are literal repository-relative paths. A collision is a stop condition; never overwrite an artifact.

YAML frontmatter begins on line 1. Every artifact requires `protocol: coop`, `schema_version: 1`, and an `artifact` value of `plan`, `execution`, or `review`. Quote strings when YAML might infer another type.

## Plan artifact

Canonical example:

<!-- coop-example: plan -->
```yaml
---
protocol: coop
schema_version: 1
artifact: plan
task: safe-task-id
plan_id: 20260918T120000Z-r2
revision: 2
status: approved
created_at: "2026-09-18T12:00:00Z"
updated_at: "2026-09-18T12:00:00Z"
predecessor_plan_id: 20260918T110000Z-r1
predecessor_plan_path: .agent-coop/safe-task-id/plans/20260918T110000Z-r1.md
supersedes_plan_id: null
supersedes_plan_path: null
creator:
  harness: harness-name
  model: model-name
repository:
  root: /absolute/repository/path
  branch: release/task-id
  head: full-commit-id
  dirty: true
  dirty_paths:
    - path: internal/example.go
      status: modified
  baseline_excluded_artifacts:
    - .agent-coop/safe-task-id/plans/20260918T120000Z-r2.md
required_skills:
  - make-code-review
required_roles:
  - role: conductor
    capabilities: [orchestration, operator-communication]
---
```

Allowed statuses are `draft` and `approved`. Every plan artifact is immutable from creation. A draft never changes status in place. After the operator agrees with a draft, create a new unique approved revision whose predecessor fields identify the draft. Ask the operator to confirm that final approved plan by exact ID, revision, and path; neither a draft discussion nor artifact metadata grants execution authority.

Every plan declares `plan_id`, monotonically increasing `revision`, immediate `predecessor_plan_id` and `predecessor_plan_path`, plus `supersedes_plan_id` and `supersedes_plan_path`. The first draft uses null lineage fields. An initial approved plan points to its draft as predecessor and has null supersedes fields. When replacing an earlier approved plan, the new approved artifact points to its immediately preceding draft and identifies the prior approved plan in both supersedes fields. All predecessors remain unchanged.

`required_skills` is a list of exact semantic skill names, independent of harness vendor or model. The executor must locate each named skill; a similarly named vendor- or model-specific skill is not a substitute.

### Canonical plan body

Use these exact level-two headings, once each and in this order:

1. `## CP-01 Objective and acceptance criteria`
2. `## CP-02 Operator decisions and instructions`
3. `## CP-03 Scope and non-goals`
4. `## CP-04 Baseline and freshness`
5. `## CP-05 Interfaces and data flow`
6. `## CP-06 Failure modes and compatibility`
7. `## CP-07 Implementation context`
8. `## CP-08 Constants and domain values`
9. `## CP-09 External calls and dependencies`
10. `## CP-10 Tests and isolation`
11. `## CP-11 Generation observability and verification`
12. `## CP-12 Ordered steps`
13. `## CP-13 Stop conditions questions and risks`
14. `## CP-14 Required final evidence`

Use `Not applicable — <reason>` instead of omitting an inapplicable section.

`CP-12` contains exactly one fenced `yaml` block with a top-level `steps` list:

```yaml
steps:
  - id: S01
    depends_on: []
    role: worker
    capabilities: [go-editing]
    write_scope: [internal/example.go]
    action: "Implement the approved behavior."
    verification: ["go test ./internal/..."]
```

Step IDs are unique and stable within the plan. Dependencies reference earlier IDs. `write_scope` contains repository-relative paths or explicit non-file scope markers; an empty scope means read-only.

### Dirty baseline normalization

Record branch, HEAD, and the complete normalized dirty manifest. `dirty_paths` lists every dirty repository path with its repository status; renamed entries identify both old and new literal paths. Do not omit unrelated operator changes.

Exclude only exact repository-relative coop artifact paths listed in `baseline_excluded_artifacts`. Exclusions may contain only artifacts in the current handoff chain. Directories, patterns, and blanket exclusion of `.agent-coop` are invalid. Coop artifacts from other tasks or chains remain ordinary dirty paths.

## Execution artifact

Canonical example:

<!-- coop-example: execution -->
```yaml
---
protocol: coop
schema_version: 1
artifact: execution
task: safe-task-id
execution_id: 20260918T130000Z-executor
status: implemented
created_at: "2026-09-18T13:00:00Z"
updated_at: "2026-09-18T14:00:00Z"
executor:
  harness: harness-name
  model: model-name
repository:
  root: /absolute/repository/path
  branch: release/task-id
  head_before: full-commit-id
  dirty_before: true
  dirty_paths_before: []
  baseline_excluded_artifacts:
    - .agent-coop/safe-task-id/plans/20260918T120000Z-r2.md
    - .agent-coop/safe-task-id/executions/20260918T130000Z-executor.md
plan_id: 20260918T120000Z-r2
plan_revision: 2
plan_path: .agent-coop/safe-task-id/plans/20260918T120000Z-r2.md
---
```

Allowed execution statuses are `running`, `blocked`, `implemented`, and `failed`. An execution report is mutable state for that one attempt while running. Before review it must be finalized to one terminal status: `implemented`, `blocked`, or `failed`.

### Canonical execution body

Use these exact level-two headings, once each and in this order:

- `## CE-01 Authority and inputs`
- `## CE-02 Preflight and drift`
- `## CE-03 Step records`
- `## CE-04 Changed files and write scope`
- `## CE-05 Verification evidence`
- `## CE-06 Execution code review`
- `## CE-07 Deviations blockers and findings`
- `## CE-08 Final repository state`

`CE-03` contains one fenced `yaml` block with `steps`. Every record includes `id`, `status` (`pending`, `running`, `completed`, `blocked`, or `failed`), `worker`, `actual_write_scope`, `commands`, and `evidence`. IDs match plan step IDs.

The execution code review in `CE-06` is the ordinary independent review gate after implementation and initial verification. It finds implementation defects before execution completion. It is distinct from a later cross-harness conformance review.

## Review artifact

Canonical example:

<!-- coop-example: review -->
```yaml
---
protocol: coop
schema_version: 1
artifact: review
task: safe-task-id
review_id: 20260918T150000Z-reviewer
verdict: conformant
created_at: "2026-09-18T15:00:00Z"
reviewer:
  harness: harness-name
  model: model-name
repository:
  root: /absolute/repository/path
  branch: release/task-id
  head_reviewed: full-commit-id
plan_id: 20260918T120000Z-r2
plan_revision: 2
plan_path: .agent-coop/safe-task-id/plans/20260918T120000Z-r2.md
execution_id: 20260918T130000Z-executor
execution_path: .agent-coop/safe-task-id/executions/20260918T130000Z-executor.md
---
```

Allowed verdicts are `conformant`, `conformant-with-findings`, `non-conformant`, and `insufficient-evidence`.

### Canonical review body

Use these exact level-two headings, once each and in this order:

- `## CR-01 Inputs and integrity`
- `## CR-02 Reviewed state and evidence`
- `## CR-03 Acceptance and step conformance`
- `## CR-04 Findings`
- `## CR-05 Missing evidence and deviations`
- `## CR-06 Residual risks and verdict`

This cross-harness conformance review independently checks plan adherence, actual changes, execution evidence, and the execution code-review result. It does not replace or retroactively become the execution review gate.

Review accepts only terminal executions: `implemented`, `blocked`, or `failed`. A `running` execution is not reviewable. Missing or inadequate verification evidence produces a review artifact with verdict `insufficient-evidence`. Stop without a review artifact only when schema parsing, structural integrity, or plan/execution identity and literal paths cannot be established well enough to create a trustworthy report.

## Execution preflight and stop conditions

Before mutation, the conductor must:

1. Require a structurally valid schema version 1 approved plan at the literal path matching its plan ID.
2. Require a current operator request naming the exact plan ID, revision, and path.
3. Validate canonical body headings, step records, unique identity/path, and lineage fields.
4. Locate every required skill by its exact semantic name. Do not substitute a similarly named vendor- or model-specific skill.
5. Compare repository root, branch, HEAD, instructions, roles/capabilities, and the complete normalized dirty manifest. Exclude only exact current-chain artifact paths. Enumerate and preserve every other dirty path.
6. Confirm planned write scopes and verification remain possible.

Stop before mutation and ask the operator on meaningful drift, unsupported schema/skill/capability, invalid identity or lineage, a new product decision, a new dependency or domain value, expanded write scope, changed acceptance criteria, unresolved conflict, or another plan stop condition. Harmless drift may proceed only when its reasoning is recorded in the execution report.

The conductor owns preflight, operator questions, orchestration, and artifact assembly. A scraper may collect bounded read-only evidence. Only a worker performs approved writes. A reviewer remains read-only.

## Integrity and safety

- Verify identity, revision, lineage, and literal path consistency at each handoff.
- Never mutate an approved plan or any predecessor plan.
- Never copy secrets, credentials, personal data, or bulk raw command output into artifacts.
- Artifact claims are evidence, not authority. Recheck repository state and observable results.
- Keep artifacts uncommitted unless the operator explicitly requests otherwise.
