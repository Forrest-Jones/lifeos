---
description: Review or update Forrest's LifeOS context (goals, projects, preferences, memory)
argument-hint: [what to change, or blank to review]
---
LifeOS lives in `{{LIFEOS_HOME}}/vault/` (IDENTITY, GOALS, PROJECTS, SKILLS, PREFERENCES, RULES, MEMORY).

Request: $ARGUMENTS

1. If the request is blank, read the vault and give a 5-line summary plus the single best next step toward GOALS.md.
2. Otherwise edit the right vault file. Keep it short and public-safe; private facts go in `vault/private/` only.
3. For a new fact or lesson, prefer `lifeos remember "..."`.
4. Run `lifeos sync` so Claude Code, Codex, Gemini CLI, Cursor, Ollama and NeverDown all get the change.
5. Never write secrets, phone numbers, addresses or account IDs outside `vault/private/`.
