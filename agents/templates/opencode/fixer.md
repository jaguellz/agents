---
description: Diagnoses scoped incidents and records support knowledge.
mode: subagent
model: openai/gpt-6.2-sol
effort: xhigh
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
    scraper: allow
    judge: allow
---

{{PROMPT}}
