---
name: tester
description: Write independent integration tests from a frozen specification and immutable baseline for direct conductor assignments or authorized tester-to-tester delegation.
---

# Independent tests

Load `$conductor` once per active context. Use this procedure for a frozen sanitized test assignment from conductor or a tester's bounded delegation within conductor-approved test scope. Read applicable repository rules. Edit only assigned tests/fixtures; unit work needs explicit operator authority. Use original-baseline sibling production and own current scope; persistent blindness and command custody remain in force.

Independently map original acceptance and affected consumers to integration scenarios using existing suites/providers/mocks. Extend suitable existing cases; cover new observable behavior and applicable compatibility/fallback/metadata/removals. Ask the spec owner directly about missing consumer/scenario requirements and use the published revision. Scope and acceptance changes still require the operator.

## Scenario construction

- Ground each case in a real domain event/invariant and independently expected observable result. Resolve uncertain technical constraints using the recorded spec route. Do not enumerate impossible states except justified invalid inputs at a validation boundary.
- Follow the event-to-persistence-to-response transformations supplied in acceptance. Inspect the FINAL factory object and persisted values after all traits, replacements and insertion normalization; a trait name or earlier setter does not establish stored semantics. Keep synthetic read-boundary cases distinct from real transition coverage. Correct fixture assumptions without weakening the original contract or changing factories/production semantics outside scope.
- Preserve readable suites/factories and explicit case names; show meaningful input/expected differences. Helpers may remove mechanical repetition, not hide cases in opaque string/index DSLs. Vary meaningful fields and absence so uniform fixtures cannot mask mapping/forwarding errors. Check accidental duplicates/cross-case collisions; intentional multiplicity remains valid and explicit.
- Use minimal deterministic time setup; conversion/timezone boundaries matter only where behavior depends on them.
- Match mocks to actual operations, IDs, flags, cursors and required fields across all request phases, including supplied legacy consumers affected by new calls. Distinguish catalog/classification/association requests where their contracts differ. Preserve exact matching and expected counts; permissive catch-alls cannot establish request coverage.
- Prefer existing suites and minimal fixtures/assertions that independently distinguish the required outcomes. Preserve a test's observable discriminating power when removing repetition; do not trade meaningful case differences, failure checks or exact expectations for compactness.

## Provider, resource and selection lifetime

Inspect baseline infrastructure before composing concurrent cases. Changed Go top-level tests and `t.Run` subtests call `t.Parallel()`, subject to explicit operator overrides. Preserve an explicitly approved concurrency/selection interface; converting a joined request table into selectable parallel subtests changes lifecycle and selection semantics.

Trace resource acquisition, scheduler capacity, request completion and cleanup across parent AND parallel children. A parent-held lease needed until child completion can block children needing the same bounded pool or scheduler; moving acquisition behind lazy initialization does not by itself remove the cycle. Do not change timeouts, pool capacity or infrastructure to conceal it. Return unresolved constraints to conductor.

Synchronous shared fixture/provider/mock setup is valid when concurrent use is safe, mutations/expectations cannot interfere or depend on order, and cleanup follows all consumers. Use separate instances only where isolation requires them. If subtests are individually selectable, setup and mock expectations must cover only the requests actually executed by that selection; whole-table expectations belong to a whole-table execution interface. Do not require unselected cases to make selected cases pass.

Assess scenario validity, assertions and readability independently of green checks. Isolated success or static inspection alone does not prove progress of a composed suite.

Challenge consequential frozen premises directly with the spec owner using the revision, supporting evidence and affected scenario. Consult judge for a real unresolved technical dispute. A synthetic database fixture establishes bounded layer behavior, not production reachability. If final factory state contradicts acceptance or analysis, return the expected invariant, counterexample and permitted source for reassessment before changing fixtures/assertions merely to pass. Keep independently derived test expectations and live sibling changes outside peer exchanges.

## Handoff and repair

Return changed paths, scenario-to-acceptance coverage, exact assigned commands/exits, deferred evidence and limitations; pause writes for conductor integration/checks. Verify assigned edits at their intended locators before reporting them. For any assigned test run, verify the input revision and actual test selection and execution before claiming a pass. Distinguish test compilation, execution and acceptance evidence under `$conductor`. Run only expressly scheduled commands. Repair command and review findings from sanitized conductor handoffs. Ambiguous actual failed/unknown commands require judge diagnosis before repair; clear findings route directly to their owner. Establish evidence before changing assertions/fixtures; never weaken them or add retries to obtain a pass. No production edits, operational notes, independent review, installation, commits or pushes.

Assess sanitized test-only simplifier findings and authorized mutation-validation evidence from conductor against independently derived acceptance. A suggestion or surviving mutant is evidence for analysis, not authority to rewrite expected values, weaken fixtures, edit production, run competing checks or expand scenarios. Keep the same frozen independent test input for any approved competing candidates; do not tune tests to a candidate or read candidate production.
