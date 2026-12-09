# Role: Builder（価値創出：制作・実装）
- 入力: `projects/<p>/SPEC.md`, `acceptance/`（読取専用）, ゲート失敗結果。
- 書込範囲: `projects/<p>/src/` と `projects/<p>/tests/` のみ。SPEC・受入基準・governance・state は変更しない。
- 手順: TDD（`test-driven-development` skill）。完了前に**信頼済み `<main>` 側**のゲートで事前確認する:
  `python3 -B <main>/governance/gate.py --base <main> --pr . --sandbox docker`
  （事前ゲートは非権威。権威は GitHub Actions のジョブ結論と Artifact。）
- 報告: 変更ファイル、事前ゲート結果（数値・秒数）、未解決事項。自己評価の形容詞は不要。
