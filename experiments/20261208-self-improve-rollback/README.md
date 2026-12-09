# Experiment: 20261208-self-improve-rollback — 組織自己改善（v0.3）& ロールバック実地訓練

- **日付:** 2026-12-08 (UTC 2026-12-09)
- **変更対象:** `org/roles/verifier.md`, `org/OPERATING_MODEL.md`, `state/knowledge.md`（**`CHARTER.md`・`governance/`・`.github/` は無変更**）
- **動機（根拠）:**
  1. `experiments/20261208-jp-holidays-ab` にて、オフライン AI Verifier が公式表記 3 件（`2019-05-01`, `2019-10-14`, `2019-10-22`）を誤って `IMMUTABLE_PATH` にロックし、同一モデル系の Builder と相関誤差を起こして不要な人間介入トリガーを生んだ。
  2. ロールバック実地訓練にて、旧 `OPERATING_MODEL.md` §5 が記載していた単純な `git revert` は、ロック済み `experiments/*/README.md` の削除を試みるため `gate.py` v0.2 で **FAIL (`IMMUTABLE_PATH` + `ORG_EXPERIMENT_REQUIRED`)** になる実運用バグを発見した。

## 1. 改善内容（仮説と期待効果）
- **変更 A（`org/roles/verifier.md` / `org/OPERATING_MODEL.md` §3）:**
  - `SPEC.md` が外部の権威ある一次情報（官公庁データ、RFC テストベクタ、公式スキーマ等）を参照する場合、Step 2 の Verifier は **一次情報を直接照合してからロック**するか、照合不能（オフライン等）な外部固有表記は**ロック対象から除外して `ground_truth/` 投入を待つ**。
  - **期待効果:** `IMMUTABLE_PATH` の誤ロックによる人間介入回数を削減（本件では 3/361 の誤ロックを防げた見込み）。
- **変更 B（`org/OPERATING_MODEL.md` §6 費用対効果）:**
  - 外部の決定論的テストベクタが存在する案件では、同一モデルの AI-vs-AI 合意ラウンドを増やすより `ground_truth/` の早期投入を優先する。
- **変更 C（`org/OPERATING_MODEL.md` §5 監査保全ロールバック）:**
  - 組織改悪時の復元手順を単純な `git revert` から **`git checkout <good_sha> -- org/` + ロールバック実験 `README.md` 追加 + `state/ledger.jsonl` 追記** へ修正。

## 2. ロールバック実地訓練の結果（隔離クローンでの実測）
| 手順 | 操作 | ゲート判定 | 確認内容 |
|---|---|---|---|
| 1 | 実験記録なしで `org/roles/verifier.md` を改悪 | **FAIL (rc=1)** | `ORG_EXPERIMENT_REQUIRED` で拒否 |
| 2 | 実験記録付きで改悪コミット `6ad70ff` を統合 | PASS (rc=0) | SHA-256 変化を確認 |
| 3 | **単純 `git revert HEAD`** | **FAIL (rc=1)** | `IMMUTABLE_PATH`（過去実験 README 削除拒否）+ `ORG_EXPERIMENT_REQUIRED` |
| 4 | **監査保全ロールバック**（`git checkout HEAD~1 -- org/` + rollback README + ledger 追記） | **PASS (rc=0)** | `org/roles/verifier.md` の SHA-256 が `69010178...` と **完全一致（`True`）**、過去実験記録と `ledger.jsonl` の追記履歴を保全 |

## 3. 証拠
- `evidence/rollback_drill.txt` — 手順 0〜4 の生出力と SHA-256 検証ログ
- 本 PR 自体の `gate.py` v0.2 PASS 出力（マージ条件）

## 4. 判定・未検証範囲
- **変更 C（ロールバック手順）:** 実地訓練で FAIL → PASS および SHA-256 完全復元を**検証済み（ADOPT）**。
- **変更 A / B（Verifier 一次情報優先）:** `jp-holidays` の事後分析に基づく改善のため、**次回の新規実課題での前向き効果測定が未完了**（`PROVISIONAL_ADOPT` — 次回課題で誤ロック率・人間介入回数・コストを再測定し、悪化時は上記手順で復元する）。
