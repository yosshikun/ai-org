#!/usr/bin/env python3
"""Install, update, check, or uninstall the ai-org global priority rule & skill.

Cross-platform (macOS, Linux, WSL, Windows) using Python stdlib only.
Preserves all existing user instructions by managing only a clearly delimited
marker block inserted at the top of each target instruction file (top priority).
Never creates symlinks (compatible with governance/gate.py rules).

Targets:
  - claude:      ~/.claude/CLAUDE.md + ~/.claude/skills/ai-org/SKILL.md
  - codex:       ~/.codex/AGENTS.md  + ~/.agents/skills/ai-org/SKILL.md
  - antigravity: ~/.gemini/config/rules/ai-org-global.md (trigger: always_on)
                 + ~/.gemini/config/skills/ai-org/SKILL.md
  - gemini:      ~/.gemini/GEMINI.md (optional; for Gemini CLI users)
"""
import argparse
import os
import pathlib
import re
import sys

BEGIN_MARKER = "<!-- BEGIN AI-ORG GLOBAL RULE (managed by yosshikun/ai-org) -->"
END_MARKER = "<!-- END AI-ORG GLOBAL RULE -->"
BLOCK_RE = re.compile(
    re.escape(BEGIN_MARKER) + r".*?" + re.escape(END_MARKER) + r"\n*",
    re.DOTALL,
)

DEFAULT_TARGETS = ("claude", "codex", "antigravity")
ALL_TARGETS = ("claude", "codex", "antigravity", "gemini")


def repo_root_from_script():
    return pathlib.Path(__file__).resolve().parent.parent


def load_global_rule(repo_root):
    src = repo_root / "templates" / "GLOBAL_RULE.md"
    if not src.is_file():
        raise FileNotFoundError(f"Missing template: {src}")
    return src.read_text(encoding="utf-8").strip()


def make_managed_block(rule_body):
    return f"{BEGIN_MARKER}\n{rule_body}\n{END_MARKER}\n"


def make_antigravity_rule_file(rule_body):
    return (
        "---\n"
        "trigger: always_on\n"
        "description: Top-priority global rule routing all development through yosshikun/ai-org\n"
        "---\n\n"
        f"{make_managed_block(rule_body)}"
    )


def upsert_top_block(existing_text, managed_block):
    """Insert managed block at the very top, or replace it in place if present."""
    normalized = existing_text.replace("\r\n", "\n")
    if BEGIN_MARKER in normalized and END_MARKER in normalized:
        updated = BLOCK_RE.sub(lambda _: managed_block + "\n", normalized, count=1)
        return updated.rstrip("\n") + "\n"
    if not normalized.strip():
        return managed_block
    return managed_block + "\n" + normalized.lstrip("\n")


def remove_managed_block(existing_text):
    normalized = existing_text.replace("\r\n", "\n")
    if BEGIN_MARKER not in normalized or END_MARKER not in normalized:
        return existing_text, False
    updated = BLOCK_RE.sub("", normalized, count=1).lstrip("\n")
    if updated and not updated.endswith("\n"):
        updated += "\n"
    return updated, True


def plan_targets(home_dir, repo_root, targets, include_skills):
    rule_body = load_global_rule(repo_root)
    rule_body += f"\n\nこの端末の着手前確認手順: `{repo_root / 'org' / 'CAPABILITY_DISCOVERY.md'}`"
    managed_block = make_managed_block(rule_body)

    codex_skill_src = repo_root / ".agents" / "skills" / "ai-org" / "SKILL.md"
    claude_skill_src = repo_root / ".claude" / "skills" / "ai-org" / "SKILL.md"

    ops = []
    for t in targets:
        if t == "claude":
            ops.append(("upsert_rule", home_dir / ".claude" / "CLAUDE.md", managed_block))
            if include_skills:
                ops.append(("copy_skill", home_dir / ".claude" / "skills" / "ai-org" / "SKILL.md", claude_skill_src))
        elif t == "codex":
            ops.append(("upsert_rule", home_dir / ".codex" / "AGENTS.md", managed_block))
            override = home_dir / ".codex" / "AGENTS.override.md"
            if override.exists() or override.is_symlink():
                ops.append(("upsert_rule", override, managed_block))
            if include_skills:
                ops.append(("copy_skill", home_dir / ".agents" / "skills" / "ai-org" / "SKILL.md", codex_skill_src))
        elif t == "antigravity":
            ops.append(
                (
                    "write_dedicated_rule",
                    home_dir / ".gemini" / "config" / "rules" / "ai-org-global.md",
                    make_antigravity_rule_file(rule_body),
                )
            )
            if include_skills:
                ops.append(
                    ("copy_skill", home_dir / ".gemini" / "config" / "skills" / "ai-org" / "SKILL.md", codex_skill_src)
                )
        elif t == "gemini":
            ops.append(("upsert_rule", home_dir / ".gemini" / "GEMINI.md", managed_block))
    return ops


