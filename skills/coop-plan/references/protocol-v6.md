# Coop protocol v6

New implementation flows use schema_version 6 and protocol_version 6.0.0. Only conductor physically writes the journal. Explicit dispatch preserves historical v1–v5 semantics and documents; v6 is a separate runtime.

## Historical dispatch

Read the artifact schema_version before selecting its immutable protocol document. All filenames below are relative to the canonical installed directory `$HOME/.agents/skills/coop-plan/references/`:

| schema_version | Protocol file |
| --- | --- |
| 1 | protocol-v1.md |
| 2 | protocol.md |
| 3 | protocol-v3.md |
| 4 | protocol-v4.md |
| 5 | protocol-v5.md |
| 6 | protocol-v6.md |

Do not apply v6 launch, role, budget or completion rules to an older artifact. Historical documents and replay semantics remain immutable. V6 does not silently migrate a legacy journal or adopt inherited legacy consumption as zero.

## Material-stop conditions

Use the same complete stop taxonomy as MAIN. Ask the operator only when continuation requires resolution of a material ambiguity, scope or acceptance expansion, a new product decision, a dependency, a closed domain value, a breaking change, an unauthorized destructive or external mutation, meaningful drift, an unavailable capability, an instruction conflict, or no evidence-justified useful next step after conductor assessment. Selection among multiple active flows when no flow path was supplied is an orchestration stop, not a reviewer finding.

Conductor alone communicates operator decisions and approval questions. It may resolve routine technical contract or implementation mappings within already authorized behavior; a phase transition, unchanged approach, internal ID or ordinary in-scope repair is not a new approval gate. Judge reports evidence and uncertainty without expanding authority. Supervisor advises. Conductor owns continuation assessment using evidence, a falsifiable hypothesis, expected result and usefulness; detect semantic recurrence and oscillation without treating duration or round count alone as failure. The cumulative repair/diagnostic budget below still applies during review fixes and continuation; a new report, resume or supervisor summary cannot reset or extend it.

## Phase contexts

Every phase agent starts in a fresh context isolated from all prior conversation history. In Codex use `fork_turns="none"`; all other harnesses must use an equivalent no-history launch. Supply self-contained original requirements, role instructions, immutable baseline inputs and bounded permitted evidence. Persistent worker/tester blindness and exceptional disclosure rules remain in force throughout repairs.

## Architecture and command interface

Separate ReplayV6 (prefer coop/v6.py); preserve Replay/ReplayV4/ReplayV5 behavior and protocol-v1.md, protocol.md, protocol-v3.md through protocol-v5.md byte-identical. Add dispatch to existing flow_quality.py. Reuse snapshot and strict JSON helpers. VERSION 6.0.0; compatible 6.x.y explicit dispatch. No automatic historical migration.

CLI (JSON stdout, exit 0 success, 1 validation/execution failure):
- Existing snapshot --repo ROOT --flow FLOW and validate FLOW [--repo ROOT] retain historical outputs.
- append FLOW --event-file JSON [--repo ROOT]: one strict JSON event; candidate replay before atomic append, preserve prior bytes/prose; rejected candidate leaves flow byte-identical. Lock mutations; reject symlink flow/parent/control path traversal and binding conflicts.
- run FLOW --check CHECK_ID --repo ROOT --output ABS_PATH: fixed argv/cwd from registered check with shell=False, output outside measured repository. Cheap preflight before admission; refusal does not spawn or change flow. Persist start before spawn (failed spawn consumes start), hold shared heavy lock until actual child exit, with its descriptor retained by a separate command guardian and inherited by the actual child so runner termination or executable descriptor cleanup alone cannot release exclusion, capture before/after snapshots and actual result, append finish even on nonzero. JSON includes run_id, status, exit_status (nullable), before_snapshot, after_snapshot, output_path. Unknown lost exit is never success. No automatic retries.

Conductor-owned .agent-coop/.v6-runtime/ contains immutable task ID to canonical flow binding and advisory locks, no second journal and no .git writes. Create control files on first flow.created before baseline capture; lock file bytes remain unchanged. Same declared task cannot use second flow to reset limits; resume same journal. Document trust boundary: cannot detect invented task IDs describing same task. Legacy adoption unsupported initially: inherited must be null; never silently zero legacy consumption.

## Envelope

