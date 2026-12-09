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

- ローカル事前ゲート（非権威 — **必ず信頼済み `<main>` 側の `gate.py` を起動**）:
  `python3 -B <main>/governance/gate.py --base <main> --pr . --sandbox docker`
- ゲート自己試験:
  `python3 -B -m unittest governance/test_gate.py -v`
