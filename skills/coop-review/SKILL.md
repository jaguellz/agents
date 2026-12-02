---
name: coop-review
description: Dispatch version-selected independent implementation and contract review for Coop or OpenSpec, preserving historical combined review.
---

# Engineering review dispatch

Load `$conductor` once per active context if not already loaded; it owns review dispatch and depth decisions, and this procedure assumes its governing contract. For resumed work, load the recorded protocol version (frozen protocol-v9.md for v9 tasks) before shared procedures. Preserve the selected mode.

Each review is a fresh subagent spawned by the context that owns the work, never by the change's author, and receives only sources: the original request and acceptance criteria; it gathers facts itself under its assigned procedure. Dispatch depth and the `$review-contract` trigger follow `$conductor`. When both run, initial verdicts stay blind to one another and each loads only its assigned procedure; do not add a third reviewer. Conductor deduplicates/routes findings without losing origin; each reviewer closes its own findings. Renew affected review after changes, both if behavior or acceptance is affected.

For new work, give reviewers the canonical spec locator/revision and relevant peer locators. Each review may use its own bounded read-only evidence helpers and the published-contract question, premise challenge and unresolved-dispute routes under `$conductor`. Preserve blind initial verdicts, independent evidence and conductor's finding/repair routing.

For resumed v1–v8, retain one combined `$make-code-review` and the recorded closure rules. Direct existing invocations of that skill also retain combined conformance/code review. Never apply the split review merely because shared skill files changed.

OpenSpec status completeness does not replace evidence. Return current review verdicts/dispositions, unresolved findings/gaps and evidence limits under the selected contract; do not introduce a machine verdict, expensive check or supervisor gate.
