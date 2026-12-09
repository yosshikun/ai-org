#!/usr/bin/env python3
"""Bootstrap another repository with ai-org multi-agent governance conventions.

Copies vendor-neutral AGENTS.md (referencing yosshikun/ai-org), CLAUDE.md,
.agents/skills/ai-org/SKILL.md, .claude/skills/ai-org/SKILL.md, and
.claude/settings.json as regular files (no symlinks). Never overwrites existing
files unless --force is passed.
"""
import argparse
import json
import pathlib
import sys


REPO_AGENTS_TEMPLATE = """# AGENTS.md — `ai-org` 規約準拠プロジェクト

このリポジトリは `yosshikun/ai-org` の憲章（`CHARTER.md`）・運用モデル（`org/OPERATING_MODEL.md`）の基準に沿って開発・運用します。

## 必須ルール（M1〜M7）
- **目的・権限境界の維持（M1 / M2）:** 人間専用ファイル（`.github/*`, `CODEOWNERS`, `.gitmodules`, `.gitattributes`）を自己判断で変更・統合しない。
- **実装前の受入基準と独立検証（M2 / M3）:** 実装前に受入基準を明確化し、一次情報を優先して検証する。完了・合格の主張には必ず実測コマンド出力を添える。
- **役割分離（RT-14）:** 可能な限り Builder（実装）と Verifier（検証）を別コンテキストで分離する。ただし最終強制力は GitHub Ruleset と CI が担う。
- **未達・制約の明示（M7）:** 未検証・未稼働の仕組みを実現済みとして報告しない。
- **禁止物:** シークレット混入、シンボリックリンク、`__pycache__/`・`*.pyc`（Python は `python3 -B` / `PYTHONDONTWRITEBYTECODE=1`）。
- **知識還元（M5）:** 再利用可能な教訓や重要な検証結果は `yosshikun/ai-org` の `state/knowledge.md` / `state/ledger.jsonl` へ還元を提案する。
"""

REPO_CLAUDE_TEMPLATE = """# CLAUDE.md

@AGENTS.md

- プロジェクトスキル `/ai-org`（`.claude/skills/ai-org/SKILL.md`）を利用できます。
- `.claude/settings.json` で `PYTHONDONTWRITEBYTECODE=1` と `.github/**` 等編集時の確認を設定しています。
"""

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


def bootstrap(target_dir, ai_org_root, force=False, dry_run=False):
    target = pathlib.Path(target_dir).expanduser().resolve()
    if not target.is_dir():
        raise FileNotFoundError(f"Target directory does not exist: {target}")

    files = [
        (target / "AGENTS.md", REPO_AGENTS_TEMPLATE),
        (target / "CLAUDE.md", REPO_CLAUDE_TEMPLATE),
        (
            target / ".agents" / "skills" / "ai-org" / "SKILL.md",
            (ai_org_root / ".agents" / "skills" / "ai-org" / "SKILL.md").read_text(encoding="utf-8"),
        ),
        (
            target / ".claude" / "skills" / "ai-org" / "SKILL.md",
            (ai_org_root / ".claude" / "skills" / "ai-org" / "SKILL.md").read_text(encoding="utf-8"),
        ),
        (
            target / ".claude" / "settings.json",
            json.dumps(REPO_CLAUDE_SETTINGS, indent=2, ensure_ascii=False) + "\n",
        ),
    ]

    mode = " (dry-run)" if dry_run else ""
    print(f"== ai-org bootstrap{mode} -> {target} ==")
    for dest, content in files:
        if dest.exists() and not force:
            print(f"[SKIP] {dest} (already exists; pass --force to overwrite)")
            continue
        action = "OVERWRITE" if dest.exists() else "CREATE"
        print(f"[{action}] {dest}")
        if not dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write(content)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bootstrap another repository with ai-org multi-agent rules and skills.")
    ap.add_argument("target_dir", help="Path to target repository directory")
    ap.add_argument("--force", action="store_true", help="Overwrite existing files")
    ap.add_argument("--dry-run", action="store_true", help="Show planned actions without writing files")
    args = ap.parse_args(argv)

    try:
        return bootstrap(args.target_dir, repo_root_from_script(), force=args.force, dry_run=args.dry_run)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
