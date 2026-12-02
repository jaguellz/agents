---
name: make-code-review
description: Perform a read-only, defect-first review of a specified code change and return every actionable finding. Use when another agent delegates review of uncommitted changes, a base-branch diff, a commit, or custom review instructions.
---

# Make code review

This remains one combined conformance/code review for direct existing invocations and resumed v1–v8 tasks. `$coop-review` dispatches split lifecycle reviews to their assigned procedures. Keep the combined review's conformance and code checks together.

For resumed work, load the recorded protocol version (frozen protocol-v9.md for v9 tasks) before applying shared procedures; preserve its mode, authority, baseline, evidence and counters. For new work, load `$conductor` once per active context. Use its published-contract question, bounded premise challenge and technical dispute routes without transferring findings or verdict ownership. Remain read-only: no edits, commits, pushes, external review messages or mutating generators/index synchronization. Use only your own bounded read-only evidence helpers. Read applicable repository instructions. Historical reviews retain their assigned contracts. Report missing required inputs/capabilities as evidence gaps.

Input: sources only — the original request/authority, acceptance criteria and the change's diff/comparison ref; the rest you gather yourself: read the integrated artifacts, consumer/scenario paths and actual command evidence within assigned bounds, and attach read-only helpers for research when needed. No author summary or curated package substitutes for your own reading. Identify exactly which files/result and evidence are reviewed. No separate machine verdict or event closure is needed.

## Inspect and reconcile

Inspect the complete target diff and enough surrounding code, callers and tests to establish behavior; continue after the first finding. For base-branch reviews compare what would merge: resolve the comparison ref to its upstream if that upstream exists and is ahead, otherwise use the local ref. Run `git merge-base HEAD <comparison-ref>` and inspect `git diff <merge-base-sha>`. Try a configured upstream before declaring an unresolved local comparison unavailable.

Perform one combined conformance/code review. Reconcile ORIGINAL intent and confirmed analysis facts with the real event-to-persisted-state-to-response path, final fixtures, current direct/indirect consumers and actual coverage/evidence. Trace where each criterion is established or remains a gap; a synthetic state or passing test must not silently replace the required real path. Include current constructor/API test callers and legacy mocked paths via conductor’s inventory. Apply `$tester` scenario/provider guidance only where changed tests need that detailed procedure; do not repeat or mechanically impose it on unrelated changes.

Check introduced correctness, security, compatibility, concurrency, error-handling, performance and maintainability defects. Inspect generation triggers/outputs, integration coverage, required commands/actual exits and writer independence under the recorded contract. Absence of unit/client-only tests is not a finding without explicit authority or mandatory repository coverage; missing required integration coverage is.

Select failure scenarios from the changed contract and callers: applicable retries/duplicate delivery/idempotency, concurrency, partial operations/recovery and old clients/data. Trace trigger, persisted state and observable outcome; inspect timeout/cancellation boundaries without changing policy. Check unnecessary repeated fetches, IDs, joins, payloads or publications only where semantics permit reuse; order, multiplicity and distinct valid events remain meaningful. For changed concurrent tests examine composed provider/resource lifetimes and selection-specific expectations where relevant. Do not infer a defect solely from repetition, shared setup or a hypothetical safeguard.

Assess coverage/run-size completeness and current/retained evidence under the recorded contract rather than automatically demanding a full suite or rerun. Production build does not establish test compilation, execution, acceptance or lint compliance. Preserve actual failed/unknown outcomes and prior findings through repairs; review causal sufficiency of retained evidence. Required missing evidence is a verification finding, not an invented code defect/location.

Flag a code issue only if meaningful, discrete, introduced, actionable and demonstrated on an actual scenario/path that the author would fix. No speculative concerns, pre-existing defects, intended behavior or cosmetic nits. An unexecuted scenario is an evidence gap unless a concrete defect is established. Read-only evidence/reproduction must remain within assigned command permissions.

## Return the result

Present every actionable finding first, ordered by severity, one per issue:

`[P1][auto-fixable] Imperative title — path/to/file:line`

Explain the affected scenario, demonstrated failure and concrete repair in a short paragraph. Cite the smallest relevant location overlapping the diff. Priorities: P0 critical/universal release blocker; P1 urgent; P2 ordinary; P3 lower impact but worth fixing. If none qualify, say `No findings.` Do not fabricate findings or locations for gaps.

Classify each finding as `material-stop` only for MAIN’s material-stop conditions; otherwise `auto-fixable`. Return findings through conductor for automatic routing to the RESPONSIBLE owner: worker for production/configuration/generated artifacts, tester for tests/fixtures. Peer questions do not dispatch repairs. No operator finding selection is needed for ordinary in-scope fixes.

Return one verdict: `conformant`, `conformant-with-findings`, `non-conformant` or `insufficient-evidence`, with acceptance mapping, evidence gaps and residual risks. Disposition every earlier finding as fixed, fixed-without-rerun, open or accepted-limitation; only actual operator authority accepts a limitation. Apply the recorded contract’s precise failed-lint correction/review exception without waiving unknown/environment/missing checks. Reviewer supplies closing dispositions; review alone does not complete the task, and supervisor feedback is not another gate.
