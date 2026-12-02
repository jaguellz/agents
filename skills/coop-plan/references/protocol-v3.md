# Coop protocol v3

Canonical path: `$HOME/.agents/skills/coop-plan/references/protocol-v3.md`.
Legacy v1 and v2 are immutable at `$HOME/.agents/skills/coop-plan/references/protocol-v1.md`
and `$HOME/.agents/skills/coop-plan/references/protocol.md`; dispatch by
`schema_version` and never rewrite them. A legacy v1/v2 continuation or
completed-cycle re-review creates one v3 successor with
`lineage.successor_of`; a completed single-phase v3 flow continues an
authorized remaining phase in the same journal. Predecessors and successors
form one chain and are not both active.

## Contract

Frontmatter requires `protocol: coop`, `schema_version: 3`, `artifact: flow`,
`flow_id`, `mode: analyze|execute|review|cycle`, `phase`, `status`,
`repository.root`, `repository.head_at_start`, and `lineage` (`null` or
`{successor_of,applicability}`). A completed single-phase flow may resume an
authorized remaining phase in the same journal; completed-cycle re-review uses
a successor. Legacy continuation always creates a successor. Statuses:
`running`, `awaiting-input`,
`budget-exhausted`, `complete`, `blocked`, `failed`. Phases: `analysis`,
`implementation`, `review`, `complete`. Legal transitions are running to any
non-terminal state, awaiting-input to running after operator answer, and
budget-exhausted to running only with explicit renewed budget authority.
`complete` may transition to running only for an authorized remaining phase of
a completed single-phase flow. Every transition has
`state.changed` with `from_status`, `to_status`, `from_phase`, `to_phase`,
`reason`, and optional `authority_ref`; terminal re-review uses a successor.
A completed single-phase continuation has the exact sequence new authority,
`resume.recorded` with `reason: continuation` and `prior_state: complete`, then
`state.changed` from `complete` to `running`. Ordinary `running` to `running`
phase changes within an unfinished flow remain valid.
A completed single-phase continuation retains the original
`flow.created.mode` and frontmatter `mode`, and its cumulative
`authority.requested_phases` remains ordered as `analysis`, `implementation`,
`review` without removals, duplicates, or reordering. Naming a remaining phase
does not implicitly authorize another phase.

Early `review.recorded` events are permitted as preliminary or diagnostic
evidence. A terminal review selected for completion must follow the latest
completed implementation phase; early reviews remain historical and do not
satisfy that terminal gate.

Top-level flow `status` uses `complete`; `phase.recorded.data.status` uses the
canonical values `pending|running|completed|blocked|failed`.

The journal is append-only and conductor-owned. Agents return payloads; only
conductor writes flow files. JSONL is exactly between
`<!-- coop-events:v3 -->` and `<!-- /coop-events:v3 -->`. Every envelope has
`id,type,at,actor,flow_id,refs,data`; IDs are unique, `at` is UTC RFC3339, and
refs resolve to earlier events or declared entities. Actors are exactly
`conductor|analyst|worker|reviewer|supervisor|operator`; an author payload is
not permission to write the journal.

Required data:

* `flow.created`: `flow_id`, `schema_version`, `mode`, optional `lineage`.
* `authority.recorded`: `scope`, `requested_phases`, `applicability`, and
  `original_requirements`, an object of stable requirement ID to original text;
  optional `budget_extension_authority` contains the nonempty original
  operator grant text or reference and is required when positive
  `budget_extension_seconds` is present. `state.changed` has the exact
  transition fields above.
* `snapshot.captured`: `snapshot_id`, `head:{commit,tree}`, `index:{digest}`,
  `entries:[{path,status,head,index,worktree}]`, `excluded_flow`. The snapshot
  CLI output includes `excluded_flow` as the exact canonical absolute flow
  path. `snapshot_id` is the SHA256 of canonical `{head,index,entries}` data,
  excluding `excluded_flow` and `snapshot_id`. Stability is computed from two
  matching captures; a caller-supplied `stable` boolean is invalid.
* `issue.opened`: `issue_id`, `symptom`, `requirement_ids`, `evidence_refs`.
  `issue.updated`: `issue_id`, `state: open|fixed|recurred|rejected`,
  `evidence_refs`; fixed/rejected requires a fresh reviewer disposition on the
  current snapshot matching the target and evidence in
  `data.issue_dispositions`. Optional `issue_dispositions` maps issue ID to
  `{state:fixed|rejected,rationale,evidence_refs}`; rejected also requires
  `rejected_by_review_id`. Supervisor opinion alone cannot reject a finding.