Existing Markdown frontmatter identity with schema_version: 6, protocol_version: 6.0.0, repository.root, flow_id and existing mode conventions. Markers <!-- coop-events:v6 --> and <!-- /coop-events:v6 -->. Existing frontmatter parser conventions remain.
Each event: id, type, at (UTC ISO timestamp), actor, flow_id, refs (prior event IDs), data. Optional envelope note, display_refs, extensions; presentation only. Event IDs and typed entity IDs are separate namespaces. Reject duplicate/unknown semantic fields, invalid types/enums, nonfinite values, backward timestamps, unknown/unresolved references. Optional semantic fields below use explicit null (or empty collections) rather than implicit facts.

Payload field contract:
- flow.created: task_id, flow_id, schema_version (6), protocol_version, mode, inherited (null).
- authority.recorded: authority_id, scope (string), original_requirements (ID->text map), operator_decision (string), authorized_test_kinds (list), budget_extension_seconds (nonnegative number), extra_launches ({lint:int,full-suite:int}).
- snapshot.captured: existing complete snapshot payload (including snapshot_id).
- plan.recorded: plan_id, authority_ref, baseline_snapshot, baseline_material ({path:string,manifest_sha256:string}), objective, required_roles (worker/tester subset), role_reason (string), testing_decision (required/none/pending), test_kinds (list), scenarios (below), checks (below), lint_not_applicable_reason (nullable string), question (nullable string), answer_ref (nullable authority ID).
- role.assigned: assignment_id, role, plan_id, baseline_snapshot, workspace (canonical path), workspace_reason (nullable), write_scope (safe repo-relative prefix list), baseline_read_scope (list), commands (argv list).
- submission.recorded: submission_id, assignment_id, role, baseline_snapshot, artifact_digest (SHA256), changed_paths (list), stage (initial/repair), route_ref (nullable route ID), handoff_ref (nullable handoff ID).
- integration.recorded: integration_id, snapshot_id, submissions (role->submission ID map).
- disclosure.recorded: disclosure_id, recipient (worker/tester), source_role (worker/tester), paths, content_digest (SHA256), reason.
- handoff.recorded: handoff_id, recipient, source_refs (prior event IDs), summary, disclosure_refs (disclosure IDs).
- command.started: run_id, check_id, plan_id, snapshot_id, argv, cwd, kind, started_at, output_path, retry (null or {previous_run_id,changed_condition_refs:[event IDs],hypothesis,expected_result}).
- command.finished: run_id, status (passed/failed/unknown), exit_status (int/null), finished_at, after_snapshot_ref, output_path, evidence_refs (prior event IDs).
- issue.recorded: issue_id, category (product/verification/environment/administrative), summary, scenario_ids, paths, source_refs (event IDs), ambiguous (bool).
- judgment.recorded: judgment_id, issue_id, run_id, classification (implementation/test/both/environment/insufficient-evidence), reason, evidence_refs.
- route.recorded: route_id, issue_id, owner (worker/tester/evidence/operator), judgment_ref (nullable), hypothesis, expected_result, reason.
- coverage.recorded: coverage_id, snapshot_id, rows (below), limitations (string list).
- review.recorded: review_id, snapshot_id, coverage_ref, verdict (approved/changes-required), issue_dispositions (list of {issue_id,status,reason,authority_ref:null or authority ID}), disclosure_refs, limitations.
- activity.started: activity_id, kind (repair/diagnostic), started_at, reason.
- activity.finished: activity_id, finished_at, outcome.
- supervisor.recorded: summary, problems (list of {key,state,evidence_refs,memory_status:recorded/pending,receipt:null or string,error:null or string}).
- metadata.corrected: target_event_id, patch (only note/display_refs), reason.
- state.changed: status (running/paused), reason, authority_ref (nullable).
- terminal.recorded: status (complete), snapshot_id, review_ref, coverage_ref, limitations.

Actors: authority=operator; submission=matching worker/tester; review=reviewer; judgment=judge; supervisor=supervisor; all others conductor. Actor is asserted provenance, not OS authentication. Only conductor physically writes journal.

## Semantics

Implementation required_roles nonempty subset worker/tester; no analyst prerequisite. Testing required requires tester, none permits worker-only, pending blocks dependent execution but not analysis. Unit work requires operator authorized_test_kinds unit. Baseline custody remains original across updates/late tester. Safe relative disjoint owner scopes; reject flow/control paths, escape, cross-role overlap. Latest submission of exactly selected roles integrated. Repair requires matching owner route and later sanitized handoff. Prior disclosure identifies recipient and source scope; all disclosure IDs acknowledged by final review. Runtime cannot attest model blindness. No direct worker/tester contact; no sibling live reads, growing flow/global searches/raw joint logs at any phase. Shared workspace default, isolation only concrete technical reason.

