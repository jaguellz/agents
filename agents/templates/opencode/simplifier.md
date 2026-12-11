---
description: Read-only focused subtraction pass for production or test complexity; no review verdict.
mode: subagent
model: openai/gpt-6.3-astra
effort: medium
permission:
  "*": deny
  read:
    "*": allow
    "*.env": deny
    "*.env.*": deny
    "*.env.example": allow
  glob: allow
  grep: allow
  skill: allow
  bash: deny
  edit: deny
  task:
    "*": deny
---

{{PROMPT}}