* `cause.recorded`: `cause_id`, `summary`, `confidence: confirmed|probable|unknown`,
  `evidence_refs`.
* `attempt.recorded`: `attempt_id`, `issue_refs`, `hypothesis`, `action`,
  `input_snapshot`, `output_snapshot`, `evidence_refs`, `progress_delta`.
  Progress has exact keys `new_evidence_event_ids`, `resolved_requirement_ids`,
  `new_cause_ids`. Evidence IDs must be actual verification, review, or cause
  events with their own evidence references; action events or invented IDs are
  invalid. A real typed evidence event already credited by an earlier attempt
  is valid but contributes zero progress on a repeated attempt; unknown,
  self-referential, future, or wrong-type references remain invalid. New IDs,
  text, or an unverified raw claim of novelty alone are zero progress, and a
  zero-progress attempt requires supervisor review before the next action or
  terminal intent.
* `action.started`/`action.finished`: `action_id`, `kind: repair|diagnostic`,
  increasing `action_seq`; finish also has `started_at`, `finished_at`,
  `duration_seconds`. Starts and finishes pair exactly, use actual UTC times,
  and have non-negative durations. No new start after exhaustion; an ongoing
  indivisible check may finish.
* `review.recorded`: `review_id`, `snapshot_id`, `verdict`, `finding_ids`,
  `gap_ids`, `performed_at`, and `acceptance_matrix` containing every authority
  requirement ID with `plan`, `code`, and `evidence` outcomes
  `pass|fail|not-applicable`; `not-applicable` requires `reason`.
* `verification.recorded`: `check_id`, `snapshot_id`, `command`, `exit_status`,
  `performed_at`.
* `route.recorded`: `gap_id`, `route: evidence-collection|supervisor|operator`,
  `owner`, `reason`; every gap has a route.
* `budget.recorded`: immutable base profile `limit_seconds:7200`,
  `warning_seconds:5400`,
  `accounted_through_action_seq`. Usage is derived from paired finished
  intervals and cannot decrease on resume. Effective limit is 7200 plus the
  sum of explicit positive authority extensions; warning remains 5400.
  `accounted_through_action_seq` is an audit checkpoint derived from paired
  finished intervals; it may lag in intermediate `running` or
  `budget-exhausted` state, while the helper reports next-required bookkeeping,
  but it cannot decrease or exceed the computed last finished sequence.
  Admission uses computed usage so a stale checkpoint cannot bypass the
  effective cap; terminal intent requires a current checkpoint, and resume
  `preserved_action_seq` equals the computed last finished sequence.
* `supervisor.recorded`: `trigger_refs` (exact event IDs causing the trigger),
  `issue_refs`, `cause_refs`, evidence-linked `diagnosis`, `recommendations`,
  `summary`. Regression means review acceptance deterioration or recurrence;
  conflict means different verdict/acceptance on one snapshot.
* `resume.recorded`: `prior_state`, `reason:
  awaiting-input|budget-exhausted|continuation`, `preserved_action_seq`,
  `applicability`; a continuation reason is only for a completed single-phase
  flow resuming its remaining phase. Continuation also requires a new
  `authority_ref`, preserved action sequence, and matching applicability. The
  subsequent `complete` to `running` transition must use that same resume and
  authority, and cannot skip, reuse, or precede it. Awaiting-input and
  budget-exhausted resumes also require their own new `authority_ref`, matching
  applicability and `prior_state`; the subsequent matching transition must use
  that same authority and cannot skip, reuse, or precede the resume.
  `authority_ref` points to the new authority after a pause or exhaustion;
  usage and the last finished action sequence remain preserved. Exhaustion
  requires renewed budget authority and never silently resets usage.
* `terminal.recorded`: `outcome`, `snapshot_id`, mode-appropriate nullable
  `review_id`, `verification_ids`, `issue_ids`, `supervisor_id`; these fields
  reference the corresponding verification check IDs, review entity ID, and
  supervisor event ID consistently.

## Gates and freshness

