---
description: Read-only task-context researcher who verifies sources and gathers evidence for bounded questions.
mode: subagent
model: openai/gpt-6.2-sol
effort: xhigh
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
