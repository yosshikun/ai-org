# OPERATING MODEL（AI改善可：ゲート通過＋`experiments/YYYYMMDD-<id>/README.md` 追加が条件）

## 1. 参照アーキテクチャとの対応と強制力の境界
| 参照図の機能 | 本体制での実装 | 強制力の源泉 |
|---|---|---|
| 人間（目的・制約・予算・権限） | `CHARTER.md`（人間専用パス） | `gate.py` が変更を FAIL、GitHub Ruleset が未通過マージを拒否 |
| 独立ガバナンス・実行制御基盤 | GitHub Ruleset（`main` + `v*` タグ）+ `quality-gate`（`pull_request_target`, SHA 固定）+ `governance/*` | AI トークンに `Administration` / `Workflows` 書込権限が無いこと（人間設定後・実測で確認） |
| 統括エージェント | メインセッション（Antigravity / OpenAI Codex / Claude Code 等。`AGENTS.md`・`CLAUDE.md`・`ai-org` skill 準拠） | 統括の PR も同一ゲートを通過。バイパス権なし |
| 独立品質保証系（統括も監査対象） | ①決定論的 CI ゲート（`gate.py`） ②新規コンテキスト Verifier ③Red Team | ①は AI 非依存・最終判定。②③はバイアス低減・欠陥発見 |
| 価値創出機能（課題発見〜統合） | Builder（各ツールの新規コンテキストサブエージェント / 別セッション）、調査は読取専用エージェント | 固定部署を作らず工程＋既存 Skill で動的編成 |
| 独立検証機能 | 実装前ロック済み `acceptance/`、外部 `ground_truth/`、ケース単位回帰ラチェット、反例探索 | 既存ケース変更不可、コンテナは `src/` のみ読取専用マウント、合格ケースの後退禁止 |
| 適応的な実行・品質制御 | §3 の判定表 | ゲート結果（数値）と反例のみで分岐 |
| 成果物・現実環境での実証 | `projects/*/ground_truth/`（公的・外部データ）を CI で 100% 照合 | ロック済み（高保証案件では AI 非読取の別リポジトリ保管を推奨） |
| 組織・能力の自己改善 | `experiments/<YYYYMMDD-id>/`（仮説・指標・前後比較・証拠）、監査保全ロールバックで復元（§5） | `org/`・`knowledge.md` 変更には実験記録追加をゲートで強制。過去 `README.md` / `evidence/` はロック |
| 共通情報・状態管理基盤 | Git（`state/ledger.jsonl` 厳格追記専用、`state/knowledge.md`）、CI Artifact | 追記専用・LF 終端・JSON object 形式をゲートで強制 |

> **信頼境界の明示（RT-14）:** 同一マシン上では全サブエージェントが同一 OS ユーザー・同一トークンを共有するため、
> プロンプト上の役割分離やクライアント設定（`.claude/settings.json` 等）は**偶発的バイアス・確証バイアス・誤編集の低減**には有効だが、悪意ある統括 AI との共謀は防げない。
> 悪意や逸脱に対する強制力は、**GitHub 側の Ruleset + 権限非対称トークン + `gate.py`（決定論的 CI）**が担う。

## 2. マルチエージェント対応 & 既存 Skills 連携（重複排除）
特定ベンダーに固定せず、`AGENTS.md` を共通正本として各エージェントの標準入口へ橋渡しする（シンボリックリンクは `gate.py` で禁止のため通常ファイルを使用）:
- **OpenAI Codex（CLI / Web）:** `AGENTS.md` + `.agents/skills/ai-org/SKILL.md`（`$ai-org`）
- **Claude Code（CLI / Desktop / Web）:** `CLAUDE.md`（`@AGENTS.md` を読込）+ `.claude/skills/ai-org/SKILL.md`（`/ai-org`）+ `.claude/agents/{builder,verifier,red-team}.md` + `.claude/settings.json`
- **Antigravity / その他（Cursor・Gemini CLI 等）:** `AGENTS.md` + `.agents/skills/ai-org/SKILL.md` + 環境固有の実証済み Skill
- **共通ローカル実行:** `bash scripts/setup_env.sh`（環境準備）および `python3 -B scripts/check_gate.py`（信頼済み base 側 `gate.py` の事前実行）
- **全環境・全案件の入口統一（グローバルルール）:** `templates/GLOBAL_RULE.md` を正本とし、`python3 -B scripts/install_global_rules.py` で各 PC の Claude Code / Codex CLI / Antigravity グローバル設定へ導入。別リポジトリで作業する場合は `python3 -B scripts/bootstrap_repo.py <dir>` で規約を持ち込む（ただし機械的強制力は GitHub Ruleset + CI が担う）。


