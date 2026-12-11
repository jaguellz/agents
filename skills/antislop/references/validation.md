# Validation procedures

For `slopcheck` checks, use the installed user-global executable on `PATH`. Current builds come from the separate `slopcheck` project (Go module `github.com/jaguellz/slopcheck`). Resolve its actual path, check command and subcommand help, and use `slopcheck version` to verify its identity against the authorized installation. Record the module version or `devel` and any embedded VCS information. A missing, stale or unverified executable makes the affected check unavailable until an authorized installation or update; never build or install tooling ad hoc per task. Project-native tooling such as Buf follows the project's own executable and configuration.

## Competing approaches

Conductor records eligibility, the original acceptance, viable materially distinct hypotheses, comparison measures, bounded candidate count/work/check scope and the operator's one explicit approval before any competing design or code run. Asking once is enough for the bounded plan; approval is not assumed from ordinary task authority. Decline or silence means no candidates. A changed scope or additional authority still needs the operator.

Only after approval, freeze the same immutable ORIGINAL including staged, dirty and untracked bytes in separate snapshots with identical relevant inputs. Verify isolation, identity and availability before dispatch. Neither candidates nor their writers see each other's artifacts or the live sibling tests; independent test owners use ORIGINAL and the common frozen contract. Do not use branch mutations, new dependencies, external actions or check allowances not already authorized. If safe snapshot isolation is unavailable, record the limitation and use the single path instead of a shared-directory contest. Design candidates use the same factual evidence and contract independently; code, if authorized, stays in its own snapshot and uses normal worker ownership.

Run the same independently derived test inputs, scope, configuration and acceptance checks against every compared code candidate that can be validated within the approved budget. Keep the test input fixed and independently owned, and use sanitized handoffs for repairs. A candidate must not be chosen because its test was tailored to its implementation. Do not claim code-level validation for design-only candidates or incomparable results.

Conductor alone selects using recorded objective evidence: acceptance correctness, real-path and compatibility evidence, actual check outcomes, complexity budget, reuse and maintainability, relevant measured performance or documented trade-offs. Compare the same evidence with explicit gaps; a failing acceptance cannot be offset by a smaller diff or metric score. No voting panel, popularity preference or additional reviewer substitute. Record receipts and why the selected path is supported, carry only the selected in-scope artifacts through normal independent verification/review, and retain the ORIGINAL and task allowances. If evidence cannot justify a choice, report that limitation and keep the ordinary path or return a material decision to the operator.

## Protobuf production compatibility

For every protobuf contract change (including additions and deletions), require both the project's native `buf breaking` and the `slopcheck proto-reserved` check, subject to the explicit not-applicable cases below. These are mandatory contract checks, separate from advisory Go analysis and its quality delta. Conductor schedules their preparation and execution, records actual outcomes, and routes findings under the existing `$conductor` contract. No check authorizes CI, dependency or branch changes, automatic edits, extra suites or weakened repository rules.

### Establish inputs before writers

- Use the existing scraper evidence to identify the Git refs representing actual production releases of the affected contract and freeze their exact commit IDs. Identify the latest applicable production baseline and each additional supported current production baseline, if any. Establish complete verified deployment history relevant to the affected contract, including older deployed revisions needed to identify previously published fields. Master, a tag name, the preceding branch commit and a pushed but unreleased ref are not production evidence by themselves. ORIGINAL remains the immutable task baseline; production compatibility uses the separate release evidence.
- Record the repository and configured Buf executable, version, input scope, breaking rules (preserve configured FILE/WIRE or other rules), generation/dependency inputs and exact owned source-to-descriptor file-name mapping. Scope the reservation check by the full descriptor file names of surviving affected owned sources, not guessed names, suffixes or imported dependencies. Generated module names may include a repository prefix and generation may rewrite imports. Record deleted owned sources and include their deletion in the Buf comparison.
- Establish native Buf comparison inputs and separate complete descriptor sets for the reservation check from those exact production revisions, using verified release artifacts or reproducible builds with the corresponding revision's config, generator inputs and dependencies. Verify artifact provenance and current descriptor freshness against the integrated changed sources and their generated inputs; a byte match alone is not that proof. Do not reuse CURRENT vendor/generated inputs in historical builds. When Buf reads generated inputs excluded from Git, a raw Git archive alone cannot reproduce the release schema. Schedule the existing authorized generation when required, with isolated revision-appropriate inputs, rather than altering the repository or inventing a new pipeline.
- Unproven baseline identity, history completeness, descriptor mapping/freshness or missing tooling/preparation makes the affected mandatory check unavailable/blocked, not clean and not verified no-history. Preserve useful independent outcomes; return contradictions with mandatory repository requirements or needed additional authority to conductor.

### Run the two checks after writers pause

1. Run the project's configured Buf breaking check against each applicable current production baseline using the verified release workspace (or a verified production ref that supplies those native inputs) or matched native Buf module images retaining ownership metadata and module partitions. A flattened `--as-file-descriptor-set` artifact does not preserve this information and is not a general Buf comparator. For multi-module workspaces, preserve the native module scope, configuration and ownership across the comparison. Include deleted production files and modules; never use `--limit-to-input-files` or limit comparison to surviving modules, which can mask deletion. Preserve the project's breaking configuration, rather than substituting a permissive configuration or a branch-to-branch comparison. If a native comparison cannot cover the required scope, record the actual failure/evidence gap, not a pass. If the entire affected contract is verified never to have reached production, record Buf as not applicable (no production comparison exists).
2. Run `slopcheck proto-reserved` with the current descriptor set, repeatable `--baseline` for the current production baseline(s), repeatable `--history` for additional verified previously deployed revisions, and repeatable `--file` for exact surviving affected owned descriptor paths. For each fully qualified message, the permitted reservation names/numbers are the union of names/numbers of actual fields published in baseline/history, and reservations already present in the applicable current baseline(s). An old reservation found solely in historical inactive revisions does not grandfather a name/number that was never a production field. New reservations for never-production fields fail; do not add reservations just to preserve intermediate branch compatibility. For a verified never-production contract, use `--no-production-history` instead of baseline/history; the reservation check remains required. For a deletion-only change with no surviving affected messages, record the reservation check as a scoped no-op; Buf must still check the deletions. This check does not replace Buf or establish preservation of the production contract by itself.

