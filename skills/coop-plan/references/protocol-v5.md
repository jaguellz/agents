# Coop protocol v5

New flows use schema 5 and protocol 5.0.0. Read [protocol-v3.md](protocol-v3.md)
for the shared envelope, snapshots, phases, modes, authority, progress, resume,
issue dispositions, supervisor and terminal gates, and [protocol-v4.md](protocol-v4.md)
for judge classifications, routes, actor checks and failed-check gates. Those
rules apply except where explicitly replaced below. Historical v1–v4 documents
and replay behavior remain unchanged; dispatch their own versions. A legacy
continuation needing a successor creates one lineage-linked v5 flow. Verify the
predecessor evidence and ensure only one active successor; the validator cannot
prove exclusivity across files. Never rewrite historical journals.

## Version and journal

`VERSION` contains `5.0.0` with a trailing newline. Release policy is vX.Y.Z:
Z fixes, Y compatible features, X new agents, protocols or incompatible semantics.
All releases within the same major are mutually compatible. Frontmatter has
`schema_version: 5` and `protocol_version: "5.0.0"`. `flow.created.data` has
integer schema_version 5 and the identical protocol_version string. Canonical
numeric `5.Y.Z` is accepted without leading zeroes; malformed versions, other
majors and mismatches are rejected. Same-major additions belong only in the
optional non-gating `extensions` object; ignored extensions cannot authorize
work or satisfy gates. New mandatory fields, events or semantics need a major
version. Unknown event types are rejected.

Markers are exactly `<!-- coop-events:v5 -->` and
`<!-- /coop-events:v5 -->`. Each nonempty line between them is one JSON object
with the exact envelope `{id,type,at,actor,flow_id,refs,data}`. UTC timestamps,
monotonic event order, globally unique event/entity IDs, prior typed references
and duplicate-JSON-key rejection remain mandatory. Only conductor writes the
append-only journal. Actor identifies the source role of the returned payload.
Never invent role output, timestamps, command exits or operator answers.

## Decisions, baseline and information boundaries

Conductor decides testing; analyst recommends with evidence and tester performs
assigned work. Record `required`, `none` or `pending` separately from existing
checks. New or changed unit tests require actual explicit operator authority.
Pending permits independent analysis, including its completion, but blocks
execution, assignments, submissions, integration and joint checks. Ask a concrete
question and continue useful independent analysis; silence is never an answer.
Pause the whole flow only when useful independent work is exhausted.

The default is a shared workspace with fresh no-history worker/tester contexts.
Use isolation only for a concrete technical reason. Freeze immutable baseline
material before either writer starts. A commit can preserve clean bytes; dirty,
staged and untracked bytes, modes, symlinks and deletions need actual custody.
A metadata digest alone does not preserve content. Do not commit or stash the
operator's work to manufacture a baseline. Late tester starts from the original
baseline, with original interfaces and infrastructure.

Record disjoint write scopes, baseline read scopes and permitted commands before
work. Worker owns production/configuration; tester alone owns tests. Baseline
reads use immutable material; own current scope is readable. No direct sibling
communication, new artifacts, tests/code changes, messages, growing flow, global
diff/search, or revealing raw joint logs may pass to either writer. This boundary
persists after submission, integration and throughout repairs. Reconcile generic
mandatory checks before assignment: conductor runs shared checks and keeps raw
output; defer explicitly and retain every required check. A no-history context
and JSON records cannot prove actual reading or OS isolation.

Conductor, judge and reviewer inspect the complete result. Conductor forwards
sanitized scenario, expected/actual behavior and violated requirement. If a
specific sibling fragment is indispensable, record disclosure before transmission
with exact scope and digest. Derived independence for that fragment is never
automatically restored. Do not claim complete independence after disclosure.

With `none`, do not launch tester or fabricate its submission. Existing checks,
review and supervisor still apply. If test changes become necessary, update to
`required` and assign tester from the original baseline. After execution, do not
withdraw tester or reduce test work.

## V5 events

All new events have actor conductor unless specified. Strings are nonempty and
lists unique unless explicitly nullable or allowed empty. IDs are declared as
entities; event references remain distinct. Inherited fields retain their rules.

- `question.recorded`: question_id, question, blocking_for (nonempty subset of
  testing-decision|execution|override), evidence_refs (nonempty).
- `authority.recorded`, actor operator: all inherited authority fields. Optional
  answers_question_id requires a prior question in envelope refs and actual
  operator_decision. An unsolicited operator_decision needs no invented question.
  Optional authorized_test_kinds is a unique subset of integration|contract|unit
  and requires operator_decision containing the actual grant. Conductor cannot
  mark a denial as authorization.
