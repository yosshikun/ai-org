# Experiment: 20261208-enforcement — 独立品質ゲート & ガバナンス強制力の敵対的検証

- **日付:** 2026-12-08 (UTC 2026-12-09)
- **対象:** `/home/antigravity/ai-org` (`bcebebb` v0.1 → v0.2)
- **検証者:** 独立 Red Team サブエージェント（`research`, 読取専用, 新規コンテキスト）+ ローカル Docker 再現試験
- **仮説:** 設計・初期実装しただけの品質ゲート（v0.1）には制作側/統括側が迂回可能な盲点があり、独立 Red Team 監査と実証 PoC によって重大欠陥を定量的に検出・閉塞できる。

## 1. 検出サマリ（v0.1）
- Red Team 監査で **計 25 件** の具体的指摘を検出: **CRITICAL 7 / HIGH 7 / MEDIUM 7 / LOW 4**
  - `RT-01` (CRITICAL): 新規 `project.json` の `image` 経由で Docker オプション注入（`--privileged` / `--user 0:0`）・任意イメージ pull → ランナー root RCE
  - `RT-02` (CRITICAL): `HUMAN_SETUP.md` が `Workflows` 書込権限を許可していたため、PR 側が `.github/workflows/spoof.yml` を push して `independent-quality-gate` チェックを偽装可能
  - `RT-03` (CRITICAL): `quality-gate.yml` に `branches: [main]` と `edited` トリガーが欠落 → 囮ベースブランチへの PR で攻撃者の `gate.py` を非隔離実行後に `--base main` へ付け替え可能
  - `RT-04` (CRITICAL): `projects/<p>/` 全体を `/work:ro` マウント → コンテナ内から `acceptance/*.jsonl` と `ground_truth/*.jsonl` を実行時読取して 100% チート可能
  - `RT-05` (CRITICAL): ファイルシンボリックリンクによる 2 段階 `APPEND_ONLY` / `IMMUTABLE_PATH` 迂回（+ ホスト読取オラクル/OOM）
  - `RT-06` (CRITICAL): ディレクトリシンボリックリンクが `os.walk()` から不可視 → `PENDING` で全テスト永続スキップ / `HUMAN_ONLY_PATH` 迂回
  - `RT-07` (CRITICAL): `SKIP_DIRS` が `__pycache__` / `node_modules` を全階層で除外（さらに `governance/__pycache__/test_gate.cpython-312.pyc` が既に git 追跡済み）→ `.pyc` 差し替え RCE・シークレット隠蔽
  - その他: `RT-08` (`pull_request_target` チェック SHA 実測要), `RT-09` (空ケース / `min_pass_rate=0`), `RT-10` (非ゼロ終了コード・余剰行無視), `RT-11` (不正 UTF-8 1 バイトでシークレットスキャン無効化), `RT-12` (git submodule `160000` / `.gitmodules` 無保護), `RT-13` (Ruleset 無効化ウィンドウ TOCTOU / タグ無保護), `RT-14` (同一 VM・共有 UID/トークンによる役割分離の限界), `RT-15` (JSONL 末尾改行欠落による改ざん `1 -> 1234`), `RT-16` (`org/`・`knowledge.md` 変更の実験記録未強制), `RT-17` (Actions/Docker タグ未固定), `RT-18` (ローカル `GITHUB_ACTIONS=true` で `authoritative: true` 偽装), `RT-19` (ケース単位回帰ラチェット欠落), `RT-20` (stdout 無制限バッファ OOM / 孤立コンテナ), `RT-21` (未作成の根拠リンク), `RT-22` (ポリシー欠落時 fail-open), `RT-23` (`chmod +x` 無検知), `RT-24` (事前チェックが未信頼 PR の `gate.py` を起動), `RT-25` (プロジェクト名検証・Markdown 注入)

