# 初回外部探索　2026-12-14

対象期間は直近の組織実績（12月9〜10日）以降を中心に、必要な手法調査では期間を延長。公式サイト、GitHub、論文、作者の技術記事・制作記録、動画の公開先を探索した。事例集は発見用。評価対象は一次資料にたどれた範囲。公開事例の列挙は探索窓の全件数を意味しない。

| ID | 確認事項 | 証拠と限界 |
|---|---|---|
| R1 | GPT‑6.3 Astraを12月11日に公開。音声・動画入力の理解とCodexのpersistent modeを告知。 | 提供元の告知範囲。利用プラン、実行環境、生成に使うツールの組合せは個別確認。[OpenAI](https://openai.com/index/introducing-gpt-6-3-astra/) |
| R2 | Gemini Transcribe 1とLive 1を12月10日に公開。長尺の一括文字起こしとリアルタイム向け。 | 提供元の仕様。日本語の固有語、時刻、話者は案件の正解例を使って検証する候補。[Google](https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-transcribe-1/) |
| R3 | Qwen4-35B-A3Bの12月7日の変更はMTPモジュール。Thinking Machines Labは12月11日にマルチモーダルのInkling 2 Mini Baseを公開。 | 重み・利用条件の候補。前者は主モデルの変更と区別し、後者は事後学習前の研究用提供。[Qwen](https://huggingface.co/Qwen/Qwen4-35B-A3B) · [Thinking Machines Lab](https://huggingface.co/thinkingmachines/Inkling-2-Mini-Base) |
| A1 | 実OSS PRで正解例と隠し検査を用いたAstraの評価、同条件に近い手順を公開。 | 実装成功とレビューでのマージ可能性を分けている。評価者モデルと各条件の推論設定に依存。[MergeReady-Bench](https://arxiv.org/abs/2612.02506) · [評価実装](https://github.com/relai-ai/agent-eval-loop) · [評価者の12月12日報告](https://www.reddit.com/r/ChatGPTCoding/comments/1yiswtu/i_benchmarked_gpt63_astra_in_codex_on_50_real_prs/) |
| A2 | 静止画とレンダリングコードから動画を構成し、別の3D試行では初期フレームから見えない失敗も明記。 | 作者による工程とC++、Python、JSの成果物。画像モデルの版は推定で、動画・3Dベンチの代表値には不向き。[Simon Willison](https://feeds.simonwillison.net/2026/Dec/13/astra-is-a-beast/) · [成果物](https://github.com/simonw/zero-likes) |
| A3 | 3Dショットとブラウザ録画を再利用して英仏の動画を制作。画像、字幕、音声を工程別に検査。日本語事例ではカット別の目視修正と中断再開の工程がある。 | Codex、Blender、Python、FFmpeg、人間の確認を組み合わせた制作事例。制作時間や品質の横断比較は未検証。[AIVidPipeline](https://aividpipeline.com/blog/codex-blender-video) · [saoto](https://note.com/saooooto/n/n95ec2e222103) |
| A4 | KiCad基板の両モデル案でDRCと接続を検査した比較。中国語の別事例では配線前後とGerberを提示。 | KiCad比較はモデルごとに一回で費用は定価換算。製造条件や実機の品質は検査の範囲外。[KiCadの実験](https://github.com/mgwalkerjr95/ai-pcb-layout-boards#usb-c-to-nvme-adapter) · [中国語の作者リポジトリ](https://github.com/staystrongluo-eng/lceda-layout-skill) |
| A5 | アルハンブラの3D案内は機能検査と作者採点が異なる。数学の比較では欠けている試行の推定を公表。 | ブラウザの正常動作と地理・史実の正確性を独立に検査する候補。期待成績は素の正答率とは計算が異なる。[3D案内の判定](https://github.com/webreactiva/benchmarks/blob/main/resultados/openai_gpt-6.3-astra-medium/A3D/juicio.md) · [MathArena](https://matharena.ai/models) |
| M1 | スキルの有効性は手順の具体性・案件との適合で変わる。 | SWE-Skills-Benchでは39/49スキルで合格率改善なし。異なる課題セットの別研究ではファイル探索を助けるスキルで低コスト側に大きな改善。自組織での転移を別途測る。[SWE-Skills-Bench](https://arxiv.org/abs/2603.15401) · [構成要素の対照実験](https://arxiv.org/abs/2612.12725) |
| M2 | スキルを訓練可能な手順として最適化する方法と、強弱モデルの振り分け方法が公開されている。 | 保持課題、モデル差、実行環境の影響を確認する評価設計に使う。今回の組織での改善幅、ライセンス・導入維持費は未評価。[SkillOpt](https://www.microsoft.com/en-us/research/blog/skillopt-agent-skills-as-trainable-parameters/) · [RouteLLM](https://arxiv.org/abs/2406.18665) |

## 候補の採否

| 候補 | 現在の判定 | 実課題で必要な証拠 |
|---|---|---|
| 一次資料の入口と着目点だけを担当に渡す探索補助 | 今回のクライアント統合作業で比較 | 同じモデルの探索補助前後、同じ補助でモデルを上げた条件、独立採点 |
| 3D・映像の途中成果と完成品を別時点で抽出してレビュー | CONDITIONAL | 既存映像課題の固定フレームと動きの検査、検出数と人の修正時間 |
| 同一3Dレンダーを言語別の字幕・音声から独立させる | CONDITIONAL | 実際に複数言語の制作課題がある場合に字幕、差し替え工数、画と音の同期を比較 |
| 電子CADでDRCと実機・電気評価を分ける | DEFER | 対象課題、部品仕様に照合した同条件ベースライン、製造条件と電気検査 |
| 新しい汎用スキル最適化基盤や自動インストール | DEFER | 既存Skillsで解決できない課題、独立の保持課題、維持費を含む優位性 |

出典に含まれるソフトウェア・プロンプトの自動実行や導入は行っていない。窓外の事例、非公開事例、事例集の全項目は確認対象外。公開事例の成績を組織の実測値に移さない。
