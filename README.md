# LifeOS (Forrest Jones edition)

**One context vault. Every AI knows you.** Write who you are, your goals, projects, skills, preferences and rules once in plain markdown. LifeOS wires that same context into Claude Code, Codex, Gemini CLI, Cursor, Ollama, NeverDown (so every free routed model gets it), and gives you paste-once blocks for ChatGPT, Grok and Meta's Muse.

[![CI](https://github.com/Forrest-Jones/lifeos/actions/workflows/ci.yml/badge.svg)](https://github.com/Forrest-Jones/lifeos/actions/workflows/ci.yml) · MIT · zero dependencies (Python 3.8+ standard library) · Linux, macOS, Windows

> Inspired by NetworkChuck's "5-step AI setup" (Nov 2026), whose step 2 is **LifeOS**, Daniel Miessler's open-source AI harness ([danielmiessler/LifeOS](https://github.com/danielmiessler/LifeOS), MIT, [ourlifeos.ai](https://ourlifeos.ai)). This repo is an independent, lightweight take on its core idea, *AI that knows you*, made portable across every tool. It does not copy upstream code, and it can install the full upstream harness for you (`lifeos upstream`).

## Quickstart

**Linux / macOS / WSL**
```bash
curl -fsSL https://raw.githubusercontent.com/Forrest-Jones/lifeos/main/install.sh | bash
```

**Windows (PowerShell)**
```powershell
irm https://raw.githubusercontent.com/Forrest-Jones/lifeos/main/install.ps1 | iex
```

Then:
```bash
lifeos status                      # what is linked, and which of the 5 steps are done
nano ~/.lifeos/vault/GOALS.md      # make it yours
lifeos sync                        # push the change to every tool
lifeos remember "Finished pwn.college Linux Luminarium"   # dated memory, synced everywhere
```

Re-running the installer is safe: unchanged files are left alone, and any file it changes is first copied to `~/.lifeos/backups/<timestamp>/`.

## What gets wired where

| Tool | How LifeOS reaches it | Automatic? |
|---|---|---|
| **Claude Code** | Managed block in `~/.claude/CLAUDE.md` that `@imports` `~/.lifeos/LIFEOS.md`, plus a `/lifeos` slash command and a `lifeos` skill | yes |
| **Gemini CLI** | Managed block in `~/.gemini/GEMINI.md` | yes |
| **Codex** (and other AGENTS.md tools) | Managed block in `~/.codex/AGENTS.md` (`$CODEX_HOME` respected) | yes |
| **NeverDown** | Adds `ND_SYSTEM_FILE` to `~/.config/neverdown/.env`, so every free routed model (Gemini, Groq, OpenRouter, Ollama...) gets your context | yes, if NeverDown is installed |
| **Ollama** | `Modelfile` with your context as `SYSTEM`; creates model `lifeos` when the base model is pulled | yes, if Ollama + base model exist (`LIFEOS_OLLAMA_BASE`, default `llama3.2`) |
| **Cursor** | Per repo: `lifeos project .` writes `.cursor/rules/lifeos.mdc` + `AGENTS.md`. Globally: paste `lifeos show cursor` into Settings > Rules > User Rules | per repo yes, global paste once |
| **ChatGPT** | `lifeos show chatgpt`: two blocks sized for Settings > Personalization > Custom instructions (1,500 chars each) | paste once |
| **Grok** | `lifeos show grok`: paste into Customize > Custom instructions | paste once |
| **Muse (Meta)** | `lifeos show muse`: paste into Assistant icon > Identity > **Soul** (how to work with you) and **Memory** (facts). Or paste into chat and say "save this to your memory" | paste once |

Muse, ChatGPT and Grok are cloud apps with no local config file, so no installer can write to them. That is why they get paste blocks.

## The vault

```
~/.lifeos/
  vault/IDENTITY.md  GOALS.md  PROJECTS.md  SKILLS.md  PREFERENCES.md  RULES.md  MEMORY.md
  vault/private/     <- never committed, never in paste blocks (contact, accounts, money)
  LIFEOS.md          <- compiled context every tool reads
  adapters/          <- generated paste blocks, Modelfile, Cursor rule, short system prompt
  snapshots/ backups/
```

Add any extra `*.md` file to `vault/` and it is included. Files in `vault/private/` go only into your **local** compiled context, and only with `lifeos sync --include-private`. They never go into the paste blocks for cloud apps.

## NetworkChuck's 5 steps, done free

| Step | Here |
|---|---|
| 1. AI in your terminal (Claude Code or Codex) | Detected by `lifeos status`. Free paths: Gemini CLI's free tier, or `neverdown claude` (Claude Code on free models via [NeverDown](https://github.com/Forrest-Jones/neverdown)) |
| 2. LifeOS | This repo. For Daniel Miessler's full harness (memory hooks, 97 skills, the Algorithm): `lifeos upstream --yes` (needs bun + Claude Code). Our CLAUDE.md block survives it because it sits between LIFEOS markers |
| 3. herdr (many agent panes, pings when one is blocked) | `lifeos herdr --yes` runs herdr's official installer ([herdrdev/herdr](https://github.com/herdrdev/herdr), Apache-2.0) |
| 4. A machine that's always up | [docs/ALWAYS-UP.md](docs/ALWAYS-UP.md): free options instead of a paid VPS |
| 5. Snapshots you can roll back | `lifeos snapshot` saves the vault and every file LifeOS manages (plus a git commit in `~/.lifeos`). `lifeos restore latest` rolls back, after taking a safety snapshot first |

## Commands

```
lifeos install [--dry-run] [--include-private] [--no-ollama]
lifeos sync [--include-private]      rebuild + update every tool
lifeos status                        linked tools + 5-step checklist
lifeos remember "text"               dated memory (refuses things that look like secrets)
lifeos project [dir]                 AGENTS.md + Cursor rule for one repo
lifeos show chatgpt|grok|muse|cursor|system|modelfile|full
lifeos snapshot [-m msg] / restore [name|latest]
lifeos ollama | herdr [--yes] | upstream [--yes]
lifeos uninstall                     removes only LifeOS blocks/files (with backups); keeps your vault
```

## Safety

- Public vault content is public-safe only. CI fails if a phone number, personal email, SSN, street address or API key appears in the repo.
- The installer never deletes your own content in `CLAUDE.md`, `GEMINI.md` or `AGENTS.md`; it manages only the text between `<!-- LIFEOS:BEGIN -->` and `<!-- LIFEOS:END -->`.
- Nothing is sent anywhere. LifeOS only writes local files.

## Tests

`python -m unittest discover -s tests -t .` covers install, idempotence, backups, remember, private-data isolation, NeverDown linking, snapshots/restore and uninstall. CI runs them on Linux, macOS and Windows, tests both installers in a throwaway HOME, and runs a Claude Code end-to-end check against a fake Anthropic API to prove Claude Code really loads the context (`tests/claude_e2e.sh`).

## Credits

- [LifeOS](https://github.com/danielmiessler/LifeOS) by Daniel Miessler (MIT): the original AI life operating system and the TELOS idea of moving from current state to ideal state.
- [NetworkChuck](https://www.youtube.com/watch?v=oeDmO6Z-yns): "My 5-Step AI Setup (Steal This)".
- [herdr](https://github.com/herdrdev/herdr) (Apache-2.0).

By Forrest Jones. MIT.
