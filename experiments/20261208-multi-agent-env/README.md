# Experiment: 20261208-multi-agent-env — マルチエージェント対応（Codex / Claude Code / Antigravity 共通開発環境）

- **日付:** 2026-12-08 (UTC 2026-12-09)
- **対象:** `yosshikun/ai-org` (`f299ffd` → マルチエージェント対応)
- **目的:** OpenAI Codex（CLI / Web）、Claude Code（CLI / Desktop / Web）、Antigravity、およびその他 `AGENTS.md` / Agent Skills 準拠ツールから、同一の憲章・運用モデル・役割分離・信頼済みローカル事前ゲート・コンテナ環境を利用可能にする。

## 1. 追加・更新した構成（シンボリックリンク不使用・通常ファイルのみ）
- `AGENTS.md` — 全エージェント共通の自動読み込み正本（Cold-Start Sequence、権限境界、禁止ファイル、共通コマンド、監査保全ロールバック）
- `CLAUDE.md` — `@AGENTS.md` をインポートする Claude Code 向け薄い入口（重複排除）
- `.agents/skills/ai-org/SKILL.md` — OpenAI Codex CLI / Agent Skills 標準スキル（`$ai-org`）
- `.claude/skills/ai-org/SKILL.md` — Claude Code プロジェクトスキル（`/ai-org`）
- `.claude/agents/{builder,verifier,red-team}.md` — `org/roles/` に基づく Claude Code カスタムサブエージェント（新規コンテキスト分離）
- `.claude/settings.json` — `PYTHONDONTWRITEBYTECODE=1` および人間専用パス編集時の確認プロンプト（`permissions.ask`）
- `scripts/check_gate.py` — 信頼済み base（`origin/main` または `main`）を `git archive` で一時展開し、そちらの `governance/gate.py` を起動する全エージェント共通ラッパー（非権威、RT-24 準拠）
- `scripts/setup_env.sh` — 初回環境診断・ピン留め済み Docker 検証イメージ取得スクリプト
- `.devcontainer/devcontainer.json` — Python 3.12 + GitHub CLI + Docker-outside-of-Docker の標準開発コンテナ定義
- `.gitignore` / `README.md` / `org/OPERATING_MODEL.md` — ローカル個人設定の除外とマルチエージェント運用手順の追記

## 2. 検証結果（実測）
- JSON 検証（`.claude/settings.json`, `.devcontainer/devcontainer.json`）: **OK**
- Frontmatter 検証（SKILL.md 2 件, `.claude/agents/*.md` 3 件）: **OK**
- シンボリックリンク検査: **0 件**
- `bash -n scripts/setup_env.sh` & `bash scripts/setup_env.sh`: **rc=0**（Docker 29.10.0、ピン留め済みイメージ存在、全エージェント設定ファイル存在を確認）
- 負例試験（`experiments/` 追加前に `python3 -B scripts/check_gate.py --sandbox docker` 実行）: **FAIL (`ORG_EXPERIMENT_REQUIRED`, rc=1)** — ポリシー強制が正常動作
- `python3 -B -m unittest governance/test_gate.py -v`: **24/24 OK（35.383s, rc=0）**
- 正例試験（本記録追加後に `python3 -B scripts/check_gate.py --sandbox docker` 実行）: **PASS（rc=0、`jp-holidays` 397/397 合格・違反 0 件）**

## 3. 制約・未達事項の明示（M7）
- 本 VM には `codex` / `claude` CLI バイナリ自体は未インストールのため、実際の両 CLI 起動テストはユーザー環境で実施予定。本検証では各公式仕様に基づく構文・ファイル配置・フロントマター・`gate.py` 適合性を実測確認した。
- `.claude/settings.json` 等のクライアント側ガードは誤操作防止の補助であり、最終強制力は引き続き GitHub Ruleset + 権限非対称トークン + CI（`quality-gate`）に依存する（現時点のリモート Ruleset は 0 件・未稼働）。

## 4. 証拠ファイル
- `evidence/verification.txt` — 設定検証、`setup_env.sh`、負例ゲート、ユニットテスト 24/24、正例 Docker ゲートの実測サマリ

## 5. 判定
**ADOPT（採用）** — 人間専用パスおよびロック済みパスを一切変更せず、Codex / Claude Code / Antigravity 共通の開発環境と信頼済み事前ゲートランチャーを統合。
