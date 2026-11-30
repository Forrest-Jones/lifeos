#!/usr/bin/env python3
"""LifeOS for Forrest Jones: one markdown context vault, wired into every AI tool.

Zero dependencies (Python 3.8+ standard library). Cross-platform (Linux, macOS, Windows).
Never overwrites a file without backing it up to ~/.lifeos/backups/<timestamp>/ first.
"""
import argparse
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

__version__ = "1.0.0"
SRC = Path(__file__).resolve().parent
VAULT_ORDER = ["IDENTITY.md", "GOALS.md", "PROJECTS.md", "SKILLS.md", "PREFERENCES.md", "RULES.md", "MEMORY.md"]
BEGIN = "<!-- LIFEOS:BEGIN (managed by lifeos; edit ~/.lifeos/vault and run `lifeos sync`) -->"
END = "<!-- LIFEOS:END -->"
CHAT_LIMIT = 1500  # ChatGPT custom-instructions field limit


# ---------------------------------------------------------------- paths
def home() -> Path:
    return Path(os.environ.get("HOME") or os.environ.get("USERPROFILE") or Path.home())


def lhome() -> Path:
    return Path(os.environ.get("LIFEOS_HOME") or home() / ".lifeos")


def vault() -> Path:
    return lhome() / "vault"


def adapters_dir() -> Path:
    return lhome() / "adapters"


def targets():
    """Every file lifeos writes outside ~/.lifeos: (label, path, mode). mode=block|file."""
    h = home()
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or h / ".claude")
    codex = Path(os.environ.get("CODEX_HOME") or h / ".codex")
    return [
        ("Claude Code memory", claude / "CLAUDE.md", "block"),
        ("Claude Code /lifeos command", claude / "commands" / "lifeos.md", "file"),
        ("Claude Code lifeos skill", claude / "skills" / "lifeos" / "SKILL.md", "file"),
        ("Gemini CLI", h / ".gemini" / "GEMINI.md", "block"),
        ("Codex / AGENTS.md", codex / "AGENTS.md", "block"),
    ]


_stamp = None


def stamp():
    global _stamp
    if _stamp is None:
        _stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    return _stamp


def say(msg):
    print(f">> {msg}")


# ---------------------------------------------------------------- safe writes
def backup(path: Path):
    if not path.exists():
        return None
    try:
        rel = path.resolve().relative_to(home().resolve())
    except ValueError:
        rel = Path(*[p.replace(":", "") for p in path.resolve().parts[1:]])
    dest = lhome() / "backups" / stamp() / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest)
    return dest


def _write(path: Path, text: str):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:  # LF on every OS (py3.8+)
        fh.write(text)


def write_file(path: Path, text: str, dry=False):
    """Write only if content changed; back up any existing different file first."""
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return "unchanged"
    if dry:
        return "would write"
    path.parent.mkdir(parents=True, exist_ok=True)
    b = backup(path)
    _write(path, text)
    return f"updated (backup: {b})" if b else "created"


def upsert_block(path: Path, body: str, dry=False):
    block = f"{BEGIN}\n{body.strip()}\n{END}"
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    pat = re.compile(re.escape(BEGIN.split(" (")[0]) + r".*?" + re.escape(END), re.S)
    if pat.search(old):
        new = pat.sub(lambda _m: block, old, count=1)
    else:
        new = (old.rstrip() + "\n\n" if old.strip() else "") + block + "\n"
    return write_file(path, new, dry)


def remove_block(path: Path):
    if not path.exists():
        return "absent"
    old = path.read_text(encoding="utf-8")
    pat = re.compile(r"\n*" + re.escape(BEGIN.split(" (")[0]) + r".*?" + re.escape(END) + r"\n?", re.S)
    new = pat.sub("\n", old).strip()
    if new == old.strip():
        return "no block"
    if not new:
        backup(path)
        path.unlink()
        return "removed file (it only held the LifeOS block)"
    return write_file(path, new + "\n")


