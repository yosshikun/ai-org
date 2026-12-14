#!/usr/bin/env python3
"""Bootstrap one or more repositories with ai-org multi-agent governance conventions.

Copies vendor-neutral AGENTS.md (referencing yosshikun/ai-org), CLAUDE.md,
.agents/skills/ai-org/SKILL.md, .claude/skills/ai-org/SKILL.md, and
.claude/settings.json as regular files (no symlinks). Python 3.9+ compatible.

Modes:
  - Default: installs the managed rule in AGENTS.md and CLAUDE.md, preserving
    existing instructions. Skips other files that already exist.
  - --merge: preserves existing AGENTS.md, CLAUDE.md, and .claude/settings.json
    by prepending a managed ai-org block / merging required keys idempotently.
  - --force: overwrites target files completely.
"""
import argparse
import json
import pathlib
import re
import sys

BEGIN_MARKER = "<!-- BEGIN AI-ORG REPO RULE (managed by yosshikun/ai-org) -->"
END_MARKER = "<!-- END AI-ORG REPO RULE -->"
BLOCK_RE = re.compile(
    re.escape(BEGIN_MARKER) + r".*?" + re.escape(END_MARKER) + r"\n*",
    re.DOTALL,
)

REPO_AGENTS_BODY = """# AGENTS.md — `ai-org` 規約準拠プロジェクト

このリポジトリは `yosshikun/ai-org` の憲章（`CHARTER.md`）・運用モデル（`org/OPERATING_MODEL.md`）の基準に沿って開発・運用します。

組織必須の外部能力探索は、全案件・役割・モデル・セッション・実行環境に継承される。新規課題は実作業前に `yosshikun/ai-org` の `org/CAPABILITY_DISCOVERY.md` に従う。同一課題では課題IDと確認IDを共有し、未確認はHOLD。個別指示やエージェントに省略・緩和・変更の権限はなく、例外は既存のOwner承認手続きに従う。

## 必須ルール（M1〜M7）
- **目的・権限境界の維持（M1 / M2）:** 人間専用ファイル（`.github/*`, `CODEOWNERS`, `.gitmodules`, `.gitattributes`）を自己判断で変更・統合しない。
- **実装前の受入基準と独立検証（M2 / M3）:** 実装前に受入基準を明確化し、一次情報を優先して検証する。完了・合格の主張には必ず実測コマンド出力を添える。
- **役割分離（RT-14）:** 可能な限り Builder（実装）と Verifier（検証）を別コンテキストで分離する。ただし最終強制力は GitHub Ruleset と CI が担う。
- **未達・制約の明示（M7）:** 未検証・未稼働の仕組みを実現済みとして報告しない。
- **禁止物:** シークレット混入、シンボリックリンク、`__pycache__/`・`*.pyc`（Python は `python3 -B` / `PYTHONDONTWRITEBYTECODE=1`）。
- **知識還元（M5）:** 再利用可能な教訓や重要な検証結果は `yosshikun/ai-org` の `state/knowledge.md` / `state/ledger.jsonl` へ還元を提案する。"""

REPO_CLAUDE_BODY = """# CLAUDE.md — `ai-org` 規約連携

@AGENTS.md

- プロジェクトスキル `/ai-org`（`.claude/skills/ai-org/SKILL.md`）を利用できます。
- `.claude/settings.json` で `PYTHONDONTWRITEBYTECODE=1` と `.github/**` 等編集時の確認を設定しています。"""

REPO_CLAUDE_SETTINGS = {
    "env": {
        "PYTHONDONTWRITEBYTECODE": "1",
    },
    "permissions": {
        "ask": [
            "Edit(./.github/**)",
            "Edit(./CODEOWNERS)",
            "Edit(./docs/CODEOWNERS)",
            "Edit(./.gitmodules)",
            "Edit(./.gitattributes)",
        ]
    },
}


def repo_root_from_script():
    return pathlib.Path(__file__).resolve().parent.parent


def write_utf8_lf(dest, content):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def managed_block(body):
    return f"{BEGIN_MARKER}\n{body.strip()}\n{END_MARKER}\n"


def upsert_top_block(existing_text, block):
    normalized = existing_text.replace("\r\n", "\n")
    if BEGIN_MARKER in normalized and END_MARKER in normalized:
        updated = BLOCK_RE.sub(block + "\n", normalized, count=1)
        return updated.rstrip("\n") + "\n"
    if not normalized.strip():
        return block
    return block + "\n" + normalized.lstrip("\n")


