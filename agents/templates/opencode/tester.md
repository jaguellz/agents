---
description: Independent test author and verifier for a bounded specification.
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
    tester: allow
    scraper: allow
    judge: allow
---

{{PROMPT}}
