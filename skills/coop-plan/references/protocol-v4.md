# Coop protocol v4

New implementation flows use v4. Read [protocol-v3.md](protocol-v3.md) for the
shared envelope, snapshots, phases, modes, statuses, authority, budget/progress,
resume, reviewer issue dispositions, supervisor freshness and terminal gates.
Those rules remain in effect except the explicit additions below. Legacy v1,
v2 and v3 documents stay byte-identical. Historical v3 uses its own validator
semantics; do not silently upgrade or add a legacy bypass to v4. Legacy work
requiring a successor creates one lineage-linked v4 flow, preserving scope and
original authority; never activate predecessor and successor together.

Frontmatter has `schema_version: 4`; flow.created.data.schema_version is integer
4. Journal markers are exactly `<!-- coop-events:v4 -->` and
`<!-- /coop-events:v4 -->`. Envelope remains
`{id,type,at,actor,flow_id,refs,data}`. Additional actors are tester, judge and
scraper. Only conductor writes the journal; role actors identify returned
payloads, not filesystem permission. New event/entity IDs are globally unique.
All references resolve to earlier events/entities. Current snapshot means the
latest registered stable real capture, not a caller-provided freshness flag.

## Lifecycle and real isolation

Analyze-only work requires no pair. Any v4 execution/review/cycle involving
implementation requires completed analysis, a frozen blind worker/tester pair,
both initial submissions, integration of both latest submissions, fresh joint
verification, judge diagnosis and owner routing of every failed joint check,
fresh successful verification, then final reviewer and supervisor as authorized
by the requested phases. Execute-only never implicitly authorizes final review.
Review/terminal retain v3 phase, reviewer-close, budget and supervisor gates.
Repair/diagnostic budget is unchanged: 7200 seconds, warning at 5400.

Both roles start in no-history contexts from the same frozen repository
baseline, in distinct nonnested isolated workspaces. Worker owns production and
configuration, tester owns tests and fixtures; scopes are disjoint safe relative
path prefixes. Before both initial submissions neither may inspect sibling new
code/tests, artifacts, messages or a growing flow containing them. Conductor
must enforce real environment/artifact isolation; a journal cannot prove that
filesystem access was actually isolated. Missing isolation is a capability
blocker. Both initial submissions remain mandatory when no new tests apply;
tester independently verifies analyst applicability evidence.

## New events

`pair.started`, actor conductor:

- pair_id; baseline_snapshot, the current registered snapshot;
- worker_workspace and tester_workspace: absolute normalized distinct nonnested
  paths;
- worker_scope and tester_scope: nonempty arrays of disjoint safe relative path
  prefixes, with no absolute paths, backslashes, dot/dotdot/empty components or
  glob expressions; prefix p covers p itself and p/descendants;
- test_required: boolean; test_reason: nonempty text. False additionally requires
  nonempty evidence_refs referring to phase.recorded completed analysis applicability
  whose envelope actor is analyst; conductor/worker completion cannot substitute.
  False never bypasses the pair.

The baseline and pair are immutable for the flow.

`submission.recorded`, actor worker or tester equal to data.role:
submission_id, pair_id, role, baseline_snapshot, artifact_digest (lowercase SHA256),
changed_paths, evidence_refs, stage initial|repair. Paths must fall inside that
role's scope and baseline_snapshot must equal the pair baseline. Exactly one
initial submission per role precedes first integration. Repair requires both
initial submissions, prior integration and route_ref to an applicable earlier
route.recorded for that role after its prior submission and current integration.
Only implementation-fix/worker and test-fix/tester authorize repairs; generic
evidence-collection never does. The route source must belong to the current
integration: judgment.integration_id matches, or reviewer.snapshot_id matches
the integrated snapshot and the review follows integration. A changed snapshot
captured while applying an authorized repair does not invalidate that route; a
new integration or that role's next submission does. Changed paths describe
the submitted artifacts; digest binds the actual submitted patch/artifact. The
journal cannot independently attest unprovided artifact contents.

`integration.recorded`, actor conductor: integration_id, pair_id,
worker_submission, tester_submission, snapshot_id, evidence_refs. Both latest
submissions are mandatory and snapshot_id is current. Integration IDs are unique.
A repair may reuse the unchanged sibling's submission, but cannot integrate a
stale submission in place of a newer one.