Mode gates are explicit: analyze completion requires `phase.recorded` analysis
evidence and supervisor summary only; it does not require review or code
verification. Execute requires completed analysis, implementation evidence,
fresh checks with exit 0, and supervisor summary; it never starts review
implicitly. Review requires completed analysis and implementation, fresh current
review, and summary. Cycle requires all requested phases, fresh final review,
and checks. Gates use current authorized `requested_phases` and prerequisites
and retain earlier completed phases. Supervisor is mandatory before the next
action and before terminal intent, and on stagnation, recurrence, regression,
conflicting review, warning, and exhaustion. `phase.recorded` has `phase`,
`status`, `evidence_refs`; its completed value is `completed`.
Running/awaiting-input may have open issues. `complete` requires no open or
recurred issues/gaps and the mode gate. A closing review disposition must
follow the latest issue opening, reopening, or recurrence on the current
snapshot. Terminal confirmation checks the same boundary while allowing the
fixing disposition event itself to precede the terminal review. A supervisor
dispute needs rationale and a fresh reviewer’s explicit disposition on the
current snapshot.

Snapshots capture real Git HEAD, index, worktree, and untracked non-ignored
files as metadata/digests without copying contents; only the exact flow path is
excluded. `snapshot` emits the direct result without file contents. `validate
--repo` performs a live capture and compares it to the event snapshot; without
`--repo` validation is structural only and never claims live freshness.
Freshness means matching the latest stable snapshot ID and ordering,
never a boolean. Repair/diagnostic budget includes targeted verification,
review, and supervisor work: 7200 seconds, warning at 5400. Primary work and
operator waiting are excluded. After exhaustion only read-only summary, the supervisor role contract's narrow
source-project Memory feedback reporting exception, and completion of an ongoing
check are allowed. Feedback reporting grants no repairs, diagnostics, or renewed
budget. Only conductor records feedback receipts or pending failures inside the
existing `supervisor.recorded` payload; no new event type or completion gate is
introduced. Validation also requires final
frontmatter `phase` and `status` to match the latest `state.changed`
transition.

Read-only helper commands:

```text
python3 -B coop/flow_quality.py snapshot --repo <root> --flow <exactpath>
python3 -B coop/flow_quality.py validate <flow> [--repo <root>]
```

The helper validates markers, JSONL, IDs/refs, transitions, requirement matrix,
issue dispositions, progress evidence, snapshots, intervals, budget, routes,
supervisor triggers, resume and mode-aware completion. It runs no agents,
actions, or mutations.

## Valid running example

The surrounding flow uses this frontmatter and canonical body headings:

```yaml
protocol: coop
schema_version: 3
artifact: flow
flow_id: f1
mode: cycle
phase: implementation
status: running
repository:
  root: /repo
  head_at_start: abc
lineage: null
```

```text
## CF-01 Request and authority
## CF-02 Repository baseline
## CF-03 Analysis
## CF-04 Execution and verification
## CF-05 Review
## CF-06 Fix rounds
## CF-07 Final outcome
```

The example snapshot IDs are illustrative placeholders; validation of a real
flow requires IDs emitted by the snapshot CLI and the live repository capture.

