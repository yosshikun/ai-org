# ai-org — 自律AI組織の運用リポジトリ

人間の目的（`CHARTER.md`）の下で、AIが課題を自律的に遂行し、**AIが変更できない独立ゲート**で成果を判定する。

> **現在の強制状態:** ローカル `gate.py` v0.2 + Docker 隔離は検証済み。GitHub リモートの Ruleset / CI 強制力は `governance/HUMAN_SETUP.md` の初回設定完了まで **未稼働**。

| 読む順 | ファイル | 役割 |
|---|---|---|
| 1 | `CHARTER.md` | 目的・必須条件・権限・予算（人間専用） |
| 2 | `org/OPERATING_MODEL.md` | 参照図との対応、標準フロー、判定表、自己改善、既存Skill連携 |
| 3 | `state/knowledge.md` | 蓄積された教訓（根拠リンク必須。後続セッションは必ず読む） |
| 4 | `state/ledger.jsonl` | 追記専用の実績ログ（課題・判定・数値） |
| — | `governance/` | ゲート本体 v0.2・ポリシー・Ruleset・人間向け手順（人間専用） |
| — | `projects/<p>/` | `SPEC.md`・`project.json`・`acceptance/`・`ground_truth/`（ロック）、`src/`（制作） |
| — | `experiments/` | 品質効果・強制力・組織改善の実験記録と証拠（ロック） |
| — | `AGENTS.md` / `CLAUDE.md` | Codex / Claude Code / Antigravity 等の自動読み込み共通指示 |
| — | `scripts/` / `.devcontainer/` | 全エージェント共通の環境確認・信頼済み事前ゲート実行・開発コンテナ |

## マルチエージェント利用（Antigravity / Codex / Claude Code）

| ツール | 自動読み込みされる設定・スキル | 使い始め方 |
|---|---|---|
| **OpenAI Codex（CLI / Web）** | `AGENTS.md`, `.agents/skills/ai-org/SKILL.md` | リポジトリを開いて作業開始（Codex Web の Setup Script 欄には `bash scripts/setup_env.sh --skip-docker-pull` を指定可）。スキルは `$ai-org` で呼び出し |
| **Claude Code（CLI / Desktop / Web）** | `CLAUDE.md`（`@AGENTS.md` を読込）, `.claude/skills/ai-org/SKILL.md`, `.claude/agents/*.md`, `.claude/settings.json` | リポジトリで `claude` を起動（スキル `/ai-org`、サブエージェント `builder` / `verifier` / `red-team` が利用可能） |
| **Antigravity / その他（Cursor・Gemini CLI 等）** | `AGENTS.md`, `.agents/skills/ai-org/SKILL.md` | リポジトリを開き `ai-org` スキルまたは `AGENTS.md` に沿って運用 |

- 初回環境チェック & Docker 検証イメージ取得:
  `bash scripts/setup_env.sh`
- ローカル事前ゲート（非権威 — **内部で信頼済み `origin/main` または `main` を一時展開し、そちらの `governance/gate.py` を起動**）:
  `python3 -B scripts/check_gate.py`
- ゲート自己試験:
  `python3 -B -m unittest governance/test_gate.py -v`