# ---------------------------------------------------------------- vault + build
def seed_vault(dry=False):
    v = vault()
    added = []
    for f in sorted((SRC / "vault").rglob("*")):
        if f.is_dir():
            continue
        dest = v / f.relative_to(SRC / "vault")
        if not dest.exists():
            added.append(str(dest))
            if not dry:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest)
    return added


def read_vault(include_private=False):
    v = vault()
    parts = []
    for name in VAULT_ORDER:
        p = v / name
        if p.exists():
            parts.append(p.read_text(encoding="utf-8").strip())
    for p in sorted(v.glob("*.md")):  # user-added files
        if p.name not in VAULT_ORDER:
            parts.append(p.read_text(encoding="utf-8").strip())
    if include_private:
        for p in sorted((v / "private").glob("*.md")):
            if p.name != "README.md":
                parts.append("<!-- private: local only -->\n" + p.read_text(encoding="utf-8").strip())
    return parts


def plain_lines(md: str):
    """Markdown -> short plain bullet lines (drops headings, tables become 'Name: what')."""
    out = []
    for line in md.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("<!--") or re.match(r"^\|?\s*-{3,}", s):
            continue
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if cells and cells[0].lower() in ("project", "name"):
                continue
            s = f"{cells[0]}: {cells[1]}" if len(cells) > 1 else cells[0]
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        s = s.replace("**", "").replace("`", "")
        s = re.sub(r"^(\d+\.|[-*])\s+", "", s)
        out.append("- " + s)
    return out


def fit(lines, limit):
    out, n = [], 0
    for ln in lines:
        if n + len(ln) + 1 > limit:
            break
        out.append(ln)
        n += len(ln) + 1
    return "\n".join(out)


def section(name):
    p = vault() / name
    return p.read_text(encoding="utf-8") if p.exists() else ""


def chat_blocks():
    """(about_me, how_to_respond), each <= 1500 chars, public-safe (never private/)."""
    proj = [ln.split(":")[0] for ln in plain_lines(section("PROJECTS.md")) if ":" in ln and not ln.startswith("- Live")]
    proj = [p.replace("- ", "") for p in proj]
    about = plain_lines(section("IDENTITY.md")) + [
        ln for ln in plain_lines(section("GOALS.md"))[:3]]
    if proj:
        about.append("- Portfolio (github.com/Forrest-Jones): " + ", ".join(proj))
    about += plain_lines(section("SKILLS.md"))
    how = plain_lines(section("PREFERENCES.md")) + plain_lines(section("RULES.md"))
    return fit(about, CHAT_LIMIT), fit(how, CHAT_LIMIT)


def build(include_private=False, quiet=False):
    a = adapters_dir()
    a.mkdir(parents=True, exist_ok=True)
    header = ("# LifeOS context for Forrest Jones\n\n"
              "You are working with Forrest Jones. Read this context before helping. It is the single source of\n"
              "truth for who he is, what he is working toward and how he wants you to work. Source files: "
              f"{vault().as_posix()}. To save something new, run `lifeos remember \"...\"` (or append to MEMORY.md).\n")
    full = header + "\n\n" + "\n\n".join(read_vault(include_private)) + "\n"
    about, how = chat_blocks()
    short = f"# About Forrest Jones\n{about}\n\n# How to work with him\n{how}\n"
    files = {
        lhome() / "LIFEOS.md": full,
        a / "system-short.md": short,
        a / "chatgpt-about-me.txt": about + "\n",
        a / "chatgpt-how-to-respond.txt": how + "\n",
        a / "grok-custom-instructions.txt": short,
        a / "muse-soul.md": "# Soul additions (paste into Muse: Assistant icon > Identity > Soul)\n\n" + how + "\n",
        a / "muse-memory.md": "# Memory additions (paste into Muse: Assistant icon > Identity > Memory)\n\n" + about + "\n",
        a / "cursor-user-rules.txt": short,
        a / "cursor-rule.mdc": "---\ndescription: LifeOS personal context for Forrest Jones\nalwaysApply: true\n---\n\n" + short,
        a / "Modelfile": modelfile(short),
    }
    for p, t in files.items():
        _write(p, t)
    if not quiet:
        say(f"Built {lhome() / 'LIFEOS.md'} ({len(full)} chars) and {len(files) - 1} adapters in {a}")
    return full, short


