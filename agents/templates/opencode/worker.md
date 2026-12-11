---
description: Implements a bounded, approved specification with acceptance criteria.
mode: subagent
model: openai/gpt-6.3-astra
effort: medium
tools:
  bash: true
  read: true
  edit: true
  glob: true
  grep: true
  skill: true
permission:
  task:
    "*": deny
    worker: allow
    scraper: allow
    judge: allow
---

{{PROMPT}}