- `testing.decided`: decision_id, decision required|none|pending, reason,
  evidence_refs (nonempty), test_kinds (subset integration|contract|unit), checks
  (`[{name,command}]`), question_id (nullable), answer_ref (nullable authority
  EVENT ID). Required needs nonempty kinds; none needs empty kinds. Implementation
  needs nonempty checks with unique names and exact commands. Pending needs an
  unanswered testing-decision question and null answer_ref. Resolving pending
  needs that question's real operator answer. An unsolicited operator authority
  may be answer_ref with question_id null. Unit work requires answer_ref to
  operator authority whose authorized_test_kinds includes unit and whose actual
  operator_decision grants it. Latest decision controls work; changed check plans
  require fresh success for every current command.
- `execution.started`: execution_id, baseline_snapshot (current), decision_id
  (latest resolved), workspace_mode shared|isolated, workspace_reason,
  baseline_material `{location,manifest_digest}`. Completed analysis required;
  one immutable execution. Location is canonical absolute, digest lowercase
  SHA256. Isolated mode needs its concrete reason.
- `role.assigned`: assignment_id, execution_id, role worker|tester,
  baseline_snapshot, workspace, write_scope, baseline_read_scope, commands,
  decision_id, evidence_refs (nonempty). Exactly one assignment per role; worker
  required, tester only for required. Workspace is canonical absolute. Scopes
  are nonempty safe relative prefixes: no globs, backslashes, absolute paths,
  traversal, empty components, escapes or flow artifacts. Reject lexical and
  symlink-resolved write overlap. Shared roots may coincide; isolated roots must
  be distinct and nonnested. Commands may be empty.
- `submission.recorded`, actor matching worker|tester role: submission_id,
  execution_id, assignment_id, role, baseline_snapshot, artifact_digest,
  changed_paths (may be empty), evidence_refs, stage initial|repair. No pair_id.
  Digest is lowercase SHA256 of only that owner's artifacts. Exactly one initial
  per assigned role; late tester initial is valid. Repair needs its own initial,
  current integration, applicable owner route_ref and handoff_id whose source_refs
  include that route event. Keep v4 route freshness and ownership rules.
- `handoff.recorded`: handoff_id, execution_id, recipient worker|tester,
  source_refs (nonempty), summary (sanitized), disclosure_refs (may be empty).
  Recipient is assigned; disclosure refs match recipient and execution.
- `disclosure.recorded`: disclosure_id, execution_id, recipient worker|tester,
  source_role worker|tester, paths (nonempty), content_digest (lowercase SHA256 of
  the disclosed fragment), reason. Distinct assigned roles; paths lie in source
  scope. Record before transmitting. Review acknowledges every disclosure ID.
- `integration.recorded`: integration_id, execution_id, decision_id, submissions
  `{worker:ID,tester?:ID}`, snapshot_id, evidence_refs. Latest decision and latest
  submissions, exactly assigned roles, tester enrolled when required. Pause both
  writers before full capture/integration and through checks. Capture the entire
  tree after submissions; never hide sibling artifacts from the snapshot.
- `override.recorded`: override_id, requirement_ids (original IDs), authority_ref
  (same-flow operator authority EVENT with actual operator_decision), scope,
  replacement, reason. If answering a question it concerns override. Keep original
  text and matrix keys unchanged; scope is bounded to this flow. An override
  cannot waive protocol safety, role ownership, budget or evidence gates. Reuse
  an applicable existing authorization without asking again.
- Initial `budget.recorded` adds inherited null without lineage, otherwise
  `{predecessor_flow,evidence,spent_seconds,reserved_seconds,reserve_reason}`
  matching lineage.successor_of. Amounts are finite and nonnegative; positive
  reserve needs a reason. Evidence is a nonempty reference/location string.
  Seed cumulative usage once with spent+reserve and never reset it on resume or
  successor. Unknown historical usage needs an honest reserve, not invented
  timing. Later budgets may omit inherited; supplied inheritance must be
  unchanged. Preserve warning 5400, limit 7200 and extension authority.

`action.finished.at` equals finished_at from one actual timestamp. Diagnostics
and repairs share the cumulative budget. After exhaustion only summary and the
supervisor's narrow feedback reporting exception remain; no renewed repair work.

## Joint verification, failures and completion

Joint `verification.recorded` actor is conductor. Retain inherited check_id,
integration_id, snapshot_id, command, exit_status and performed_at; add check_name,
started_at, finished_at, before_snapshot_ref, after_snapshot_ref. Optional
evidence_refs resolves to prior typed entities/events; optional output_path is a
nonempty string identifying log metadata only. Neither field grants freshness,
pass status or progress. Other arbitrary data fields remain rejected; future
optional additions use extensions. Snapshot refs
are earlier snapshot EVENT IDs, both identifying the integrated full snapshot.
Ordering is integration <= before capture <= start <= finish <= after capture
<= recording; performed_at equals finished_at. Start follows all applicable
failure-resolution evidence. Name and exact command match the latest plan.

Capture HEAD/index/worktree before and after each check; preserve external changes
and reconcile drift. Differing interval snapshots reject success even for exit 0.
Two equal captures cannot prove absence of transient reverted changes. Same-digest
recapture after honest check finish does not make success stale by replacing its
capture timestamp. Changed snapshot/integration/decision/submissions or later
failure invalidate success; never relabel an old pass after diagnosis. Do not
rerun valid checks solely to produce new journal rows.

