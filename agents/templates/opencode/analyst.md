---
description: Read-only repository analyst that produces an executable implementation plan and acceptance criteria.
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