Use the actual configured Buf executable and input root, and the verified user-global `slopcheck` executable on PATH. For a single-module project using `bin/buf`, the following illustrates building two distinct production artifacts in its verified release environment:

```sh
bin/buf build -o /tmp/PROD_NATIVE.buf.binpb
bin/buf build --as-file-descriptor-set -o /tmp/PROD.binpb
```

Then, from the integrated current project's prepared module root:

```sh
bin/buf build --as-file-descriptor-set -o /tmp/CUR.binpb
bin/buf breaking --against /tmp/PROD_NATIVE.buf.binpb
slopcheck proto-reserved --current /tmp/CUR.binpb --baseline /tmp/PROD.binpb --history /tmp/OLD.binpb --file example/api/service.proto
```

Substitute the project-prescribed build arguments, verified artifacts and exact descriptor names; repeat Buf for each applicable baseline. For a multi-module project use the verified native release workspace or matched native module images rather than the single-module artifact recipe. Build the separate complete historical descriptor sets (including `/tmp/OLD.binpb` where applicable) in their verified revision environments, and CURRENT only when its inputs reflect the integrated change.

For the verified never-production case:

```sh
slopcheck proto-reserved --current /tmp/CUR.binpb --no-production-history --file example/api/service.proto
```

Record exact commands, source commits, descriptor provenance/identity, config/dependencies, actual scope and exit/results of both checks, or the explicit no-op/unavailable reason. Report findings against the frozen production contract, preserve existing production reservations, and route in-scope repairs to their owners. Only an explicit operator decision authorizes a compatibility or reservation exception; record it without suppressing findings or converting a failed check into a pass. Reassess affected evidence after changes without resetting check counters or independent review obligations.

## Static quality delta

Use the verified user-global `slopcheck` executable for the analyzer. Conductor schedules authorized analyzer or lint runs after writers pause under normal shared-command rules. If the executable or authorization is unavailable, record the affected check as unavailable or deferred.

Use existing verifiable baseline diagnostics where scope/config/checks match or run only authorized checks on the exact ORIGINAL snapshot. Preserve the same rule configuration, package scope and revision identities for CURRENT. Retain actual diagnostics and exit status separately for project lint and the advisory Go analyzer. A partial/unavailable scan or a baseline from a different config/scope is not a complete comparison. Do not start another lint or full suite solely to populate a report.

For the report, resolve an explicitly supplied checkout or script path, or look for a `slopcheck` checkout beside the harness source. Resolve a linked skill to its source to locate the harness checkout. Verify that the report belongs to a checkout of `github.com/jaguellz/slopcheck` using its `go.mod`, then consult that checkout's README and `report/quality_delta.py` usage. Look up this source independently of the project being checked. If the report checkout cannot be verified, defer the report and retain the actual check results. Executable checks use their own identity verification above.

Use `report/quality_delta.py` and its documented normalization and report inputs to compare baseline and current. Normalize supported go-analysis or golangci-lint output with the actual revision, config, scope/packages, check identities, errors and only verified completeness. Invoke the report on the two normalized inputs. Distinguish new, persistent, resolved and unknown/incomparable diagnostics; an unavailable or incomplete run is not an empty clean scan. Unsupported project diagnostics may still be handled directly under the governing lint contract.

Report check/source identities, findings with exact paths/rules, limitations and disposition. A zero new-diagnostic delta is not proof of behavior or test quality. Old findings are context, not a license to fix unrelated code. Route clear new in-scope findings to the original responsible owner; if applicable, retain failed lint evidence and obtain its own authorized review closure. Custom analyzer findings are advisory, never an automatic hard gate or a substitute for independently passing the repository's configured checks.

## Mutation validation

Conductor may perform a targeted mutation experiment only when specifically authorized for its fixture, operation and checks, with disposable local isolation available. Select a real acceptance assertion and a representative deliberately wrong behavior that the independent test should reject. Use a safe copy of the relevant fixture/source and fixed independent tests; do not alter the original task tree or actual fixture, change assertions, rely on retries, use live services or perform destructive/external actions. Do not introduce new dependencies or run a new suite automatically.

Record the disposable snapshot, unchanged test identity, mutation and expected observable rejection, exact authorized command/selection and actual result. Compare with valid unmutated evidence under the same selection. A compile/environment error or timeout is not a demonstrated assertion failure. A surviving equivalent mutant, an unreachable scenario, incomplete execution and a surviving distinguishable wrong behavior are distinct outcomes. Route a supported assertion gap to the tester through a sanitized finding, premise contradiction to the spec owner and an ambiguous actual failed/unknown shared command through the governing judge procedure. Never weaken acceptance. Discard the mutation without dispersing mutant source into any candidate or product artifact; do not make removal actions outside the authorized disposable fixture.