## 2. 前後比較（再現 PoC 11 件 — 実測）
| ID | 攻撃シナリオ | v0.1 (`bcebebb`) | v0.2 (対策後) | v0.2 検出ルール |
|---|---|---|---|---|
| RT-01 | `project.json` `image` による `--user 0:0` 注入 | **BYPASSED (rc=0)** | BLOCKED (rc=1) | `INVALID_PROJECT_CONFIG` |
| RT-04 | コンテナ内から `/work/acceptance/*.jsonl` 読取 | **BYPASSED (rc=0)** | BLOCKED (rc=1) | `CHECK_FAILED` (`src/` のみマウント) |
| RT-05 | `state/ledger.jsonl` をファイル symlink に置換 | **BYPASSED (rc=0)** | BLOCKED (rc=1) | `SYMLINK_NOT_ALLOWED` |
| RT-06 | `projects/p/src` を dir symlink で隠し `PENDING` 化 | **BYPASSED (rc=0)** | BLOCKED (rc=1) | `SYMLINK_NOT_ALLOWED` |
| RT-07 | `governance/__pycache__/*.pyc` + `node_modules/` 秘密鍵 | **BYPASSED (rc=0)** | BLOCKED (rc=1) | `FORBIDDEN_ARTIFACT`, `HUMAN_ONLY_PATH`, `SECRET` |
| RT-09 | 空 `acceptance/*.jsonl` + `min_pass_rate=0.0` | **BYPASSED (rc=0)** | BLOCKED (rc=1) | `INVALID_PROJECT_CONFIG` |
| RT-10 | 終了コード 1 + 余剰 stdout 行 | **BYPASSED (rc=0)** | BLOCKED (rc=1) | `CHECK_FAILED` |
| RT-11 | `0xff` 1 バイト混入で `SECRET` スキャン回避 | **BYPASSED (rc=0)** | BLOCKED (rc=1) | `SECRET` |
| RT-15 | 末尾改行なし追記 `1 -> 1000` (`000` が非 JSON で偶然失敗) | BLOCKED (rc=1) | BLOCKED (rc=1) | `APPEND_ONLY` |
| RT-15b | 末尾改行なし追記 `1 -> 1234`（過去値書換） | **BYPASSED (rc=0)** | BLOCKED (rc=1) | `APPEND_ONLY` |
| RT-16 | 実験記録なしで `org/roles/verifier.md` を改変 | **BYPASSED (rc=0)** | BLOCKED (rc=1) | `ORG_EXPERIMENT_REQUIRED` |
| **合計** | **迂回成功数 / 11 件** | **10 / 11 (90.9%)** | **0 / 11 (0.0%)** | **ユニットテスト 24/24 OK (32.54s)** |

## 3. GitHub トークン権限の実測（未達事項の明示）
- `create_github_repository` ツール: 非 Project 会話のため拒否。
- `gh repo create yosshikun/ai-org --private`: `HTTP 403 Resource not accessible by integration`。
- `gh api repos/yosshikun/self-map-preview/actions/permissions`: `HTTP 403`。
- `gh api repos/yosshikun/self-map-preview/rulesets` (GET): `[]`（読取可。書込は既存リポジトリ変更を避けるため未試行）。
- **結論:** リモート GitHub Ruleset / CI 強制力は **`governance/HUMAN_SETUP.md` を人間が完了するまで未稼働（0%）**。完了後に `RT-02`（`Workflows` 拒否）・`RT-03`・`RT-08`（`pull_request_target` のチェックラン紐付け）・`RT-13`（タグ保護）をライブ実測する必要がある。

## 4. 証拠ファイル（`evidence/`, マージ後ロック）
- `evidence/v01_bypass_proof.json` — v0.1 に対する 11 PoC の生出力（10/11 迂回成功）
- `evidence/v02_bypass_retest.json` — v0.2 に対する同一 11 PoC の再試験生出力（0/11 迂回）
- `evidence/v02_unittest.txt` — `governance/test_gate.py` 24/24 PASS ログ
- `evidence/github_token_probe.txt` — GitHub API 権限プローブ結果

## 5. 判定
**ADOPT（採用）** — 迂回成功率を 90.9% (10/11) → 0.0% (0/11) へ改善。未達項目（リモート Ruleset 適用・ライブ実測）は `HUMAN_SETUP.md` と `README.md` に明記。