Check: {id,kind,argv,cwd,scenario_ids,required:bool,preflight:string}. Kinds lint/full-suite/targeted/build/vet/generation/benchmark/lightweight. All except lightweight heavy and serialized. All checks run by conductor with paused writers. integration.recorded attests that selected writers have submitted and are quiescent for shared checks; a new assignment, submission or owner repair handoff invalidates this attestation until reintegration. state.changed paused pauses the entire task and blocks commands until explicit resume; command admission requires running task and a current integration. One lint and <=one full-suite start per task; starts include failed/unknown. New check names/argv aliases/plan IDs/resume/agents cannot reset counts; immutable existing check ID definition. Extra actual operator authority can add scoped allowance. Exact targeted retry needs changed relevant conditions or falsifiable hypothesis; no unchanged blind retry. Persist real start/finish and snapshots. Passed requires exit0 and unchanged interval. Failed requires nonzero integer. Unknown lost exit nullable. Drift with real exit0 records status unknown and preserves exit0 (explicit exception to lost-exit null, never eligible as pass). No timeout policy changes.

Scenario: {id,requirement_ids:[IDs],consumers:[strings],paths:[safe prefixes],verification:test/review}. All requirements represented, all affected consumers/scenarios declared. New functional behavior needs integration tests. Review-only criteria need explicit reason.
Coverage row: {scenario_id,run_ids:[IDs],review_only_reason:null or string,applicability:current/retained,changed_paths:[paths],reason:string}. Exactly one row per current scenario. Referenced runs declare scenario. Current requires successful run on same artifacts. Retained requires historical success and explicit intervening changed paths/reason; compute changed paths from snapshots. Relevant path changes need fresh targeted success, no semantic relabel. New integration IDs, equal snapshots and administrative notes do not stale evidence/review. Reviewer checks causal sufficiency and indirect consumers; runtime validates declared mapping, not arbitrary causality. Full suite on old snapshot plus current sufficient targeted evidence allowed; report actual version honestly.

Issues: actual failed/unknown command required for judgment, no invented failures. Ambiguous issue requires judge before repair route. Clear lint/reviewer issue routes directly. Reviewer dispositions fixed/fixed-without-rerun/open/accepted-limitation. Accepted limitation needs actual operator authority. Failed lint may complete with findings linked to run, routed owner repair and reviewer fixed-without-rerun; retain failed status and explicit 'lint findings corrected and reviewed; lint not rerun'. Does not waive environment/unknown/missing verification. Unknown required checks block unless explicitly authorized limitation. Required checks and scenario coverage both assessed; no broad fake green status.

Budget: one repair/diagnostic activity interval; real elapsed time + prior usage, no double counting commands; open interval counts for admission. Warning5400s/block7200s for new repair/diagnostic work, actual extension authority only. Resume/correction never resets. Honest closing of open command/activity remains allowed after ceiling. Coordinator uses evidence/hypothesis/value, recurrence and oscillation to decide continuation, not time/round count alone. Supervisor advisory, no extra completion gate; all problems require Memory reporting, failures remain pending.

Metadata patch only note/display_refs, overlay not byte rewrite; cannot modify command/status/times/snapshots/authority/scopes/ownership/baseline/counters/requirements. Invalid appends rejected before poisoning journal. Complete requires current independent approved review, sufficient coverage, resolved findings, honest limitations. Review and completion revalidate the executable current plan, its exact selected role integration and current coverage obligations; an added role/scenario or pending decision cannot reuse an earlier approval that no longer satisfies those obligations. Approval is internally bound to the semantic plan obligations, including selected roles, requirements, scenarios and their consumer/path/verification mappings, and check definitions; changing them needs fresh independent approval. Plan IDs, ordering of set-like fields and administrative references do not change that binding. Equal-content evidence remains reusable when the current obligations are unchanged and satisfied. Journal validation is not monitoring of unrecorded commands or actual file reads.


## Operating the journal

