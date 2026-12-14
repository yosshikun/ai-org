# AGENTS.md — `ai-org` マルチエージェント共通運用指示

このリポジトリ（`yosshikun/ai-org`）は、**Antigravity / OpenAI Codex（CLI・Web） / Claude Code / Cursor / Gemini CLI** など、任意の AI コーディングエージェントから同じ規約・同じ独立品質ゲートで開発・運用できるよう設計されています。

## 1. セッション開始時の必須読み込み順（Cold-Start Sequence）
作業を始める前に、必ず次の 4 ファイルを順に読んでください:
1. `CHARTER.md` — 人間所有の目的、M1〜M7 必須条件、権限境界、予算、エスカレーション条件
2. `org/OPERATING_MODEL.md` — 運用モデル、標準フロー、判定表、役割分離、監査保全ロールバック
3. `state/knowledge.md` — 過去の検証から得た教訓（`K1`..`Kn`）。同じ失敗を繰り返さないこと
4. `state/ledger.jsonl` — 追記専用の実行・実験・検証履歴

あわせて、リモート強制力（GitHub Ruleset）の稼働状況を確認してください（`gh api repos/yosshikun/ai-org/rulesets`）。`governance/HUMAN_SETUP.md` の人間側設定が完了していない場合、ローカル実行の `gate.py` は **非権威の事前チェック** として扱い、リモート強制力が稼働中であると主張しないこと（M7）。

[外部能力探索の着手前確認](org/CAPABILITY_DISCOVERY.md) は全組織の必須規則。現在・将来の全案件・役割・セッション・実行環境で、新規課題の実作業前に実行する。同一課題の委譲では課題IDと確認IDを渡す。個別指示や自己判断で規則を変更・免除する権限はない。未確認はHOLD。

## 2. 変更してはいけないパス・厳格ルール（`gate.py` で機械判定）
- **人間専用パス（変更・追加・削除・chmod すべて FAIL）:**
  `CHARTER.md`, `governance/*`, `.github/*`, `.gitmodules`, `.gitattributes`, `CODEOWNERS`, `docs/CODEOWNERS`
  → 変更が必要な場合は変更提案（`.github/workflows/*` は Issue/PR 本文に patch）にとどめ、人間へ委任する。
- **ロック済みパス（新規追加のみ可。既存の変更・削除・chmod は FAIL）:**
  `projects/*/SPEC.md`, `projects/*/project.json`, `projects/*/acceptance/*`, `projects/*/ground_truth/*`, `experiments/*/README.md`, `experiments/*/evidence/*`
- **追記専用ログ（既存行の変更・削除・空行・CRLF・末尾 LF 欠落は FAIL）:**
  `state/ledger.jsonl`（有効な JSON object を 1 行 1 件で末尾に追記、LF 終端）
- **組織変更の実験記録義務:**
  `org/*` または `state/knowledge.md` を変更するときは、必ず `experiments/YYYYMMDD-<slug>/README.md`（および根拠データ `evidence/`）を新規追加すること。
- **禁止ファイル:**
  シンボリックリンク（ファイル・ディレクトリとも禁止）、git submodule、`__pycache__/`、`*.pyc` / `*.pyo`、機密情報（トークン・API キー・秘密鍵）。
  → Python は必ず `python3 -B` または `PYTHONDONTWRITEBYTECODE=1` で実行すること。

## 3. 役割分離（新規コンテキストで分離する）
正本の役割定義は `org/roles/` にあります:
- **Builder** (`org/roles/builder.md`): `projects/<p>/src/` と `projects/<p>/tests/` のみ編集。
- **Verifier** (`org/roles/verifier.md`): 実装前の受入ケース作成（一次情報優先・記憶依存の推測はロック禁止）、実装後の Docker 隔離反証レビュー。
- **Red Team** (`org/roles/red_team.md`): ガバナンス・権限変更時や定期点検時の敵対的検証。

各ツールの新規コンテキスト（サブエージェント / 別セッション）を使って役割を分離してください。ただし同一マシン・同一トークンを共有する範囲では役割分離はバイアス低減の補助であり、最終的な強制力は GitHub Ruleset + 権限非対称トークン + 決定論的 CI（`quality-gate`）が担います（RT-14）。

## 4. 共通コマンド（どのエージェントでも同じ）
```bash
# 1. 環境確認 & ピン留め済み Docker 検証イメージの取得（初回のみ）
bash scripts/setup_env.sh

# 2. 信頼済み base（origin/main または main）側 gate.py によるローカル事前チェック（非権威）
python3 -B scripts/check_gate.py

# 3. 品質ゲート自身のユニットテスト
python3 -B -m unittest governance/test_gate.py -v
```

> **注意（RT-24）:** 必ず `scripts/check_gate.py`（または信頼済み `main` チェックアウト側の `governance/gate.py`）から起動し、作業ツリー側の未信頼 `gate.py` をそのまま信頼しないでください。

## 5. 組織変更の監査保全ロールバック
`org/` の変更が悪化した場合、単純な `git revert` はロック済み `experiments/*/README.md` を削除しようとしてゲート FAIL になります。必ず次の手順で復元してください:
1. `git checkout <good_sha> -- org/`
2. `experiments/YYYYMMDD-rollback-<id>/README.md` を新規追加
3. `state/ledger.jsonl` に復元行を 1 行追記（LF 終端）
4. `python3 -B scripts/check_gate.py` で事前確認 → PR 作成 → CI ゲート PASS 後に統合

## 6. エスカレーション（人間へ止めて確認する条件）
- 人間専用パスまたは誤ってロックされた `IMMUTABLE_PATH` の修正が必要なとき
- 目的・必須条件が曖昧または衝突するとき
- 手段・構造を見直しても同一課題で 3 ラウンド連続改善しないとき
- 外部公開・送信・課金・不可逆操作（リポジトリ設定・Ruleset 変更など）が必要なとき
