---
description: Read-only agent-system architect for a bounded catalog and scenario design.
mode: subagent
model: openai/gpt-6.3-astra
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
    judge: allow
---

{{PROMPT}}
