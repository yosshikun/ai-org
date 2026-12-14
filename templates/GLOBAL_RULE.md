# 最優先グローバル運用ルール（`yosshikun/ai-org` 経由開発）

すべての開発・設計・調査・改修・運用タスクにおいて、以下のルールを最優先で適用すること。

## 1. 入口の統一（`yosshikun/ai-org` を必ず経由する）
- 開発・業務タスクは原則として `yosshikun/ai-org` の憲章・運用モデル・品質ゲートを経由して進める。
- `yosshikun/ai-org` リポジトリ内で作業するときは、必ず最初に次の 4 ファイルを順に読む（Cold-Start Sequence）:
  1. `CHARTER.md`（人間所有の目的・M1〜M7 必須条件・権限境界・予算）
  2. `org/OPERATING_MODEL.md`（標準フロー・役割分離・判定表・監査保全ロールバック）
  3. `state/knowledge.md`（過去の実測教訓 `K1`..`Kn`）
  4. `state/ledger.jsonl`（追記専用の実行・実験履歴）

## 2. 組織必須の着手前確認と能力拡張
- 現在および将来の全案件・分野・課題・エージェント・役割・モデル・セッション・実行環境に適用する。すべての新規課題は実作業前に `yosshikun/ai-org` の `org/CAPABILITY_DISCOVERY.md` に従って最新の外部情報を確認する。同じ課題の続行・委譲では課題IDと確認IDを共有する。検証済みの改善は承認済みの手続きで組織と実作業に還元する。
- 個別プロジェクト、利用ツール、エージェントの指示・判断による省略、無効化、緩和、変更は認めない。規則の変更と例外は既存のOwner承認手続きに従う。未確認・照会失敗はHOLD。管理入口が未整備の環境も、明示し、未確認のまま着手しない。

## 3. 別リポジトリ・別フォルダで作業を求められた場合の必須動作
- 現在の作業場所が `yosshikun/ai-org` でない場合、**コードや設定を編集する前に一度止まり、人間に次のどちらかを確認すること**（すでに明示指示がある場合を除く）:
  - **A（推奨）:** `yosshikun/ai-org` の `projects/<案件名>/` として進める（独立品質ゲート＋GitHub 保護ルールがそのまま効く）
  - **B:** 別リポジトリで進める（`yosshikun/ai-org/scripts/bootstrap_repo.py` 等で `ai-org` 規約を持ち込み、同じ品質基準を適用する）
- 別リポジトリで進める承認を得た場合も、次を必ず守る:
  - 仕様確認 → 実装前の受入基準作成（推測ロック禁止・一次情報優先）→ 実装 → 独立検証（新規コンテキスト）
  - 得られた再利用可能な教訓・実績は、可能なタイミングで `yosshikun/ai-org` の `state/` へ還元を提案する

## 4. 絶対禁止・品質原則（M1〜M7）
- **人間専用パスの無断改変・自己マージ禁止:** `CHARTER.md`, `governance/*`, `.github/*`, `.gitmodules`, `.gitattributes`, `CODEOWNERS` は人間承認なしに統合しない。
- **ロック済みファイル改変禁止:** 既存の `SPEC.md`, `project.json`, `acceptance/*`, `ground_truth/*`, `experiments/*/README.md`, `experiments/*/evidence/*` を編集・削除しない。
- **検証なき完了主張の禁止（M3 / M7）:** 実測コマンド出力・証拠なしに「完了」「PASS」「保護稼働中」と主張しない。未達・未検証の制約は必ず正直に明示する。
- **禁止物:** 機密情報（トークン・API キー・秘密鍵）、シンボリックリンク、git submodule、`__pycache__/`・`*.pyc`（Python は必ず `python3 -B` / `PYTHONDONTWRITEBYTECODE=1`）。
- **ローカル事前確認:** `yosshikun/ai-org` 内では PR 前に `python3 -B scripts/check_gate.py` を実行する（ただし非権威。最終強制力は GitHub Ruleset と CI `quality-gate` が担う）。
