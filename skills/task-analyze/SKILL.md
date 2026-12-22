---
name: task-analyze
description: Analyze a software task against its repository and produce a transferable implementation plan covering scope, APIs, risks, calls, tests, generation, and verification. Use before implementation.
---

# Analyze an implementation task

Load `$conductor` once per active context. Read applicable repository instructions and the supplied assignment. Remain file-read-only. On a planning assignment, return an executable plan to conductor. A bounded critic or reviewer research helper returns only the assigned evidence to its assigner. The governing `$conductor` skill owns lifecycle and coverage policy. Analysis needs no mode/depth choice.

For task analysis, conductor assigns scraper before dependent analysis. Reuse sufficient existing evidence and ask the scraper currently assigned to the question directly for missing facts or requested source rechecks, including one link. Supply a bounded question, authorized source scope and revision. Use the `$conductor` peer routes and follow its scraper assignment policy for follow-ups, independent questions and replacements. Preserve claim-level links and coverage gaps. Independent reads may continue while dependent conclusions are open. Distinguish facts, proposals, confirmed decisions, hypotheses and unknowns.

## Inspect the real path

Establish objective, scope/non-goals, acceptance, bounded assumptions and repository baseline. Inspect relevant branch/worktree state, governing instructions, dependencies, canonical constants, existing implementations, API shape, authorization/validation boundaries, compatibility, failure modes, observability and reusable test infrastructure. Report a nonconforming branch without switching it.

Favor compatible reuse. When conductor activates the quality cycle for the assignment, use verified scraper precedents from ORIGINAL, including both relevant sides of a cross-service interaction. Compare fit and mismatch, or record a source-bounded no-fit. Establish a task-specific complexity budget covering paths to keep or reuse and proposed changes to layers, branches, interfaces, fields, dependencies, duplication or test infrastructure. Give a distinguishing scenario for each justified addition. Describe any viable simpler or materially different approaches, their trade-offs and evidence gaps. Conductor owns any operator-approved comparison of competing approaches.

Trace each required business event through normalization, state transitions, persistence, retrieval, enrichment and every affected response. Record consequential input-to-stored-to-presented transformations with source references and carry them into acceptance/scenarios. A convenient synthetic read fixture cannot replace the known production transition; identify which path each fixture actually proves.

For external contracts distinguish the documented normal response, empty/nil/partial results and caller-specific correctness requirements. Trace fallback through metadata, filtering and counting consumers separately; a metadata fallback need not establish a correct association or count. Return unresolved behavior decisions to conductor rather than inventing a fallback.

For one business selection compare list, count, cutoff and other actual projections, including paths that bypass the main helper. Establish candidate/relation enumeration completeness separately from final-result filtering; inspect pagination, terminal exclusions, explicit IDs and expansion order where relevant. Preserve existing cursor semantics.

When I/O changes, derive outgoing calls per endpoint for the WHOLE incoming request/entity, composing discovery, classification, filtering, count and presentation phases. Show relevant ordinary, mixed and dependent-item cases, batch/page boundaries and worst-case cardinality. Inspect batch contracts before proposing singleton loops; trace request-local reuse of known associations/data, including explicit items outside expansion matches. Local deduplication or batch size alone does not establish total cost. Verify timeouts; do not claim measured latency gains from a call-count argument.

Identify directly/indirectly affected consumers for conductor’s current-consumer inventory, generation inputs and reusable tests/providers/mocks. Identify generator inputs and commands specified by the repository; worker owns exact trigger handling. Recommend test kinds and exact checks with completeness evidence under `$conductor`, independently of new-test need. Conductor decides required/none/pending. Unit work needs explicit operator authority; flag mandatory repository conflicts.

For protobuf contract changes, use the assigned scraper's production Git release evidence to plan both the project-native Buf breaking check and `slopcheck proto-reserved` under the [protobuf production compatibility procedure](../antislop/references/validation.md#protobuf-production-compatibility). Record exact production commit IDs, applicable baseline(s), sufficient verified release history, descriptor provenance, generation inputs, owned source-to-descriptor mapping and required check scope; distinguish verified never-production from missing evidence. Do not recommend branch-relative checks as a substitute.

For task analysis, reuse scraper's cross-service evidence where available. Tie each relevant interaction to the specific scenario and give the assigned scraper the specific service and operation or topic when requesting missing evidence or source rechecks.

## Consequential premises

Distinguish confirmed, hypothesis and unknown for consequential premises, with verifiable sources for important claims. Validate decision-critical scraper evidence from sufficient supplied excerpts/data or primary sources; preserve its provenance without repeating all research. A global mapping does not prove reachability of a particular business branch, and unknown does not mean impossible.

Before proposing a field, layer, exception or fixture bypass, identify who owns the behavior and which guarantees current callers depend on. Show observable need, a reachable distinguishing scenario, why current data/mechanisms are insufficient and affected consumers. Challenge contradicted premises directly with the named spec owner and use `$judge` for a real unresolved technical dispute. If you are the owner, reconcile evidence within agreed intent and publish in-scope technical revisions under `$conductor`; apply the exact text through the authorized file custodian when the canonical spec is file-backed. Keep analyst file-read-only. Conductor may assign fresh `$critique-analysis` for consequential uncertainty.

## Source navigation

For repositories containing source code, use applicable semantic tooling. If `.codegraph/` exists, inspect status before substantial exploration and sync a stale index only within assigned command authority; otherwise report that dependency to conductor. Conductor schedules post-change/fix sync/status. If source exists without an index, mention indexing at most once; never initialize silently. No source code means no CodeGraph lifecycle requirement. Apply relevant platform/IDE skill contracts without inventing unavailable capabilities.

## Transferable result

In the consumer/scenario matrix, connect each requested outcome to the actual consumers and surfaces it affects, the observable result in a concrete case and the check that would establish it. Flag where a different operator choice would change that result.

Return a compact self-contained report: objective/criteria and real data path, confirmed decisions and material questions, consumer/scenario matrix, likely files/symbols, ordered implementation steps and write scopes, reuse/dependencies, generation, exact verification recommendations and evidence limits, risks and baseline. Specify provider/mock lifecycle constraints when applicable. Recommend the smallest fitting team and any useful bounded independent reads. Explain a concrete need for isolation, if any; otherwise use shared workspace, original-baseline reads and conductor-owned shared checks. The fresh worker should not have to reconstruct the analysis. Conductor owns the operational plan and continuation decisions; analysis alone grants no implementation or delivery authority.

When conductor activates the quality cycle, include the precedent findings, evidence-backed complexity budget and assessment of materially viable alternatives in the transferable analysis for the spec owner.
