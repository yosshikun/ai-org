# Experiment: 20261209-global-routing — 全環境・全案件で `ai-org` を最優先経由させるグローバル導入基盤

- **日付:** 2026-12-09 (UTC 2026-12-09)
- **対象:** `yosshikun/ai-org` (`d2aaabd` → グローバルルーティング導入基盤追加)
- **目的:** OpenAI Codex（CLI / Web）、Claude Code（CLI / Desktop / Web）、Antigravity（App / CLI / IDE / クラウド）、および別リポジトリで作業する際にも、最優先で `yosshikun/ai-org` の憲章・運用モデル・独立品質ゲートを経由させる入口を整備する。

## 1. 追加・更新した構成
- `templates/GLOBAL_RULE.md` — 全ツール共通の最優先グローバルルール正本（コピペ 1 回用 兼 自動導入ソース）
- `scripts/install_global_rules.py` / `scripts/install_global_rules.sh` — 既存ユーザー設定を破壊せずマーカー管理ブロックをファイル先頭へ冪等挿入するクロスプラットフォーム導入ツール（Claude Code `~/.claude/CLAUDE.md`・Codex CLI `~/.codex/AGENTS.md`・Antigravity `~/.gemini/config/rules/ai-org-global.md`（`trigger: always_on`）・任意で Gemini CLI `~/.gemini/GEMINI.md` ＋ 各グローバル `SKILL.md`。`--dry-run` / `--check` / `--uninstall` 対応、シンボリックリンク不使用）
- `scripts/bootstrap_repo.py` — 別リポジトリへ `ai-org` 規約（`AGENTS.md`, `CLAUDE.md`, `.agents/skills/ai-org/SKILL.md`, `.claude/skills/ai-org/SKILL.md`, `.claude/settings.json`）を非破壊導入するツール
- `scripts/test_scripts.py` — 上記スクリプトと `scripts/check_gate.py --check-env` のユニットテスト 4 件
- `README.md` / `org/OPERATING_MODEL.md` — グローバル導入・別リポジトリ適用手順の追記
- Antigravity アカウント側 `ai-org` スキル — `update_skill` により全案件最優先経由ルールと `scripts/check_gate.py` へ最新化

## 2. 検証結果（実測）
- `bash -n scripts/install_global_rules.sh` & `bash scripts/install_global_rules.sh --dry-run`: **OK (rc=0)**
- `python3 -B -m unittest scripts/test_scripts.py -v`: **4/4 OK（1.197s, rc=0）**
- `python3 -B scripts/check_gate.py --sandbox docker`: **PASS（rc=0、違反 0 件、`jp-holidays` 397/397 合格）**

## 3. 強制力の境界と未達事項（M7）
- グローバルルール（`~/.claude/CLAUDE.md`・`~/.codex/AGENTS.md`・`~/.gemini/config/rules/ai-org-global.md`・Antigravity Customizations）は全案件で `ai-org` 経由を思い出させる**プロンプト層の入口**であり、機械的ロックではない。
- リモートの機械的強制力（GitHub Ruleset）は現時点で **0 件（未稼働）** であり、ユーザーによる GitHub 設定完了後に初めて有効化される。
- ローカル PC 側への `install_global_rules.py` 実行およびクラウド画面への `templates/GLOBAL_RULE.md` 貼り付けはユーザー側の端末・アカウント操作が必要。

## 4. 証拠ファイル
- `evidence/verification.txt` — ユニットテストおよび Docker 隔離ローカル事前ゲートの実測出力

## 5. 判定
**ADOPT（採用）** — 既存設定非破壊・冪等・解除可能なグローバル導入基盤と別リポジトリ初期化ツールを自動テスト付きで整備し、品質ゲートを通過。
