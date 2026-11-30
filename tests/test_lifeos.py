import contextlib
import io
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lifeos

ROOT = Path(__file__).resolve().parent.parent


class Base(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        env = {"HOME": str(self.home), "USERPROFILE": str(self.home)}
        for k in ("LIFEOS_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "ND_HOME"):
            env[k] = ""
        self.p = mock.patch.dict(os.environ, env)
        self.p.start()
        for k in ("LIFEOS_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "ND_HOME"):
            os.environ.pop(k, None)
        lifeos._stamp = None

    def tearDown(self):
        self.p.stop()
        shutil.rmtree(self.home, ignore_errors=True)

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            lifeos.main(list(args))
        lifeos._stamp = None
        return out.getvalue()

    def backups(self):
        b = self.home / ".lifeos" / "backups"
        return [p for p in b.rglob("*") if p.is_file()] if b.exists() else []


class TestInstall(Base):
    def test_install_links_every_tool(self):
        self.run_cli("install", "--no-ollama")
        h = self.home
        claude = (h / ".claude" / "CLAUDE.md").read_text()
        self.assertIn("@~/.lifeos/LIFEOS.md", claude)
        self.assertTrue((h / ".claude" / "commands" / "lifeos.md").exists())
        self.assertIn("name: lifeos", (h / ".claude" / "skills" / "lifeos" / "SKILL.md").read_text())
        for f in (h / ".gemini" / "GEMINI.md", h / ".codex" / "AGENTS.md", h / ".lifeos" / "LIFEOS.md"):
            self.assertIn("Forrest Jones", f.read_text())
        a = h / ".lifeos" / "adapters"
        for n in ("chatgpt-about-me.txt", "chatgpt-how-to-respond.txt"):
            self.assertLessEqual(len((a / n).read_text()), lifeos.CHAT_LIMIT + 1)
        self.assertIn("FROM ", (a / "Modelfile").read_text())
        self.assertIn("alwaysApply: true", (a / "cursor-rule.mdc").read_text())
        self.assertTrue(list((h / ".lifeos" / "snapshots").glob("snap-*.tar.gz")))

    def test_idempotent_no_backups_on_rerun(self):
        self.run_cli("install", "--no-ollama")
        before = {p: p.read_text() for p in self.home.rglob("*.md") if "snapshots" not in str(p)}
        self.run_cli("install", "--no-ollama")
        self.assertEqual(self.backups(), [])
        for p, t in before.items():
            self.assertEqual(p.read_text(), t)
        self.assertEqual(self.home.joinpath(".claude/CLAUDE.md").read_text().count("LIFEOS:BEGIN"), 1)

    def test_existing_files_kept_and_backed_up(self):
        c = self.home / ".claude" / "CLAUDE.md"
        c.parent.mkdir(parents=True)
        c.write_text("# my own rules\nalways use tabs\n")
        self.run_cli("install", "--no-ollama")
        t = c.read_text()
        self.assertTrue(t.startswith("# my own rules\nalways use tabs"))
        self.assertIn("LIFEOS:BEGIN", t)
        b = [p for p in self.backups() if p.name == "CLAUDE.md"]
        self.assertEqual(len(b), 1)
        self.assertEqual(b[0].read_text(), "# my own rules\nalways use tabs\n")

    def test_user_vault_edits_survive_reinstall(self):
        self.run_cli("install", "--no-ollama")
        g = self.home / ".lifeos" / "vault" / "GOALS.md"
        g.write_text("# Goals\n- win the Volatility contest\n")
        self.run_cli("install", "--no-ollama")
        self.assertIn("Volatility contest", g.read_text())
        self.assertIn("Volatility contest", (self.home / ".codex" / "AGENTS.md").read_text())

    def test_dry_run_writes_nothing(self):
        self.run_cli("install", "--dry-run")
        self.assertFalse((self.home / ".claude").exists())
        self.assertFalse((self.home / ".lifeos").exists())


class TestFeatures(Base):
    def setUp(self):
        super().setUp()
        self.run_cli("install", "--no-ollama")

    def test_remember_syncs(self):
        self.run_cli("remember", "Prefers", "Kali", "for", "labs")
        self.assertIn("Prefers Kali for labs", (self.home / ".gemini" / "GEMINI.md").read_text())

    def test_remember_rejects_secrets(self):
        for bad in (["api_key=abc123"], ["call", "832-555-1234"], ["sk-abcdefghijklmnopqrstuvwxyz"]):
            with self.assertRaises(SystemExit):
                self.run_cli("remember", *bad)

    def test_private_never_in_paste_blocks(self):
        priv = self.home / ".lifeos" / "vault" / "private" / "CONTACT.md"
        priv.write_text("PRIVATE-MARKER-123\n")
        self.run_cli("sync")
        a = self.home / ".lifeos" / "adapters"
        self.assertNotIn("PRIVATE-MARKER-123", (self.home / ".lifeos" / "LIFEOS.md").read_text())
        self.run_cli("sync", "--include-private")
        self.assertIn("PRIVATE-MARKER-123", (self.home / ".lifeos" / "LIFEOS.md").read_text())
        for f in a.iterdir():
            self.assertNotIn("PRIVATE-MARKER-123", f.read_text(), f.name)

    def test_neverdown_link(self):
        env = self.home / ".config" / "neverdown" / ".env"
        env.parent.mkdir(parents=True)
        env.write_text("GROQ_API_KEY=x\n")
        self.run_cli("sync")
        self.run_cli("sync")
        t = env.read_text()
        self.assertEqual(t.count("ND_SYSTEM_FILE="), 1)
        self.assertTrue(t.startswith("GROQ_API_KEY=x\n"))

    def test_project(self):
        d = self.home / "repo"
        d.mkdir()
        self.run_cli("project", str(d))
        self.assertIn("Forrest Jones", (d / "AGENTS.md").read_text())
        self.assertTrue((d / ".cursor" / "rules" / "lifeos.mdc").exists())

    def test_restore_named(self):
        c = self.home / ".claude" / "CLAUDE.md"
        good = c.read_text()
        snaps = sorted((self.home / ".lifeos" / "snapshots").glob("snap-*.tar.gz"))
        c.write_text("broken by an agent\n")
        self.run_cli("restore", snaps[-1].name)
        self.assertEqual(c.read_text(), good)

    def test_uninstall(self):
        c = self.home / ".claude" / "CLAUDE.md"
        c.write_text("mine\n\n" + c.read_text())
        self.run_cli("uninstall")
        self.assertEqual(c.read_text(), "mine\n")
        self.assertFalse((self.home / ".gemini" / "GEMINI.md").exists())
        self.assertTrue((self.home / ".lifeos" / "vault" / "GOALS.md").exists())

    def test_status_runs(self):
        self.assertIn("linked", self.run_cli("status"))


class TestPublicSafety(unittest.TestCase):
    """The public repo must never hold personal info."""
    PATTERNS = [
        (r"\b\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b", "phone"),
        (r"[A-Za-z0-9._%+-]+@(gmail|yahoo|outlook|hotmail|icloud)\.com", "personal email"),
        (r"\b\d{3}-\d{2}-\d{4}\b", "SSN"),
        (r"(?i)\b\d{1,5}[ \t]+\w+[ \t]+(street|st|avenue|ave|road|rd|drive|dr|lane|ln)\b", "street address"),
        (r"sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}", "API key"),
    ]

    def test_no_pii_in_tracked_text(self):
        for p in ROOT.rglob("*"):
            if p.is_dir() or ".git" in p.parts or "private" in p.parts or p.suffix in (".png", ".pyc"):
                continue
            if p.suffix == ".py":
                continue
            t = p.read_text(encoding="utf-8", errors="ignore")
            for pat, what in self.PATTERNS:
                self.assertIsNone(re.search(pat, t), f"{what} in {p}")


if __name__ == "__main__":
    unittest.main()
