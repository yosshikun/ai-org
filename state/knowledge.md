# Knowledge（後続セッション向けの教訓。根拠リンク必須）

- **K1 (2026-12-08):** Antigravity の GitHub トークンは GitHub App 統合トークン。`/user/repos` 作成と `/actions/permissions` 参照は HTTP 403。非 Project 会話では `create_github_repository` も使用不可。リポジトリ作成・初回 workflow push・Ruleset 適用は人間が行う前提とする。
  根拠: `experiments/20261208-enforcement/evidence/github_token_probe.txt`
- **K2 (2026-12-08):** 初期設計した品質ゲート v0.1 は独立 Red Team 監査で 25 件（CRITICAL 7）の欠陥が見つかり、11 PoC 中 10 件で実際に迂回できた。特に `docker run` の引数検証欠落・`projects/<p>/` 全体マウント・`SKIP_DIRS`・symlink・`Workflows: write` 権限は致命的。ガバナンス変更時は必ず Red Team 監査＋PoC 再試験を行う。
  根拠: `experiments/20261208-enforcement/README.md`, `evidence/v01_bypass_proof.json`, `evidence/v02_bypass_retest.json`
- **K3 (2026-12-08):** 同一 VM 上のサブエージェントは OS ユーザー `antigravity` と GitHub トークンを共有するため、役割分離は偶発的バイアス低減には効くが、悪意ある統括 AI への強制力は外部の GitHub Ruleset + 非対称トークン + 決定論的 CI のみが担う。
  根拠: `experiments/20261208-enforcement/README.md` (RT-14)
- **K4 (2026-12-08):** 同一モデル系のオフライン AI-vs-AI 検証には相関誤差がある。`jp-holidays` では Verifier が `2019-05-01` / `2019-10-14` / `2019-10-22` の公式表記を誤ってロックし（358/361）、Builder も同一表記で 3 差分を残した（26,660/26,663）。一方、一次情報 CSV（`ground_truth/`）の決定論的ゲートは推論コスト 0・0.85 秒で全差分を検出し 26,663/26,663 に到達。記憶依存の外部表記はロックしないこと。
  根拠: `experiments/20261208-jp-holidays-ab/README.md`
- **K5 (2026-12-08):** `experiments/*/README.md` を `IMMUTABLE_PATH` 化しているため、組織変更の復元時に単純 `git revert` すると `IMMUTABLE_PATH` + `ORG_EXPERIMENT_REQUIRED` でゲート FAIL になる。`git checkout <good_sha> -- org/` + 新規ロールバック `README.md` + `state/ledger.jsonl` 追記の「監査保全ロールバック」を使うこと。
  根拠: `experiments/20261208-self-improve-rollback/evidence/rollback_drill.txt`
- **K6 (2026-12-15):** Codex CLI 0.155.1 の一時プロジェクトでは、`UserPromptSubmit` の終了値2でモデル呼出しが停止しても外側のCLIは終了値0を返した。ネイティブの着手前確認は、フックの判断、モデル応答、無害なツールの出力を同じ試行で照合する。システム管理による設定固定は別環境で実測する。
  根拠: `experiments/20261214-mandatory-capability-policy/evidence/codex-native-tool.log`