Implementation `verification.recorded` retains the v3 fields check_id,
snapshot_id, command, exit_status, performed_at, and adds integration_id matching
the current integration and snapshot. Historical analysis evidence is not a
joint implementation check. A later failure invalidates an earlier pass until a
new pass. Record actual output/evidence through references; an invented success
claim is not verification. performed_at must be at or after current integration
and all applicable latest failed-check, judgment, route, operator-resolution and
diagnostic-cause evidence timestamps, and at or before the recording event time.
Recording a new event with an old check time cannot satisfy fresh verification
after failure/resolution. Analysis-only and historical v3 semantics are unchanged.

`judgment.recorded`, actor judge: judgment_id, integration_id, verification_ids
(nonempty failed check IDs of the current integration/snapshot), classification
implementation|test|both|environment|ambiguous|insufficient-evidence, issue_id
(existing), evidence_refs (nonempty), rationale (nonempty). Judge must inspect
requirements, production code, tests and actual logs/environment, not infer
blame from logs alone. Judge cannot write review.recorded or close issues.

`route.recorded`, actor conductor, retains gap_id, route, owner, reason and adds
judgment_id for a judged failure. gap_id equals judgment.issue_id. Routes follow
the judgment:

| Classification | Route | Owner |
| --- | --- | --- |
| implementation | implementation-fix | worker |
| test | test-fix | tester |
| both | both implementation-fix and test-fix routes | worker and tester respectively |
| environment or insufficient-evidence | evidence-collection | worker or scraper |
| ambiguous | operator | operator |

Existing evidence-collection/supervisor/operator routes remain supported.
Reviewer-origin findings can also route implementation-fix/worker or
test-fix/tester without inventing a failed-check judgment. Such a route requires
data.review_id resolving to an earlier fresh review.recorded entity on the
current integrated snapshot after integration; gap_id must be explicitly listed
in that review's finding_ids or gap_ids. Exactly the corresponding owner is
allowed. A repair route selects either judgment_id or review_id, never both.
Judgment routes must refer to the current integration, not a previous repair.
Repairs must cite the applicable route event in route_ref; old routes cannot be
reused after another integration or the owner's next submission.

For ambiguous classification, after the operator route append new
`authority.recorded` actor operator with all normal authority fields plus
resolves_judgment_id equal to the judgment ID, nonempty operator_decision
containing the original operator answer, and the judgment in envelope refs.
Only then may repair, integration or verification continue. No inferred answer
or timeout is authority.

For environment/insufficient-evidence, after an evidence-collection route append
new cause.recorded with nonempty evidence_refs and summary of actual diagnostic
evidence, then perform a fresh check on the current integration. Cause alone
never means success; factual sufficiency remains for reviewer assessment.

## Failure and completion gates

An undiagnosed failed joint check forbids repair, next integration, final review
and terminal completion. Diagnosis requires matching routes; both requires both
owners. Evidence/operator gates above apply before continuation. Do not close a
check merely by changing classification, snapshot or integration. Every failure
must remain diagnosed in history. Issue closure remains exclusively supported
by a fresh final reviewer disposition under v3 rules; judge cannot substitute.

Review and completion require the latest pair/submissions integrated and at
least one current successful joint check after any later failure. Terminal
verification_ids must select current joint success. Final reviewer must follow
the latest completed implementation and review the actual merged change and
snapshot. Supervisor summary must follow the required current evidence;
warning, exhaustion, stagnation, recurrence, regression, conflicting review and
resume gates remain unchanged. Failed/blocked outcomes may report unresolved
evidence honestly and must not claim successful acceptance.

## Read-only CLI

`python3 -B coop/flow_quality.py snapshot --repo ROOT --flow PATH` returns
`{ok,snapshot}`. `python3 -B coop/flow_quality.py validate PATH [--repo ROOT]`
returns JSON ok and exit status 0/1. Dispatch by schema_version 3 or 4; without
--repo validation is structural only. Live validation compares actual repository
HEAD/index/worktree/untracked digests, excluding only the exact flow path. The
helper never runs agents, mutates repositories or proves isolation from journal
assertions alone.
