# Engineering task outcomes

Conductor assigns supervisor a sanitized outcome at engineering task completion, block or cancellation, even when there were zero operator corrections. Use the stable source-project identity and a stable task ID from the authoritative task context across chats and resumes. Do not derive identity from a chat, attempt, branch or current revision. Correction episodes have their own keys and visibility. Reuse the configured UMP store and supervisor's scope and receipt verification procedure. Outcomes are private by default. Public visibility for an outcome requires explicit operator authority and public-safe fields. No additional persistence path or telemetry collection is authorized.

In the exact UMP owner and project scope, use `task-outcome:<task_id>` as the stable key and write `body.text` as a single JSON object with the fields below. The example uses fictional public-safe identifiers. Exclude prose, evidence details, quotes and raw payloads.

```json
{
  "schema_version": 1,
  "key": "task-outcome:TASK-1",
  "project": "example/example-project",
  "task_id": "TASK-1",
  "config_revision": "example-config-revision",
  "plugin_revision": "example-plugin-revision",
  "task_kind": "engineering",
  "result": "completed",
  "evidence_completeness": "complete",
  "operator_corrections": 0,
  "manual_fixes": 0,
  "scope_changes": 0,
  "backward_routes": 0,
  "verification_gaps": 0,
  "first_ci": "passed",
  "defects": []
}
```

- `project` is the assigned stable repository remote URL or `namespace/repo`, exactly as used for the UMP project. Short project names are display labels only. `task_id` is the assigned stable task identifier. `key` must match the task ID exactly. `config_revision` and `plugin_revision` identify the configuration and plugin revisions for the task, or are `null` when unknown. `task_kind` is a nonempty task classification. `result` is `completed`, `blocked` or `cancelled`.
- `evidence_completeness` is `complete`, `partial` or `unknown`. It describes the completeness of evidence for the outcome. A documented verification gap is a known outcome fact. Use `null` for unknown totals, and zero or `[]` only when evidence establishes none. A missing or pending outcome is unknown for statistics.
- Count distinct required corrective interventions by the operator in `operator_corrections`. Count manual operator fixes in `manual_fixes`, including fixes that also qualify as a correction. Count distinct authorized scope changes, recorded backward routes and unresolved verification gaps in their respective fields. Each count is a nonnegative integer or `null`. A confirmed one-shot completion requires `result` of `completed`, complete evidence, and zero operator corrections, manual fixes and verification gaps.
- `first_ci` is the result of the first actual applicable CI run, `passed` or `failed`. Use `not_applicable` only when CI is known to be inapplicable and `unknown` when the first result is unverified. A rerun cannot replace the first result.
- `defects` is an array of unique confirmed issues or `null` when issue evidence is unavailable. Keep confirmed issues even when evidence completeness is partial. Each issue has exactly `id`, `origin`, `detected`, `reviewed` and `recurrent`. Use a stable sanitized ID per task and issue across revisions. `origin` and `detected` record the origin and first detection stages. Allowed stage values are `intake`, `spec`, `implementation`, `tests`, `verification`, `review`, `ci`, `operator`, `external` and `unknown`. `reviewed` and `recurrent` are Boolean or `null`. `reviewed` is true when the defect is known to have reached review, whether it was caught there or missed. `recurrent` is true when recurrence is verified.

Derive internal detections from `intake` through `review`, and external detections from `ci`, `operator` and `external`. Use `detected` of `ci` for defects first caught by CI. Derive reviewed escapes from external detection with `reviewed` true. Keep unknown stages or exposure unknown. Count unique issues and keep first CI run status distinct from the issues it detected.

On resume or supported late evidence, verify and revise the same current outcome. Preserve verified cumulative interventions, events, unique issues and the first CI result. Update result and outstanding gaps to the current disposition and add confirmed late escapes without duplicating issues. After a write or deduplication, including reuse of an existing receipt, parse the current record's `body.text` and verify that the entire object equals the intended sanitized v1 outcome. Return the verified current record ID, exact owner and project, key and actual visibility to conductor. If the parsed outcome differs or scope, visibility, current revision, write result or receipt cannot be verified, report persistence as pending and resolve it before another write.

## Ozon reference trial

Conductor passes the stable rule and sanitized English lesson for each confirmed corporate knowledge gap to supervisor with the ordinary outcome handoff. Deduplicate findings by issue. A review finding alone never counts as an operator correction.

Only in a private outcome, use a searchable defect ID such as `ozon-ref-<rule>-<issue>` for a tagged issue without an existing ID. Preserve existing IDs for late attribution. Where supported, include `body.structured.ozon_lessons` in the same write, keyed by defect ID with the stable rule and short sanitized English lesson as the value. Keep the v1 `body.text` schema unchanged. Exclude trial tags and lessons from public records and never write a separate record for them.

On resume or revision, retain prior lessons and merge supported updates by ID. Verify the intended map alongside the outcome on write, deduplication and receipt reuse. Report uncertain retention or verification as pending. After 20–30 relevant tasks, reassess recurring rules and the usefulness of the references from private outcomes. Recommend changes for operator consideration only.