def write_utf8_lf(dest, content):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def run_install(ops, dry_run):
    for kind, dest, payload in ops:
        if kind == "upsert_rule":
            existing = dest.read_text(encoding="utf-8") if dest.exists() else ""
            new_text = upsert_top_block(existing, payload)
            status = "UNCHANGED" if existing == new_text else ("UPDATE" if dest.exists() else "CREATE")
            print(f"[{status}] {dest}")
            if not dry_run and existing != new_text:
                write_utf8_lf(dest, new_text)
        elif kind == "write_dedicated_rule":
            existing = dest.read_text(encoding="utf-8") if dest.exists() else ""
            status = "UNCHANGED" if existing == payload else ("UPDATE" if dest.exists() else "CREATE")
            print(f"[{status}] {dest}")
            if not dry_run and existing != payload:
                write_utf8_lf(dest, payload)
        elif kind == "copy_skill":
            src_text = payload.read_text(encoding="utf-8")
            existing = dest.read_text(encoding="utf-8") if dest.exists() else ""
            status = "UNCHANGED" if existing == src_text else ("UPDATE" if dest.exists() else "CREATE")
            print(f"[{status}] {dest}")
            if not dry_run and existing != src_text:
                write_utf8_lf(dest, src_text)
    return 0


def run_check(ops):
    ok = True
    for kind, dest, payload in ops:
        if not dest.is_file():
            print(f"[MISSING] {dest}")
            ok = False
            continue
        actual = dest.read_text(encoding="utf-8")
        if kind == "upsert_rule":
            if payload.strip() in actual:
                print(f"[OK] {dest}")
            else:
                print(f"[OUTDATED] {dest}")
                ok = False
        elif kind == "write_dedicated_rule":
            if actual == payload:
                print(f"[OK] {dest}")
            else:
                print(f"[OUTDATED] {dest}")
                ok = False
        elif kind == "copy_skill":
            expected = payload.read_text(encoding="utf-8")
            if actual == expected:
                print(f"[OK] {dest}")
            else:
                print(f"[OUTDATED] {dest}")
                ok = False
    return 0 if ok else 1


def run_uninstall(ops, dry_run):
    for kind, dest, _ in ops:
        if not dest.exists():
            print(f"[ABSENT] {dest}")
            continue
        if kind == "upsert_rule":
            existing = dest.read_text(encoding="utf-8")
            updated, changed = remove_managed_block(existing)
            if not changed:
                print(f"[SKIP] {dest} (no managed block)")
                continue
            if not updated.strip():
                print(f"[REMOVE] {dest} (empty after removing managed block)")
                if not dry_run:
                    dest.unlink()
            else:
                print(f"[CLEAN] {dest} (preserved user content)")
                if not dry_run:
                    write_utf8_lf(dest, updated)
        else:
            print(f"[REMOVE] {dest}")
            if not dry_run:
                dest.unlink()
    return 0


def parse_targets(raw):
    if raw == "all":
        return list(ALL_TARGETS)
    items = [x.strip().lower() for x in raw.split(",") if x.strip()]
    unknown = [x for x in items if x not in ALL_TARGETS]
    if unknown:
        raise ValueError(f"Unknown targets: {unknown}. Valid: {', '.join(ALL_TARGETS)}, all")
    seen = []
    for x in items:
        if x not in seen:
            seen.append(x)
    return seen


def main(argv=None):
    ap = argparse.ArgumentParser(description="Install global top-priority ai-org rules for Codex, Claude Code, and Antigravity.")
    ap.add_argument(
        "--targets",
        default=",".join(DEFAULT_TARGETS),
        help=f"Comma-separated targets from {','.join(ALL_TARGETS)},all (default: {','.join(DEFAULT_TARGETS)})",
    )
    ap.add_argument("--home", default=None, help="Override home directory (default: current user home)")
    ap.add_argument("--no-skills", action="store_true", help="Install only global rules without copying SKILL.md files")
    ap.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files")
    ap.add_argument("--check", action="store_true", help="Verify installed rules/skills are present and up to date")
    ap.add_argument("--uninstall", action="store_true", help="Remove managed ai-org blocks and installed skills")
    args = ap.parse_args(argv)

    if args.check and args.uninstall:
        print("ERROR: --check and --uninstall cannot be combined.", file=sys.stderr)
        return 2

    try:
        targets = parse_targets(args.targets)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    home_dir = pathlib.Path(args.home).expanduser().resolve() if args.home else pathlib.Path.home().resolve()
    repo_root = repo_root_from_script()
    ops = plan_targets(home_dir, repo_root, targets, include_skills=not args.no_skills)
    for _, dest, _ in ops:
        if dest.is_symlink():
            print(f"ERROR: Cannot manage inherited rules through symlink: {dest}", file=sys.stderr)
            return 2

    mode = "CHECK" if args.check else ("UNINSTALL" if args.uninstall else "INSTALL")
    suffix = " (dry-run)" if args.dry_run else ""
    print(f"== ai-org global rules {mode}{suffix} (home={home_dir}, targets={','.join(targets)}) ==")

    if args.check:
        return run_check(ops)
    if args.uninstall:
        return run_uninstall(ops, dry_run=args.dry_run)
    return run_install(ops, dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