Use `python3 -B "$HOME/.agents/coop/flow_quality.py"` with the commands above. Initialize a Markdown file with the established frontmatter keys protocol: coop, schema_version: 6, protocol_version: 6.0.0, artifact: flow, flow_id, mode, phase, status, repository.root, repository.head_at_start and lineage: null; keep established nested repository conventions. Place the v6 opening/closing markers around an initially empty body. Use append for first flow.created, then capture and append the original snapshot; runtime controls and immutable task binding must exist before baseline measurement. Every payload field listed above is mandatory; use explicit null/empty collections for optional semantics. Typed IDs are distinct from event IDs; refs, source_refs and evidence_refs address prior events.

Register literal command argv, canonical repository cwd, required flag, scenarios and a nonempty human-readable preflight description. The runner performs mechanical cheap admission (plan/state/binding/allowance/budget/cwd/executable/output/freshness/lock checks); conductor confirms the declared preflight conditions. Shell strings are never executed. Writes stay paused during command execution; runtime serializes with immutable-byte advisory locks. Output must be a new canonical absolute path outside the measured repository with an existing parent. An executable missing or lacking execute permission during cheap preflight refuses before admission without consuming a start; a genuine post-admission spawn failure persists start and closes unknown/null exit; a killed runtime leaves an open consumed start for honest manual unknown closure, never automatic retry. A separate local command guardian retains the heavy-lock descriptor while waiting for the real child and sends its actual exit over an ephemeral pipe; the guardian is not a second journal or command allowance. Runner death cannot release exclusion before child exit, including when the executable closes inherited descriptors. All controls are local and trusted; advisory locks cannot prevent an uncooperative outside actor.

The runner derives a targeted retry record only from relevant intervening scenario-path changes or a later applicable recorded route hypothesis. A route for an unrelated scenario cannot justify a retry. Refusal leaves flow bytes unchanged and spawns nothing. Existing check definitions and original scenario/requirement mappings are immutable; updates may add work, not remove required work or withdraw roles. No legacy adoption, automatic successor or automatic retry exists in this release.

Plan with the smallest sufficient worker/tester team and optional analyst. Tester-only is supported; testing none is worker-only, required includes tester, pending waits for actual authority answer. Preserve original baseline material, permissions/modes, staged and untracked content, symlinks and deletions. Shared workspace and sequential roles are default; isolation requires technical reason. Disjoint owner scopes and frozen assignments persist through repairs. Writer commands and read scopes must honor blindness; conductor owns shared heavy checks and logs. Only an explicit scheduled generation owner may run a generator that requires integrated inputs, with disclosure/access reconciled first.

Every original requirement appears in scenarios; declare direct and indirect consumers. Test scenarios need actual successful registered runs. Review-only criteria require explicit reason. New behavior needs integration tests; unit work requires actual operator authority. Coverage retained rows list the computed union of changed paths from referenced successes to the current snapshot and justify why evidence still applies. If any relevant path changed, include fresh current targeted success. The runtime checks declared paths and scenario mapping; reviewer checks causal sufficiency, indirect effects and whether tests are integration evidence in context.

Review records must disposition every historical issue and acknowledge every disclosure. Completion selects current independent approved review, its matching coverage and the integrated latest submissions. Same-content recapture, administrative overlays and new integration IDs do not stale artifacts. Lint failure correction requires a linked issue/run, owner route, repair submission and reviewer fixed-without-rerun, plus exact terminal limitation “lint findings corrected and reviewed; lint not rerun”. Other missing/unknown/environment evidence needs actual resolution or explicit operator-authorized limitation. Terminal limitations include coverage/review limitations.

One repair/diagnostic interval at a time accumulates real elapsed seconds; commands within it are not counted twice. Warning at 5400 seconds and admission block at 7200, plus actual operator extension, preserve usage across resume. Closing already-open activity/command remains legal after ceiling. New owner repair handoffs and every role assignment, including a first late-role assignment, require budget admission; administrative recording does not authorize further repair dispatch. Conductor assesses useful evidence/hypothesis/value and recurrence before further work; time alone is not stagnation. Supervisor reports every problem to Memory with receipts or pending failures but is advisory, not an extra acceptance gate.

Metadata correction overlays only note/display_refs on a prior event and preserves all old bytes. It cannot modify semantic facts or reset counters/budget. After complete, only presentation corrections and supervisor feedback may append. Actor is asserted provenance, not authentication. Runtime cannot detect unrecorded commands, arbitrary causal sufficiency, actual model reads, invented task IDs for the same work or tampering by an authorized local writer. Do not claim those protections from successful validation.