Every failed joint check retains v4 diagnosis gates: judge classifies
implementation, test, both, environment, ambiguous or insufficient-evidence;
conductor routes owners. Environment/insufficient-evidence needs a new cause with
actual evidence after route and a fresh check. Ambiguous needs an actual operator
answer. Repair handoffs preserve persistent blindness. No repair or reintegration
bypasses diagnosis. There is no fixed round limit; budget and progress gates apply.

An honest non-conformant review may retain unresolved issues in finding_ids or
gap_ids. Every historical issue must have a disposition or appear in those lists;
closed issues still require matching fresh reviewer dispositions. Open or recurred
issues always block terminal completion.

Final review uses the current full snapshot, every historical issue disposition,
all disclosure_ids and fresh success for every current required check. Final
reviewer remains the only source of issue-closing dispositions. Terminal selects
all corresponding successful check IDs, current review as authorized and a later
supervisor. The selected final review must follow the current testing decision,
integration and selected required verification evidence, even if the snapshot
digest has not changed. V3 phase/completion gates remain: execute-only does not implicitly
add review. Append-only original requirements and historical issues survive fixes.

Supervisor reports review_state, last confirmed memory_state and pending operation
separately. After uncertain revise, recall the exact nonempty project/key/current
ID first, verify identity and actual receipts, and only then retry against the
verified current ID. Never duplicate remember, invent successor IDs, or reopen
fixed code because Memory lags. Feedback reconciliation grants no repair budget.

## Continuation assessment

Conductor decides whether another repair/diagnostic action is worthwhile;
supervisor supplies evidence, causes and options as advice. Compare semantic
issue/cause/approach/outcome history before continuing, including recurrence and
A-to-B-to-A oscillation. State a falsifiable hypothesis, expected observable
result and why the action adds evidence or removes a defect. Record this in
existing route reason, sanitized handoff summary and attempt hypothesis/action,
evidence_refs and progress_delta fields; no new events or framework are needed.
A prospective hypothesis is not earned progress_delta. Negative diagnostic
evidence can count when it excludes a concrete cause. Equivalent retries need
changed relevant conditions. Equivalent checks with only new timestamps,
capture IDs, integration IDs or log metadata do not earn progress; snapshot,
command and outcome remain semantic evidence. Interval freshness checks still
use the original timing and capture fields.

Long-running useful work is acceptable. Duration, fixed round counts, agent
restart and new wording alone establish neither stagnation nor progress. If no
justified useful next action remains or an operator decision is necessary,
conductor asks a concrete question with tried approaches, evidence and options,
continuing unrelated authorized work while waiting. Silence is not permission;
a supervisor summary alone grants no renewed permission. Preserve the cumulative
120 minute ceiling and 90 minute warning as emergency limits, not usefulness
detectors; required verification and all other safety gates remain mandatory.

## Recording examples and CLI

Use the canonical data shape, actual timestamps and prior IDs. For example,
a decision without new tests (after analysis and authority event `e-authority`):

```json
{"id":"e-testing","type":"testing.decided","at":"2026-10-23T09:00:00Z","actor":"conductor","flow_id":"example","refs":["e-authority"],"data":{"decision_id":"testing-1","decision":"none","reason":"Existing integration check covers the bounded change","evidence_refs":["e-authority"],"test_kinds":[],"checks":[{"name":"integration","command":"make integration-test"}],"question_id":null,"answer_ref":null}}
```

For a joint check, capture before and after with the existing snapshot CLI,
append both snapshot.captured events, then append the check with their EVENT IDs:

```json
{"id":"e-check","type":"verification.recorded","at":"2026-10-23T09:03:02Z","actor":"conductor","flow_id":"example","refs":["integration-1","e-before","e-after"],"data":{"check_id":"check-1","integration_id":"integration-1","snapshot_id":"FULL_SNAPSHOT_SHA256","check_name":"integration","command":"make integration-test","exit_status":0,"started_at":"2026-10-23T09:01:01Z","finished_at":"2026-10-23T09:03:00Z","performed_at":"2026-10-23T09:03:00Z","before_snapshot_ref":"e-before","after_snapshot_ref":"e-after"}}
```

The snapshot placeholder must be replaced by the actual registered digest.
Do not copy example success, timestamps or commands as evidence. Record full
canonical events directly; no append helper or new CLI is introduced.

`python3 -B coop/flow_quality.py snapshot --repo ROOT --flow PATH` retains
`{ok,snapshot}`. `python3 -B coop/flow_quality.py validate PATH [--repo ROOT]`
retains JSON and exit status 0/1. V5 results additionally include protocol_version,
testing_decision (null|required|none|pending), assigned_roles and disclosures
(entity IDs). Without --repo checks are structural; live validation compares the
complete actual snapshot excluding only the exact flow path. Validate after
consequential transitions and after terminal recording, before claiming completion.
