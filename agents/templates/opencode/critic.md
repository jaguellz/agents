---
description: Fresh read-only spec critic for consequential hypotheses and uncertain structural proposals before implementation.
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
    analyst: allow
    judge: allow
---

{{PROMPT}}