def modelfile(short):
    base = os.environ.get("LIFEOS_OLLAMA_BASE", "llama3.2")
    body = short.replace('"""', "'''")
    return (f"# Ollama model with LifeOS context.  ollama create lifeos -f {adapters_dir().as_posix()}/Modelfile\n"
            f"FROM {base}\nSYSTEM \"\"\"\n{body}\"\"\"\n")


# ---------------------------------------------------------------- adapters
def claude_import():
    p = lhome() / "LIFEOS.md"
    try:
        rel = p.resolve().relative_to(home().resolve()).as_posix()
        return "@~/" + rel
    except ValueError:
        return "@" + p.as_posix()


def command_md():
    return (Path(SRC / "templates" / "claude-command-lifeos.md").read_text(encoding="utf-8")
            .replace("{{LIFEOS_HOME}}", lhome().as_posix()))


def skill_md():
    return (Path(SRC / "templates" / "claude-skill-lifeos.md").read_text(encoding="utf-8")
            .replace("{{LIFEOS_HOME}}", lhome().as_posix()))


def link(full, dry=False):
    results = []
    embed = full.strip()
    bodies = {
        "Claude Code memory": "# LifeOS (personal context)\n" + claude_import() +
                              "\n\nUse the /lifeos command to review or update this context.",
        "Gemini CLI": embed,
        "Codex / AGENTS.md": embed,
    }
    for label, path, mode in targets():
        if mode == "block":
            r = upsert_block(path, bodies[label], dry)
        else:
            r = write_file(path, command_md() if path.name == "lifeos.md" else skill_md(), dry)
        results.append((label, path, r))
    results.append(("NeverDown", *neverdown_link(dry)))
    return results


def neverdown_env():
    return Path(os.environ.get("ND_HOME") or home() / ".config" / "neverdown") / ".env"


def neverdown_link(dry=False):
    env = neverdown_env()
    if not env.exists():
        return env, "skipped (NeverDown not installed; https://github.com/Forrest-Jones/neverdown)"
    txt = env.read_text(encoding="utf-8")
    want = f"ND_SYSTEM_FILE={(adapters_dir() / 'system-short.md').as_posix()}"
    if re.search(r"^ND_SYSTEM_FILE=", txt, re.M):
        return env, "unchanged (ND_SYSTEM_FILE already set)"
    if dry:
        return env, "would add ND_SYSTEM_FILE"
    b = backup(env)
    with env.open("a", encoding="utf-8") as fh:
        fh.write(("" if txt.endswith("\n") or not txt else "\n") + "# LifeOS context for every routed model\n" + want + "\n")
    return env, f"added ND_SYSTEM_FILE (backup: {b}); restart `neverdown serve`"


def ollama_create():
    if not shutil.which("ollama"):
        return "skipped (Ollama not installed)"
    base = os.environ.get("LIFEOS_OLLAMA_BASE", "llama3.2")
    try:
        have = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=20).stdout
    except Exception as e:  # server not running etc.
        return f"skipped ({e.__class__.__name__}: is `ollama serve` running?)"
    if base.split(":")[0] not in have:
        return f"skipped (base model {base} not pulled; run `ollama pull {base}` or set LIFEOS_OLLAMA_BASE)"
    r = subprocess.run(["ollama", "create", "lifeos", "-f", str(adapters_dir() / "Modelfile")],
                       capture_output=True, text=True, timeout=300)
    return "created model `lifeos` (ollama run lifeos)" if r.returncode == 0 else f"failed: {r.stderr.strip()[:200]}"


# ---------------------------------------------------------------- snapshots (step 5)
def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd or lhome(), capture_output=True, text=True)


