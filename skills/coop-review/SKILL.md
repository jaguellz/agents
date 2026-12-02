---
name: coop-review
description: Dispatch independent implementation and contract review for Coop or OpenSpec.
---

# Engineering review dispatch

Load `$conductor` once per active context if not already loaded; it owns review dispatch and depth decisions, and this procedure assumes its governing contract. Preserve the selected mode.

Each review is a fresh subagent spawned by the context that owns the work, never by the change's author, and receives only sources: the original request and acceptance criteria; it gathers facts itself under its assigned procedure. Dispatch depth and the `$review-contract` trigger follow `$conductor`. When both run, initial verdicts stay blind to one another and each loads only its assigned procedure; do not add a third reviewer. Conductor deduplicates/routes findings without losing origin; each reviewer closes its own findings. Renew affected review after changes, both if behavior or acceptance is affected.

Give reviewers the canonical spec locator/revision and relevant peer locators. Each review may use its own bounded read-only evidence helpers and the published-contract question, premise challenge and unresolved-dispute routes under `$conductor`. Preserve blind initial verdicts, independent evidence and conductor's finding/repair routing.

OpenSpec status completeness does not replace evidence. Return current review verdicts/dispositions, unresolved findings/gaps and evidence limits under `$conductor` within the existing check budget.