def merge_claude_settings(existing_text):
    obj = json.loads(existing_text)
    if not isinstance(obj, dict):
        raise ValueError("settings.json root is not a JSON object")
    env = obj.setdefault("env", {})
    if not isinstance(env, dict):
        raise ValueError("settings.json 'env' is not an object")
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    perms = obj.setdefault("permissions", {})
    if not isinstance(perms, dict):
        raise ValueError("settings.json 'permissions' is not an object")
    ask = perms.setdefault("ask", [])
    if not isinstance(ask, list):
        raise ValueError("settings.json 'permissions.ask' is not a list")
    for rule in REPO_CLAUDE_SETTINGS["permissions"]["ask"]:
        if rule not in ask:
            ask.append(rule)
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def bootstrap_one(target_dir, ai_org_root, force=False, merge=False, dry_run=False):
    target = pathlib.Path(target_dir).expanduser().resolve()
    if not target.is_dir():
        print(f"ERROR: Target directory does not exist: {target}", file=sys.stderr)
        return 2
    if target == ai_org_root.resolve():
        print(f"[SKIP] {target} is the ai-org repository itself (already configured).")
        return 0

    agents_block = managed_block(REPO_AGENTS_BODY)
    claude_block = managed_block(REPO_CLAUDE_BODY)
    default_settings = json.dumps(REPO_CLAUDE_SETTINGS, indent=2, ensure_ascii=False) + "\n"

    codex_skill = (ai_org_root / ".agents" / "skills" / "ai-org" / "SKILL.md").read_text(encoding="utf-8")
    claude_skill = (ai_org_root / ".claude" / "skills" / "ai-org" / "SKILL.md").read_text(encoding="utf-8")

    mode = " (dry-run)" if dry_run else ""
    strategy = "force" if force else ("merge" if merge else "safe")
    print(f"== ai-org bootstrap [{strategy}]{mode} -> {target} ==")

    items = [
        ("markdown", target / "AGENTS.md", agents_block),
        ("markdown", target / "CLAUDE.md", claude_block),
        ("skill", target / ".agents" / "skills" / "ai-org" / "SKILL.md", codex_skill),
        ("skill", target / ".claude" / "skills" / "ai-org" / "SKILL.md", claude_skill),
        ("settings", target / ".claude" / "settings.json", default_settings),
    ]
    override = target / "AGENTS.override.md"
    if override.exists() or override.is_symlink():
        items.append(("override", override, agents_block))

    for _, dest, _ in items:
        path = dest
        while path != target:
            if path.is_symlink():
                print(f"ERROR: Cannot install inherited rules through symlink: {path}", file=sys.stderr)
                return 2
            path = path.parent

    for kind, dest, payload in items:
        if not dest.exists():
            print(f"[CREATE] {dest}")
            if not dry_run:
                write_utf8_lf(dest, payload)
            continue

        existing = dest.read_text(encoding="utf-8")
        if force and kind != "override":
            status = "UNCHANGED" if existing == payload else "OVERWRITE"
            print(f"[{status}] {dest}")
            if not dry_run and existing != payload:
                write_utf8_lf(dest, payload)
            continue

        if kind in ("markdown", "override"):
            merged = upsert_top_block(existing, payload)
            status = "UNCHANGED" if existing == merged else "MERGE"
            print(f"[{status}] {dest}")
            if not dry_run and existing != merged:
                write_utf8_lf(dest, merged)
        elif not merge:
            print(f"[SKIP] {dest} (already exists; pass --merge or --force)")
        elif kind == "skill":
            status = "UNCHANGED" if existing == payload else "UPDATE"
            print(f"[{status}] {dest}")
            if not dry_run and existing != payload:
                write_utf8_lf(dest, payload)
        elif kind == "settings":
            try:
                merged = merge_claude_settings(existing)
            except (ValueError, json.JSONDecodeError) as e:
                print(f"[SKIP] {dest} (cannot safely merge existing JSON: {e})")
                continue
            status = "UNCHANGED" if existing == merged else "MERGE"
            print(f"[{status}] {dest}")
            if not dry_run and existing != merged:
                write_utf8_lf(dest, merged)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bootstrap one or more repositories with ai-org multi-agent rules and skills.")
    ap.add_argument("target_dirs", nargs="+", help="Path(s) to target repository directories")
    ap.add_argument("--merge", action="store_true", help="Non-destructively prepend/merge into existing AGENTS.md, CLAUDE.md, and .claude/settings.json")
    ap.add_argument("--force", action="store_true", help="Overwrite existing files")
    ap.add_argument("--dry-run", action="store_true", help="Show planned actions without writing files")
    args = ap.parse_args(argv)

    if args.merge and args.force:
        print("ERROR: --merge and --force cannot be combined.", file=sys.stderr)
        return 2

    ai_org_root = repo_root_from_script()
    rc = 0
    for d in args.target_dirs:
        sub_rc = bootstrap_one(d, ai_org_root, force=args.force, merge=args.merge, dry_run=args.dry_run)
        if sub_rc != 0:
            rc = sub_rc
    return rc


if __name__ == "__main__":
    sys.exit(main())