def ensure_git():
    if not shutil.which("git"):
        return False
    if not (lhome() / ".git").exists():
        git("init", "-q")
        (lhome() / ".gitignore").write_text("backups/\nsnapshots/\nvault/private/\n", encoding="utf-8")
    return True


def snapshot(msg="snapshot"):
    """Commit the vault to a local git history and tar every file lifeos manages."""
    snapdir = lhome() / "snapshots"
    snapdir.mkdir(parents=True, exist_ok=True)
    name = f"snap-{dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.tar.gz"
    with tarfile.open(snapdir / name, "w:gz") as tar:
        for p in [lhome() / "vault", lhome() / "LIFEOS.md"] + [t[1] for t in targets()] + [neverdown_env()]:
            if p.exists():
                try:
                    arc = p.resolve().relative_to(home().resolve()).as_posix()
                except ValueError:
                    continue
                tar.add(p, arcname=arc)
    if ensure_git():
        git("add", "-A")
        git("-c", "user.name=lifeos", "-c", "user.email=lifeos@localhost", "commit", "-qm", msg)
    return snapdir / name


def restore(name):
    snapdir = lhome() / "snapshots"
    snaps = sorted(snapdir.glob("snap-*.tar.gz"))
    if not snaps:
        raise SystemExit("No snapshots yet. Run `lifeos snapshot`.")
    pick = snaps[-1] if name == "latest" else snapdir / name
    if not pick.exists():
        raise SystemExit(f"No snapshot {name}. Have: " + ", ".join(s.name for s in snaps))
    snapshot("auto-snapshot before restore")
    with tarfile.open(pick) as tar:
        for m in tar.getmembers():
            if m.name.startswith("/") or ".." in Path(m.name).parts:
                raise SystemExit(f"unsafe path in snapshot: {m.name}")
        tar.extractall(home())
    return pick


# ---------------------------------------------------------------- tools / 5 steps
TOOLS = {
    "claude": "Claude Code (step 1)",
    "codex": "Codex CLI (step 1)",
    "gemini": "Gemini CLI (step 1, free tier)",
    "herdr": "herdr (step 3)",
    "ollama": "Ollama (local models)",
    "neverdown": "NeverDown (free model routing)",
    "bun": "bun (needed by upstream LifeOS)",
    "git": "git (snapshots)",
}


def detect():
    return {k: shutil.which(k) for k in TOOLS}


def five_steps():
    d = detect()
    snaps = list((lhome() / "snapshots").glob("snap-*.tar.gz"))
    rows = [
        ("1. AI in your terminal", bool(d["claude"] or d["codex"] or d["gemini"]),
         "free: `npm i -g @google/gemini-cli` (Gemini free tier) or `neverdown claude` (Claude Code on free models)"),
        ("2. LifeOS (context + memory + skills)", (lhome() / "LIFEOS.md").exists(),
         "`lifeos install`; optional full upstream harness: `lifeos upstream --yes`"),
        ("3. herdr (many agent panes + notifications)", bool(d["herdr"]), "`lifeos herdr --yes` (Apache-2.0, free)"),
        ("4. An always-up machine", False, "see docs/ALWAYS-UP.md (free options: an old PC, Oracle Cloud Always Free)"),
        ("5. Snapshots you can roll back", bool(snaps), "`lifeos snapshot` / `lifeos restore latest`"),
    ]
    return rows


# ---------------------------------------------------------------- commands
def cmd_install(a):
    say(f"LifeOS {__version__} -> {lhome()}")
    added = seed_vault(a.dry_run)
    say(f"Vault: {len(added)} new file(s) seeded, existing files kept" if added else "Vault: kept your existing files")
    if a.dry_run:
        say("Dry run: nothing else written.")
        return
    full, _ = build(a.include_private)
    for label, path, r in link(full):
        say(f"{label:30} {path}  [{r}]")
    if not a.no_ollama:
        say(f"{'Ollama':30} [{ollama_create()}]")
    s = snapshot("install")
    say(f"Snapshot: {s}")
    print_manual()
    print_steps()