```text
<!-- coop-events:v3 -->
{"id":"e1","type":"flow.created","at":"2026-01-01T00:00:00Z","actor":"conductor","flow_id":"f1","refs":[],"data":{"flow_id":"f1","schema_version":3,"mode":"cycle","lineage":null}}
{"id":"e2","type":"authority.recorded","at":"2026-01-01T00:00:01Z","actor":"conductor","flow_id":"f1","refs":["e1"],"data":{"scope":"bounded","requested_phases":["analysis","implementation","review"],"applicability":"new","original_requirements":{"R1":"implemented","R2":"checks pass"}}}
{"id":"e3","type":"snapshot.captured","at":"2026-01-01T00:00:02Z","actor":"conductor","flow_id":"f1","refs":["e2"],"data":{"snapshot_id":"s1","head":{"commit":"abc","tree":"def"},"index":{"digest":"i"},"entries":[],"excluded_flow":"/repo/.agent-coop/f1.md"}}
{"id":"e4","type":"budget.recorded","at":"2026-01-01T00:00:03Z","actor":"conductor","flow_id":"f1","refs":["e3"],"data":{"limit_seconds":7200,"warning_seconds":5400,"accounted_through_action_seq":0}}
{"id":"e5","type":"issue.opened","at":"2026-01-01T00:00:04Z","actor":"reviewer","flow_id":"f1","refs":["e3"],"data":{"issue_id":"i1","symptom":"missing evidence","requirement_ids":["R2"],"evidence_refs":["e3"]}}
{"id":"e6","type":"route.recorded","at":"2026-01-01T00:00:05Z","actor":"conductor","flow_id":"f1","refs":["e5"],"data":{"gap_id":"i1","route":"evidence-collection","owner":"worker","reason":"verification evidence required"}}
{"id":"e7","type":"verification.recorded","at":"2026-01-01T00:00:06Z","actor":"worker","flow_id":"f1","refs":["e6"],"data":{"check_id":"v1","snapshot_id":"s1","command":"collect-evidence","exit_status":0,"performed_at":"2026-01-01T00:00:06Z"}}
{"id":"e8","type":"cause.recorded","at":"2026-01-01T00:00:07Z","actor":"worker","flow_id":"f1","refs":["e7"],"data":{"cause_id":"c1","summary":"evidence was absent","confidence":"confirmed","evidence_refs":["e7"]}}
{"id":"e9","type":"action.started","at":"2026-01-01T00:00:08Z","actor":"worker","flow_id":"f1","refs":["e8"],"data":{"action_id":"act1","kind":"diagnostic","action_seq":1}}
{"id":"e10","type":"action.finished","at":"2026-01-01T00:01:08Z","actor":"worker","flow_id":"f1","refs":["e9"],"data":{"action_id":"act1","kind":"diagnostic","action_seq":1,"started_at":"2026-01-01T00:00:08Z","finished_at":"2026-01-01T00:01:08Z","duration_seconds":60}}
{"id":"e11","type":"attempt.recorded","at":"2026-01-01T00:01:09Z","actor":"worker","flow_id":"f1","refs":["e5","e7","e8","e10"],"data":{"attempt_id":"try1","issue_refs":["i1"],"hypothesis":"verification is now current","action":"record evidence","input_snapshot":"s1","output_snapshot":"s1","evidence_refs":["e7","e8"],"progress_delta":{"new_evidence_event_ids":["e7"],"resolved_requirement_ids":[],"new_cause_ids":["c1"]}}}
<!-- /coop-events:v3 -->
```

## Valid complete example

```text
<!-- coop-events:v3 -->
{"id":"e1","type":"flow.created","at":"2026-01-01T00:00:00Z","actor":"conductor","flow_id":"f2","refs":[],"data":{"flow_id":"f2","schema_version":3,"mode":"analyze","lineage":null}}
{"id":"e2","type":"authority.recorded","at":"2026-01-01T00:00:01Z","actor":"conductor","flow_id":"f2","refs":["e1"],"data":{"scope":"analysis","requested_phases":["analysis"],"applicability":"new","original_requirements":{"R1":"analysis is self-contained"}}}
{"id":"e3","type":"snapshot.captured","at":"2026-01-01T00:00:02Z","actor":"conductor","flow_id":"f2","refs":["e2"],"data":{"snapshot_id":"s2","head":{"commit":"abc","tree":"def"},"index":{"digest":"i"},"entries":[],"excluded_flow":"/repo/.agent-coop/f2.md"}}
{"id":"e4","type":"budget.recorded","at":"2026-01-01T00:00:03Z","actor":"conductor","flow_id":"f2","refs":["e3"],"data":{"limit_seconds":7200,"warning_seconds":5400,"accounted_through_action_seq":0}}
{"id":"e5","type":"phase.recorded","at":"2026-01-01T00:01:00Z","actor":"analyst","flow_id":"f2","refs":["e3"],"data":{"phase":"analysis","status":"completed","evidence_refs":["e3"]}}
{"id":"e6","type":"verification.recorded","at":"2026-01-01T00:01:01Z","actor":"analyst","flow_id":"f2","refs":["e5"],"data":{"check_id":"v2","snapshot_id":"s2","command":"analysis-check","exit_status":0,"performed_at":"2026-01-01T00:01:01Z"}}
{"id":"e7","type":"supervisor.recorded","at":"2026-01-01T00:01:02Z","actor":"supervisor","flow_id":"f2","refs":["e5","e6"],"data":{"trigger_refs":[],"issue_refs":[],"cause_refs":[],"diagnosis":{"confidence":"confirmed","evidence_refs":["e5","e6"]},"recommendations":[],"summary":"analysis gates satisfied"}}
{"id":"e8","type":"terminal.recorded","at":"2026-01-01T00:01:03Z","actor":"conductor","flow_id":"f2","refs":["e5","e6","e7"],"data":{"outcome":"complete","snapshot_id":"s2","review_id":null,"verification_ids":["v2"],"issue_ids":[],"supervisor_id":"e7"}}
<!-- /coop-events:v3 -->
```
