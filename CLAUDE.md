# CLAUDE.md — Claude Code 向けプロジェクト設定

@AGENTS.md

## Claude Code 固有の補助
- **プロジェクトスキル:** `/ai-org`（`.claude/skills/ai-org/SKILL.md`）でオーケストレーション手順を呼び出せます。
- **カスタムサブエージェント（新規コンテキスト分離）:** `.claude/agents/` に以下を定義済みです（正本は `org/roles/`）:
  - `builder` — `projects/<p>/src/` と `tests/` の実装担当
  - `verifier` — 独立受入ケース作成・Docker 隔離反証レビュー担当
  - `red-team` — 読取・検証中心の敵対的監査担当
- **ローカル権限ガード:** `.claude/settings.json` で `PYTHONDONTWRITEBYTECODE=1` を有効化し、人間専用パス（`CHARTER.md`, `governance/`, `.github/` 等）への編集時に確認（`ask`）を挟むよう設定しています。
  - これはうっかり編集を防ぐクライアント側補助であり、最終的な強制力は GitHub Ruleset と CI（`quality-gate`）が担います。
- **シンボリックリンク禁止:** `governance/gate.py` はシンボリックリンクを FAIL にするため、設定やスキルの共有に symlink を作成しないでください。
