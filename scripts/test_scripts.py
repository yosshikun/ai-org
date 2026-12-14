#!/usr/bin/env python3
"""Unit tests for ai-org cross-agent scripts (stdlib only, no bytecode)."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import bootstrap_repo  # noqa: E402
import install_global_rules  # noqa: E402


class InstallGlobalRulesTest(unittest.TestCase):
    def test_codex_existing_override_inherits_org_rule(self):
        with tempfile.TemporaryDirectory(prefix="ai-org-home-override-") as td:
            home = pathlib.Path(td)
            override = home / ".codex" / "AGENTS.override.md"
            override.parent.mkdir()
            original = "# Previously effective global instructions\n"
            override.write_text(original, encoding="utf-8")
            options = ["--home", td, "--targets", "codex", "--no-skills"]
            self.assertEqual(install_global_rules.main(options), 0)
            installed = override.read_text(encoding="utf-8")
            self.assertIn("組織必須の着手前確認と能力拡張", installed)
            self.assertTrue(installed.endswith(original))
            self.assertEqual(install_global_rules.main(options + ["--check"]), 0)
            self.assertEqual(install_global_rules.main(options + ["--uninstall"]), 0)
            self.assertEqual(override.read_text(encoding="utf-8"), original)

    def test_reinstall_preserves_literal_windows_preflight_path(self):
        old = install_global_rules.make_managed_block("old rule")
        new = install_global_rules.make_managed_block(r"C:\Users\example\repo\org\CAPABILITY_DISCOVERY.md")
        updated = install_global_rules.upsert_top_block(old + "\nuser content\n", new)
        self.assertEqual(updated, new + "\nuser content\n")

    def test_install_check_idempotent_preserve_and_uninstall(self):
        with tempfile.TemporaryDirectory(prefix="ai-org-home-") as td:
            home = pathlib.Path(td)
            claude_md = home / ".claude" / "CLAUDE.md"
            claude_md.parent.mkdir(parents=True, exist_ok=True)
            claude_md.write_text("# My Personal Notes\nKeep this untouched.\n", encoding="utf-8")

            # Dry-run writes nothing
            rc = install_global_rules.main(["--home", str(home), "--dry-run"])
            self.assertEqual(rc, 0)
            self.assertFalse((home / ".codex" / "AGENTS.md").exists())
            self.assertEqual(
                claude_md.read_text(encoding="utf-8"),
                "# My Personal Notes\nKeep this untouched.\n",
            )

            # Check fails before install
            self.assertEqual(install_global_rules.main(["--home", str(home), "--check"]), 1)

            # Install default targets (claude, codex, antigravity)
            self.assertEqual(install_global_rules.main(["--home", str(home)]), 0)

            # Check passes after install
            self.assertEqual(install_global_rules.main(["--home", str(home), "--check"]), 0)

            # Existing user notes preserved AFTER top-priority managed block
            merged = claude_md.read_text(encoding="utf-8")
            self.assertTrue(merged.startswith(install_global_rules.BEGIN_MARKER))
            self.assertIn(str(REPO_ROOT / "org" / "CAPABILITY_DISCOVERY.md"), merged)
            self.assertIn("# My Personal Notes\nKeep this untouched.", merged)
            self.assertLess(merged.index(install_global_rules.END_MARKER), merged.index("# My Personal Notes"))

            # Antigravity dedicated rule has always_on frontmatter
            ag_rule = home / ".gemini" / "config" / "rules" / "ai-org-global.md"
            ag_text = ag_rule.read_text(encoding="utf-8")
            self.assertTrue(ag_text.startswith("---\ntrigger: always_on\n"))
            self.assertIn("yosshikun/ai-org", ag_text)

            # Skills copied as regular files (no symlinks)
            for rel in (
                ".claude/skills/ai-org/SKILL.md",
                ".agents/skills/ai-org/SKILL.md",
                ".gemini/config/skills/ai-org/SKILL.md",
            ):
                p = home / rel
                self.assertTrue(p.is_file(), f"missing skill: {rel}")
                self.assertFalse(p.is_symlink(), f"symlink forbidden: {rel}")

            # Re-running is idempotent
            before_snapshot = {
                str(p.relative_to(home)): p.read_bytes()
                for p in home.rglob("*")
                if p.is_file()
            }
            self.assertEqual(install_global_rules.main(["--home", str(home)]), 0)
            after_snapshot = {
                str(p.relative_to(home)): p.read_bytes()
                for p in home.rglob("*")
                if p.is_file()
            }
            self.assertEqual(before_snapshot, after_snapshot)

            # Uninstall preserves personal notes and removes managed files
            self.assertEqual(install_global_rules.main(["--home", str(home), "--uninstall"]), 0)
            self.assertEqual(
                claude_md.read_text(encoding="utf-8"),
                "# My Personal Notes\nKeep this untouched.\n",
            )
            self.assertFalse((home / ".codex" / "AGENTS.md").exists())
            self.assertFalse(ag_rule.exists())
            self.assertFalse((home / ".claude" / "skills" / "ai-org" / "SKILL.md").exists())

    def test_all_targets_includes_gemini_cli_and_no_skills(self):
        with tempfile.TemporaryDirectory(prefix="ai-org-home-") as td:
            home = pathlib.Path(td)
            rc = install_global_rules.main(["--home", str(home), "--targets", "all", "--no-skills"])
            self.assertEqual(rc, 0)
            self.assertTrue((home / ".gemini" / "GEMINI.md").is_file())
            self.assertFalse((home / ".claude" / "skills" / "ai-org" / "SKILL.md").exists())
            self.assertEqual(
                install_global_rules.main(["--home", str(home), "--targets", "all", "--no-skills", "--check"]),
                0,
            )


class BootstrapRepoTest(unittest.TestCase):
    def test_bootstrap_creates_files_and_respects_existing(self):
        with tempfile.TemporaryDirectory(prefix="ai-org-target-") as td:
            target = pathlib.Path(td)
            existing_agents = target / "AGENTS.md"
            existing_agents.write_text("# Custom Repo Agents\n", encoding="utf-8")
            override = target / "AGENTS.override.md"
            override.write_text("# Existing override\n", encoding="utf-8")

            # Dry-run does not create files
            self.assertEqual(bootstrap_repo.main([str(target), "--dry-run"]), 0)
            self.assertFalse((target / "CLAUDE.md").exists())

            # Normal run inherits the mandatory rule while retaining project instructions.
            self.assertEqual(bootstrap_repo.main([str(target)]), 0)
            existing_text = existing_agents.read_text(encoding="utf-8")
            self.assertTrue(existing_text.startswith(bootstrap_repo.BEGIN_MARKER))
            self.assertTrue(existing_text.endswith("# Custom Repo Agents\n"))
            self.assertIn("org/CAPABILITY_DISCOVERY.md", existing_text)
            override_text = override.read_text(encoding="utf-8")
            self.assertTrue(override_text.startswith(bootstrap_repo.BEGIN_MARKER))
            self.assertTrue(override_text.endswith("# Existing override\n"))
            self.assertTrue((target / "CLAUDE.md").is_file())
            self.assertIn("@AGENTS.md", (target / "CLAUDE.md").read_text(encoding="utf-8"))
            self.assertTrue((target / ".agents" / "skills" / "ai-org" / "SKILL.md").is_file())
            self.assertTrue((target / ".claude" / "skills" / "ai-org" / "SKILL.md").is_file())

            settings = json.loads((target / ".claude" / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(settings["env"]["PYTHONDONTWRITEBYTECODE"], "1")

            # Force overwrites existing AGENTS.md
            self.assertEqual(bootstrap_repo.main([str(target), "--force"]), 0)
            self.assertIn("yosshikun/ai-org", existing_agents.read_text(encoding="utf-8"))
            self.assertTrue(override.read_text(encoding="utf-8").endswith("# Existing override\n"))

            # Zero symlinks created
            links = [p for p in target.rglob("*") if p.is_symlink()]
            self.assertEqual(links, [])

    def test_bootstrap_merge_preserves_existing_and_is_idempotent(self):
        with tempfile.TemporaryDirectory(prefix="ai-org-merge-") as td1, tempfile.TemporaryDirectory(
            prefix="ai-org-merge2-"
        ) as td2:
            t1, t2 = pathlib.Path(td1), pathlib.Path(td2)
            (t1 / "AGENTS.md").write_text("# Existing Repo Rules\nKeep me.\n", encoding="utf-8")
            (t1 / "CLAUDE.md").write_text("# Existing Claude Notes\nKeep claude.\n", encoding="utf-8")
            (t1 / ".claude").mkdir(parents=True, exist_ok=True)
            (t1 / ".claude" / "settings.json").write_text(
                json.dumps({"env": {"CUSTOM_VAR": "yes"}, "permissions": {"ask": ["Bash(rm -rf *)"]}}, indent=2) + "\n",
                encoding="utf-8",
            )

            # Multi-directory + self-skip
            rc = bootstrap_repo.main(["--merge", str(t1), str(t2), str(REPO_ROOT)])
            self.assertEqual(rc, 0)

            agents_txt = (t1 / "AGENTS.md").read_text(encoding="utf-8")
            self.assertTrue(agents_txt.startswith(bootstrap_repo.BEGIN_MARKER))
            self.assertIn("org/CAPABILITY_DISCOVERY.md", agents_txt)
            self.assertIn("# Existing Repo Rules\nKeep me.", agents_txt)

            claude_txt = (t1 / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertIn("@AGENTS.md", claude_txt)
            self.assertIn("# Existing Claude Notes\nKeep claude.", claude_txt)

            merged_settings = json.loads((t1 / ".claude" / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(merged_settings["env"]["CUSTOM_VAR"], "yes")
            self.assertEqual(merged_settings["env"]["PYTHONDONTWRITEBYTECODE"], "1")
            self.assertIn("Bash(rm -rf *)", merged_settings["permissions"]["ask"])
            self.assertIn("Edit(./.github/**)", merged_settings["permissions"]["ask"])

            # Second directory also created
            self.assertTrue((t2 / "AGENTS.md").is_file())
            self.assertTrue((t2 / "CLAUDE.md").is_file())

            # Idempotent re-run
            snap1 = {str(p.relative_to(t1)): p.read_bytes() for p in t1.rglob("*") if p.is_file()}
            self.assertEqual(bootstrap_repo.main(["--merge", str(t1)]), 0)
            snap2 = {str(p.relative_to(t1)): p.read_bytes() for p in t1.rglob("*") if p.is_file()}
            self.assertEqual(snap1, snap2)


class CheckGateEnvTest(unittest.TestCase):
    def test_check_env_runs_cleanly(self):
        r = subprocess.run(
            [sys.executable, "-B", str(REPO_ROOT / "scripts" / "check_gate.py"), "--check-env"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertIn("agent_files: OK", r.stdout)

    def test_scripts_python39_compatible_no_write_text_newline(self):
        import ast

        for py_path in sorted((REPO_ROOT / "scripts").glob("*.py")):
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "write_text"
                ):
                    kw_names = {kw.arg for kw in node.keywords}
                    self.assertNotIn(
                        "newline",
                        kw_names,
                        f"{py_path.name}:{node.lineno} uses Path.write_text(newline=...) which fails on Python 3.9",
                    )


if __name__ == "__main__":
    unittest.main()