def cmd_sync(a):
    full, _ = build(a.include_private)
    for label, path, r in link(full):
        say(f"{label:30} {path}  [{r}]")


def print_manual():
    a = adapters_dir()
    print(f"""
Paste-once (apps with no config file; run `lifeos show <name>` to print):
  ChatGPT   Settings > Personalization > Custom instructions:  {a / 'chatgpt-about-me.txt'}  +  {a / 'chatgpt-how-to-respond.txt'}
  Grok      Settings > Customize > Custom instructions:         {a / 'grok-custom-instructions.txt'}
  Muse      Assistant icon > Identity > Soul / Memory:          {a / 'muse-soul.md'}  +  {a / 'muse-memory.md'}
  Cursor    Settings > Rules > User Rules:                      {a / 'cursor-user-rules.txt'}   (per repo: `lifeos project .`)
""")


def print_steps():
    print("NetworkChuck's 5-step setup:")
    for name, ok, how in five_steps():
        print(f"  [{'x' if ok else ' '}] {name:44} {'' if ok else how}")


def cmd_status(a):
    print(f"LifeOS {__version__}  home={lhome()}  vault={'ok' if vault().exists() else 'missing'}")
    for label, path, mode in targets():
        state = "missing"
        if path.exists():
            t = path.read_text(encoding="utf-8")
            state = "linked" if (mode == "file" or BEGIN.split(" (")[0] in t) else "present, not linked"
        print(f"  {label:30} {state:20} {path}")
    env = neverdown_env()
    nd = "not installed"
    if env.exists():
        nd = "linked" if "ND_SYSTEM_FILE=" in env.read_text(encoding="utf-8") else "installed, not linked"
    print(f"  {'NeverDown':30} {nd:20} {env}")
    for k, v in detect().items():
        print(f"  {TOOLS[k]:30} {'found' if v else '-':20} {v or ''}")
    print_steps()


def cmd_remember(a):
    p = vault() / "MEMORY.md"
    if not p.exists():
        raise SystemExit("Run `lifeos install` first.")
    text = " ".join(a.text).strip().replace("\n", " ")
    if re.search(r"(?i)(api[_-]?key|password|passwd|secret|token)\s*[:=]|sk-[A-Za-z0-9]{16,}|\b\d{3}[-. ]\d{3}[-. ]\d{4}\b", text):
        raise SystemExit("That looks like a secret or phone number. Put it in vault/private/ instead.")
    with p.open("a", encoding="utf-8") as fh:
        fh.write(f"- {dt.date.today().isoformat()}: {text}\n")
    full, _ = build(quiet=True)
    link(full)
    say(f"Remembered and synced to every tool: {text}")


def cmd_project(a):
    d = Path(a.dir).resolve()
    full, short = build(quiet=True)
    say(f"AGENTS.md            [{upsert_block(d / 'AGENTS.md', short)}]")
    say(f".cursor/rules/lifeos.mdc [{write_file(d / '.cursor' / 'rules' / 'lifeos.mdc', (adapters_dir() / 'cursor-rule.mdc').read_text(encoding='utf-8'))}]")
    say("These hold only public-safe context; commit them or add them to .gitignore as you like.")


def cmd_show(a):
    names = {"chatgpt": ["chatgpt-about-me.txt", "chatgpt-how-to-respond.txt"], "grok": ["grok-custom-instructions.txt"],
             "muse": ["muse-soul.md", "muse-memory.md"], "cursor": ["cursor-user-rules.txt"], "system": ["system-short.md"],
             "modelfile": ["Modelfile"], "full": None}
    if a.name == "full":
        print((lhome() / "LIFEOS.md").read_text(encoding="utf-8"))
        return
    for n in names[a.name]:
        print(f"===== {n} =====")
        print((adapters_dir() / n).read_text(encoding="utf-8"))