Antigravity 等で既存 Skill が利用できる環境では、独自ルールを増やさず各工程にそのまま割り当てる:
- 課題発見・目的理解・設計: `brainstorming` / `writing-plans`
- 市場・競合・一次情報調査: `market-scout`（読取専用・URL 必須）
- 制作・実装: `test-driven-development` / `systematic-debugging` / `web-app-development`
- 検証・レビュー: `verification-before-completion` / `requesting-code-review` / `b2c-evaluator`（B2C UI 案件）
- 並列実行・ブランチ統合: `subagent-driven-development` / `finishing-a-development-branch`


## 3. 標準フロー（1課題）
外部能力探索は、現在と将来の案件・エージェント・役割・モデル・環境の共通規則。新規入口は正式運用への登録前に規則の継承とHOLDを独立検証する。個別指示で規則や例外を変更する権限はない。

0. **Discovery preflight**（統括）: [外部能力探索の着手前確認](CAPABILITY_DISCOVERY.md) で前回からの更新と課題への適用候補を確認。確認済みの同一課題では結果を共有する。外部の候補は自動導入せず、効果と導入条件を評価する。
1. **Spec**（統括）: 人間の意図 → `SPEC.md` + `project.json`。曖昧な点があれば人間に確認（1回にまとめる）。
2. **Acceptance**（Verifier, 新規コンテキスト）: `SPEC.md` から受入ケース作成 → PR → ゲート（`PENDING`）→ マージでロック。**外部の権威ある一次情報がある仕様では一次情報を直接照合するか、記憶依存の固有表記はロックから除外して Step 6（`ground_truth/`）で検証する**（v0.3）。
   *（初回 `acceptance/` と `src/` の同時追加はゲート `MIXED_INITIAL_ACCEPTANCE_AND_SRC` で拒否。）*
3. **Build**（Builder, 新規コンテキスト）: `src/` のみ変更。信頼済み `<main>` 側 `gate.py` で事前確認し PR。
4. **Gate**（CI, 権威）: PASS のみマージ可。統括は PASS 後にマージしてよい。
5. **Review**（Verifier, 新規コンテキスト・読取専用）: Docker 隔離下で反例探索。反例が見つかれば新規 `acceptance/r<N>.jsonl` として追加提案（既存は変更不可）→ Builder 修正 PR。
6. **Reality**: 公的・外部正解データや実環境計測が得られたら `ground_truth/` へ追加し以後 100% 照合を恒久化。
7. **Record**: `state/ledger.jsonl` に 1 行追記（JSON object・LF 終端）。再利用可能な教訓は実験記録と共に `state/knowledge.md` へ。

## 4. 判定表（適応制御）
| 状況 | 行動 |
|---|---|
| ゲート PASS | マージ。Verifier レビューで反例が出たら手順 5 へ |
| FAIL・原因が明確 | Builder に失敗ケース（期待値・実測値・エラー）のみ渡して修正（最大 3 ラウンド） |
| 3 ラウンド改善なし | 最良コミットを保持したまま原因分類 → ①手段変更（アルゴリズム/調査追加）→ ②構造変更（分割/役割追加）→ ③能力変更（モデル/Skill/ツール）→ ④実行環境変更。それでも不可なら人間へ委任 |
| ロック済み受入ケース自体の誤りが判明 | 一次情報・証拠付きで人間に報告。`IMMUTABLE_PATH` のため人間承認手順（`HUMAN_SETUP.md` §2）でのみ修正 |
| 人間専用パスの変更が必要 | 提案 PR（ワークフローは Issue/PR 本文の patch）を作成し人間へ。AI はマージ不可 |

## 5. 組織の自己改善とロールバック
- 変更単位: `org/`・`state/knowledge.md`・`ai-org` skill・手順。原則 1 実験 1 変更。
- 記録義務（ゲート強制）: `experiments/<YYYYMMDD-id>/README.md`（仮説・指標・前後値・判定）を新規追加し、生データは `evidence/` に保存（いずれもマージ後ロック）。
- 採否・復元（v0.3 監査保全ロールバック）: 主要指標（外部/隠し正解率、防御率、所要時間、人間介入回数、サブエージェント起動数）が悪化した場合、単純な `git revert` はロック済み `experiments/*/README.md` を削除しようとしてゲート FAIL になる。必ず次の手順で復元する:
  `git checkout <good_sha> -- org/` + `experiments/<YYYYMMDD>-rollback-<id>/README.md` を新規追加 + `state/ledger.jsonl` に復元行を追記 → PR → ゲート PASS で統合。
- 不変: `CHARTER.md`・`governance/`・`.github/` は AI の自律改善対象外。

## 6. 体制の規模（過剰組織化の回避）
- 常設は統括 1（セッション自身）。
- 課題ごとに Builder 1・Verifier 1 を動的起動（小規模変更や文書修正では不要な起動を避ける）。
- Red Team はガバナンス/権限変更時および定期点検時に起動。
- **費用対効果の原則（v0.3）:** 同一モデルの AI-vs-AI 合意には相関誤差がある。決定論的な外部テストベクタ（`ground_truth/`）が存在する課題では、AI 検証ラウンドを増やすより `ground_truth/` の早期投入を優先する。
- 役割追加は実験データで有効性が示された場合のみ採用。
