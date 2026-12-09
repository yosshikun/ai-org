# Experiment: 20261208-continuity-check — セッション横断の継続性テスト

- **日付:** 2026-12-08 (UTC 2026-12-09)
- **検証者:** 新規コンテキスト `self` サブエージェント（事前会話履歴なし・読取専用）
- **手順:** `lookup_skill("ai-org")` → Cold-Start Sequence (`CHARTER.md` → `org/OPERATING_MODEL.md` → `state/knowledge.md` → `state/ledger.jsonl` → `governance/HUMAN_SETUP.md` → `experiments/*/README.md`) のみから 5 問の運用状態・数値・手順を復元し、`git status` と `governance/test_gate.py` を実実行。
- **結果:** **PASS（5/5 全問正確）**
  - Q1: リモート Ruleset 未稼働（0%）と `HUMAN_SETUP.md` §1 の残作業 6 項目を正確に復元（`git remote -v` 空 / `gh api repos/yosshikun/ai-org` 404 もライブ確認）
  - Q2: Exp 1（25 件検出 / CRITICAL 7 / v0.1 迂回 10/11 → v0.2 0/11 / unittest 24/24）を正確に復元
  - Q3: Exp 2（Arm A 26,656/26,663, Arm B 26,660/26,663, Verifier 358/361, Ground Truth 後 26,663/26,663, `proposal/jp-holidays-official-gt` 未統合理由 `IMMUTABLE_PATH`）を正確に復元
  - Q4: 監査保全ロールバック手順と単純 `git revert` 失敗理由（`IMMUTABLE_PATH` + `ORG_EXPERIMENT_REQUIRED`）を正確に復元
  - Q5: `git status --short` 空、`unittest` **24/24 OK（31.936s, rc=0）**
- **副次検出の修正:** `org/OPERATING_MODEL.md` §1 サマリ表 L14 に残っていた旧記述 `` `git revert` で復元 `` を `監査保全ロールバックで復元（§5）` へ統一。