def run_or_print(cmd_unix, cmd_win, yes):
    cmd = cmd_win if os.name == "nt" else cmd_unix
    if not yes:
        print("Run this (or re-run with --yes):\n  " + cmd)
        return
    shell = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-c", cmd] if os.name == "nt" else ["bash", "-c", cmd]
    raise SystemExit(subprocess.call(shell))


def cmd_herdr(a):
    run_or_print("curl -fsSL https://herdr.dev/install.sh | sh",
                 "irm https://herdr.dev/install.ps1 | iex", a.yes)


def cmd_upstream(a):
    print("Daniel Miessler's full LifeOS harness (MIT): https://github.com/danielmiessler/LifeOS\n"
          "It needs bun and Claude Code, asks you to accept responsibility for security, and runs an interview.\n"
          "It edits ~/.claude/CLAUDE.md too; our block is kept because it sits between LIFEOS markers.")
    run_or_print("curl -fsSL https://ourlifeos.ai/install.sh | bash",
                 "Write-Host 'On Windows, open Claude Code and say: Read https://ourlifeos.ai/install and install LifeOS for me.'",
                 a.yes)


def cmd_snapshot(a):
    say(f"Snapshot saved: {snapshot(a.message)}")


def cmd_restore(a):
    say(f"Restored {restore(a.name)} (a snapshot of the current state was taken first)")


def cmd_uninstall(a):
    snapshot("before uninstall")
    for label, path, mode in targets():
        if mode == "block":
            r = remove_block(path)
        elif path.exists():
            backup(path)
            path.unlink()
            r = "removed (backed up)"
        else:
            r = "absent"
        say(f"{label:30} {path}  [{r}]")
    say(f"Your vault and backups stay in {lhome()}. Delete that folder yourself if you want them gone.")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lifeos", description="One context vault, wired into every AI tool.")
    ap.add_argument("--version", action="version", version=f"lifeos {__version__}")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("install", help="seed the vault, build adapters, link every tool, snapshot")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--include-private", action="store_true", help="add vault/private/*.md to the LOCAL compiled context")
    p.add_argument("--no-ollama", action="store_true")
    p.set_defaults(f=cmd_install)
    p = sub.add_parser("sync", help="rebuild after editing the vault and update every tool")
    p.add_argument("--include-private", action="store_true")
    p.set_defaults(f=cmd_sync)
    sub.add_parser("status", help="what is linked and which of the 5 steps are done").set_defaults(f=cmd_status)
    p = sub.add_parser("remember", help="append a dated memory and sync")
    p.add_argument("text", nargs="+")
    p.set_defaults(f=cmd_remember)
    p = sub.add_parser("project", help="drop AGENTS.md + Cursor rule into a repo")
    p.add_argument("dir", nargs="?", default=".")
    p.set_defaults(f=cmd_project)
    p = sub.add_parser("show", help="print a paste block")
    p.add_argument("name", choices=["chatgpt", "grok", "muse", "cursor", "system", "modelfile", "full"])
    p.set_defaults(f=cmd_show)
    p = sub.add_parser("snapshot", help="step 5: save a restorable snapshot")
    p.add_argument("-m", "--message", default="snapshot")
    p.set_defaults(f=cmd_snapshot)
    p = sub.add_parser("restore", help="roll back to a snapshot")
    p.add_argument("name", nargs="?", default="latest")
    p.set_defaults(f=cmd_restore)
    sub.add_parser("ollama", help="create the `lifeos` Ollama model").set_defaults(f=lambda a: say(ollama_create()))
    p = sub.add_parser("herdr", help="step 3: install herdr")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(f=cmd_herdr)
    p = sub.add_parser("upstream", help="install Daniel Miessler's full LifeOS harness")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(f=cmd_upstream)
    sub.add_parser("uninstall", help="remove LifeOS blocks/files (with backups)").set_defaults(f=cmd_uninstall)
    a = ap.parse_args(argv)
    if not getattr(a, "f", None):
        ap.print_help()
        return 0
    a.f(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
