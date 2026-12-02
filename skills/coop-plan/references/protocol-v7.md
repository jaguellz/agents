# Coop v7

## Working contract

New engineering tasks use this lightweight contract. Conductor keeps a compact editable task note with the original request and authority, scope, acceptance scenarios and affected consumers, role choices and reasons, ownership, original baseline, next steps, check evidence, findings and current status. Use a supplied note path or a convenient project-local Markdown file. There is no mandatory note schema, JSON event stream, universal ID set, event order, terminal event, runtime control directory, lock, validation or replay step. Editing the note is ordinary documentation; never rewrite actual past outcomes or authority. No wrapper or new runtime is required.

The root conductor alone communicates with the operator and maintains the note. It inspects read-only, assigns implementation to worker and tests to tester, and owns shared commands. It never edits task implementation, configuration, generated output or tests. A clear task needs no analyst. Select the smallest sufficient writer team: testing required selects tester, none selects worker only, and test-only work may use tester alone. Pending testing decisions block dependent execution until an actual operator answer; useful independent analysis may continue. New observable behavior needs integration coverage, preferably through existing infrastructure; new or modified unit tests need explicit operator authority.

## Independent work

Before writers start, preserve an immutable original baseline sufficient to recover the relevant original files, including staged, dirty and untracked changes, modes, symlinks and deletions. A clean commit plus captured original dirty bytes is sufficient; no universal full-repository copy or manifest ritual is required. Late roles use that same original baseline. Give each phase agent fresh no-history context (`fork_turns="none"` in Codex), original authority, a self-contained bounded assignment, disjoint write ownership, baseline read scope and permitted commands. Shared workspace and sequential roles are the default; isolation needs a concrete technical reason.

Worker and tester read sibling source only from the original baseline and may read their own current scope. They never inspect sibling new artifacts, messages, growing task notes, global diffs/searches or raw joint logs, including after submission and during repair. No direct sibling contact. They return changed paths, behavioral/scenario results, actual assigned checks and limitations, then pause writes for integration and shared checks. No submission IDs or mandatory artifact digests are needed. Conductor sends sanitized scenario, expected/actual behavior and violated contract to the responsible owner for repair. Record any indispensable fragment disclosure before sending, including recipient and fragment reference, and acknowledge its effect in review; independence is never automatically restored. Notes cannot attest actual model blindness or OS isolation.

## Verification and review

Conductor reconciles repository-required checks with role access, pauses writers and runs commands directly, sequentially for all heavy commands, including generation, targeted tests, build, vet and benchmarks. Keep command, cwd, log, actual exit status and enough identification of the tested files to judge relevance. Use a commit/diff reference or scoped digest when useful; repeated full-repository snapshots are not required. Unknown exit never passes; exit zero with relevant file drift is unknown until resolved.

One lint and at most one full-suite start per real task include failed and unknown starts. Only actual operator authority permits more. Renaming a check, note, task or agent and resuming never reset usage. Targeted retries need relevant changed conditions or a falsifiable hypothesis with an expected result. Required checks are not silently waived.

Map requirements to scenarios and all affected direct/indirect consumers. Shared behavior covers every consumer; migration work includes compatibility, fallback, metadata and agreed removal when applicable. Relevant changes need fresh targeted evidence. Retained success needs the intervening changed paths and a causal explanation; an older full-suite success plus sufficient current targeted evidence is valid if reported honestly. Equal file content or note presentation changes do not stale evidence.

Route clear lint/reviewer findings directly to owners. Judge is optional and used only for an ambiguous actual failed or unknown command before owner repair; it diagnoses rather than reviews or closes findings. Conductor supplies sanitized repairs, collects owner results and schedules affected verification. Never infer ownership from logs alone or weaken tests to obtain a pass.

A fresh read-only reviewer performs one combined original-request conformance and code review through `$make-code-review`, covering the integrated result, scenarios, required checks, earlier findings and disclosures. Return one substantive verdict with actionable findings, dispositions and limitations; no separate machine verdict is needed. After repairs review the affected result and retained evidence without demanding another expensive run just for a report. A failed lint may finish after owner correction and independent fixed-without-rerun review with the explicit limitation “lint findings corrected and reviewed; lint not rerun”, preserving the failed outcome. This does not waive unknown, environment or missing checks. Accepted limitations require actual operator authority. Completion requires current independent approval, sufficient coverage and required-check evidence, resolved findings and honest limitations; no formal terminal closure is required.

## Continuation and material stops

Ordinary phases and in-scope fixes retain original authority. Ask the operator through conductor only for material ambiguity, scope or acceptance expansion, a new product decision, dependency, closed domain value, breaking change, unauthorized destructive or external mutation, meaningful drift, unavailable capability, instruction conflict, or no evidence-justified useful next step. If multiple active task contexts cannot be distinguished, resolve which task the operator means. Internal identifiers and note formatting never require approval.

Conductor assesses evidence, a falsifiable hypothesis and useful expected result before further repair/diagnosis, detecting semantic recurrence and A-to-B-to-A oscillation. Time or round count alone establishes neither progress nor stagnation. There is no default overall wall-clock cap, mandatory 90-minute warning or cumulative elapsed-time accounting. The operator may explicitly set a deadline or budget for a specific task. Preserve individual operation timeout policies. Resume from real task context, outcomes and check-start counters without replay or validation merely to continue. Never reset check-start limits by opening another note.

Supervisor advises and reports every identified problem to source-project Memory with stable problem keys, actual receipts or honest pending operations. This is not another completion gate. Existing `agent-feedback/v1` keys remain valid; assign identifiers only for problems needing Memory, never as a prerequisite for every task. Store receipts and sanitized pending handoffs in plain notes. Memory is evidence, never execution authority.

## Historical dispatch

Historical archives remain opt-in under their original contracts and runtime semantics. Do not silently migrate or apply them to new tasks. `coop/flow_quality.py` and `coop/v6.py` remain available for those archives; v7 is not a runtime schema accepted by them.

| Historical protocol | Document |
| --- | --- |
| v1 | `protocol-v1.md` |
| v2 | `protocol.md` |
| v3 | `protocol-v3.md` |
| v4 | `protocol-v4.md` |
| v5 | `protocol-v5.md` |
| v6 | `protocol-v6.md` |

These documents live beside this file and remain unchanged. Historical v4 pair semantics and v6 limits/replay rules apply only when explicitly working with those historical artifacts. Preserve known real-task usage when continuing work; missing context is a factual gap, never zero consumption.
