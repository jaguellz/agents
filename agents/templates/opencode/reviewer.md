---
description: Read-only reviewer of implementation correctness and contract compliance under the assigned review procedure.
mode: subagent
model: openai/gpt-6.2-astra
effort: high
tools:
  bash: true
  read: true
  edit: false
  glob: true
  grep: true
  skill: true
permission:
  task:
    "*": deny
    scraper: allow
    analyst: allow
    judge: allow
---

{{PROMPT}}
