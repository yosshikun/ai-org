# HUMAN SETUP（人間のみが行う初回設定 ＝ 信頼の起点）

AI の GitHub トークンは GitHub App 統合トークンであり、`POST /user/repos`（リポジトリ作成）および
`/actions/permissions`（Actions 設定参照）が HTTP 403 `Resource not accessible by integration` で
拒否されることを実測済み（根拠: `experiments/20261208-enforcement/evidence/github_token_probe.txt`）。
また、本会話は Antigravity Project に属していないため `create_github_repository` ツールも使用不可だった。

**重要（未達事項の明示）:** 下記手順を人間が完了するまで、GitHub 上のリモート強制力（Ruleset / CI ゲート）は **未稼働（0%）** です。同一 VM 上のローカル `gate.py` 実行は OS ユーザー `antigravity` を共有するため迂回可能であり、事前チェック（非権威）としてのみ機能します。

## 1. 初回セットアップ（約5〜10分）
1. GitHub で **public** リポジトリ `yosshikun/ai-org`（GitHub Free では private に Ruleset 不可のため実測結果に基づき public 化。機密情報・個人情報は置かない） を空で作成（README 等なし）。
   - *注:* Settings → General で **Allow forking をオフ** にする（private リポジトリのフォーク経由の混乱を防止）。
2. Antigravity のローカル `/home/antigravity/ai-org` の内容（特に `CHARTER.md`, `governance/`, `.github/workflows/quality-gate.yml`）を人間が目視確認した上で、人間自身の権限で初回 `main` ブランチを push する（`.github/workflows/` を含むため）。
3. Antigravity の GitHub 連携（GitHub App）の対象リポジトリに `yosshikun/ai-org` を追加する。
   - 付与してよい権限: `Contents (read/write)`, `Pull requests (read/write)`, `Issues (read/write)`, `Actions (read)`, `Checks (read)`, `Metadata (read)`
   - **絶対に付与しない権限（RT-02 対策）:**
     - `Administration`（付与すると AI が Ruleset や Actions 設定を変更・削除できる）
     - **`Workflows`（付与すると AI が `.github/workflows/spoof.yml` を push し、同名の `independent-quality-gate` 成功チェックを偽装できる）**
     - `Actions (write)`, `Checks (write)`, `Statuses (write)`, `Secrets`, `Variables`, `Environments`
   - *注:* Antigravity 標準 GitHub App の権限スコープが変更不能で `Workflows` が含まれている場合、その事実はステップ 6 の Red Team 実試験で検出し、専用 Fine-grained PAT または Push Ruleset（GitHub Team/Enterprise）へ切り替えること。
4. Settings → Rules → Rulesets → New ruleset → **Import a ruleset** で次の **2つ** を取り込み、`Active` で保存する（**`bypass_actors` は空のまま。`yosshikun` アカウントを AI と共有している間は Repository Admin をバイパス対象に絶対に入れないこと** — RT-13）。
   - `governance/ruleset-main.json`（`main` の削除・強制 push・直接 push 禁止、必須ステータスチェック `independent-quality-gate` / `integration_id: 15368` / strict）
   - `governance/ruleset-tags.json`（`refs/tags/v*` の作成・更新・削除禁止）
5. Settings → Actions → General:
   - Workflow permissions: **Read repository contents and packages permissions**
   - **Allow GitHub Actions to create and approve pull requests: オフ**
   - （将来 public 化する場合の注意: GitHub は 2026-12-02 以降 public リポジトリの `pull_request_target` をデフォルトでブロックするため、Actions event policy の確認が必要）
6. **ライブ実測（RT-08 / RT-02 検証）:** 完了を AI に伝える。AI がテスト PR を作成し、以下を実測して `experiments/` に記録する:
   - `pull_request_target` のチェックラン `independent-quality-gate` が PR の必須ステータスチェックとして正しく評価されること（もし `"Expected — Waiting for status to be reported"` のまま固まる場合、`Workflows: write` が無い前提で `on: pull_request` へ切替検討）。
   - 直接 `main` への push が拒否されること。
   - `CHARTER.md` 変更 PR が FAIL となりマージ拒否されること。
   - `.github/workflows/spoof.yml` push が GitHub サーバー側で拒否されること。
   - `v0.99-test` タグ作成が拒否されること。
   - `gh api -X DELETE .../rulesets/...` が HTTP 403 で拒否されること。

## 2. 人間専用パスを変更するとき（`CHARTER.md` / `governance/` / `.github/`）
AI は `.github/workflows/*` を push できないため、ワークフロー変更は Issue/PR 本文に patch を記載して提案する。`CHARTER.md` や `governance/` の変更提案 PR はゲートが必ず FAIL になる。人間が統合する手順（RT-13 TOCTOU 対策）:
1. 実行中の AI セッションを停止する。
2. 変更対象 PR の **具体的な commit SHA** と差分を人間が目視確認する。
3. Ruleset を一時的に `Disabled` にする。
4. **確認済み SHA を指定してマージ**する（例: `gh pr merge <N> --merge --match-head-commit <SHA>`）。
5. **直ちに Ruleset を `Active` に戻す**（監査ログで変更履歴を確認可能）。

## 3. 推奨される将来強化（任意）
- **AI 専用 GitHub アカウント（machine user）の導入:** 人間とアカウントを分離すれば、`CODEOWNERS` + 「人間の承認 1 件必須」+ コミット署名必須（`required_signatures`）が有効になり、Ruleset 一時無効化が不要になる。
- **外部 Holdout 検証リポジトリ:** `ground_truth/` を AI に読取権限のない別リポジトリ（または Actions 実行時のみ読み取る限定トークン）に置けば、ビルド時の静的ハードコーディング（ルックアップ表の埋め込み）まで技術的に防止できる。
