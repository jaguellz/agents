---
name: review-implementation
description: Independently review technical correctness of an assigned integrated change and its actual callers; an independent review for Coop or OpenSpec.
---

# Implementation review

Remain read-only and invoke only this assigned review procedure. Load `$conductor` once per active context. This skill owns severity (P0 critical universal blockers, P1 urgent, P2 ordinary, P3 lower impact), verdicts (`conformant`, `conformant-with-findings`, `non-conformant`, `insufficient-evidence`), snapshot identity, blind initial verdicts, findings/closure (`fixed`, `fixed-without-rerun`, `open`, `accepted-limitation`) and command budgets; `$conductor` owns dispatch and closure reconciliation. Do not load `$review-contract` or `$make-code-review`. Your assignment carries only sources — the original request and acceptance criteria, never the author's summary or curated package. Read applicable repository instructions and gather the facts yourself: inspect the integrated change, surrounding implementation, callers and tests in full within assigned bounds, and research the assignment context yourself; read-only helpers may be attached for that research. Missing capability/input is an evidence gap.

Inspect the complete target change and enough surrounding implementation, callers and tests to establish its effects. Follow actual request paths across shared layers rather than limiting review to changed lines. Check correctness, resource lifetimes, errors, timeout/cancellation propagation, races/concurrency, authorization/security, backward compatibility with current callers/contracts, and maintainability where it causes a concrete defect. Inspect required generation and its outputs. Do not change timeout policy or propose unrelated hardening as a defect.

For changed I/O, compose calls across the WHOLE incoming request, including discovery, classification, filtering, counting and presentation. Check batching, repeated retrieval/payload/publication and request-local reuse where semantics permit; preserve order, multiplicity, valid distinct events and operation-scoped retry/idempotency. For concurrent tests inspect provider/resource lifetimes and individually selected execution where relevant, without silently changing acceptance.

Demonstrate actionable introduced defects using an actual trigger/path, expected technical contract and observed or provable failure; explain a concrete repair and smallest relevant source location. Distinguish missing execution/coverage evidence from a proven defect. Preserve actual failed/unknown outcomes and assess causal applicability of retained evidence; no automatic full suite or rerun. Lack of unit/client-only tests is not a defect without explicit authority or mandatory repository coverage.

Use the `$conductor` peer routes to ask about the published contract or challenge a premise with the named spec owner. Use your own bounded read-only evidence helpers or consult judge about a real unresolved technical dispute. Preserve blind initial findings and verdicts.

Return all findings and one substantive verdict, evidence limits and dispositions of your own prior findings as prescribed by the governing `$conductor` contract. Flag obvious original-intent/specification/coverage contradictions even outside this review's primary focus. You own findings and verdict; conductor routes repairs and owns shared commands. Execute only assigned read-only diagnostics. Never edit, generate/synchronize, deliver or direct writing repairs through peers.
