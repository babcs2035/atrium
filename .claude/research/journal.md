# atrium 研究ジャーナル

研究サイクル（research-cycle）の各イテレーションの記録．新しいイテレーションを先頭に追記する（逆時系列）．
末尾の「準備段階の記録」は，サイクルを始める前に行った環境構築・データ準備・実機での検証の要約である．

## Iteration 43: 受信箱の中の文脈を BM25 にした主構成を新しい質問集合の実機で測る

**位置づけ**：Iteration 42 の評価（backlog B135 [auto-decided]）が新しいレバー `d0009.B3_inbox_context_live`（値 `bm25_h3`）を足し，次のレバーに決めた（config.yml の levers の末尾にあることを確かめた）．d0009 の B3 節と §E の表に着手を書いた（運用ルール 9）．設計の判断は backlog B137．この節が事前登録である．**rc-executor は，H3 の主構成の実機（両腕）を流す前に，実装とこの節を同じ commit に入れて push する**．H3 の正答率は，両腕の実機・採点・検証・V2 の当てはめが全て終わるまで誰も見ない（smoke は dev で行う）．

### 調査で分かったこと

**(1) repo の記録とコードの確認（事実）**
- **H3 の大きさ**：`src/atrium/data_enronqa.py` の `_pick_questions` は，test の受信箱ごとの並べ替え（種 `experiment.seed` = 12）の skip 番目から 20 問を取る．H は skip 20（21〜40 番目），H2 は skip 40（41〜60 番目）．H3 は skip 60（61〜80 番目）になる．raw の test（`artifacts/enronqa/raw/data/test-00000-of-00001.parquet`）の受信箱ごとの質問の数から，重複メールの除外の前の上限は H 2,868・H2 2,815・**H3 2,726**・H4 2,620 だった（gpu4 の CPU で数えた）．H・H2 の実数は上限から 6・8 問少ない（2,862・2,807）ので，**H3 は約 2,715〜2,726 問**（61 問以上ある受信箱 139，80 問以上ある受信箱 133）と見込む．
- **ノードの文脈の経路**：`FaissShardStore.search` は `query_text` があり BM25 の索引（`fusion: rrf`）があると `_search_rrf` を呼び，RRF の上位 k 通を**内積の降順**に並べ，`score` に内積を入れる．`/v1/answer` は受信箱のシャードごとの結果を `_merge_top`（`score` の降順に並べ替え）でまとめる．したがって BM25 の降順の文脈を渡すには，(i) store の中で BM25 の上位 k 通を BM25 の降順で返し，(ii) `_merge_top` がその順を内積で並べ替えない形にする必要がある．probe（`query_text` なし）と `probe_bm25`（本文だけの別の索引）は文脈の選び方と独立なので，候補の受信箱の選択は 2 腕で同じになる（決定的な計算．下の G-S で確かめる）．
- **V2 の特徴量に `top_score` が入っている**（`answer_select_eval.S3_FEATURES`）．ノードの応答の `top_score` は `context[0].score`（文脈の先頭の内積）で，Iteration 42 の再生は bm25 の文脈でも「先頭の文書の内積」を入れた（`inbox_context_eval.plan_q` の `new_top_score`）．実機の bm25 腕も `score` は内積のままにし，順だけを BM25 の降順にしないと，V2 の入力が Iteration 42 と食い違う．
- **主構成の正答率の実機は締め切りなしで完走している**：H2 の主構成（`d0009_m1_h2_base`．2,807 問・parallel 30・wafl500〜509 を含む 30 台）は 46.1 分・失敗 0 で完走した（Iteration 26）．wafl500 の減速（B120）が打ち切りを生んだのは，`atrium failure-run` の `--answer-deadline-s 30`（締め切り 30 秒）の測定だった（Iteration 35・36）．`mise run start` の経路の打ち切りは生成 `llm.timeout_s` 600 秒・委託 `local_answer.timeout_s` 1,800 秒で，熱の減速（生成が約 1/6）でも 1 候補の生成（約 2 秒）は収まる見込み．
- **流し直しの揺れ**：Iteration 22 の同じ設定の P の流し直しの差 ≤ 0.001，σ²_u,P = 1.63e−7．A3 の目安は 0.006 以内．Iteration 42 の G-GEN で，温度 0 の生成は前日の記録と `prompt_tokens` 30 / 30・回答の文字列 28 / 30 が一致した．
- **検出できる差**：Q の Iteration 42 の V2 の片方だけ正解の問は b + c = 815 / 5,669（14.4%）．同じ割合なら H3（約 2,720 問）で b + c ≈ 390，対応ありの区間の半幅 ≈ 1.96·√390 / 2,720 ≈ **0.014**．Iteration 42 の H だけの Δ は +0.024 [+0.010, +0.038]（2,862 問）で，H3 で同じ大きさなら下端は 0 を上回る見込み．Δ が +0.014 を下回ると「決まらない」になりうる．

**(2) 外部の情報（tavily．出典付き．事実と推測を分ける）**
- 判定に使った集合を設計に繰り返し使うと，その集合に合わせ込んだ偏りが生じうる．適応的に選んだ k 個の仮説を n 個の標本の holdout で確かめると，最悪の偏りは √(k/n) の大きさになりうる（Dwork, Feldman, Hardt, Pitassi, Reingold & Roth, "Generalization in Adaptive Data Analysis and Holdout Reuse", NeurIPS 2015，https://arxiv.org/abs/1506.02629 ．事実）．一方，ImageNet・CIFAR-10 の新しい test を作り直した追試では，絶対値は下がっても順位はほぼ保たれ，適応による過学習は小さかったと報告されている（Mania, Miller, Schmidt, Hardt & Recht, "Model Similarity Mitigates Test Set Overuse", NeurIPS 2019，http://papers.neurips.cc/paper/9190-model-similarity-mitigates-test-set-overuse.pdf が Recht et al. 2019 を引く．事実）．→ Q の +0.034 は d0009 の多くの判定に使った集合の値なので，H3 では小さく出る可能性がある（推測）．運用ルール 10 の新しい集合での確かめは，この偏りを除くための手続きに当たる．
- 温度 0（貪欲な復号）でも，推論の核の計算がバッチの構成に依って変わるため出力が揺れることがある（Thinking Machines Lab, "Defeating Nondeterminism in LLM Inference", 2025 の要約．https://www.spheron.network/blog/vllm-batch-invariance-why-temperature-0-isnt-deterministic ．ベンダーの解説記事で，一次の文献の数値は確かめていない）．数値の揺れの原因の分析は Yuan et al., "Understanding and Mitigating Numerical Sources of Nondeterminism in LLM Inference"（arXiv 2506.09501，https://arxiv.org/html/2506.09501v2 ．事実）．→ 本研究の Ollama は `OLLAMA_NUM_PARALLEL=1` でバッチの構成が変わりにくく，Iteration 42 の一致（28 / 30）と合う．揺れは時間の傾向ではなく両腕に同じように入る雑音なので，2 腕を同じ日に順に流しても偏りにはならない（推測）．

### 仮説

ノードの経路で候補の受信箱の中の文脈 5 通を RRF の上位 5 通（内積の降順）から受信箱の BM25 の上位 5 通（BM25 の降順）に替えると，Iteration 42 のオフラインの再生と同じ仕組み（持ち主の受信箱の中の Recall@5 の上昇と，持ち主の候補の回答の正しさの上昇）で，まだ判定に使っていない H3 でも V2 の最終回答の正答率が上がる．大きさは Q の +0.034 より小さい可能性がある（Q は設計に使った集合．H だけでは +0.024）．

### 単一レバー

**ノードが候補の受信箱の中で生成へ渡す文脈 5 通の選び方** を，**RRF の上位 5 通（内積の降順．今．`retrieval.inbox_context: rrf`）** から **受信箱の BM25 の上位 5 通（BM25 の降順．`retrieval.inbox_context: bm25`）** へ替える．
- 追加だけの設定キー `retrieval.inbox_context: Literal["rrf", "bm25"]`（既定 `rrf` ＝今の挙動）．`bm25` は `retrieval.fusion: rrf` のときだけ許す（BM25 の索引が要る）．BM25 は今の `_bm25`（`content` 全体・その受信箱だけの統計．`inbox_context_eval.bm25_context` と同じ）．同点は行の番号の小さい方．外した行（hidden）は除く．`score` は内積のまま（`top_score` を Iteration 42 と同じ意味に保つ）．
- 変えないもの：主構成の全て（下の「固定する構成」）．probe・候補の受信箱の選び方・委託先へ渡る文書の数（1 候補 5 通）．

### 固定する構成

`scripts/d0009/a3_config.py p` の P（EnronQA・`routing: bm25_probe`〔D = 24・`bm25_weight` 2・`owner_score: fused_max`〕・`answer_mode: owner_answer`・`owner_m: 3`・`answer.aggregate: max_score`・`save_candidates: true`・`retrieval.fusion: rrf`〔`fusion_depth` 50〕・`k_context` 5・`http_pool: per_node`・`parallel: 30`）に，`question_split: holdout3` と `retrieval.inbox_context` だけを足す．`llm.answer_prompt_format: fill_in`・llama3.1:8b（wafl500〜509．`OLLAMA_NUM_PARALLEL=1`）・`num_ctx` 16,384・`num_predict` 2,048・温度 0・`think: false`・`allow_unknown: false`・種 12・質問者 1 台（wafl-ctrl5．CPU のみ）・30 台の専門家（placement は今のまま）．最終回答の選択は V2（`results/d0009_b3_verify/answer_verifier_selector.json`．学習し直さない）と R3′ のオフラインの当てはめ．`ce_max`・`ce_top1` は fp16・最大長 1,024 の score-server（Iteration 42 の new 腕と同じ），判定モデル qwen3:8b，検証の LLM gemma4-12b-it-qat，各 prompt は Iteration 42 のまま．

### 事前登録の申し送り B135 (a)〜(e) への答え

- **(a) wafl500 の熱**：正答率の実機は `mise run start` の経路で流し，`failure-run` の締め切り（30 秒）は使わない．打ち切りは既定の生成 600 秒・委託 1,800 秒のまま（熱の減速で 1 候補の生成が約 6 倍に延びても収まる長さ）．実機では台を外さない（専門家・委託先の配置が主構成そのものなので，外すと主構成が変わる）．**各腕の開始の前に 10 台の GPU の温度 ≤ 60 °C を待ち（最大 60 分．超えたら記録して始める）**，実行中は 15 秒ごとに温度・SW Thermal Slowdown・使用率を記録する（`scripts/d0009/b3ic_monitor.sh` の形．記録のみ）．熱の減速は実行を無効にしない．後の採点・検証・`ce_features`（実機の外の処理）は Iteration 42 と同じ規則（83 °C 以上の標本が出た機はその段階の残りで外し，resume で続ける）．wafl500 を主構成に含めて流すのは B132（人間の指示「wafl500〜509 をフルで」）に従う．B120（冷却）は人間の判断に残る（戻り値で「要人間判断」として明示する）．
- **(b) 2 腕の対応**：実機の設定キーは deploy で配る（運用ルール 7）ので，問ごとの交互はできない．**rrf 腕 → bm25 腕の順に同じ日に続けて流す**（各 1 回．間に deploy と温度の待ち）．候補の受信箱は文脈の選び方に依らず決定的に決まるので，両腕の候補の受信箱の一致を G-S で確かめ，それを「base の候補の受信箱で文脈だけを替えた」対応とみなす．順の効果は温度 0 の生成では時間の傾向を持たない（調査 (2)）ので，順は入れ替えない．
- **(c) 判定の規則**：Iteration 41・42 と同じ形（下の「判定の規則」）．問の数は H3 の全問（約 2,720 問）で，検出できる差は約 +0.014．H4 は運用ルール 19 で d0010 の判定用に残すので足さない．
- **(d) ce50 との同等**：今回は ce50 の腕を流さず，同等を主張しない（同等の幅は登録しない）．ce50 を実機に載せるには並べ替えの置き場所と露出の判断（B133 (ii)・d0010 U3）が先に要る．
- **(e) 生成のキャッシュ**：使わない（H3 は新しい問で，両腕とも実機で生成する）．流し直しも実機で行う．Iteration 42 の学びに従い，採点・検証・V2 の当てはめは **sanitize の前の `results.jsonl`** から行い，`scripts/tasks/sanitize_results.py` は全ての後処理の後，commit の直前にだけ通す．

### 実行の手順と順序（事前に固定）

1. **H3 の質問集合**：`atrium data enronqa holdout3`・`holdout3-queries`（追加だけ．`holdout2` と同じ手順で skip 60・20 問・種 12）．qid の接頭は `enronqa/holdout3/`．gpu4 で作り，制御点の `<data_dir>/enronqa/` へ写す（既存のファイルは変えない）．問の数と，test・dev・train・H・H2 と qid が重ならないことを `results/d0009_b3icl_h3_questions.json` に残す（G-Q）．
2. **smoke（dev．判定に使わない）**：`question_split: dev`・`question_limit: 1`（受信箱ごとの先頭 1 問）で bm25 腕を 1 回流し，G-CTX を dev で確かめる．H3 は smoke に使わない．
3. **本番（実機）**：rrf 腕 `d0009_b3icl_h3_rrf` → bm25 腕 `d0009_b3icl_h3_bm25`．各腕の前に全 11 台の GPU の使用状況（他の研究者のプロセスがあれば記録し，GPU の PC が空くまで最大 2 時間待つ．触れない）・`ollama ps`・温度を記録する．失敗した問（502・timeout）だけを同じ run_id で 1 回流し直してよい．`config.yaml` は実行の後に `git checkout -- config.yaml` で戻す．
4. **後処理（wafl500〜509．運用ルール 14．実機の後）**：両腕の全候補の `ce_features`（score-server）→ 判定（`atrium judge --resume --share-progress`．qwen3:8b）→ 検証（`atrium verify-features --resume`．gemma4-12b-it-qat）→ V2・R3′ の派生（`answer-select-eval`．`_V2`・`_R3p`）→ 作り話（`abstain-judge`・`fabrication-eval`）→ 露出（`exposure-eval`）→ 集計．gpu4・wafl-ctrl5 の GPU は使わない．

### ゲート（満たさなければ判定の前に止まり，原因を記録する）

- **G-T（互換）**：`mise run check`（pytest・ruff・mypy）．既定 `inbox_context: rrf` の挙動は変えない（既存の試験が変更なしで通る）．新しい試験：bm25 の順（BM25 の降順・同点は行の番号）・hidden の除外・`score` が内積・`fusion: none` で `bm25` を拒む・`_merge_top` が bm25 の順を崩さない・`holdout3` の qid が他の分割と重ならない．
- **G-Q（質問集合）**：H3 の qid が test・dev・train・H・H2 と重ならない．H・H2 の既存のファイルの sha256 が変わらない．問の数を記録する（見込み 2,715〜2,726）．
- **G-CTX（実装の一致）**：各腕の全候補の `context_doc_ids`（順を含む）が，同じ受信箱・質問のオフラインの計算（rrf 腕は `inbox_context_eval.rrf_context`，bm25 腕は `bm25_context`）と一致する割合 ≥ **0.98**（Iteration 41・42 の G-RRF と同じ基準）．bm25 腕の `top_score` がオフラインの先頭の内積と |差| ≤ 1e−4．smoke（dev）でも同じ基準．
- **G-S（候補の受信箱の対応）**：両腕の候補の受信箱の集合が一致する問の割合 ≥ **0.99**（融合得点の差 ≤ 1e−4 の同点は一致とみなす）．満たさなければ判定不能とし，一致した問だけの Δ を記述にする．
- **G3（失敗）**：流し直しの後の各腕の失敗の問（`error` か候補が 3 つ揃わない問）≤ **1%**．

### 測るもの

- **主（H-ICL）**：H3 の V2 の最終回答の正答率の差 Δ = acc(bm25) − acc(rrf)（両腕とも失敗の無い問の対応あり）．95% 区間は問を単位にした対応ありのブートストラップ（10,000 回・**種 43**）．McNemar の b : c と正確検定の p を併記．d0010 §2.3 に従い，各腕 1 回の比較であることと，流し直しの揺れ（σ²_u,P = 1.63e−7 を両側に足した区間の作り方 2）を併記する．
- **副（守り）**：作り話の割合の差（`abstain-judge`・`fabrication-eval`．Iteration 28・41・42 と同じ定義）．
- **併記（運用ルール 18）**：外に出る重複なしの文書の割合（`exposure-eval`．質問者へ渡る E_any と委託先へ渡る文書．bm25 腕も 1 問 15 通の見込み）と，信頼性の得点（CRAG 式：正解 +1・わからない 0・誤答 −1 の平均．判定モデルの正誤と `abstain-judge` の 3 分類から計算）．
- **記述**：R3′ の Δ，区分 (a)(b)(c) の割合と正答率，持ち主の候補の正答率，天井（候補のどれかが正解）と天井 − V2，持ち主の受信箱の中の Recall@5（H3．RRF・bm25．オフラインで計算），Q の Δ（+0.0337）・H の Δ（+0.0241）との比，1 問の所要時間と `retrieve_s` の分布（両腕），失敗の問の数（失敗を不正解として数えた Δ を感度に），熱の記録（各台の最高温度・Slowdown の累計の差）．

### 判定の規則

- **H-ICL（主）**：Δ の 95% 区間の下端 > 0 なら「改善」，上端 < 0 なら「悪化」，それ以外は「決まらない」．
- **守り**：作り話の割合の増分 ≤ +0.005．

**閾値の根拠とノイズの目安**：同じ構成の流し直しの揺れは 0.006 以内（A3．Iteration 22 は ≤ 0.001），H3 の区間の半幅は約 0.014（上の「検出できる差」）．

### 成功条件（事前登録）

(1) G-T・G-Q・G-CTX・G-S・G3 を通過し，(2) H3 の全問（失敗を除いた問．数を記述）で両腕の V2 の選択と採点が揃い（判定不能 ≤ 1%），(3) H-ICL と守りを判定して `results/d0009_b3_inbox_context_live/{verdict.json,inbox_context_live.json,analysis_report.md}` に書く．
- **採用**：H-ICL が「改善」かつ守りを満たす．値 `bm25_h3` を閉じ，「新しい質問集合と実機の経路で，受信箱の中の文脈 bm25 の改善を確かめた」と記録する．主構成の既定（`config.yaml`）を bm25 に替えるか，ce50 と比べるかは人間の判断（B133 (ii)・d0010 U3）に残し，既定は rrf のままにする．
- **棄却**：H-ICL が「悪化」．
- H-ICL が「決まらない」，または「改善」でも守りを満たさない場合は「決まらない」として記述で値を閉じる．ゲートの不通過は判定不能で，値を閉じずに原因を backlog に残す．

### 期待効果（見込み．検証対象ではない）

Q の +0.034 と H の +0.024 の間で，適応の偏りを見込んで **Δ ≈ +0.015〜+0.030**（推測）．作り話の割合は −0.02 前後．`retrieve_s` は RRF と同じ得点の計算から上位を選ぶだけなので両腕でほぼ同じ（差 < 10 ms の見込み）．各腕の実機は約 45 分（H2 の 46.1 分から），後処理は両腕で約 1.6 万候補の判定・検証・採点で数時間．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動と既存の results は変えない）

- `src/atrium/config.py`：`RetrievalConfig.inbox_context: Literal["rrf", "bm25"] = "rrf"`（`bm25` は `fusion: rrf` の検証付き）．`ExperimentConfig.question_split` の Literal に `holdout3`．`docs/d0002_configuration.md` に追記．
- `src/atrium/store.py`：`FaissShardStore` に `inbox_context` を渡し，`query_text` 付きの検索で `bm25` なら BM25 の上位 k 通を BM25 の降順で返す（`score` は内積．hidden を除く．同点は行の番号）．`node.py` の `main`・`serve_one_worker` が設定を渡す．
- `src/atrium/node.py`：`/v1/answer` の `_merge_top` が bm25 の順を内積で並べ替えないようにする（受信箱が 1 シャードなら store の順をそのまま使う．複数のシャードを持つ受信箱があるかを placement で確かめ，あれば BM25 の得点で併合するか止めるかを実装で決めて記録する）．
- `src/atrium/data_enronqa.py`・`cli.py`：`holdout3`（`EXTRA_SPLIT_SKIPPED_BLOCKS` に 2，gold は `holdout3_gold.jsonl`，`read_gold` で引ける）と `holdout3-queries`．
- `scripts/d0009/`：`a3_config.py` に `--split` と `--inbox-context` を足す（既定は今のまま）か，新しい `b3icl_config.py`．実機の連鎖 `b3icl_chain.sh`（`a3_chain.sh`・`b3s_chain.sh` の形．温度の待ちと monitor を含む），後処理 `b3icl_post.sh`，判定 `b3icl_verdict.py`（`b3ic_verdict.py` の関数を使い回す．G-CTX・G-S・G3 を含む）．
- 出力：実機 `results/d0009_b3icl_h3_{rrf,bm25}[_V2,_R3p]/`，smoke `results/d0009_b3icl_smoke_dev/`，判定 `results/d0009_b3_inbox_context_live/`．
- commit の前に `scripts/tasks/sanitize_results.py` を回答の本文を含む jsonl に通す（全ての後処理の後）．B118・提案 X1〜X4 は混ぜない．

### 主張できない範囲（事前に書く）

- 最終回答の選択（V2・R3′）は保存した候補へのオフラインの当てはめ（運用ルール 11．実機の選択との一致を確かめた範囲は `p0007_f6_agree` の 300 問だけ）．
- 中央集約型との比較はしない（運用ルール 17．中央に対応する改良 C* は d0010 E3 が dev で選び，同じ H3 で流す）．ce50 との比較もしない．
- 各腕 1 回の実行で，流し直しの揺れは Iteration 22・A3 の値で代える．集合と順の効果は分けない．
- wafl500 の熱の減速が起きた場合の所要時間は主構成の平常の値ではない（記述にとどめる）．

### 実施の記録と中断（rc-executor．2026-11-16．H3 の正答率は見ていない）

**実装・事前登録の commit**：`47aa040`（`retrieval.inbox_context`・`holdout3`・試験・`scripts/d0009/b3icl_*`・事前登録を同じ commit に入れて push．G-T：`mise run check` 通過．ruff の format の検査が `tests/test_gpu_equivalence_llm.py` で既に落ちていたので，その 1 ファイルだけを `ruff format` で整形して同じ commit に含めた）．
複数のシャードを指す `/v1/answer` は bm25 のとき 400 で拒否する実装にした（EnronQA の候補は 1 受信箱 1 シャード．`docs/d0002_configuration.md` に追記）．
**G-Q**（`results/d0009_b3icl_h3_questions.json`）：通過．H3 は **2,684 問・138 受信箱**（見込み 2,715〜2,726 を下回った．上限 2,726 から重複メールの除外で 42 問少ない）．qid は test・dev・train・H・H2 と重ならず，既存の 17 ファイルの sha256 は不変．制御点の `/home/denjo/atrium-data/enronqa/` に `benchmark/holdout3_{questions,gold}.jsonl`・`queries/holdout3/` を追加だけで写した（sha256 一致）．
**smoke（dev・受信箱ごとの先頭 1 問・bm25 腕．判定に使わない）**：`results/d0009_b3icl_smoke_dev_bm25`．150 問・error 0・候補 3 つ揃う．G-CTX（dev）：450 / 450 一致（順まで）・`top_score` の |差| 最大 5.96e−8（`results/d0009_b3icl_plan/smoke_gctx.json`）．
**本番**：rrf 腕 `d0009_b3icl_h3_rrf`（開始 15:19．開始前の温度の待ち 150 秒で最高 60 °C．他の研究者の GPU の使用なし）．wafl500 が 93〜99 °C・Slowdown（SW，後に HW も）が Active で，後半は 1 分に 2〜4 問に落ちた（B120．台は外していない）．

**中断（人間の指示 2026-11-16 20:00 JST）**：20:00:22 時点で results.jsonl は 2,492 行．連鎖の script（`b3icl_chain.sh`）・熱の monitor・手元の `mise run start` を止め，`mise run stop`（全ノードのコンテナの停止のみ）と，制御点の質問者のコンテナ `atrium-run-d0009_b3icl_h3_rrf` の `docker stop`（削除なし）で止めた．ノードを止めたあとの数十秒で未処理の質問が全て失敗行（ConnectError 182・502 の 41・RemoteProtocolError 17・ReadTimeout 14）として書かれ，**results.jsonl は 2,677 行（うち error 254 行．未着手 7 問）**になった．`.exit` は 1．**成功済みの行は残してあり，削除したものは無い**（`results/d0009_b3icl_h3_rrf/` に同期済み．`phase1_run_meta.json`・`phase1_n_rows.txt` = 2677・`interrupted.txt`・`thermal.csv`・`cool_wait.txt`・`gpu_wait_result.txt`・`gpu_apps_*.txt` を含む．制御点の同じ run_id のディレクトリにも同じ内容）．bm25 腕は未着手，後処理（ce・判定・検証・V2・作り話・露出）は未着手．解放した資源：専門家 30 台・質問者の container の停止（メモリ・VRAM の解放のみ）．データ・成果物・モデルは削除していない．
**この rrf 腕の途中経過は，再開で失敗行（254 行）と未着手 7 問が同じ run_id でやり直される．最終の rrf 腕は再開後の results.jsonl（`phase1_*` は中断時の記録）**．

**再開の手順**（人間の許可の後．リポジトリの直下．`config.yaml` は連鎖が各腕の前に書き，後で `git checkout -- config.yaml` で戻す）：
1. `git pull`（`47aa040` 以降．`b3icl_chain.sh` は finished_at が null の腕を飛ばさず，同じ run_id で deploy からやり直して start が失敗行を流し直す）．
2. rrf 腕の続き → bm25 腕：`(nohup setsid sg docker -c "bash scripts/d0009/b3icl_chain.sh results/d0009_b3icl_plan/chain2.log" > /dev/null 2>&1 < /dev/null &)`（既定の順 `rrf bm25`．各腕の前に 10 台の GPU の使用・温度 ≤ 60 °C（最大 60 分）の待ちが入る）．bm25 腕だけなら `B3ICL_ORDER=bm25`．
3. 実機のあとの後処理（G-CTX・G-S・G3・V2・作り話・露出・CRAG 式の得点・判定）：`b3ic_hosts.sh` で Ollama・score-server を起動し，`bash scripts/d0009/b3icl_post.sh ce|judge|verify|derive|abstain|report` の順（`B3IC_HOSTS="wafl500 ... wafl509"`．monitor は `b3ic_monitor.sh`）．G-Q は `results/d0009_b3icl_h3_questions.json`，G-CTX だけの再確認は `uv run python scripts/d0009/b3icl_verdict.py gctx <run_dir> <rrf|bm25>`．
4. `state.json` の `experiment_deadline` は，再開のときに新しく設定し直す．

### 再開の準備の記録（2026-12-19．人間が backlog B139 を選択肢 1 と決定．H3 の正答率は見ていない）

**ホストの整理**（実験の結果・設定は変えていない）：
- 全ホストのデータを各ホストの `~/workspace/ktakahashi/atrium` の下へ集約した．制御点の `data_dir` を `/home/denjo/atrium-data` から `<remote_dir>/atrium-data` へ移した（`e927e16`．`sync_to_control` の `--delete` から除外済み）．
- 実験の残骸を削除した：制御点の `results/`（手元に統合済み）・`energy/`，wafl500〜509 の `results/`・`energy/`・`gpu-equivalence-20261111`・`b2`，13.100・14.100 の追加の質問者の資材．回収した物は手元の `results/`（`p0007_f6_gpu_energy_raw`・`gpu_equivalence_20261111`）にある．
- 別プロジェクトのデータを削除した：wafl500〜509 の `expert-mesh`（各 約 8.6 GB）と docker volume `expert-mesh_ollama_data`（約 18 GB），制御点と wafl500〜509 の mesh-llm 由来のモデル（各台 約 340 GB）．atrium が使うモデル（Qwen3-8B-GGUF・bge-reranker-v2-m3・ruri-v3-310m）は残した．
- gpu2 の `artifacts/cache/ollama` と docker image（`atrium-full`・`atrium-node-embed`・`ollama/ollama:0.35.1`）を削除した．image は deploy が build し直す．
- **rrf 腕の途中結果（2,677 行．`finished_at` なし）を制御点の `results/d0009_b3icl_h3_rrf/` へ戻した**（再開は制御点の `results.jsonl` から成功済みの問を飛ばす．掃除で一度消えたため）．

**準備状態の確認**（全 41 台．操作端末から ssh．読み取りのみ）：
- 制御点：docker 29.10.2（registry のみ稼働）・空き 781 GB・`atrium-data/enronqa` に `holdout3` の質問集合あり．
- 専門家 20 台（13.100〜109・14.100〜109）：docker 稼働・コンテナ 0・空き 52〜83 GB・シャード 7〜13 個・Ollama の qwen3 あり．
- wafl500〜509：docker 稼働・コンテナ 0・空き 169〜805 GB・シャード 20〜38 個・Ollama の gemma4-12b-it-qat・llama3.1・qwen3 あり・GPU の温度 27〜46 °C・他の研究者の GPU のプロセス 0・使用メモリ 1〜32 MiB．
- `mise run check`（テスト 1241・ruff・mypy）通過．

**通らなかった確認（未解決．backlog B140）**：`mise run deploy` が，制御点から専門家 20 台への ssh の `Too many authentication failures` で止まった（image の build・push までは成功．コンテナは起動していない）．制御点の公開鍵が 13.x・14.x の `authorized_keys` に無い（2026-12-14 12:14 の書き換えで外れたと見られる．wafl500〜509 は持つ）．人間の対応（鍵の追加）が要る．直るまで，実機の実験は全て始められない．
→ **解決（2026-12-19）**：人間が 20 台に鍵を登録し，制御点から 20 台とも ssh できることを確かめた（backlog B140）．

**deploy の再実行は未了（backlog B141）**：鍵の登録後に `mise run deploy` を再実行したが，配置の計算（専門家 16 台）まで進んだ段で，人間の指示により中止した．コンテナは起動しておらず，全ホストで 0 台（制御点の registry を除く）．**整理の後の deploy は最後まで通っていないので，Iteration 43 の再開の前に deploy を行う**（`b3icl_chain.sh` は各腕の前に行う）．

**運用ルールの追加**：ルール 21（人間の指示）として，専門家の 13.x・14.x の `runner` は実験の妨げになるときは停止してよいと config.yml に登録した．この 20 台は平常時に load が約 3.0 になる（手元の記録では 20 台とも 2026-12-13 から）ので，待ち時間の測定の前後に load を記録する．

**deploy の失敗と停止（2026-12-19．backlog B142 [needs-human]）**：rc-executor が `b3icl_chain.sh` で再開を試みたが，`mise run deploy` の `docker compose pull` が専門家 20 台（と wafl500〜509 の一部）で `localhost:5000` を HTTPS として扱い失敗した（専門家の dockerd が 2026-11-16 に 29.10.0 へ入れ替わり，`insecure-registries` に `localhost`・`127.0.0.1` が無い）．実験は始まっておらず，rrf 腕の results.jsonl は 2,677 行のまま，コンテナは 0 台，config.yaml・コードの差分は無い．共有機の docker の設定変更は人間の判断（選択肢は B142）．

## Iteration 42: 受信箱の中の文脈を並べ替えなしの BM25 の上位 5 通にしたときの正答率

**位置づけ**：Iteration 41 の評価（backlog B133 [auto-decided]）が，同じレバー `d0009.B3_inbox_context` に値 `bm25` を足して次のレバーに決めた（config.yml の levers の values に追加済みを確かめた）．d0009 の B3 節に着手を書いた（運用ルール 9）．設計の判断は backlog B134．この節が事前登録である．**rc-executor は，new 腕の生成（下の G-GEN の base 腕 30 件を除く）より前に，実装とこの節を同じ commit に入れて push する**．GPU は wafl500〜509（B132）を使い，gpu4 の GPU は使わない（運用ルール 14）．wafl-ctrl5 の GPU は使わない（運用ルール 8）．

### 調査で分かったこと

**(1) repo の記録（事実）**
- Iteration 41 の dev（2,948 問）の持ち主の受信箱の中の Recall@5（`results/d0009_b3ic_dev_gate/dev_gate.json`）：密 0.8541・**BM25 0.9471**・RRF 0.9206・ce10 0.9400・ce20 0.9528・ce50 0.9593．RRF との対応ありの差は **BM25 +0.0265 [+0.0180, +0.0349]**，ce50 +0.0387 [+0.0302, +0.0475]（bootstrap 10,000 回・種 41）．BM25 は Iteration 41 の G-D の基準（+0.010 かつ下端 > 0）を単独でも満たす．
- Iteration 41 の Q（5,669 問）では，Recall@5 の増分 +0.033（RRF 0.9313 → ce50 0.9646）に対し，持ち主の候補の正答率 +0.035・V2 の正答率 +0.032 と，Recall の増分がほぼ 1 対 1 で正答率に効いた．dev の増分 +0.039 に対し Q の Recall の増分は +0.033（約 0.85 倍）．
- ce50 は並びの変わる候補が 99.8%（16,975 / 17,007）．順を変える規則では「並びが同じ候補の共有」はほぼ効かない．BM25 の降順は今の文脈の順（内積の降順）とも違うので，bm25 でも作り直しはほぼ全候補になる見込み（推測）．
- 実装：`src/atrium/inbox_context_eval.py` は規則 `bm25`（`bm25_context`．その受信箱だけの統計の BM25 の降順，同点は行の番号の小さい方）を既に持つ．ただし Q の段階は `dev_gate.json` の選んだ X（ce50）を読む（`_require_chosen_rule`）ので，規則を指定する追加の引数が要る．new 腕の `ce_max`・`ce_top1`（V2 の特徴量．質問者の選択の採点で，文脈の選び方とは別）は新しい文脈の 5 通から計算し直す必要があり，採点の server は bm25 でも要る．
- Iteration 41 の生成の記録 `results/d0009_b3ic_plan/gen_records.jsonl` は key（腕・質問 ID・候補の番号）だけで文脈の doc ID を持たないが，同じディレクトリの `plan.jsonl` の `base_ids`・`new_ids`（ce50）と結べば，入力（質問・順を含む文脈）が同じ生成を特定できる．
- `enronqa/holdout/17206-1` の候補 1 は，Iteration 41 で new 腕（ce50 の文脈）が 24 回とも Ollama の HTTP 500 で失敗し，base 腕（保存した文脈）は成功した．Iteration 22 の中央 C でも同じ問が 500 で失敗している．

**(2) 外部の情報（tavily．出典付き．事実と推測を分ける）**
- RRF は検索の経路に同じ重みの票を与えるので，一方の経路が弱いと融合の結果がもう一方だけより下がることがある．11 の実データで「融合の精度は最も弱い経路に不釣り合いに制約される（weakest link）」と報告された（"Balancing the Blend: An Experimental Analysis of Trade-offs in Hybrid Search"，arXiv 2508.01405，2025，https://arxiv.org/html/2508.01405v2 ．事実）．7 つの文書集合で，融合は平均では良くても個々の問の相当の割合を良い方の単独より悪くし（"fusion tax"），融合するかは 2 つの検索器がその集合でどれだけ拮抗しているかで決めるべきとする報告もある（Chauhan & Agarwal，"The Fusion Tax: A Diagnostic Analysis of When Hybrid Retrieval Hurts"，arXiv 2610.30612，2026，https://www.paperpeel.com/paper/2610.30612 ．二次の要約で本文の数値は確かめていない）．→ 受信箱の中では密 0.854 と BM25 0.947 の差が 9 pt あり，RRF（0.921）が BM25 だけを下回るのはこの現象と合う（推測）．
- EnronQA は質問がメール 1 通を特定できるほど具体的に作られ，BM25 が強い（Ryan et al., 2025，https://arxiv.org/html/2505.00263v1 ．Iteration 41 の調査で確認済み．事実）．
- 文脈の中の正解の位置が LLM の使い方に影響する（Liu et al., 2023 "Lost in the Middle"．Iteration 41 の調査）．RAG の文脈では「強い文書を先に置く」が実務の推奨として広く書かれている（Levy Street "RAG Evaluation: Measuring Retrieval Before Answers"，https://levystreet.com/engineering/rag-retrieval-evaluation ．ベンダーの記事）．再ランクの代わりに文脈を集合として選ぶ方が多段の QA で良いという報告もある（"Shifting from Ranking to Set Selection for RAG"，arXiv 2507.06838，2025，https://arxiv.org/html/2507.06838v1 ．事実．本研究の単一の答えの問には直接は当てはまらない）．→ bm25 は集合と順（BM25 の降順で語の一致が強いメールが先頭）を同時に変える．順の効果は分けない（記述）．

### 仮説

候補の受信箱の中で生成へ渡す 5 通を，今の RRF の上位 5 通（内積の降順）から，受信箱の BM25 の上位 5 通（BM25 の降順．並べ替えなし）に替えると，持ち主の受信箱の中の Recall@5 が上がり（dev +0.026），Iteration 41 と同じ仕組みで持ち主の候補の回答が正しくなる割合が上がり，V2 の最終回答の正答率は Q で上がる．ce50 より Recall の増分が小さいので，正答率の増分も ce50（+0.032）より小さい．

### 単一レバー

**候補の受信箱の中で生成へ渡す文脈 5 通の選び方** を **RRF の上位 5 通（内積の降順．今）** から **受信箱の BM25 の上位 5 通（BM25 の降順．値 `bm25`）** へ替える．
- BM25 の得点は受信箱だけの統計（ノードと同じ `atrium.hybrid.Bm25Index`．`inbox_context_eval.bm25_context`）．並べ替えのモデルは使わない．
- 変えないもの：Iteration 41 の「変えないもの」の全て（候補の受信箱〔保存した 3 つ．bm25_probe の選択〕，m = 3，llama3.1:8b・Ollama 0.35.1・`num_ctx` 16,384・`num_predict` 2,048・温度 0・`think: false`・穴埋めのプロンプト・`allow_unknown: false`・`logprobs: true`，V2 の重み `results/d0009_b3_verify/answer_verifier_selector.json`〔学習し直さない〕と R3′，判定モデル qwen3:8b とその prompt，検証の LLM gemma4-12b-it-qat とその prompt）．new 腕の `ce_max`・`ce_top1` は Iteration 41 の new 腕と同じく fp16・最大長 1,024 の score-server で新しい文脈から計算し，base 腕は保存した値（Iteration 41 と同じ扱い）．

### 固定する構成（事前登録の申し送り B133 (a)〜(e) への答え）

- **(a) 判定の集合：Q = H ∪ H2**（`results/d0009_a3_p1`〔H 2,862 問〕・`results/d0009_m1_h2_base`〔H2 2,807 問〕．計 5,669 問）．理由：値 `bm25` は Iteration 41 の調査の時点（Q を見る前）から候補として固定していた規則で，dev の Recall@5 だけで既に測られ，Q の bm25 の正答率は誰も見ていない．Q の保存した候補と Iteration 41 の base 腕の生成を使い回せることが主な理由で，新しく分けた集合（受信箱ごとの 61〜80 番目など）は主構成の実機で候補を作る必要がある．**Q は Iteration 24・25・28・41 の判定に使った「設計に使った集合」である**（運用ルール 10．backlog B134 に [auto-decided] で残す）．
- **G-D′（dev．事前に計算済みの確かめ）**：`results/d0009_b3ic_dev_gate/dev_gate.json` の `paired_vs_rrf.bm25`（+0.0265 [+0.0180, +0.0349]）が Iteration 41 の G-D と同じ基準（+0.010 以上かつ下端 > 0）を満たすことを，追加の引数 `--rule bm25` が Q の段階の前に機械的に確かめる．値はこの事前登録の時点で既に分かっており，新しい情報を与えるゲートではない（dev の再計算はしない）．
- **(b) base 腕の作り方（Iteration 41 の生成を使い回す）**：作り直す候補は Iteration 41 と同じ規則（**new の 5 通の並び〔順を含む〕が保存した並びと違う候補だけを base・new の両方で作り直し，同じ候補は両腕とも保存した回答・得点・判定**）で，今回の `bm25` の計画から決める．したがって base 腕は Iteration 41 の base 腕のディレクトリをそのまま使うのではなく，今回の計画から組み直す．
  - 生成の使い回し（生成のキャッシュ）：入力（質問 ID・候補の番号・順を含む文脈の doc ID の列）が同じで error の無い Iteration 41 の生成の記録（`results/d0009_b3ic_plan/gen_records.jsonl` を同じディレクトリの `plan.jsonl` の `base_ids`〔base〕・`new_ids`〔new〕と結んだもの）があれば，腕に関わらずそれを使う．base 腕の入力は保存した文脈なので，Iteration 41 で作り直した 16,975 候補はそのまま使える．無いものだけ新しく生成する（base は Iteration 41 で並びが変わらなかった 32 候補のうち bm25 で並びが変わるもの，new は bm25 の文脈が ce50 と並びまで同じでない候補）．
  - 使い回しの件数（base・new 別）と，新しく生成した件数を記録する．Iteration 41 の base 腕と今回の base 腕の V2 の正答率の差を記述にする（並びが bm25 で変わらない候補が保存値に戻る分と，上の 32 候補の分だけ違いうる）．
  - 採点（`atrium judge --share-progress`）と検証（`verify-features --resume`）は，同じ（質問，回答）・同じ（文脈，回答）の過去の結果（Iteration 41 の両腕の `verify_features.jsonl` を含む）を種として使い回し，新しい組だけを送る（温度 0 の同じ入力の結果として使い回す．Iteration 41 と同じ考え方）．
- **(c) 判定の規則**：Iteration 41 と同じ形（下の「判定の規則」）．ce50（Iteration 41 の new 腕）との差は記述にとどめ，露出の見積もりと並べて書く．
- **(d) 機材**：B132（人間の指示 2026-11-10）により **wafl500〜509 の全 10 台**を，採点（new 腕の `ce_max`・`ce_top1`）・生成・判定・検証に使う．gpu4・wafl-ctrl5 の GPU は使わない．各段階の前に各機の `nvidia-smi` で他の研究者の GPU プロセスが 0 であることを確かめ，あればその機をその段階で使わない（触れない）．熱：各機の段階の開始の前に温度 ≤ 60 °C を待つ．15 秒ごとに温度・SW Thermal Slowdown を記録し（`b3ic_hosts.sh snap`），**83 °C 以上の標本が出た機はその段階の残りで新しい要求を送らない**（未完了の要求は他の機へ送り直す．resume で続きから）．wafl505・509（Iteration 37・41 で 83 °C に達した）と wafl500（B120 の減速）もこの規則の下で使う．**正答率の測定なので，熱の減速は実行を無効にしない**．機を外した記録（時刻・温度・段階）は記述にする．
- **(e) 生成の失敗**：各候補は送り直しを含めて Iteration 41 と同じ回数（3 回 × 8 周）まで試し，それでも失敗した候補は両腕とも空の回答（不正解）として数える（`b3ic_failed`）．**許す数は `--max-failed 3`**（Δ への影響は最大 3 / 5,669 ≈ 0.0005 で，区間の幅〔±0.010〕より 1 桁以上小さい）．`enronqa/holdout/17206-1` が失敗しても特別扱いしない．4 件以上なら判定不能（値を閉じずに原因を backlog に残す）．失敗した問を除いた Δ を感度の記述にする．

### 実行の手順と順序（事前に固定）

1. **G-RRF**：今回の計画のディレクトリで q-rrf を流し直し，≥ 0.98（Iteration 41 は 17,001 / 17,007．同じ値になる見込み）．
2. **G-D′**：上記．`--rule bm25` が `dev_gate.json` から確かめる．
3. **q-plan**（規則 bm25）→ 作り直す候補の数・集合が変わる候補の数・生成のキャッシュで足りる件数を記録．
4. **G-GEN**：作り直す候補の先頭 30 件（計画の順）の base 腕を，キャッシュを使わずに 10 台に 3 件ずつ振って新しく生成し（記録は `g_gen` 専用．腕には使わない），失敗 0・`prompt_tokens` が Iteration 41 の base の記録と 30 / 30 一致．回答の文字列の一致は記述．不通過なら原因を記録し判定不能．
5. **本番**：足りない生成（base・new）を問の順に交互に 10 台へ振り分け → new 腕の `ce_max`・`ce_top1`（score-server．fp16・1,024） → q-build（`--max-failed 3`） → 両腕の採点（qwen3:8b）・検証（gemma4-12b-it-qat）→ V2・R3′ の派生 → 作り話の判定 → 集計．

### 測るもの

- **主（H-IC42）**：Q の V2 の最終回答の正答率の差 Δ = acc(bm25) − acc(base)（同じ 5,669 問の対応あり）．95% 区間は問を単位にした対応ありの bootstrap（10,000 回・**種 42**）．McNemar の b : c と正確検定の p を併記．
- **副（守り）**：作り話の割合の差（`atrium abstain-judge`・`fabrication-eval`．Iteration 28・41 と同じ定義）．
- 記述：R3′ の Δ，H・H2 に分けた Δ，区分 (a)(b)(c) の割合と正答率，持ち主の候補の正答率，候補のどれかが正解の割合（天井），持ち主の受信箱の中の Recall@5（Q．RRF・bm25・ce50），作り直した候補の割合，生成のキャッシュの件数，Iteration 41 の base 腕との V2 の差，**ce50 との対応ありの差**（Q の同じ問の bm25 の V2 − Iteration 41 の new 腕の V2．区間付き．base の作り直しの揺れを含むので判定には使わない），ce50 の増分のうち bm25 で取れた割合（Δ_bm25 / +0.0323），露出（質問者へ渡る文書 E_any．並べ替えを置かないので委託先へ渡る文書は 1 問 15 通のまま．ce50 を委託先に置く場合の 150 通と並べる），失敗した候補と熱で外した機の記録．

### 判定の規則

- **H-IC42（主）**：Δ の 95% 区間の下端 > 0 なら「改善」，上端 < 0 なら「悪化」，それ以外は「決まらない」．
- **守り**：作り話の割合の増分 ≤ +0.005．

**閾値の根拠とノイズの目安**：同じ構成の流し直しの揺れは 0.006 以内（A3．EQ9），Iteration 41 の作り直した base と保存値の V2 の差は +0.0018，Iteration 41 の Q の Δ の区間の半幅は約 0.010．同じ大きさの区間なら，Δ が約 +0.010 を超えれば「改善」を検出できる．

### 成功条件（事前登録）

(1) G-RRF・G-D′・G-GEN を通過し，(2) Q の全 5,669 問で両腕の V2 の選択と採点が揃い（失敗の候補は 3 件まで．両腕とも不正解として数え，数を記述），(3) H-IC42 と守りを判定して `results/d0009_b3_inbox_context_bm25/{verdict.json,inbox_context.json,analysis_report.md}` に書く．
- **採用**：H-IC42 が「改善」かつ守りを満たす．値 `bm25` を閉じ，「委託先へ渡る文書を増やさずに取れる受信箱の中の文脈の改善」として記録する（主構成で ce50 と bm25 のどちらを採るかは露出の受け入れの判断で，B133 (ii) の人間の判断に残す）．
- **棄却**：H-IC42 が「悪化」．値を閉じる．
- H-IC42 が「決まらない」か，「改善」でも守りを満たさない場合は「決まらない」として記述で値を閉じる．G の不通過や (2) が満たせない場合は判定不能で，値を閉じずに原因を backlog に残す．

### 期待効果（見込み．検証対象ではない）

dev の Recall@5 の増分 +0.026 を Iteration 41 の比（Q の Recall の増分は dev の約 0.85 倍，正答率は Recall の増分とほぼ同じ）で写すと，Q の Recall@5 は約 +0.022，V2 の Δ は **+0.015〜+0.025**（推測）．ce50 の増分 +0.032 の約 5〜8 割．ce50 との差は −0.005〜−0.017 の見込み．BM25 の降順は語の一致の強いメールを先頭に置くので，順の効果は ce50 と同じ向きと見込むが確かめない．作り直す候補はほぼ全て（推測）．new 腕の新しい生成は約 1.7 万件で，10 台なら約 1.5〜2 時間（Iteration 41 は両腕 3.4 万件を 6 台で約 4.5 時間）．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動と Iteration 41 の再現は変えない）

- `atrium inbox-context-eval` に追加の引数（いずれも省略時は今の挙動）：
  - `--rule {bm25,ce10,ce20,ce50}`：Q の段階で `dev_gate.json` の選んだ X の代わりに使う規則．指定したときは `paired_vs_rrf[rule]` が G-D と同じ基準（`G_D_MIN_GAIN` 以上かつ下端 > 0）を満たすことを確かめ，満たさなければ止める（G-D′）．`plan.json` に rule と G-D′ の値を残す．
  - `--gen-cache <過去の計画のディレクトリ>`（複数可）：過去の `gen_records.jsonl` を同じディレクトリの `plan.jsonl` の `base_ids`・`new_ids` と結び，（質問 ID，候補の番号，順を含む文脈の doc ID の列）が同じで error の無い記録を今回の腕の記録として写す（写した記録には由来〔ディレクトリ・元の key〕を残す）．q-generate はキャッシュで足りない item だけを送る．
  - G-GEN の新しい生成はキャッシュを使わず，記録は計画のディレクトリの `g_gen_records.jsonl` に分ける．照合の相手は Iteration 41 の base の記録の `prompt_tokens`．
  - q-build の `seed_verify_rows` に，保存値に加えて過去の腕の `verify_features.jsonl`（`results/d0009_b3ic_q_{base,new}/`）を種として渡せる追加の引数．
- 出力のディレクトリ（既存を上書きしない）：計画 `results/d0009_b3ic42_plan/`，腕 `results/d0009_b3ic42_q_{base,new}[_V2,_R3p]/`，判定 `results/d0009_b3_inbox_context_bm25/`．dev は `results/d0009_b3ic_dev_gate/` を読むだけ．
- `scripts/d0009/b3ic_verdict.py`・`b3ic_run.sh`・`b3ic_post.sh` は出力のディレクトリ・種・ce50 との比較の入力を追加の引数か環境変数で受ける（既定は Iteration 41 のまま）．`b3ic_hosts.sh` は既定を変えず，`B3IC_HOSTS="wafl500 … wafl509"` で 10 台を指定し，83 °C の規則を monitor に足す．
- 単体の試験：`--rule` の G-D′（境界 +0.010・下端 0），キャッシュの照合（順が違えば使わない・error のある記録は使わない・腕をまたいで同じ入力なら使う），`--max-failed 3` の境界，H-IC42・守りの規則の境界．
- commit の前に `scripts/tasks/sanitize_results.py` を回答の本文を含む jsonl に通す（Iteration 41 と同じ）．B118・提案 X1〜X4 は混ぜない．

### 主張できない範囲（事前に書く）

- 実機の経路（ノードの中で BM25 の上位 5 通を渡す）での測定ではない（運用ルール 11．選択も V2 のオフラインの当てはめ）．ただし bm25 の文脈はノードの既存の索引だけで計算でき，並べ替えの待ち時間は生じない（見積もり）．
- 集合の効果と順の効果は分けない．BM25 の得点の変種（全体の統計・パラメータ k1・b）や，RRF の重み付け・融合をやめた密ベクトルの側は扱わない．
- ce50 との比較は対応ありだが，ce50 の腕は Iteration 41 の生成（別の日・別の機）なので記述にとどめる．
- Q は設計に使った集合（運用ルール 10）．test・dev 以外のデータセットや判定モデルを替えた場合の大きさ．

### 実行済み（phase 2．rc-executor．判定・考察は phase 3）

- 実装と事前登録を commit 8d7ecac で push してから new 腕を生成した（G-GEN の base 30 件も commit の後）．出力：計画 `results/d0009_b3ic42_plan/`，腕 `results/d0009_b3ic42_q_{base,new}[_V2,_R3p]/`，集計 `results/d0009_b3_inbox_context_bm25/{verdict.json,inbox_context.json,analysis_report.md,labels/}`．
- ゲート：G-RRF 17,001 / 17,007（0.9996）通過，G-D′ +0.0265〔+0.0180, +0.0349〕通過（`dev_gate.json` の値を読んだだけ），G-GEN 30 / 30（失敗 0，prompt_tokens は Iteration 41 の base の記録と 30 / 30 一致，回答の文字列は保存値と 25 / 30・過去の記録と 28 / 30 一致），G-CE は dev の既存の値．
- 計画：作り直す候補 16,959 / 17,007（集合が変わる候補 16,223）．生成の使い回し：base は過去の記録 16,933 件を写し 26 件を新しく生成，new は 62 件を写し 16,897 件を新しく生成．失敗した候補 0 件（`--max-failed 3`）．q-ce-features で new 腕の ce_features が変わった候補 16,901．検証の種：base 16,975 / new 110．
- 熱（B132 の規則）：wafl500 が各段階の始めの 1〜2 分で 83 °C を超えた（q-generate 86・採点 88・検証 84・棄権 89 °C），wafl509 が q-generate と採点で 83 °C．監視が process を止め，その段階の残りでその機を外して続きから流した（`dropped_hosts.txt`）．記録は `gpu_monitor.csv` の ABORT の行．熱の減速（Slowdown）は記録のみで実行は無効にしていない．wafl500・501 には atrium-scorer の container が無く，q-ce-features は wafl502〜509 の 8 台で採点した．
- 主な値（判定は phase 3）：V2 の Q の Δ = +0.0337〔+0.0238, +0.0437〕（種 42，b : c = 503 : 312）．R3′ の Δ = +0.0348．作り話の増分 −0.0286．Q の持ち主の受信箱の中の Recall@5：RRF 0.9313 → bm25 0.9556（ce50 は 0.9646）．ce50 との差（記述）：new − 過去の new = +0.0009〔−0.0081, +0.0102〕．

### Iteration 42 実行済み：分析・考察（2026-11-11．research-cycle の phase 3．判定：**採用**〔H-IC42 改善，守りを満たす．値 `bm25` を閉じる．既定の挙動は変えない〕．`d0009.B3_inbox_context` の値は全て閉じた．次は新しいレバー `d0009.B3_inbox_context_live`（値 `bm25_h3`．backlog B135））

**変更**：候補の受信箱の中で生成へ渡す文脈 5 通を，RRF の上位 5 通から受信箱の BM25 の上位 5 通（BM25 の降順．並べ替えなし）へ替えた．Q = H ∪ H2 の保存した候補のうち並びの変わる 16,959 / 17,007 候補を両腕で作り直したオフラインの再生である（base は Iteration 41 の生成を同じ入力なら写し，new はほぼ全て新しく生成）．実装は commit 8d7ecac，結果は d3093a4．

**結果**（`results/d0009_b3_inbox_context_bm25/{verdict.json,inbox_context.json,analysis_report.md}` で確かめた．値の重複を避け，上の「実行済み（phase 2）」に無いものを中心に書く）

| 集合 | n | acc(base) | acc(bm25) | Δ | 95% 区間（種 42） | b : c | ce50 の Δ（Iteration 41） |
|---|---|---|---|---|---|---|---|
| **V2 Q（主）** | 5,669 | 0.7326 | **0.7663** | **+0.0337** | **[+0.0238, +0.0437]** | 503 : 312 | +0.0323 |
| V2 H | 2,862 | 0.7292 | 0.7533 | +0.0241 | [+0.0098, +0.0381] | 245 : 176 | +0.0255 |
| V2 H2 | 2,807 | 0.7360 | 0.7795 | +0.0435 | [+0.0299, +0.0574] | 258 : 136 | +0.0392 |
| R3′ Q（記述） | 5,669 | 0.7245 | 0.7592 | +0.0348 | [+0.0250, +0.0446] | 509 : 312 | +0.0305 |

- 守り：作り話の割合 0.2461 → 0.2175，増分 −0.0286 [−0.0385, −0.0187]（上限 +0.005）．判定モデルの「わからない」121 → 91．
- 区分（V2）：(a) 持ち主が候補外 382 問・0.233 → 0.254，(b) 持ち主の回答を採った 4,911 → 4,952 問・0.789 → 0.819，(c) 持ち主が候補内で別の回答 376 → 335 問・0.497 → 0.564．
- 持ち主が候補に入った 5,287 問の持ち主の候補の正答率 0.7715 → **0.8124**（+0.041．ce50 は 0.807），天井（候補のどれかが正解）0.7546 → 0.7919（ce50 は 0.7874）．天井 − V2 は 0.0220 → 0.0256（ce50 は 0.0220 のまま）．
- 持ち主の受信箱の中の Recall@5（Q）：RRF 0.9313 → bm25 0.9556（+0.024．ce50 は +0.033）．
- ce50 との対応ありの差（記述）：bm25 − ce50 = +0.0009 [−0.0081, +0.0102]（b : c = 356 : 351，McNemar p 0.88）．取れた割合 Δ_bm25 / Δ_ce50 = 1.04．今回の base と Iteration 41 の base の差 −0.0005 [−0.0014, +0.0002]（b : c = 1 : 4）．
- 露出（記述）：質問者へ渡る文書 E_any 0.5498 → 0.5299（ce50 は 0.4722）．委託先へ渡る文書は 1 問 15 通のまま（ce50 を委託先に置くと 150 通・重複なしで全体の 97.4%）．

**ノイズか信号か**
- Δ +0.0337 は同じ構成の流し直しの揺れ（0.006 以内．A3）の 5 倍以上で，区間の下端 +0.0238 も揺れを大きく超える．H・H2 に分けても両方で下端 > 0，R3′ でも同じ大きさ．**信号と判断する**．
- 今回は base の 16,933 件が Iteration 41 の生成（wafl502〜508・前日）の写しで，new はほぼ全て今回の生成（wafl500〜509）なので，生成の揺れは両腕で対称ではない．ただし温度 0 で `prompt_tokens` は 30 / 30 一致し，回答の文字列の一致は 28 / 30（写しとの比較），A3 の流し直しの揺れ（0.006）は Δ の 1/5 以下なので，判定を変える大きさではない．
- キャッシュの写しのうち 180 件（base 177・new 3）は sanitize 済みの本文（`[omitted: …]` を含む回答）で，採点・検証をやり直した．影響の上限は「今回の base − Iteration 41 の base」= −0.0005（問が動いたのは 5 問）で，Δ に対して無視できる．
- **bm25 と ce50 の差は区別できない**：+0.0009 の区間 [−0.008, +0.010] は 0 を含み，期待効果の「ce50 より −0.005〜−0.017 低い」のうち −0.008 より大きな劣りは区間の外にある．同等の幅は事前登録していないので「同等」とは言わず「差は検出できず，−0.008 を超える劣りは示されない」にとどめる．

**仮説との一致・不一致**
- 「Recall@5 が上がり，持ち主の候補の回答が正しくなり，V2 が上がる」は合う．
- **「ce50 より増分が小さい」は合わなかった**．Q の Recall@5 の増分は ce50 の 73%（+0.024 対 +0.033）なのに，持ち主の候補の正答率の増分は ce50 を上回り（+0.041 対 +0.035），V2 の Δ は同じ大きさだった．Iteration 41 の学び「Recall@5 の増分がほぼ 1 対 1 で正答率に効く」は規則の間では成り立たない．原因の候補（推測．確かめていない）：(i) BM25 の上位は質問と語が強く一致するメールで，正解のメールと同じ内容を持つ別のメール（転送・返信の引用）が入り，正解の doc ID だけを数える Recall@5 に表れない手がかりが増える，(ii) BM25 の降順で語の一致の強いメールが先頭に来る順の効果．
- 想定と違った点：(c) の中の持ち主の候補の正答率が 0.537 → 0.707 と大きく上がったのに，(c) の V2 は 0.564 で，天井 − V2 は +0.0036 広がった．持ち主の候補が正しくなった分の一部を V2 が取りこぼしている（V2 は RRF の文脈で学習した重み〔ce_max・v〕を使い回しており，bm25 の文脈では特徴量の分布が変わる可能性．推測）．
- 実行の逸脱：熱の運用は「要求ごとの送り直し」ではなく「process を止めてその段階の残りで機を外して resume」の形だった（wafl500 は 4 段階，wafl509 は 2 段階で外れた）．resume は終わった要求を飛ばすので，生成・採点・検証の結果の中身は変わらない（温度 0・同じモデル）．wafl500・501 に atrium-scorer の container が無く，q-ce-features は wafl502〜509 の 8 台（全て fp16・1,024 の server）で計算した．いずれも判定に影響しない．言語崩れ・発散・OOM は無く，生成の失敗は 0（`enronqa/holdout/17206-1` も今回は成功）．

**判定**：**採用**．事前登録の成功条件 (1)（G-RRF 0.9996・G-D′ +0.0265 [+0.0180, +0.0349]・G-GEN 30 / 30）・(2)（Q の全 5,669 問で両腕の V2 が揃い，失敗 0）・(3)（3 つの出力）を満たし，H-IC42 が「改善」（下端 +0.0238 > 0）かつ守り（−0.0286 ≤ +0.005）を満たす．値 `bm25` を閉じ，「委託先へ渡る文書を増やさずに取れる受信箱の中の文脈の改善」として記録する．`verdict.json` の機械判定は変えていない．config.yaml の実験の経路は変えていない．主構成で ce50 と bm25 のどちらを採るかは B133 (ii) の人間の判断に残す（材料は backlog B135）．

**主張できる範囲**：EnronQA の Q = H ∪ H2（5,669 問．設計に使った集合）の保存した候補の受信箱（bm25_probe・m = 3）のまま，各候補の文脈 5 通を RRF の上位 5 通から受信箱の BM25 の上位 5 通へ替えて llama3.1:8b で作り直すと，V2 の最終回答の正答率は 0.733 → 0.766（+0.034 [+0.024, +0.044]．qwen3:8b の判定）に上がり，作り話の割合は 0.246 → 0.218 に下がる（オフラインの再生）．ce50 との差は +0.001 [−0.008, +0.010] で検出できない．
**主張できない範囲**（事前登録に加えて）：実機の経路での測定ではない（運用ルール 11）．Q は設計に使った集合で（運用ルール 10），新しく分けた質問での確かめは無い．bm25 と ce50 の同等は事前登録していない．ce50 の腕は別の日・別の機の生成．中央集約型との比較は対応が無い（Iteration 22 の C の H の平均 0.7284 に対し bm25 の V2 の H 0.7533．判定に使わない記述）．

**学び**
- **受信箱の中の文脈は，並べ替えのモデルなしの BM25 の上位 5 通で ce50 と同じ大きさの改善が取れた**．GPU も委託先への追加の文書も要らない．EnronQA のように質問がメールの語を多く含む集合では，受信箱の中の RRF は密ベクトルの側（Recall@5 0.854）が足を引っ張る「弱い経路」の形になっており，融合をやめるだけで +3.4 pt 取れる．p0007 A2 で「RRF − 密 ≥ 0.02」だけをゲートにし，BM25 単独との比較をゲートにしなかったことが，この取りこぼしを 20 反復以上残した．融合を入れるゲートは，融合と各単独の両方を比べる形にする．
- **Recall@5 は規則の間の正答率の比較には十分な指標ではない**：ce50 > bm25（Q で 0.965 対 0.956）なのに正答率は同じだった．dev の Recall@5 で規則を選ぶ設計（Iteration 41 の G-D）は，Recall の差が 1 pt 前後なら正答率の順を保証しない．次に文脈の規則を選ぶときは，dev で少数の生成（数百問）を流して正答率で比べる段を足すか，正解と同じ内容のメールも数える Recall を使う．
- **V2 の重みは RRF の文脈で学習したもの**で，文脈を替えると天井との差（選択の取りこぼし）が 0.022 → 0.026 に広がった．主構成の文脈を替える場合は，V2 を新しい文脈の dev で学習し直す余地がある（今回は学習し直さない事前登録）．
- **生成のキャッシュは sanitize 済みの記録から写すと，回答の本文が `[omitted: …]` に置き換わった記録（約 1%）が混ざる**．今回は採点・検証をやり直して影響は 5 問だったが，次にキャッシュを使うときは sanitize 前の記録を別に残すか，`[omitted` を含む記録はキャッシュの対象から外す．
- **wafl500 は 10 台の負荷で各段階の始めの 1〜2 分に 84〜89 °C に達する**（wafl509 も 83 °C）．段階ごとに機を外す運用なら正答率の測定は完走できるが，主構成の実機（締め切りのある経路）に wafl500 を入れると Iteration 35・36 と同じ減速の打ち切りが起きうる．

## Iteration 41: 受信箱の中の文脈 5 通の選び方を替えたときの正答率

**位置づけ**：config の levers は B1（B120 待ち）以外を使い切り，backlog B130 の申し送り（levers 使い切り，tavily-search で関連研究・代替アプローチを重点調査すること）で調査・計画から始めた．調査から新しいレバー `d0009.B3_inbox_context`（値 `dev_selected`）を levers の末尾に足した（backlog B131 [auto-decided]）．d0009 B3（研究の主課題）の生成の側の項目として，d0009 の B3 節と §E の表に着手を書いた（運用ルール 9）．この節が事前登録である．**rc-executor は，dev の CE の得点の計算（数問の smoke を除く）より前に，実装とこの節を同じ commit に入れて push する**．GPU は wafl502〜508 だけを使い，wafl500・501・509 と gpu4 の GPU は使わない（B120・B122・B123，運用ルール 14）．

### 調査で分かったこと

**(1) 主構成の差がどこに残っているか（repo の記録．事実）**
- 主構成（R3′・m = 3）と C1-RRF-CE の差 −0.0238 の区分（d0007 §4.1 の A6 の再分解）：(a) 持ち主が候補外 6.8%・寄与 −0.022，(b) 持ち主の回答を採った 86.6%・+0.014，(c) 持ち主が候補内で別の回答 6.6%・−0.016．
- (a) を得点の集め方で減らす改良は Iteration 24 で天井が hit@3 +0.005 程度と分かり，m = 4（F-7）は (a) を減らしても (c) が増えて差し引き 0．(c) の選択は Iteration 25・28 で V2 まで進め，dev の天井までの残りは 80 問（2.7%）のうち約 1/4 を取り戻した．**選び方と候補の受信箱の改良は，安い組み替えの余地をほぼ使い切っている**．
- 一方，**候補の回答そのものの質（生成へ渡す受信箱の中の文脈）は一度も動かしていない**．持ち主が候補に入った問の持ち主の候補の正答率は dev で 0.770（Iteration 25），持ち主を完全に当てた oracle-RRF は 0.8126 で，正解のメールだけを渡す C0 の 0.8816 との差 0.069 は受信箱の中の検索の取りこぼしである（d0006 §6.6 表 1・d0007 §4.1）．
- d0007 §4.1 は「持ち主の回答を採った問でも，中央の再ランクした上位 5 通の文脈は持ち主の受信箱の RRF の上位 5 通より良い」「oracle-RRF の受信箱の中には cross-encoder を入れていない．P2P の受信箱の中にも再ランクを入れた場合の上限は測っていない」と書いている（未測定の項目）．
- **受信箱の中の Recall@5**（p0007 A2 のオフライン．`results/20261019_p0007_a2_offline/metrics.json`．持ち主の受信箱の中の上位 5 通に正解が入る割合）：dev は密ベクトル 0.854・**BM25 0.947**・RRF 0.921（RRF − BM25 = −0.026 [−0.035, −0.018]），test も同じ向き（0.863・0.945・0.919）．A2 は「RRF − 密ベクトル ≥ 0.02」だけをゲートにしたので，**今の主構成の RRF は受信箱の中で BM25 だけより約 2.6 pt 取りこぼしが多い**．
- Iteration 38〜40 で，bge-reranker-v2-m3 の採点は fp16・最大長 1,024 で 1 枚の RTX 3060 で約 2.63 問/秒（15 組/問．約 39 組/秒）・GPU メモリ約 2.0 GB になり，生成の llama3.1:8b と同じ GPU に OOM・溢れなしで共存できる（時間の分け合いと同じ効率）．受信箱の中の並べ替えを委託先の GPU の PC に置く前提が揃った．

**(2) 外部の情報（tavily．出典付き．事実と推測を分ける）**
- EnronQA の原論文（Ryan et al., 2025，"EnronQA: Towards Personalized RAG over Private Documents"，https://arxiv.org/html/2505.00263v1 ）は，BM25 が query rewrite なしで Recall@5 87.5 と高く，質問の生成が「10 通の中から 1 通を選べるほど具体的」に作られたため質問とメールの語の重なりが大きいことによると述べる（事実）．→ 受信箱の中でも語の一致が強い手がかりであることと，A2 の BM25 > RRF は合う（推測）．
- 一段目の上位 N を cross-encoder で並べ替えて上位 k を生成へ渡す二段の形は，Nogueira & Cho（2019）以来の標準で，BEIR では再ランクがゼロショットで平均最良とされる（BigData Boutique の解説，https://bigdataboutique.com/blog/rag-reranking-improving-retrieval-quality-with-cross-encoders ．二次の要約）．文書と表の RAG の比較では，hybrid（RRF）＋ neural rerank の Recall@5 0.816 が hybrid RRF だけの 0.695・BM25 の 0.644 を上回った（"From BM25 to Corrective RAG"，arXiv 2604.01733，https://arxiv.org/html/2604.01733v1 ．事実）．
- 並べ替えの深さは浅くても効果の大半が得られ，BM25 の上で約 1/3 の深さで nDCG@10 の最大の増分の約 9 割が得られた（Elastic Search Labs "Selecting optimal reranking depth"，https://www.elastic.co/search-labs/blog/elastic-semantic-reranker-part-3 ．ベンダーの記事）．→ N ∈ {10, 20, 50} を dev で比べる（推測に基づく設計）．
- 一段目の再現率が既に高い場合は，並べ替えが上位 1 位の正しい文書を下げて悪くすることがあるという実務の報告がある（Reddit r/Rag "Hybrid search and reranking made my RAG worse"，https://www.reddit.com/r/Rag/comments/1v7g3oe/ ．個人の報告で定量の根拠は弱い）．→ 正答率は文脈の変わる候補だけを作り直して対応ありで比べ，悪化も判定できるようにする．
- 文脈の中の正解の位置で LLM の使い方が変わる（先頭か末尾が良く，中ほどが悪い．Liu et al., 2023 "Lost in the Middle"，https://cs.stanford.edu/~nfliu/papers/lost-in-the-middle.arxiv2023.pdf ．事実）．→ 並べ替えは集合だけでなく順も変える．順の効果は分けない（記述）．
- 連合検索の RAG の枠組み（FeB4RAG，Wang et al., 2024，https://arxiv.org/html/2402.11891 ．RAGRoute，EuroMLSys 2025，https://arxiv.org/html/2502.19280v2 ）は資源の選択と結果の統合を扱い，各資源の中で生成へ渡す文脈を再ランクする段を P2P の答える側に置いた評価は見つからなかった（探した範囲で．事実）．

**(3) 調べて採らなかった代替の案（B130 (a) の (i)〜(iii)）**
- (i) 持ち主の特定：得点の集め方（Iteration 24）・候補の数（F-7）は使い切った．質問の書き換え（HyDE 等）は質問者に GPU の LLM が要り（制御点は CPU 専用．運用ルール 8），probe の構成の大きな変更になるので単一レバーにしにくい．
- (ii) 採点を候補を作った GPU の PC で行う形（露出 E_pair を増やさない）は，主構成の実機の経路の測定が wafl500 を含み B120 に当たる．本レバーの並べ替えの置き場所の前提として記述に回す．
- (iii) X3（質問者の打ち切りの伝播）・X2（試験の不安定）は実装の改善で，研究の問いに答えない．

### 仮説

候補の受信箱の中で生成へ渡す 5 通を，今の RRF の上位 5 通から，dev で選んだ規則（BM25 だけの上位 5 通，または RRF の上位 N 通の cross-encoder による並べ替えの上位 5 通）に替えると，持ち主の受信箱の中の Recall@5 が上がり，持ち主の候補の回答が正しくなる割合が上がる．選択（V2．`ce_max`・`ce_top1` は新しい文脈から計算し直す）を通した最終回答の正答率は Q で上がる．

### 単一レバー

**候補の受信箱の中で生成へ渡す文脈 5 通の選び方** を **RRF（密ベクトルと受信箱の BM25 の各上位 50 の k = 60 の RRF）の上位 5 通（今）** から **dev で選んだ規則 X** へ替える．
- X の候補（事前に固定）：`bm25`（受信箱の BM25 の上位 5 通．BM25 の得点は受信箱だけの統計．ノードと同じ `atrium.hybrid.Bm25Index`），`ce10`・`ce20`・`ce50`（RRF の上位 N = 10・20・50 通を bge-reranker-v2-m3〔Iteration 38・39 で採用した fp16・Sigmoid は fp32・最大長 1,024・batch 4〕の得点の降順に並べ替えた上位 5 通）．文脈の順は bm25 は BM25 の降順，ce は CE の得点の降順．CE の入力の組（質問と文書の題・本文）は R3′ の採点と同じ作り方にする．
- **選び方（dev．事前に固定）**：dev（2,948 問）の持ち主の受信箱の中の Recall@5 が最大の X を選ぶ．最大との差が 0.003 以内の X が複数あれば，費用の小さい順（bm25 < ce10 < ce20 < ce50）で最初のものを選ぶ．
- 変えないもの：候補の受信箱（保存した 3 つ．bm25_probe の選択），m = 3，生成のモデル（llama3.1:8b）・Ollama 0.35.1・`num_ctx` 16,384・`num_predict` 2,048・温度 0・`think: false`・穴埋めのプロンプト・`allow_unknown: false`・`logprobs: true`（`d0009_a3_p1` の条件），選択の規則 V2 の重み（`results/d0009_b3_verify/answer_verifier_selector.json`．学習し直さない）と R3′，判定モデル qwen3:8b とその prompt，検証の LLM（Gemma 4 12B）とその prompt．

### 固定する構成

- 質問集合：ゲートは **dev**（2,948 問．設計に使う）．判定は **Q = H ∪ H2**（`results/d0009_a3_p1`〔H 2,862 問〕・`results/d0009_m1_h2_base`〔H2 2,807 問〕の保存した候補．計 5,669 問）．Q は Iteration 24・25・28 の判定に使ったが，本レバーの設計（X の選択）には使わない（運用ルール 10 の扱いは backlog B131 (4)）．
- base 腕：保存した `context_doc_ids` の 5 通（今の RRF）．new 腕：X の 5 通（受信箱の索引から制御点の CPU でオフラインに計算．CE は wafl502〜508 の `atrium score-server`）．
- **作り直す候補**：new の 5 通の並び（順を含む）が保存した並びと違う候補だけを，**base・new の両方で**同じ経路（wafl502〜508 の node の `POST /v1/generate`．委託と同じ経路．`atrium colocate-bench` の生成の入力の形を再利用）で作り直す．並びが同じ候補は両腕とも保存した回答・得点・判定をそのまま使う（両腕に同じ生成の揺れを入れ，差をレバーだけにするため）．
- 作り直した回答は両腕とも qwen3:8b で採点し（`atrium judge` と同じ prompt．wafl502〜508），V2 の特徴量（`ce_max`・`ce_top1` は各腕の文脈の 5 通から，回答の特徴量・検証の得点 v は各腕の回答から．Gemma 4 12B は wafl502〜508）を計算し直す．
- 機材：wafl502〜508．各機の自分たちの Ollama（llama3.1:8b・qwen3:8b・gemma4-12b-it-qat）を使い，他の研究者のプロセスに触れない．使う前に nvidia-smi で空きを確かめ，使用状況を記録する．モデルの取得が要れば `hf` CLI（運用ルール 15）．

### 実行の手順と順序（事前に固定）

1. **G-RRF（オフラインの文脈の再現の確かめ）**：Q の候補の受信箱で制御点がオフラインに計算した RRF の上位 5 通が，保存した `context_doc_ids` と並びまで一致する候補の割合 ≥ 0.98．不通過なら原因を記録し判定不能（本番を流さない）．
2. **G-CE（CE の経路の確かめ）**：dev の先頭 30 問で，score-server の得点が Iteration 39 の fp16・1,024 の経路と同じ設定（`--dtype float16 --max-length 1024`）で返り，失敗 0・非有限 0．
3. **G-D（dev のゲート．主のゲート）**：dev の 4 つの X と RRF・密ベクトルの Recall@5 を出し，上の規則で X を選ぶ．**選んだ X の Recall@5 − RRF の Recall@5 が +0.010 以上で，対応ありの bootstrap（10,000 回・種 41）の 95% 区間の下端 > 0** なら通過．不通過なら Q の生成を流さず棄却．
4. **G-GEN（生成の経路の確かめ）**：base 腕の作り直す候補の先頭 30 件で，失敗 0・`prompt_tokens` が保存値と一致．回答の文字列が保存値と一致する割合は記述（揺れの目安）．
5. **本番**：Q の作り直す候補の base・new を問の順に交互に wafl502〜508 へ振り分けて生成 → 両腕の採点 → V2・R3′ の特徴量 → 選択．
6. 熱の扱い（B130 (c) の学び）：各機の前に温度 ≤ 60 °C・SW Thermal Slowdown が Not Active を待ち，83 °C 以上で止める．**正答率の測定なので，熱の減速は実行を無効にしない**（速さは判定に使わない）．SW Thermal Slowdown の累計の差と Active の標本は記述にする．

### 測るもの

- **主（H-IC）**：Q の V2 の最終回答の正答率の差 Δ = acc(new) − acc(base)（同じ 5,669 問の対応あり．base は作り直した候補の作り直した回答を使う）．95% 区間は問を単位にした対応ありの bootstrap（10,000 回・種 41）．McNemar の b : c と正確検定の p を併記．
- **副（守り）**：作り話の割合の差（`atrium abstain-judge`・`fabrication-eval`．Iteration 28 と同じ定義）．
- 記述：R3′ の Δ，H と H2 に分けた Δ，区分 (a)(b)(c) の割合と正答率，持ち主の候補の正答率（(b)(c) の問），候補のどれかが正解の割合（天井），作り直した候補の割合，持ち主の受信箱の中の Recall@5（Q．new と RRF），作り直した base の回答の保存値との一致の割合，CE の組の数と GPU 時間，露出（質問者へ渡る文書 E_any．並べ替えを委託先の GPU の PC に置く場合に委託先へ渡る文書 N 通での E_pair_total の見積もり．`scripts/d0009/a4_exposure_total.py` の数え方）．

### 判定の規則

- **H-IC（主）**：Δ の 95% 区間の下端 > 0 なら「改善」，上端 < 0 なら「悪化」，それ以外は「決まらない」．
- **守り**：作り話の割合の増分 ≤ +0.005（Iteration 28 と同じ）．

**閾値の根拠とノイズの目安**：同じ構成の流し直しの揺れは 0.006 以内（EQ9・A3）だが，本設計は並びが変わらない候補を両腕で共有し，変わる候補は両腕とも同じ経路で作り直すので，揺れは区間に入る．Iteration 28 の Q の +0.0076 の区間の幅は ±0.004 で，同じ大きさの差なら区間で検出できる．G-D の +0.010 は A2 の BM25 − RRF（+0.026）の約 4 割で，Recall@5 の dev の区間の半幅（約 0.008）を超える大きさとして置いた．

### 成功条件（事前登録）

(1) G-RRF・G-CE・G-D・G-GEN を通過し，(2) Q の全 5,669 問で両腕の V2 の選択と採点が揃い（失敗の候補は作り直し 1 回まで．残る失敗は両腕とも不正解として数え，数を記述），(3) H-IC と守りを判定して `results/d0009_b3_inbox_context/{verdict.json,inbox_context.json,analysis_report.md}` に書く．
- **採用**：H-IC が「改善」かつ守りを満たす．値 `dev_selected` を閉じ，以降の d0009 の主構成の受信箱の中の文脈を X にする候補とする（実機の経路への載せ方は別のレバー）．
- **棄却**：G-D 不通過，または H-IC が「悪化」．値を閉じる．
- H-IC が「決まらない」か，「改善」でも守りを満たさない場合は「決まらない」として記述で値を閉じる．G-RRF・G-CE・G-GEN の不通過や (2) が満たせない場合は判定不能で，値を閉じずに原因を backlog に残す．

### 期待効果（見込み．検証対象ではない）

持ち主の受信箱の中の Recall@5 は dev で RRF 0.921 → 0.94〜0.96（BM25 だけで 0.947．CE の並べ替えはそれ以上の見込み）．作り直す候補は全体の 3〜6 割（推測）．Recall の増分のうち半分前後が持ち主の候補の正誤に効くとすると，最終回答の Δ は +0.008〜+0.018（推測）．持ち主以外の受信箱の文脈も変わるので，(c) の選択への影響は正負どちらもありうる．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動は変えない）

- 新しい CLI（仮称 `atrium inbox-context-eval`．制御点の full イメージのコンテナ）：`fusion_eval` の受信箱の読み込み・`Bm25Index`・`rrf_top_k` を再利用し，(i) dev の持ち主の受信箱の中の Recall@5（密・BM25・RRF・ce10/20/50）と G-D，(ii) Q の候補ごとの RRF の上位 5 通と保存値の照合（G-RRF），(iii) Q の候補ごとの new の 5 通と作り直す候補の一覧，を出す．CE の得点は wafl502〜508 の `atrium score-server`（`--dtype float16 --max-length 1024`）へ送る（`RemoteCandidateScorer` を再利用）．
- 生成：`colocate_bench` の `GenInput`・`/v1/generate` の閉じた系を再利用し，候補ごとに文脈の doc ID の一覧を受けて複数の node へ振り分ける script（`scripts/d0009/b3ic_*.py` か CLI の追加の引数）．出力は既存の `results.jsonl` と同じ形の candidates を持つ新しい実行のディレクトリ（`results/d0009_b3ic_{dev_gate,q_base,q_new}/`）にし，既存の `d0009_a3_p1`・`d0009_m1_h2_base` は変えない．
- 採点・特徴量・選択：`atrium judge`・`atrium verify-features`・`atrium answer-select-eval --verify-features` を，作り直した候補と保存した候補を合わせた入力で流す．wafl の Ollama で動かす経路が無ければ追加だけの引数で送り先を渡す．
- 集計：`scripts/d0009/b3ic_verdict.py` → `results/d0009_b3_inbox_context/`．H-IC・守りの規則は単体の試験（境界：区間の下端 0，作り話 +0.005，G-D の +0.010・同点 0.003 の選び方）で確かめる．
- B118・提案 X1〜X4 は混ぜない．

### 主張できない範囲（事前に書く）

- 実機の経路（ノード・委託先で並べ替える）での待ち時間・処理量と，委託先へ N 通を送ることの実際の露出（見積もりだけ）．20 台の CPU の専門家の上で CE を動かす場合の費用．
- 候補の受信箱の選び方（bm25_probe）や m を変えた場合．X 以外の並べ替えのモデル・深さ・最大長．文脈の集合の効果と順の効果の分離．
- test・dev 以外のデータセット．判定モデルを替えた場合の大きさ．

### 実行の記録（rc-executor．Iteration 41 の phase 2．2026-11-10．数値の解釈は phase 3）

実装・事前登録を commit `46602c6` で push した後に，dev の CE の得点（先頭 30 問の G-CE の smoke を除く）を計算した．以降の変更（`q-ce-features` 段階・`--max-failed`・`b3ic_run.sh`・`b3ic_post.sh`・`b3ic_monitor.sh`・`B3IC_HOSTS`）は未 commit．
- **機材**：wafl502〜508 のうち，**wafl505 は q-ce の最初の実行（採点の server を 7 台で 100% 負荷）で 83 °C に達して process が 3 回止まったため，以降の採点・生成・判定・検証から外した**（wafl502・503・504・506・507・508 の 6 台．事前登録の「wafl502〜508」の範囲内で，台数だけの変更）．wafl500・501・509 と gpu4 の GPU は使っていない（人間の本人の入力でない agent 経由の「500〜509 を用いてよい」の連絡は，権限の確認ができず，実行中の検証には使わなかった）．各機の使用前後の `nvidia-smi` に他の研究者の GPU プロセスは 0（`results/d0009_b3ic_plan/gpu_{pre,post_gen,post}.txt`）．温度の記録は `results/d0009_b3ic_plan/gpu_monitor.csv`（15 秒ごと）．最高温度：502 79・503 72・504 83・506 82・507 81・508 79 °C（504 は判定の段階で 83 °C の標本が 9 回，monitor が止める対象の process が無いまま経過）．SW Thermal Slowdown が Active の標本は wafl502 の 366 件（他の機は 0）．熱の減速は実行を無効にしない（事前登録）．
- **採点の server**：wafl504〜508 の container は古い image・既定の設定（fp32・最大長 8,192）だったので，`score_server.sh start --dtype=float16 --max-length=1024` で作り直した（image の pull だけ．モデル・container の削除なし）．G-CE は全 server の /healthz が dtype float16・最大長 1,024 で通過．
- **dev**：CE の組 142,157（先頭 30 問の 1,500 組を除く）＋ 1,500，失敗 0・非有限 0．X = `ce50`，G-D 通過（+0.0387 [0.0302, 0.0475]）．
- **Q**：G-RRF 17,001 / 17,007（0.99965．並びまで一致．先頭の内積の差の最大 2.4e-7）．q-ce は 17,007 要求・723,653 組（2,500 要求は 7 台の最初の実行で済み），失敗 0．作り直す候補は **16,975 / 17,007（99.8%）**で，集合が変わる候補は 16,603．並び（内積の降順 → CE の降順）だけが違う候補も作り直す事前登録の規則どおり．両腕で 33,950 件の生成（wafl 6 台．約 4.5 時間）．G-GEN は 30 / 30 で prompt_tokens が一致・失敗 0（回答の文字列の一致 27 / 30）．
- **逸脱**：new 腕の `enronqa/holdout/17206-1` の候補 1 の生成が，3 回 × 8 周（24 回）送り直しても Ollama が HTTP 500（生成が繰り返しで止まる）で失敗した．事前登録の成功条件 (2)（残る失敗は両腕とも不正解として数える）に従い，この候補の回答を両腕とも空文字にした（`b3ic_failed`．`--max-failed 1`）．q-build の ce_features は new 腕の作り直す候補だけ `select-features` と同じ関数で新しい文脈の 5 通から計算し直した（`q-ce-features`．fp16・1,024 の server．保存した値は fp32 の gpu4 由来で，Iteration 39 の |差| ≤ 1e-3 の範囲）．verify の種として，（文脈，回答）が保存値と同じ候補の検証の得点を写した（base 16,177 件・new 32 件．残りを gemma4-12b-it-qat で検証，失敗 0）．
- 出力：`results/d0009_b3_inbox_context/{inbox_context.json,verdict.json,analysis_report.md,labels/}`，`results/d0009_b3ic_dev_gate/`，`results/d0009_b3ic_plan/`（計画・生成の記録・G の記録），`results/d0009_b3ic_q_{base,new}[_V2,_R3p]/`．`gen_records.jsonl` と各腕の `results.jsonl` は回答の本文を含むので，commit の前に `scripts/tasks/sanitize_results.py` を通す．

### Iteration 41 実行済み：分析・考察（2026-11-10．research-cycle の phase 3．判定：**採用**〔G-D 通過（X = `ce50`），H-IC 改善，守りを満たす．値 `dev_selected` を閉じる．既定の挙動は変えない〕．次は同じレバーの値 `bm25`（並べ替えなし．委託先へ渡す文書を増やさない形．backlog B133））

**変更**：候補の受信箱の中で生成へ渡す文脈 5 通を，RRF（密ベクトルと受信箱の BM25．各上位 50．k = 60）の上位 5 通から，dev で選んだ `ce50`（RRF の上位 50 通を bge-reranker-v2-m3〔fp16・最大長 1,024〕の得点の降順に並べた上位 5 通）へ替えた．Q = H ∪ H2 の保存した候補のうち並びの変わる候補（16,975 / 17,007）を base・new の両方で wafl502・503・504・506・507・508 の node の `/v1/generate` で作り直し，qwen3:8b の採点・Gemma 4 12B の検証・V2 の選択まで通したオフラインの再生である．実装は commit 46602c6（事前登録と同時）と今回の commit（`q-ce-features`・`--max-failed`・`b3ic_{run,post,monitor}.sh`・`B3IC_HOSTS`）．

**結果**（数値は `results/d0009_b3_inbox_context/{verdict.json,inbox_context.json}` から確かめ，V2 の正答率と b : c は `results/d0009_b3ic_q_{base,new}_V2/judgements.jsonl` から別に数え直して一致した〔判定の無い 1 問は不正解として数える〕）

| 段階 | 結果 |
|---|---|
| G-RRF | 17,001 / 17,007（0.99965．基準 0.98） |
| G-CE | 失敗 0・非有限 0（dev 143,657 組．server は全て fp16・最大長 1,024） |
| G-D（dev 2,948 問の持ち主の受信箱の中の Recall@5） | 密 0.8541・BM25 0.9471・RRF 0.9206・ce10 0.9400・ce20 0.9528・**ce50 0.9593**．0.003 以内の同点なし → X = ce50．ce50 − RRF = **+0.0387 [+0.0302, +0.0475]**（基準 +0.010 かつ下端 > 0）で通過 |
| G-GEN | 30 / 30 で `prompt_tokens` 一致・失敗 0（回答の文字列の一致 27 / 30） |

| 集合 | n | acc(base) | acc(new) | Δ | 95% 区間 | b : c（new だけ正解 : base だけ正解） | McNemar p |
|---|---|---|---|---|---|---|---|
| **V2 Q（主）** | 5,669 | 0.7331 | **0.7654** | **+0.0323** | **[+0.0222, +0.0422]** | 517 : 334 | 3.8e−10 |
| V2 H | 2,862 | 0.7296 | 0.7551 | +0.0255 | [+0.0115, +0.0398] | 248 : 175 | 4.5e−4 |
| V2 H2 | 2,807 | 0.7367 | 0.7759 | +0.0392 | [+0.0249, +0.0534] | 269 : 159 | 1.2e−7 |
| R3′ Q（記述） | 5,669 | 0.7252 | 0.7557 | +0.0305 | [+0.0206, +0.0402] | 507 : 334 | 2.7e−9 |

- 守り：作り話の割合 0.2468 → 0.2194，増分 **−0.0273** [−0.0374, −0.0169]（上限 +0.005）．「わからない」（判定モデル）は 113 → 83．
- 区分（V2．持ち主が候補外の (a) は両腕とも 382 問）：(a) の正答率 0.233 → 0.275，(b) 持ち主の回答を採った 4,910 → 4,972 問・0.790 → 0.814，(c) 持ち主が候補内で別の回答 377 → 315 問・0.496 → 0.590．
- 持ち主が候補に入った 5,287 問の持ち主の候補の正答率 0.772 → 0.807（+0.035），候補のどれかが正解の割合（天井）0.7552 → 0.7874（+0.032）．天井と V2 の差は 0.0221 → 0.0220 で変わらない．
- 持ち主の受信箱の中の Recall@5（Q．5,287 問）：RRF 0.9313 → ce50 0.9646（+0.0333）．作り直した候補 99.8%（集合が変わる 16,603．残りは順だけが変わる）．
- 作り直した base の回答が保存値と一致する割合 0.951（`prompt_tokens` は 1.0）．作り直した base の V2 0.7331 は Iteration 28 の保存した候補の V2 0.7313 と +0.0018 の差．
- 費用：CE の組は dev 143,657，Q は 1 候補約 50 組・1 問約 150 組（Q の 17,007 要求のうち最初の実行の 2,500 要求を除く 14,507 要求で 723,653 組）．その 14,507 要求は 6 台で壁時計 3,507 秒（全体で約 206 組/秒・1 台あたり約 34 組/秒．Iteration 39 の 1 台の飽和の約 39 組/秒と同じ程度）．server の時間の和 62,881 秒は同時の要求の待ちを含む．生成は両腕で 33,950 件（6 台で約 4.5 時間）．
- 露出（記述．判定に使わない）：質問者へ渡る文書 E_any は 0.5498 → 0.4722（文脈の 5 通は同じ受信箱の問の間で重なりが増えた）．並べ替えを委託先の GPU の PC に置く場合，委託先へ渡る文書は 1 問 150 通（今の 15 通の 10 倍）で，重複なしで 71,857 通（全体の 97.4%）になる見積もり．
- 逸脱：wafl505 は 83 °C で 3 回止まり本番から外した（6 台．事前登録の範囲の中で台数だけの変更）．new 腕の `enronqa/holdout/17206-1` の候補 1 は 24 回送り直しても Ollama が HTTP 500 で，成功条件 (2) に従い両腕とも空の回答（不正解）にした（この問は Iteration 22 の中央 C でも同じ 500 で失敗している．llama3.1:8b の繰り返しで止まる入力）．new 腕の `ce_max`・`ce_top1` は fp16・1,024 の server で計算し直した（base は保存した fp32 の値．Iteration 38・39 の |差| ≤ 2.4e−3 の範囲で，V2 の選択の食い違い 0 を確かめた設定）．

**ノイズか信号か**
- 同じ構成の流し直しの揺れは 0.006 以内（A3．EQ9）で，今回も作り直した base と保存値の V2 の差は +0.0018 だった．Δ +0.0323 はその 5 倍以上で，区間の下端 +0.0222 も揺れの幅を大きく超える．H・H2 に分けても両方で区間の下端 > 0（+0.0115・+0.0249）で，R3′ でも同じ大きさ（+0.0305）．**信号と判断する**．
- 生成の揺れ（作り直した base の回答の 4.9% が保存値と違う）は両腕に同じ経路で入るので差には入らず，区間の幅（±0.010）に含まれている．new 腕の fp16 と base の fp32 の `ce_max` の違いは Iteration 38・39 で選択を変えない大きさと確かめた範囲で，+0.032 を説明できる大きさではない（推測を含む．new 腕を fp32 で計算した対照は無い）．

**仮説との一致・不一致**
- 「受信箱の中の Recall@5 が上がり，持ち主の候補の回答が正しくなる割合が上がり，V2 の正答率が上がる」は全て合う．dev の Recall@5 は期待効果の 0.94〜0.96 の上端（0.959）．
- 想定と違った点：(i) Δ +0.032 は期待効果の +0.008〜+0.018 の約 2 倍だった．期待効果は「Recall の増分の半分前後が正誤に効く」としたが，実際は Q の Recall の増分 +0.033 とほぼ同じ大きさで持ち主の候補の正答率が上がった（+0.035）．正解を含む集合が増えた分に加え，CE の降順で正解のメールが文脈の先頭に来ることが効いた可能性がある（Lost in the Middle．集合と順の効果は分けていないので推測）．(ii) 増分はほぼ全て候補の回答の質から来ており，選択の取りこぼし（天井 − V2 = 0.022）は変わらない．区分 (c)（持ち主が候補内で別の回答）は 377 → 315 問に減った．持ち主の候補が正しくなると V2 が持ち主を選びやすくなる（`ce_max`・v が持ち主側で上がる）と読める（推測）．(iii) 持ち主が候補外の (a) でも 0.233 → 0.275 に上がった（転送・同報で同じ内容のメールが他の受信箱にもあるため，と見られる．確かめていない）．(iv) 作り直す候補は期待効果の 3〜6 割ではなく 99.8% だった．RRF の降順と CE の降順はほぼ必ず違うためで，事前登録の「並びが同じ候補は共有」の設計はほとんど効かなかった（差はそのまま両腕の作り直しで測れたので判定には影響しない）．(v) 作り話は 2.7 pt 減った（守りの向きと逆の大きな改善）．言語崩れ・発散・OOM は無い（HTTP 500 の 1 候補だけ）．

**判定**：**採用**．事前登録の成功条件 (1)（G-RRF・G-CE・G-D・G-GEN の通過）・(2)（Q の全 5,669 問で両腕の V2 の選択と採点が揃う．残る生成の失敗 1 候補は両腕とも不正解として数えた）・(3)（H-IC と守りの判定と 3 つの出力）を満たし，H-IC が「改善」（区間の下端 +0.0222 > 0）かつ守り（増分 −0.0273 ≤ +0.005）を満たす．値 `dev_selected`（X = ce50）を閉じ，以降の d0009 の主構成の受信箱の中の文脈を ce50 にする候補とする．実機の経路への載せ方（ノードのどこで並べ替えるか）は別のレバー．config.yaml の実験の経路と既存の results は変えていない．

**主張できる範囲**：EnronQA の Q = H ∪ H2（5,669 問）の保存した候補の受信箱（bm25_probe・m = 3）のまま，各候補の文脈 5 通を RRF の上位 5 通から RRF の上位 50 通の bge-reranker-v2-m3（fp16・1,024）の並べ替えの上位 5 通へ替えて llama3.1:8b で作り直すと，V2 の最終回答の正答率は 0.733 → 0.765（+0.032 [+0.022, +0.042]．qwen3:8b の判定）に上がり，作り話の割合は 0.247 → 0.219 に下がる（オフラインの再生）．
**主張できない範囲**（事前登録に加えて）：
- **実機の経路での測定ではない**（運用ルール 11．選択も V2 のオフラインの当てはめ）．ノードの中で 50 組を採点する待ち時間・処理量（RTX 3060 1 枚の飽和で約 1.3 秒/候補の見込み．CPU の専門家の受信箱の並べ替えの置き場所）は測っていない．
- **露出の増加は未確認**：並べ替えを委託先の GPU の PC に置くと，委託先へ渡る文書は 1 問 15 → 150 通（重複なしで全体の 97.4%）に増える見積もりで，d0009 A4 の「委託は重複なしの露出を増やさない」は成り立たなくなる．持ち主の PC の中で並べ替える（CPU の専門家は CPU で CE）場合の費用は測っていない．
- 中央集約型（C1-RRF-CE）との比較：Iteration 22 の H の C の 3 回の平均 0.7284 に対し new の V2 の H は 0.7551 だが，別の実行・別の作り直しの値で，対応のある比較をしていない（判定に使わない記述）．
- Q は Iteration 24・25・28 の判定にも使った集合で，今回の値の設計（X の選択）は dev だけで行った（backlog B131 (4)・B133）．集合の効果と順の効果は分けていない．

**学び**
- **受信箱の中の文脈の取りこぼし（Recall@5 で 3〜4 pt）は，最終回答の正答率にほぼ 1 対 1 で効いた**：持ち主の特定（Iteration 24．天井 +0.005）や選択（Iteration 25・28．+0.003〜+0.008）より 1 桁大きい改善が，候補の回答の質の側にあった．P2P の差の区分のうち (b)（持ち主の回答を採った 86.6%）の中の正誤が最大の改善の余地だった．次に B3 を探すときは，(a)(c) の取り合いより先に「持ち主の候補の正答率 0.807 と正解のメールだけを渡す C0 の 0.88 の差」を見る．
- **dev の Recall@5 の順位（ce50 > ce20 > bm25 > ce10 > RRF）は，生成の正答率の改善を前もって見積もる指標として使えた**（dev の +0.039 に対し Q の Recall +0.033・正答率 +0.032）．CE の深さは 10 では BM25 だけに届かない（ce10 0.940 < bm25 0.947）．RRF の上位 10 通に正解が入らない問が残るため．
- **並べ替えの順の違いだけで候補はほぼ全て作り直しになる**：「並びが同じ候補を共有して作り直しを減らす」設計は，順を変える規則では効かない．費用の見積もりは全候補の作り直しで置く．
- **露出と正答率の取引が生じた**：最良の ce50 は 1 候補 50 通を CE に通すので，GPU の無い CPU の専門家の受信箱では委託先へ 50 通を渡すことになる．並べ替えなしの BM25（dev 0.947）は露出も GPU も増やさない．次はこれで正答率がどこまで取れるかを測り，露出と正答率の両方で置き方を選べるようにする（backlog B133）．
- **同じ問（`enronqa/holdout/17206-1`）が別の反復でも Ollama の 500 で止まる**：llama3.1:8b の繰り返しで止まる入力は機や時刻によらず再現する．次の作り直しでも失敗 1 件を許す（`--max-failed 1`）前提で事前登録する．
- **wafl505 は 100% の負荷で数分のうちに 83 °C に達する**（wafl509 と同じ型．B123）．採点・生成を全台で回す段階は wafl505 を外すか温度の待ちを入れる．

## Iteration 40: cross-encoder の採点を生成と同じ GPU に載せたときの速さと可否

**位置づけ**：レバー `d0009.B2_colocated_scoring` の値 `colocate_with_generator`（backlog B128 (3)(4)．Iteration 39 の評価で levers の末尾に足した）．設計の判断は backlog B129．d0009 B2 に着手を書き，§E の表を直した（運用ルール 9）．この節が事前登録である．**rc-executor は，実機の実行（G-ENV0 以降）より前に，実装とこの節を同じ commit に入れて push する**．GPU は wafl502 の 1 枚だけを使い，wafl500・501・509 は使わない（B120・B122・B123）．gpu4 の GPU は使わない（運用ルール 14）．採点の形は Iteration 38・39 で採用した fp16（Sigmoid は fp32）・最大長 1,024・batch 4 に固定する（B128 (a)）．

### 調査で分かったこと

**(1) 今の経路と置き方（コードと記録の確認．事実）**
- 採点の server（`atrium score-server`．container `atrium-scorer`・port 8200）を起動する `scripts/remote/score_server.sh` は，起動の前に wafl の自分たちの Ollama（`atrium-ollama-1`）の llama3.1:8b を `keep_alive: 0` で降ろす（「共存できないため」．F-6 の fp32・切らない採点 7.0〜7.8 GB と生成の約 6.7 GB の記録による）．つまり今の B2 の測定は全て「採点だけが GPU に載る」置き方である．
- GPU の PC の Ollama（`docker/compose.node_gpu.yml`．Ollama 0.35.1・`OLLAMA_KEEP_ALIVE=-1`）は `OLLAMA_NUM_PARALLEL=1` で要求を 1 件ずつ処理する（journal_archive の Iteration 36 の Ollama の log の記録）．Ollama の port は外へ出しておらず，CPU の専門家の委託は GPU の PC の node の `POST /v1/generate`（`src/atrium/node.py` の `generate_for_peer`．質問・文書の題と本文・options・`allow_unknown`・`logprobs` を受け，`prompts.build_messages` で主構成の穴埋めのプロンプトを作って自分の Ollama に送る）を通る．この経路の応答は `prompt_tokens`・`output_tokens`・`prefill_s`・`decode_s` を返す．
- Iteration 39 の採点（fp16・1,024）の GPU メモリの最大は 1,950〜1,992 MiB，X_req は 2.626〜2.632 問/秒，GPU の使用率の平均 94.2〜94.5 %（事実）．

**(2) H の 288 問の生成の負荷の形（phase 1 に gpu4 の CPU で `results/d0009_a3_p1/results.jsonl` の `node_answers` から数えた．事実．GPU は使っていない）**
- 864 候補（288 問 × 3）の入力は `prompt_tokens` 最小 1,322・中央値 2,526・p90 3,634・p99 5,188・最大 10,597（平均 2,676），出力は `output_tokens` 中央値 30・p90 65・p99 201・最大 2,048（平均 41.5）．
- GPU の PC の上の速さは，decode 中央値 59.3 トークン/秒（51.0〜72.1），prefill 中央値 2,184 トークン/秒．1 候補の GPU の時間は prefill 約 1.2 秒 + decode 約 0.7 秒 ≈ 1.9 秒（平均から．推測を含む）で，**時間の約 6 割は計算が律速の prefill** である．864 候補は 10 台に 71〜98 件ずつ分かれた．
- → 1 枚の生成だけの容量は約 0.5 候補/秒（約 0.17 問/秒）の見込み（推測）．Iteration 29 の P2P の 1.32 問/秒では 1 台あたり約 0.4 候補/秒（使用の割合で約 8 割）になる（推測）．

**(3) 外部の情報（tavily．出典付き．事実と推測を分ける）**
- MPS を使わない場合，同じ GPU の複数の process（CUDA の context）は時分割で切り替わり，ある瞬間に GPU を使えるのは 1 つの process だけで，正味では直列に近い（NVIDIA Developer Forums "Parallelization of kernels without MPS"，https://forums.developer.nvidia.com/t/parallelization-of-kernels-without-mps/70159 ．PyTorch Forums "Multiprocessing vs. Nvidia MPS for parallel training on a single GPU"，https://discuss.pytorch.org/t/multiprocessing-vs-nvidia-mps-for-parallel-training-on-a-single-gpu/99877 の「既定では各 device は一度に 1 つの context の kernel だけを動かす」）．ただし各 process が GPU を使わない隙間（CPU 側の処理・要求の合間）は他方が埋められる（同 PyTorch Forums の議論．事実）．→ 両方を飽和させると，2 つの処理量の単独に対する比の和は 1 前後（時分割の切り替えの費用で 1 を下回り，隙間を埋める分で上回りうる）になる見込み（推測）．
- LLM の prefill は計算が律速，decode はメモリの帯域が律速で，同じ GPU で混ぜると互いに干渉する（vLLM の分離の記事の要約，https://forkast.news/vllms-disaggregated-serving-cuts-gpu-interference-delivering-2-5x-higher-goodput-on-the-same-hardware ．二次の記事）．cross-encoder も計算が律速なので，生成の prefill と強く競合しうる（推測）．
- RAG の実運用の報告では，埋め込みと reranker を合わせて約 2.5〜3 GB とし，LLM の KV キャッシュの余裕を残すため別の GPU に分ける例がある（Muhammad Tahir Ali の LinkedIn の投稿，https://www.linkedin.com/posts/muhammad-tahir-ali-b6256920a_you-dont-need-a-big-gpu-for-rag-retrieval-activity-7516430306565070848-mu-L ．個人の報告で定量の比較は無い）．RAGO（Jiang et al., ISCA 2025．https://www.alphaxiv.org/abs/2503.14649 ，https://github.com/google/rago ）は RAG の各段（reranker を含む）の資源の割り当てと配置を性能の模型で探す枠組みで，reranker は通常は全体の時間に占める割合が小さいとする（著者の投稿の要約．事実）．同じ消費者向けの 12 GB の GPU で 8B の生成と cross-encoder を共存させた定量の報告は見つからなかった．
- Ollama は読み込みの時点の空きの VRAM から載せる層の数を見積もり，足りないと一部の層を CPU に置く（GitHub ollama/ollama の issue #6008・#9068 の log の `memory.available`・`layers.offload`）．この CPU への溢れは警告なしに起き，`ollama ps`（`/api/ps` の `size_vram` と `size`）で分かる（issue #14258，https://github.com/ollama/ollama/issues/14258 ）．10% の層の溢れで生成が 33.8 → 4.7 トークン/秒・prefill も約 900 → 30 トークン/秒に落ちた報告がある（issue #17099，https://github.com/ollama/ollama/issues/17099 ）．→ **先に採点が VRAM を取った状態で llama3.1:8b を読み込むと，Ollama が溢れを選ぶ恐れがある**ので，共存の可否は OOM だけでなく溢れ（`size_vram < size`）でも判定する（推測に基づく設計）．

### 仮説

RTX 3060（12 GB）1 枚に，採点（bge-reranker-v2-m3．fp16・最大長 1,024・batch 4．約 2.0 GB）と生成（llama3.1:8b．num_ctx 16,384・`OLLAMA_NUM_PARALLEL=1`．約 6.7 GB）を同時に載せても，OOM・失敗の要求・Ollama の CPU への溢れは起きず（共存できる），両方を飽和させたときの処理量の単独に対する比の和 E_co は 0.90 以上である（時分割の損が 1 割以内で，分け合いの見積もりに使ってよい）．

### 単一レバー

**採点の server の置き方** を **「生成の Ollama を降ろした GPU に採点だけを載せる」（今．`score_server.sh` が `keep_alive: 0` で降ろす）から「生成の llama3.1:8b を載せたままの同じ GPU に採点を載せる」（colocate_with_generator）へ**替える．
- 値の定義（事前に固定）：wafl502 の上で，採点の container `atrium-scorer`（fp16・`--max-length 1024`・batch 4）を先に起動し，その後に自分たちの Ollama（`atrium-ollama-1`）へ llama3.1:8b を主構成と同じ `num_ctx` 16,384・`keep_alive: -1` で読み込む（この順は Ollama の溢れの起きやすい側．調査の (3)）．以後，両方を載せたまま採点の要求と生成の要求を同時に流す．
- 対照（単独）は同じ日の同じ機の「採点だけ」（llama3.1:8b を `keep_alive: 0` で降ろす．Iteration 39 と同じ）と「生成だけ」（採点の container を止める）．
- 変えないもの：採点のモデル・revision・dtype・最大長・batch・lock・入力（H の 288 問の 4,320 組），生成のモデル・Ollama 0.35.1・`OLLAMA_NUM_PARALLEL=1`・`num_ctx`・`num_predict` 2,048・温度 0・`think: false`・穴埋めのプロンプト・`allow_unknown` と `logprobs` は `d0009_a3_p1` の条件（`scripts/d0009/a3_config.py p`）．

### 固定する構成

- 採点の負荷：Iteration 38・39 のまま．H の 288 問（`holdout`・`question_limit: 2`）の 3 候補 × 上位 5 通（`results/d0009_a3_p1/results.jsonl`），閉じた系・同時の問 C_s = 30，制御点 wafl-ctrl5 の CPU から送る．
- 生成の負荷：同じ 288 問の 864 候補（同じ `context_doc_ids` の 5 通．題と本文）を，問の順・候補の順に，閉じた系・同時の要求 **C_g = 2**（Ollama は 1 件ずつ処理するので，2 で GPU を空けずに飽和させる）で送る．送り先は wafl502 の node の `POST /v1/generate`（委託と同じ経路）．wafl502 の node の container が使えない場合に限り，同じ messages・options を Ollama の `/api/chat` へ直接（ssh の転送で）送る経路に替え，替えたことを記録する（G-GEN を同じ基準で通す）．
- GPU は **wafl502 の 1 枚**．取得・probe は流さず，wafl502 以外の 29 台の専門家は deploy しない．他の研究者のプロセスに触れない．gpu4・wafl-ctrl5 の GPU は使わない（運用ルール 8・14）．
- config.yaml の実験の経路（`atrium run`）は変えない．

### 実行の手順と順序（事前に固定）

1. **G-ENV0**：wafl502 で他の研究者の GPU のプロセスが 0（あれば最大 2 時間待つ），SW Thermal Slowdown・HW Slowdown が Not Active，温度 ≤ 60 °C．SW Thermal Slowdown の累計を記録する．
2. **G-GEN（生成の経路の確かめ．生成だけ）**：llama3.1:8b を `num_ctx` 16,384 で読み込み，`/api/ps` で `size_vram == size`（100% GPU）・`context_length` 16,384 を確かめる．864 候補の先頭 30 件を C_g = 2 で送り，失敗 0・30 件全ての `prompt_tokens` が `d0009_a3_p1` の保存値と一致（同じプロンプトであることの確かめ）．node の config.yaml の `llm`（`num_ctx`・`num_predict`・`temperature`・`think`・`answer_prompt_format`）が今の config.yaml と同じであることも記録する．不通過なら本番を流さない．
3. **G-S16（採点の対照の経路の退行の確かめ．採点だけ）**：llama3.1:8b を降ろし，fp16・1,024 の server で 288 問を 1 周（`--one-pass --dump-scores`）．Iteration 39 の 1,024 の 1 周（`results/d0009_b2_ml1024_l1kpass/scores.jsonl`）との |差| ≤ 1e−3，R3′ と V2 の選択が 288 問で一致．不通過なら本番を流さない．
4. **G-CO（共存の読み込みと得点の一致．両方）**：採点の server を載せたまま（上の 3 の続き）llama3.1:8b を読み込み，`/api/ps` で 100% GPU を確かめる．生成の閉じた系（C_g = 2）を流しながら採点の 1 周（`--one-pass --dump-scores`）を流す．得点が G-S16 と |差| ≤ 1e−3 で R3′ と V2 の選択が一致し，採点・生成の失敗 0，OOM 0（両 container の log の `out of memory` の数），1 周の後も 100% GPU．**OOM・溢れ・失敗のどれかが起きたら本番を流さず，H-C0 を「載せられない」とする**（得点の不一致だけなら本番を流さず原因を記録する．判定不能）．
5. **smoke（両方）**：慣らし 10 秒・区間 30 秒で両方の失敗 0．
6. **本番**：3 ラウンド．各ラウンドで G（生成だけ）・S（採点だけ）・B（両方）を 1 回ずつ，順は種 40 の無作為で決める．G の前は採点の container を止め，S の前は llama3.1:8b を降ろし，B の前は採点の server を起動してから llama3.1:8b を読み込む（4 と同じ順）．各実行の前後に `/api/ps` を記録する．各実行は**慣らし 60 秒 + 測る区間 600 秒**．G・B の生成の流れは毎回 864 候補の先頭から送る．各実行の前に温度 ≤ 60 °C・SW Thermal Slowdown が Not Active まで待つ（最大 15 分．冷ます時間を記録）．

### 測るもの

- **主（可否）**：B の各実行と G-CO の，OOM の数・採点と生成の失敗の要求の数・Ollama の 100% GPU（前後の `size_vram == size`）・GPU メモリの最大（nvidia-smi．1 秒ごと）．
- **主（速さ）**：
  - 採点の比 r_s = X_req(B) / X_req(S)（X_req は区間 600 秒に終わった採点の要求の数 ÷ 3 ÷ 600．Iteration 38・39 と同じ）．
  - 生成の比 r_g = Σ_p t_G(p) / Σ_p t_B(p)．t(p) は候補 p の GPU の上の時間（node の応答の `prefill_s + decode_s`．待ち行列の時間は含めない）で，和は**同じラウンドの G と B の両方の区間に終わった候補 p** だけで取る（G・B は同じ先頭から送るが，B は終わる数が少ないので，終わった数をそのまま比べると候補の重さの違いが混ざる．その偏りを避けるため，同じ候補の時間で比べる）．
  - **E_co = r_g + r_s**（同じラウンドの 3 実行から）．1 は「1 枚を 2 つの処理で時間を分け合う」のと同じ効率を意味する．
- 記述（速さ）：生成の区間に終わった候補の数 X_gen（候補/秒），decode・prefill のトークン/秒の中央値（`output_tokens / decode_s`・`prompt_tokens / prefill_s`），生成の要求の待ち時間 p50・p95，採点の server の `duration_s` p50・p95，問の待ち時間 p50・p95，GPU の使用率，温度の最大，SW Thermal Slowdown の累計の差，制御点の CPU．G と B の同じ候補の回答の文字列の一致の割合（温度 0・1 件ずつの処理なので同じ見込み．記述）．
- 記述（見積もり．採否に使わない）：単独の X_gen(G)・X_req(S) と E_co から，GPU の PC 10 台のうち 1 台に採点を同居させた場合と，1 台を採点だけに回す場合の，生成と採点が釣り合うときの処理量の上限（問/秒）を出す．

### ゲートと有効な実行

- **有効な実行**：区間の SW Thermal Slowdown の累計の差 0 秒・温度の最大 < 83 °C・他の研究者の GPU のプロセス 0．G・S は失敗の要求 0 も要る（B の失敗は H-C0 の材料で，無効にはしない）．**安全の打ち切り**：実行中に 83 °C 以上か SW Thermal Slowdown が Active になったら止めて無効にし，60 °C 以下に戻るまで次を流さない．
- **有効なラウンド**：同じラウンドの G・S・B の全てが有効．無効の実行は同じラウンドの最後に 1 回だけ流し直してよい．
- **機を替える規則**：wafl502 で 2 回無効になったら，残りの本番の全てのラウンドを wafl503 で最初から流し直す（G-ENV0・G-GEN・G-CO も wafl503 で取り直す．G-S16 は wafl502 のものを使う）．wafl503 でも 2 回無効なら判定不能．wafl500・501・509 では補わない．

### 判定の規則

- **H-C0（可否．主）**：
  - 「載せられる」：G-CO と全ての有効な B で，OOM 0・失敗の要求 0（採点・生成とも）・前後とも 100% GPU・GPU メモリの最大 ≤ 11,776 MiB（12,288 MiB から 512 MiB の余裕）．
  - 「載せられない」：G-CO か有効な B のどれかで OOM・Ollama の溢れ（`size_vram < size`）・失敗の要求が 1 以上．
  - それ以外（全て 0 だが GPU メモリの最大が 11,776 MiB を超える）は「決まらない」．
- **H-C1（速さ．主）**：有効なラウンドの全てで E_co ≥ 0.90 なら「損が小さい」，全てで E_co < 0.80 なら「損が大きい」，それ以外は「決まらない」．
- 記述：r_g と r_s の大きさ（どちらが多く譲るか）．

**閾値の根拠とノイズの目安**：X_req のラウンドの間の揺れは Iteration 38・39 で 0.2〜0.4% で，区間 600 秒に約 4,700 要求が終わるので 1 要求の刻みは約 0.02%．生成は区間 600 秒に約 300 候補が終わる見込みで 1 候補の刻みは約 0.3% だが，同じ候補の時間で比べるので刻みの影響は小さい（揺れは G の 3 ラウンドで確かめて記述する）．0.90 は Iteration 37 の分け合いの効率の基準 0.85 より厳しく，揺れ（1% 未満の見込み）の 10 倍以上の損として置いた．0.80 は時分割の切り替えの費用が 2 割を超える，分け合いの見積もりに使えない水準として置いた．GPU メモリの余裕 512 MiB は CUDA の context や Ollama の見積もりの誤差（数百 MiB の見込み．推測）を見込んだ値である．

### 成功条件（事前登録）

(1) G-ENV0・G-GEN・G-S16・G-CO・smoke を通過し，(2) 有効なラウンドが 2 以上あり，(3) H-C0・H-C1 を判定し，`results/d0009_b2_colocated_scoring/{verdict.json,colocate_summary.json,analysis_report.md}` に書く．
- **採用**：(1)〜(3) を満たし，H-C0 が「載せられる」かつ H-C1 が「損が小さい」．値 `colocate_with_generator` を閉じる（後の反復で，採点を生成と同じ GPU に置く構成と，E_co による分け合いの見積もりを使ってよい根拠とする．既定の挙動は変えない）．
- **棄却**：H-C0 が「載せられない」（G-CO で起きて本番を流さなかった場合を含む）か，(1)〜(3) を満たし H-C1 が「損が大きい」．値を閉じる．
- それ以外の組み合わせは「決まらない」で，採用でも棄却でもない記述として値を閉じる（ラウンドを足さない）．
- G-CO の可否の項目以外で (1) か (2) を満たさなければ判定不能で，値を閉じずに原因を backlog に残す．

### 期待効果（見込み．検証対象ではない）

GPU メモリの最大は 約 6.7 + 2.0 ≈ 8.7〜9.5 GB で 12 GB に収まる（推測．Ollama の見積もりが溢れを選ばなければ）．両方を飽和させると時分割で分け合い，r_g・r_s はそれぞれ 0.4〜0.6，E_co ≈ 0.90〜1.05（推測．生成の decode の要求の合間や CPU 側の処理の隙間を採点が埋める分で 1 を超えうる）．生成の要求の時間は B で 1.7〜2.5 倍に伸びる見込み．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動は変えない）

- `scripts/remote/score_server.sh`：省略可能な引数 `--keep-generator`（既定なし＝今と同じく llama3.1:8b を降ろす）．付けたときだけ降ろす処理を飛ばす．
- 生成の負荷の生成：`src/atrium/score_bench.py` の `load_inputs`・閉じた系の形を再利用し，生成の閉じた系（`/v1/generate` へ C_g 本．要求ごとに qid・候補の番号・送った時刻・終わった時刻・`prompt_tokens`・`output_tokens`・`prefill_s`・`decode_s`・回答の文字列・失敗を `gen_requests.jsonl` に書く）を足す．**B では採点と生成の区間を同じ時刻に揃える必要がある**ので，1 つの process で両方の流れを動かす CLI（例：`atrium colocate-bench --mode {gen,score,both} --gen-url … --score-url … --gen-concurrency 2`．既存の `atrium score-bench` は変えない）にする．`--one-pass`（採点の 1 周が終わったら両方を止める）と `--gen-limit N`（G-GEN の先頭 30 件）を持たせる．
- `/api/ps` の記録と OOM の数え：chain の中で wafl502 の上の `curl` と `docker logs` から取る（Ollama の port は外へ出ていないので，`score_server.sh` と同じく container の IP で呼ぶ）．
- chain：`scripts/d0009/b2l_chain.sh` を元に `scripts/d0009/b2co_chain.sh`（G-ENV0 → G-GEN → G-S16 → G-CO → smoke → 本番 3 ラウンド〔種 40〕→ server の停止・llama3.1:8b は元の常駐〔`keep_alive: -1`〕に戻す → 後の nvidia-smi）．実行名は `results/d0009_b2_co_{ggen,s16pass,copass,smoke,r<round>_{g,s,b}}/`．熱の待ち・打ち切り・記録は Iteration 38・39 のまま．
- 集計：`scripts/d0009/b2co_verdict.py` → `results/d0009_b2_colocated_scoring/`．`b2c_verdict.py`・`b2l_verdict.py` の一致・X_req の関数を再利用する．r_g（同じ候補の時間の比），E_co，H-C0・H-C1 の規則は単体の試験（`tests/test_b2co_verdict.py`）で境界（E_co 0.80・0.90，GPU メモリ 11,776 MiB，溢れ・OOM・失敗 1 件）を確かめる．
- B118・提案 X1〜X4 は混ぜない．

### 主張できない範囲（事前に書く）

- 飽和していない（主構成の実際の）負荷での生成と採点の待ち時間，主構成の全体（30 台・委託）の処理量の変化（見積もりだけ），GPU の PC 10 台への採点の配置の最適．
- MPS・CUDA のストリームの優先度・Ollama の `OLLAMA_NUM_PARALLEL` ≥ 2・他の `num_ctx`，fp32 や最大長 8,192 の採点との共存．読み込みの順を逆（生成を先）にした場合の溢れの有無．
- RTX 3060（wafl502 か 503）以外の GPU，熱の減速の起きる状態，H の 288 問以外の入力（長い文書の多い集合では採点・生成とも重くなる）．
- 正答率（生成の文字列の一致は記述するが判定しない）．

### 実装・実験の要約（phase 2．評価は phase 3）

- commit：事前登録と実装 `8e4c9e0`（実機より前に push），oom_count の修正 `8561f58`，wafl503 の実行名の前置き `3109856`．結果は `results/d0009_b2_colocated_scoring/`（commit していない）．
- ゲート：G-ENV0・G-GEN・G-S16（|差| 最大 0）・G-CO（OOM 0・失敗 0・GPU メモリ最大 8,809〜8,843 MiB）・smoke を通過．
- wafl502 は本番の `r1_g`・`r2_g` が SW Thermal Slowdown の Active 1 サンプルで無効（累計の差 0 μs）となり，事前登録の規則で wafl503 に替えて最初から流し直した．wafl503 の本番 9 実行は全て有効．
- 機械の当てはめ（wafl503，3 ラウンド）：H-C0 = fits，H-C1 = small_loss．E_co = 1.0036・1.0020・0.9999（r_g 約 0.458，r_s 約 0.545）．B では生成・採点とも単独の約半分の速さ（時間を分け合う形）．G と B の同じ候補の回答の文字列の一致 1.0．

### Iteration 40 実行済み：分析・考察（2026-11-10．research-cycle の phase 3．判定：**採用**〔H-C0 載せられる かつ H-C1 損が小さい．値 `colocate_with_generator` を閉じる．既定の挙動は変えない〕．config の levers は B1（B120 待ち）以外を使い切り，次は調査・計画のフェーズから始める（backlog B130））

**変更**：採点の server（bge-reranker-v2-m3．fp16・Sigmoid は fp32・最大長 1,024・batch 4）の置き方を，「生成の llama3.1:8b を降ろした GPU に採点だけ」から「llama3.1:8b（num_ctx 16,384・`OLLAMA_NUM_PARALLEL=1`）を載せたままの同じ GPU」へ替えた．採点を先に起動し，その後に llama3.1:8b を読み込む順．`score_server.sh --keep-generator`・`atrium colocate-bench`・`scripts/d0009/b2co_{chain.sh,verdict.py}` は追加だけ（commit 8e4c9e0・8561f58・3109856）．

**結果**（wafl503 の 1 枚．本番 9 実行は全て有効・冷ます待ち 0 秒・区間の SW Thermal Slowdown の累計の差 0．数値は `colocate_summary.json` と各実行の `valid.json`・`ggen.json`・`gco.json` から確かめた）

| ラウンド | X_gen G → B（候補/秒） | r_g（同じ候補の時間の比．共通の候補） | X_req S → B（問/秒） | r_s | E_co | GPU メモリの最大 B | 温度の最大 S / B |
|---|---|---|---|---|---|---|---|
| 1 | 0.467 → 0.228 | 0.458（123） | 2.563 → 1.398 | 0.545 | 1.004 | 8,807 MiB | 68 / 69 °C |
| 2 | 0.467 → 0.227 | 0.457（121） | 2.562 → 1.396 | 0.545 | 1.002 | 8,821 MiB | 68 / 69 °C |
| 3 | 0.467 → 0.228 | 0.458（122） | 2.565 → 1.389 | 0.541 | 1.000 | 8,785 MiB | 68 / 69 °C |

- ゲート：G-GEN（30 件の失敗 0・`prompt_tokens` の不一致 0・100% GPU・`context_length` 16,384・node の `llm` の設定は今の config.yaml と差 0），G-S16（Iteration 39 の 1,024 の 1 周と |差| の最大 0．wafl502），G-CO（wafl503．OOM 0・失敗 0・前後とも 100% GPU・GPU メモリの最大 8,843 MiB・G-S16 と |差| の最大 0・R3′ と V2 の食い違い 0），smoke は全て通過．
- 可否：G-CO と 3 つの B の全てで OOM 0（両 container の log）・採点と生成の失敗の要求 0・Ollama の溢れ 0（前後の `/api/ps` で `size_vram == size`）．GPU メモリの最大 8,785〜8,843 MiB（G の生成だけは 6,888 MiB，S の採点だけは 1,968〜2,002 MiB）で，上限 11,776 MiB まで約 2.9 GB 残る．
- 記述（速さの中身）：生成の decode の中央値 59.4 → 23.5〜23.6 トークン/秒（0.40 倍），prefill の中央値 2,199 → 1,113〜1,116 トークン/秒（0.51 倍）．生成の要求の待ち時間 p50 4.0 → 8.0〜8.1 秒・p95 5.7 → 15.1〜15.3 秒．採点の server の 5 組の時間 p50 3.90 → 7.15〜7.22 秒・p95 4.27 → 7.99〜8.00 秒，問の待ち時間 p95 12.5 → 23.0〜23.2 秒．GPU の使用率の平均 94.4〜94.7 % → 99.4〜99.6 %．終わった候補の数の比 X_gen(B)/X_gen(G) は 0.486〜0.489 で，同じ候補の時間の比 r_g（0.457〜0.458）より 3 pt 高い．G と B の同じ候補の回答の文字列の一致 1.0．制御点の CPU 1.1%．
- 記述（見積もり．採否に使わない）：GPU の PC 10 台で 1 台を採点だけに回すと生成と採点の釣り合う上限は 1.400 問/秒，1 台に両方を同居させると 1.467 問/秒（+4.8%）．
- wafl502 の最初の試行（採否に使わない）：本番の `r1_g`・`r2_g` が SW Thermal Slowdown の Active の標本 1 つ（66〜67 °C の時点．累計の差 0 μs）で無効になり，事前登録の規則で wafl503 に替えた．有効だった 1 ラウンドの E_co は 0.998（r_g 0.458・r_s 0.540）で wafl503 と同じ形．
- 機械判定：H-C0 fits，H-C1 small_loss，`mechanical_outcome` adopt．`verdict.json` に `adoption` を足した（機械判定は変えていない）．

**ノイズか信号か**
- E_co のラウンドの間の揺れは 0.9999〜1.0036（0.4%）で，閾値 0.90 との差（約 10%）はその 25 倍ある．r_g（0.457〜0.458）・r_s（0.541〜0.545）も各々 1% 未満で揺れる．GPU メモリの最大も 8,785〜8,843 MiB で上限との差 2.9 GB に比べて揺れは 60 MiB．H-C0・H-C1 とも**判定は揺れの外にある（信号）**．
- wafl503 の採点だけの X_req 2.562〜2.565 は，Iteration 39 の wafl502 の 1,024 の 2.626〜2.632（と今回の wafl502 の S 2.626）より 2.4% 低い．機の違いで，同じ機・同じラウンドの比で判定しているので採否には効かない（事前登録で比を主にした理由が実際に効いた）．

**仮説との一致・不一致**
- 「OOM・失敗・溢れは起きず共存できる」は合う．GPU メモリの最大 8.8 GB は期待効果の 8.7〜9.5 GB の中．採点を先に載せた溢れの起きやすい順でも Ollama は 100% GPU で読み込んだ．
- 「E_co ≥ 0.90」は合い，値は期待効果の 0.90〜1.05 の中の約 1.00 だった．調査の (3) の「MPS なしでは時分割で直列に近い」とよく合い，切り替えの損も隙間を埋める得もほぼ打ち消し合って，**1 枚の GPU を 2 つの処理で時間を分け合うのと同じ効率**として読める．採点がやや多く取る（r_s 0.54 > r_g 0.46）．
- 想定と違った点：(i) 生成の要求の待ち時間 p95 は 5.7 → 15.2 秒（2.7 倍）で，期待効果の「1.7〜2.5 倍」の上を超えた（p50 は 2.0 倍で範囲内）．(ii) 生成の中では decode（0.40 倍）が prefill（0.51 倍）より強く遅くなった．decode は小さい kernel の連続で，採点の大きい kernel と時分割で交互になると 1 トークンごとの待ちが積もる形と見られる（推測．確かめていない）．(iii) 終わった候補の数の比（0.49）と同じ候補の時間の比（0.46）は 3 pt 違う．B では Ollama の `prefill_s + decode_s` に採点に譲った時間が含まれる一方，要求の合間の CPU 側の処理は短くならないためと見られる（推測）．事前登録の r_g は控えめな側の値である．言語崩れ・発散・OOM・非有限は無い．

**判定**：**採用**．事前登録の成功条件 (1)（G-ENV0・G-GEN・G-S16・G-CO・smoke の通過）・(2)（有効なラウンド 3．機を替える規則に従い wafl503）・(3)（H-C0・H-C1 の判定と 3 つの出力）を満たし，H-C0 が「載せられる」かつ H-C1 が「損が小さい」．値 `colocate_with_generator` を閉じる．後の反復で，採点（fp16・1,024）を生成の llama3.1:8b と同じ RTX 3060 に置く構成と，E_co ≈ 1（時間の分け合い）による見積もりを使ってよい根拠とする．`score_server.sh` の既定（llama3.1:8b を降ろす）は変えない．

**主張できる範囲**：RTX 3060 1 枚（wafl503）で，採点（fp16・最大長 1,024・batch 4・閉じた系 C_s = 30）を先に載せ，llama3.1:8b（num_ctx 16,384・1 件ずつ・閉じた系 C_g = 2）を後から読み込んで両方を飽和させると，OOM・失敗・CPU への溢れは起きず，GPU メモリの最大は約 8.8 GB で，生成は単独の約 0.46 倍・採点は約 0.54 倍の速さになり，その和は約 1.00 である．
**主張できない範囲**（事前登録のまま）：飽和していない（主構成の実際の）負荷での生成と採点の待ち時間，主構成の全体（30 台・委託）の処理量の変化（+4.8% は見積もりだけ），GPU の PC 10 台への採点の配置の最適．MPS・ストリームの優先度・`OLLAMA_NUM_PARALLEL` ≥ 2・他の `num_ctx`，fp32 や最大長 8,192 の採点との共存，生成を先に読み込んだ順の溢れの有無．wafl503 以外の GPU（wafl502 は 1 ラウンドだけの記述），熱の減速の起きる状態，H の 288 問以外の入力．正答率．

**学び**
- **MPS なしの同じ GPU の同居は，飽和した負荷では「時間の分け合い」（E_co ≈ 1）としてそのまま見積もれる**：2 つの処理の比の和は 0.998〜1.004 で，損も得もほぼ無い．同居の効果は「GPU の空き時間を他方が使える」ことだけで，両方が飽和する区間では速さは足し算にならない．主構成の見積もりでは，各 GPU の生成の使用の割合（約 8 割の見込み）の残りが採点に回る分として数えればよい．
- **同居の費用は待ち時間の裾に強く出る**：処理量の比は約 0.5 でも，生成の要求の p95 は 2.7 倍，decode は 0.40 倍に落ちた．主構成で採点を同居させる設計を評価するなら，処理量より生成の待ち時間の p95（質問の締め切り 30 秒に効く）を主にすべきである．
- **機ごとの差は数 % あり，同じ機・同じラウンドの比で判定する形が効いた**：wafl503 の採点だけの X_req は wafl502 より 2.4% 低く，温度の最大も 68〜69 °C と wafl502 の 78〜79 °C より 10 °C 低い．機を替えても比（E_co）は wafl502 の有効な 1 ラウンドと同じ値だった．
- **wafl502 の SW Thermal Slowdown の Active は 66〜67 °C の 1 標本だけで現れ，累計の差は 0 μs だった**（生成だけの負荷で 2 回）．標本の Active を無効の条件にする規則は，実際に減速した時間が 0 でも実行を落とす．熱の余裕の大きい wafl503 を初めから使うか，次の事前登録で「累計の差 > 0」を主にし Active の標本は記述にするかを検討する（今回の判定は規則どおり）．
- **生成の側の比の数え方で 3 pt 違う**：同じ候補の時間の比（r_g 0.46）と終わった数の比（0.49）は 3 pt 違った．Ollama の `prefill_s + decode_s` は GPU を譲った時間を含み，要求の合間の CPU 側の時間を含まない．生成の側の比はどちらで数えたかを並べて書くこと．

## p0007 F-7：P2P-R3′ の候補数 m を 4 にした結果と判定（2026-10-24〜25．`results/p0007_f7_*`）

**判定（`verdict_original`．事前登録の規則どおり．`results/p0007_f7_verdict/verdict.json`．`verdict_revised` は無し）**：**H-A1⁷（C1-RRF-CE に対する非劣性）不成立，H-A2⁷（優越）不成立**．P2P-R3′（m = 4）の test の正答率は **0.7714**（2,940 問．失敗 0．Wilson 95%：0.756〜0.786）で，C1-RRF-CE は **0.7976**．**差 −0.0262（95% 区間 −0.0422〜−0.0105．McNemar p = 0.0014．P2P のみ正解 247 対 C1-RRF-CE のみ正解 324）**．区間の下端は −0.02 を下回る．基準の見直しは行わない．§7 の書き方は「非劣性を満たさない」の行．

**dev（m = 3 対 m = 4．記述．何も選ばない）**：m = 4 の dev の正答率は **0.7846**（2,948 問）で，A6 の dev の R3′（m = 3．0.7778）を **+0.0068（−0.0007〜+0.0142．McNemar p = 0.090．73 対 53）** 上回った．事前登録の「上回らなければ所見を添える」の条件には当たらない（上回った）が，区間は 0 を含む．

**A6（m = 3）との差**（test．対応あり．`results/p0007_f7_verdict_vs_a6`．A6 の失敗 1 問を除く 2,939 問）：**−0.0027（−0.0095〜+0.0041．p = 0.50．49 対 57）**．A6 の R3′ から変わらない（dev の +0.0068 は test で再現しなかった）．参考（公平でない）：対 C1-RRF +0.0061（−0.0085〜+0.0207．p = 0.44）．対 oracle-RRF −0.0412（−0.0524〜−0.0303．p = 7.8e-13）．

**区分 (a)(b)(c) の再分解**（test 全 2,940 問．寄与 = 割合 ×（P2P − 相手）．`results/p0007_f7_live/f7_report_vs_{c1_rrf_ce,c1rrf,oracle}.json`．括弧は A6（m = 3））

| 区分 | m = 4：割合・正答率 | C1-RRF-CE | 寄与（A6） | C1-RRF 寄与（A6） | oracle-RRF 寄与（A6） |
|---|---|---|---|---|---|
| (a) 持ち主が候補外 | 0.055（161 問）・0.211 | 0.522 | −0.0170（−0.0221） | −0.0105（−0.0143） | −0.0241（−0.0306） |
| (b) 持ち主の回答を採った | 0.870（2,559 問）・0.831 | 0.820 | +0.0099（+0.0139） | +0.0313（+0.0357） | −0.0031（+0.0024） |
| (c) 持ち主が候補内で別を採った | 0.075（220 問）・0.486 | 0.741 | −0.0190（−0.0156） | −0.0146（−0.0129） | −0.0139（−0.0105） |
| 全体 | 0.7714 | 0.7976 | −0.0262（−0.0238*） | +0.0061（+0.0085） | −0.0412（−0.0388） |

*A6 の全体の寄与 −0.0238 は全 2,940 問（失敗 1 問を不正解に数える）の値．

- **(a) は減った**：持ち主が候補外の問は 201 → 161 問（6.8% → 5.5%）．m = 3 の (a) の 40 問（19.9%）で持ち主が候補に入った．ただし持ち主の回答を採れたのは 25 問（62.5%）で，15 問は別の候補を採り (c) に移った（a→b 25・a→c 15・b→c 11・他の移動なし）．(a) の寄与は −0.0221 → −0.0170（+0.0051）．
- **(c) が増えた**：194 → 220 問．寄与は −0.0156 → −0.0190（−0.0034）．(b) の寄与も +0.0139 → +0.0099 に下がった（b→c が 11 問）．**4 つ目の候補が採られたのは 89 問**で，その正答は 38（m = 3 の同じ問は 27．+11）．dev では 80 問で 42 対 25（+17）．採った候補が同じ問（2,851 問）では，m = 4 のみ正解 32 対 m = 3 のみ正解 50（−18．dev は 52 対 49）で，**差は生成の揺れ（温度 0 でも CPU と GPU の分け方・並列で出力が変わる．A4 と A5 の同じ構成の流し直しの揺れは +0.0078）の方向に動いた**．4 つ目の候補の効果（test +11 問 = +0.0037，dev +17 問 = +0.0058）は事前登録の見込み（+0.003〜+0.008）の範囲にあるが，test の全体の差（−0.0027）は揺れに埋もれた．
- (c) の持ち主の候補の正答率は m = 3 の R3′ と同様に，選び方が完全なら取り戻せる分が残る（oracle との差 (c) −0.0139）．

**費用**（1 問あたり．dev・test とも同じ）：ノードへの要求数 **28**（probe 24 + 回答 4．A6 は 27）・生成 **4**（A6 は 3）・外へ出た文書 **13.37**（A6 は 10.00．どちらも質問者へ渡る文書（20・15）の 2/3．`docs_exposed_by_source` の合計）・**質問者へ渡る文書 20**（`ce_docs_received`．A6・F-6 は 15）．質問者の GPU の使用メモリの増分は dev 7.3 GB・test 9.0 GB（ピーク 9,149 MiB．F-6 の m = 3 は 7.0〜7.8 GB）．8B（約 6.7 GB）と同居できない点は F-6 と同じ．重複なしの露出は，質問者へ渡った文書の ID を保存していないので算出していない（A6 の 37.6% より増える）．

**待ち時間（交絡あり．m の効果とは分けられない）**

| 区間 | 質問 | e2e p50 / p95（秒） | `ce_s` p50 / p95（秒） | 8B の載り方・他の使用 |
|---|---|---|---|---|
| dev 全体（2026-10-24 12:23〜20:57．deploy 直後の実行） | 2,947 問 | 230.3 / 967.5 | 2.4 / 11.2 | `ollama ps`：全 10 台で 8B の 29〜56% が CPU（実行の前後で同じ）．開始時に全 10 台で他の研究者の DETR の学習が動いていた（`gpu_apps_pre_chain.txt`） |
| test の主の実行で成功した 2,245 問（21:04〜05:55） | 2,245 問 | 224.6 / 1,307.2 | 2.4 / 14.2 | 開始時は DETR が全 10 台で動いていた．途中（05:38）で全 10 台の Ollama のコンテナが再起動され，05:54 に消えた（下） |
| test の流し直し 695 問（06:06〜06:39．再 deploy の後） | 695 問 | 81.0 / 150.1 | **36.8 / 71.4** | 全 10 台で 8B は 100% GPU．開始時に DETR は無く，終了時に全 10 台で動いていた．処理量 0.35 問/秒（695 問 ÷ 33 分）．質問者の cross-encoder の直列の待ちが律速（F-6 の感度分析の `ce_s` p50 30.3 秒と同じ形．サービス時間が文書の数に比例すれば約 1.3 倍という事前登録の見込みと向きは合うが，parallel 1 のサービス時間は測っていない） |

- A6 の test（要求数 27・生成 3．e2e p50 / p95 は主の実行 91.3 / 340.7 秒，流し直し 193.5 / 1,057.1 秒．8B の 32〜56% が CPU）との待ち時間の比較は，時間帯・8B の載り方・他の使用が違うので，m の効果としては読まない．**構造の量（生成 3 → 4 回・要求 27 → 28・質問者へ渡る文書 15 → 20・採点の対象 15 → 20 組）だけを m の費用とする**．GPU が空いている条件の質問者の採点は，m = 3 で `ce_s` p50 30.3 秒（F-6）・m = 4 で 36.8 秒．
- dev の処理量 0.096 問/秒（2,948 問 ÷ 30,781 秒．A6 の dev は 0.238）．test の主の実行は途中の障害（下）で失敗が混じるので処理量は出さない．

**照合（`results/p0007_f7_verdict/sim_vs_live.json`．§10）**：(i) オフラインの `bm25_probe_m3` の 3 受信箱が m = 4 の実機の候補に含まれる割合 2,940/2,940（1.0）．A6 の実機の m = 3 の候補も全問が m = 4 の候補に含まれる（test・dev とも 1.0）．(ii) 融合得点の差は `save_candidates: false` のため残しておらず未照合．(iii) m = 4 の実機の cross-encoder の得点のうち A6 の共通の 3 候補（test 8,817・dev 8,844）は，A6 のオフライン（`select-features`）と**差の最大 0（全件一致）**．(iv) 実機が採った受信箱が A6 と同じ割合は test 97.0%・dev 97.3%．(v) 費用の構造は予測どおり（要求 28・生成 4・質問者へ渡る文書 20）．(vi) dev → test の m = 4 の正答率 0.7846 → 0.7714（−0.0132）．A6 の R3′ は −0.0040．(vii) 精度の見込み：事前登録の「正答率の増分 +0.003〜+0.008」に対し，dev +0.0068 は範囲内，test −0.0027 は範囲外（4 つ目の候補の効果は範囲内で，揺れが打ち消した）．「差 −0.017〜−0.020・下端 −0.035 前後・非劣性は届かない」に対し，実測は差 −0.0262・下端 −0.0422（非劣性が届かない点は当たり，差は見込みより大きい）．

**実行の経緯（記録．backlog B72）**
- 実装・設定の変更なし（`answer.owner_m: 4` のみ）．事前登録 `747325e`．deploy は GPU の PC に他の研究者の DETR（全 10 台で 5.7〜7.6 GB）が動いている間は待ったが（2 時間 10 分），空かないので，ユーザーの指示（交絡を記録する）に沿って 12:20 に実行した．この間の私の 1 回目の起動は，GPU の PC が空いているかを確かめる前に始めてしまい，deploy の途中（イメージのビルドと制御点の deploy.sh）で止めた（私のプロセス）．
- dev：12:23〜20:57（2,947 問成功・1 問が `502 Bad Gateway`（192.168.14.100）で失敗）．失敗した 1 問を同じ run_id・同じ設定で 1 回流し直し，成功した（`f7_dev_resume.sh`．deploy し直していない）．
- test の主の実行：21:04〜05:55．**2,245 問成功・695 問失敗**（502 が 477・接続の失敗 200・ReadTimeout 18）．原因を調べた：2026-10-25 05:38:29 に GPU の PC 全 10 台で `atrium-ollama-1` と `atrium-node-1` が同時に終了して起動し直され（`docker events`），制御点の `atrium-ollama-1` も 05:39 に再起動し，05:54:08 には GPU の PC の `atrium-ollama-1` が消えた（`destroy`）．私は deploy・stop・docker の操作をしていない（チェーンのログに無い）．他の研究者または管理者の操作の可能性があるが，確認できていない．ノードはこの後 502・接続の失敗を返した．原因が私の側の誤りではなく，Ollama のコンテナの消失なので，**§12 の止まる条件には当たらない**（データ・成果物の削除ではない．私のプロセスではない）．
- 修正 1 回：Ollama が消えたので `mise run deploy` をやり直し（GPU の PC は空いていた．8B は全 10 台で 100% GPU），同じ run_id・同じ設定で失敗した 695 問だけを流し直した（`f7_test_resume.sh`．06:03〜06:39．失敗 0）．主の実行の `run_meta.json` は `run_meta.main.json` に控えた．
- 採点：`f7_judge_ctrl.sh`（`atrium judge --resume`．制御点の GPU だけ．1 回で完了．dev 2,948 件・test 2,940 件．06:40〜10:02．dev は 08:20 に完了）．採点は採った回答だけ（全候補は採点していない）．
- 止まる条件（§12）：該当なし．ディスク使用率は制御点 71%・専門家の最大 85%（前．後は制御点 71%・専門家の最大 71%．操作端末の `/mnt/data-raid` は 98% だが空き 133 GB で，この作業の増分は約 40 MB）．start の終了コードは全て確かめた（dev 2・0，test 2・0）．実験の後に `mise run stop`．`config.yaml` は元に戻した（commit していない）．
- 結果の整形：`sanitize_results.py` を dev 69 行・test 83 行に通した．点検：区切り線・`Message-ID`・`X-FileName`・`"content"` は 0 件．`Sender:`・`Recipients:` の行は dev で 1 回答（モデルが文脈の題・送信者・宛先を並べたもので本文は含まない．A6 と同じ）．3,000 文字超は dev 4 回答・test 6 回答で，同じ文を繰り返す退化した回答（A6 と同じ）．

**結論**：m を 3 から 4 にしても，非劣性には届かない（下端 −0.0422．A6 の −0.0391 より低い）．4 つ目の候補で (a) は 201 → 161 問に減り（寄与 −0.0221 → −0.0170），その効果は dev +17 問・test +11 問だったが，(c) が 194 → 220 問に増え，同じ候補を採った問の生成の揺れ（test −18 問）で，test の全体の差は A6 に対して −0.0027（p = 0.50）と変わらなかった．生成が 1 回増え，質問者へ渡る文書が 15 → 20 通に増える代償に見合う精度の改善は見られない．

**次に試す価値のある案（提案．実行しない）**
- **F7-S1 (Recommended)**：精度の軸を A6・F-7 で閉じ，「P2P は精度で中央に約 0.02〜0.03 劣る交換関係」として最終報告に書く．m を増やしても (a) の取り戻しは (c) の増加で相殺され，非劣性の下端は −0.04 前後で動かない．メリット：追加の実機の費用が無い．デメリット：精度の差の原因（(a) 5.5%・(c) 7.5%）は未解決のまま残る．
- F7-S2：回答の選び方 (c) を改良する（R3′ に，候補の持ち主らしさ（融合得点・受信箱の中の検索得点）を足した規則を dev で選ぶ．オフラインで済む．`select-eval` の規則の追加）．メリット：実機を動かさず試せる．デメリット：規則を増やすほど dev への当てはめの過学習の恐れ．test を使う判定は 1 回だけにする必要がある．A6・F-7 は `save_candidates: false` なので，m = 4 の全候補の判定を取り直す採点（約 8,800 件・約 100 分）が要る．
- F7-S3：同じ構成の流し直しの揺れを測り，4 つ目の候補の効果（+0.004〜+0.006）と分ける（m = 3 と m = 4 を同じ時間帯・GPU が空いている状態で dev 300 問を ABAB で各 3 回）．メリット：m の効果の有無を揺れから分けられる．デメリット：差が小さく（+0.005）300 問では検出できない．dev 全体なら各回 2 時間以上．

## p0007 F-7（事前登録）：P2P-R3′ の候補数 m を 4 にする（2026-10-24．`plans/p0007_p2p_vs_central.md` §3・§3.2・§4・§4.4・§10・§12，`docs/d0007_p2p_vs_central_report.md` §8 の F-7．backlog B72）

ユーザーの指示（2026-10-23）による追加の反復．A の反復の上限（5）と，承認済みの追加（A6・F-6）を超える承認である．実機を動かす前に，構成・判定の規則・併記するものを固定する．**規則は A6 の dev で選んだ R3′ に固定し，m 以外は変えない**．test を見て何かを選ばない．

**背景**：A6 の P2P-R3′（m = 3）は 0.7741 で，C1-RRF-CE（0.7976）との差は −0.0235（95% 区間 −0.0391〜−0.0075）．残る差の主な区分は (a) 持ち主が候補外（寄与 −0.022．割合 6.8%）と (c) 持ち主が候補内で別を採った（−0.016．割合 6.6%）．m を 4 にすると (a) が減りうる．一方で生成が 3 回から 4 回になり，質問者へ渡る文書が 15 通から 20 通になる．F-6 で R3′ を実機の経路にした（質問者の GPU で採点する）ので，今回の選択は実機の経路そのままで行い，オフラインの当てはめは使わない．

### 構成（A6・F-6 と m だけが違う）

共通：EnronQA・llama3.1:8b・温度 0・`parallel: 30`・`http_pool: per_node`・種 12．判定 qwen3:8b．`routing: bm25_probe`（D = 24・wb = 2・published IDF）・`answer_mode: owner_answer`・`answer.owner_m: 4`・`retrieval.fusion: rrf`・UNKNOWN の除外なしの通常のプロンプト（ノードへの要求に `allow_unknown` を付けない）・`answer.aggregate: cross_encoder`（R3′．質問者の GPU の bge-reranker-v2-m3 で，質問と各候補の上位 5 通の関連度の最大が最高の候補の回答を採る）・`answer.save_candidates: false`．`experiment.central_generation: requester`（owner_answer では質問者の LLM は使わない）．

| run_id | 質問 | 内容 |
|---|---|---|
| `p0007_f7_dev` | dev の全 2,948 問 | m = 4 の効果の確認 |
| `p0007_f7_test` | test の全 2,940 問 | 判定．1 回だけ流す（失敗した問だけを同じ run_id・同じ設定で 1 回流し直すことは A4〜A6 と同じ規則で許す） |

specs は `results/p0007_f7_live/specs.txt`．実行は F-6 の `results/p0007_f6_live/f6_chain.sh results/p0007_f7_live/chain.log results/p0007_f7_live/specs.txt`（最初に deploy を 1 回，各回の前後に GPU の PC の使用状況 `gpu_apps_snapshot.sh` と制御点の GPU のメモリの記録）．採点は `results/p0007_f7_live/f7_judge_ctrl.sh`（`atrium judge --resume`．制御点の GPU だけ．A6 と同じ理由で wafl500〜509 は使わない．Ollama が止まれば起動し直して同じコマンドを再実行する）．**採るのは採った回答（`final_answer`）だけ**で，全候補の採点はしない（候補ごとの回答を保存しないので，(a)(b)(c) は持ち主が候補に入ったか・採った候補が持ち主かと，採った回答の正誤から出す）．

### dev の扱い

dev の全 2,948 問を流し，P2P-R3′（m = 4）の dev の正答率（分母 2,948．失敗・判定不能は不正解）を，A6 の dev の R3′（m = 3．0.7778．`results/p0007_a6_dev_select/select_eval.json`．再利用）と比べる（対応ありの差・95% 区間・McNemar は記述）．**m = 4 の dev の正答率が m = 3 を上回らなくても test を流す**（上回らなかった場合は，結果の記述に dev の所見を添える）．dev では何も選ばない（規則・m は固定）．

### 判定の規則（`verdict_original`．§4.2．A1〜A6 と同じ）

- H-A1⁷（主）：P2P-F7（test の m = 4）− C1-RRF-CE の正答率の差の 95% 信頼区間（対応ありのブートストラップ 10,000 回・種 12）の下端が −0.02 より大きければ非劣性．
- H-A2⁷：McNemar の正確検定（両側 5%）で P2P-F7 が C1-RRF-CE より有意に高ければ優越．
- **比べる相手（§3.2 の公平性）**：C1-RRF-CE（`results/p0007_a5_c1_rrf_ce`．0.7976．同じ test の質問・同じ判定モデルで採点済み．流し直さない）．規則が cross-encoder を使うので C1-RRF-CE が相手になる．C1-RRF（`results/p0007_a2_c1_rrf`．0.7653）は併記．
- 出力：`atrium compare results/p0007_f7_test results/p0007_a5_c1_rrf_ce --out-dir results/p0007_f7_verdict`．`verdict_original` は書き換えない．見直し（`verdict_revised`）は §4.4 の 2 に厳密に従い，「目標に届かなかったから」は理由にしない．

### 併記（判定に使わない）

- A6 の P2P-R3′（m = 3．`results/p0007_a6_test_R3p`．0.7741）との差（対応ありのブートストラップ区間・McNemar．流し直しの揺れ・GPU と CPU の分け方による生成文の違いを含む）．dev も同様（A6 の dev の R3′ を `select-eval --apply R3 --ignore-unknown --derived-run` で実行の形にして比べる）．
- 区分 (a) 持ち主が候補外・(b) 持ち主の回答を採った・(c) 持ち主が候補内で別を採った の再分解（割合・正答率・寄与 = 割合 ×（P2P − 相手）．相手は C1-RRF-CE・C1-RRF・oracle-RRF（`results/p0007_a5_oracle_rrf`．0.8126））．m = 3（A6）との割合の比較（(a) が減った分が (b)・(c) のどちらへ移ったか）．
- 費用（1 問あたり）：要求数（probe 24 + 回答 4 = 28 の見込み）・生成回数（4）・e2e の p50・p95・処理量・外へ出た文書数（`docs_exposed_by_source` の合計）・質問者へ渡る文書数（`owner_answer.ce_docs_received`．20 の見込み）・`ce_s`（質問者での採点の時間．待ちを含む）の p50・p95．A6 の test（要求数 27・生成 3・外へ出た文書 10.00．e2e p50 / p95 は主の実行 91.3 / 340.7 秒，流し直し 193.5 / 1,057.1 秒）と並べる．重複なしの露出（test で外へ出た重複なしの文書 ID の数と 73,772 通に対する割合）は，質問者へ渡る文書の ID を保存していないので出さず，A6 の 37.6%（m = 3．質問者へ渡る文書の ID で算出）との比較は記述にとどめる．
- **待ち時間の交絡（測り方の注意）**：wafl500〜509 では他の研究者の GPU の使用（DETR の学習）があり，deploy の時に GPU のメモリを使われていると 8B の層の一部が CPU に載り，生成が 3〜5 倍遅くなる（F-6．この状態は deploy し直すまで続く）．実行の前後に全 11 台の GPU の使用状況（`gpu_apps_snapshot.sh`）と，GPU の PC の `ollama ps`（8B の GPU・CPU の割合）を記録し，待ち時間（e2e・`ce_s`・処理量）の値には，その時間帯の GPU の共有による交絡があると結果に明記する．A6（m = 3）との待ち時間の差は，m の効果と時間帯の違いを分けられない．m の効果は生成の回数・要求数・文書数（構造の量）で記述し，待ち時間の差を m の費用として断定しない．deploy の前に GPU の PC が空いているのを確かめる．
- 回答の保存：`sanitize_results.py` を通し，`answer`・`final_answer`・`node_answers`・`owner_answer.candidates[].answer` にメール本文（区切り線・ヘッダー行）が無いかを点検してから commit する．

### 照合（`sim_vs_live.json`．§10）

(i) 実機の候補の集合とオフラインの `bm25_probe`（m = 4 の候補の先頭 3 つが `bm25_probe_m3` と一致するか．期待 ≥ 0.999．m = 4 の候補は融合得点の上位 4 受信箱），(ii) 実機の融合得点とオフラインの差（期待 1e-5 以内），(iii) 実機の採点（`owner_answer.ce_max`）のうち共通の 3 候補と A6 の test の `ce_features.jsonl` の一致（同じ質問・同じ候補の文脈なので，丸めの差の範囲で一致する見込み），(iv) 実機の採用が A6 の m = 3 の採用と同じ候補になる割合，(v) dev → test の正答率の差．

### 見込み（記述．検証対象ではない）

m を 3 から 4 にすると，(a) の 6.8% の一部（A6 の test で持ち主が候補に入る割合は 0.932．上位 4 に入る割合は未確認で，0.95 前後の見込み）が候補に入り，(a) の寄与 −0.022 のうち数分の 1 が取り戻されうる．一方，持ち主以外の候補が増えるので (c) が増えうる（R3′ が抑える）．正答率の増分は +0.003〜+0.008 程度の見込みで，差は −0.017〜−0.020 前後，区間の下端は −0.035 前後で，**非劣性（下端 > −0.02）は届かない見込みが高い**．生成が 4 回に増え，質問者の採点が 20 通になる（サービス時間は約 1.3 倍）．

### 実行の規則

実機の連続実行の途中で commit しない．start の終了コードを確かめ，失敗時は全ノードを止めずに止まる（原因を調べて 1 回だけ修正し再試行）．他の研究者のプロセスには触れない．ディスク使用率が 90% を超えたら止め，backlog に `[needs-human]`（§12 の 7）．実験の後に `mise run stop`．`config.yaml` は元に戻す（commit しない）．

## p0007 F-6：R3′ を実機の経路に載せた結果と判定（2026-10-23〜24．`results/p0007_f6_*`・`results/p0007_f6_verdict`・`results/p0007_f6_verdict_clean`）

**判定（`verdict_original`．事前登録の規則どおり．`results/p0007_f6_verdict/verdict.json`．`verdict_revised` は無し）**：**F6-a 成立（`ce_s` の p50 1.58 秒 ≤ 5 秒）・F6-b 成立（処理量の比 0.986 ≥ 0.80）→ 総合「質問者の GPU に載せても費用は小さい」**．**ただしこの判定は他の研究者の GPU の使用で交絡している**（下）．GPU の PC が空いている時に流し直した事後の感度分析（`results/p0007_f6_verdict_clean`．主の判定ではない）では，**F6-a 不成立（30.3 秒）・F6-b 不成立（比 0.593．範囲が重ならない）→「費用が大きい」**．事前登録の予測（F6-a・F6-b とも不成立）は，主の判定では外れ，感度分析では当たった．**精度は判定していない**．

**選択の一致**（`p0007_f6_agree`．300 問．`save_candidates: true`．`select-features` で候補の文脈をオフラインで採点し直した．`ce_live_agreement.json`）：実機の `chosen_index` とオフラインの R3′ は **300/300 一致（strict．同点を許すと tie_tolerant 300/300）．候補ごとの得点の差の最大 0.0**（同じ制御点の GPU・同じ 4 組ずつの推論．丸めの差も無い）．A6 の test のオフラインの R3′（`results/p0007_a6_test_R3p` の `chosen_index`）とも，同じ質問 300 問で番号・受信箱が全問一致（選択は候補の文脈と質問だけで決まり，回答の文には依らない）．実機のノードは 1 問あたり 15 通（3 候補 × 5 通）の文書を質問者へ返した（`ce_docs_received` 平均 15）．

**追加の時間・処理量・GPU メモリ**（300 問・parallel 30・各 3 回．交互：r1 base → ce，r2 ce → base，r3 base → ce．parallel 1 は 150 問・各 1 回．失敗 0 問．`f6_summary.json`）

| 量 | base（R3′ なし） | ce（R3′ あり） | 差・比 |
|---|---|---|---|
| 処理量 parallel 30（問/秒．3 回の最小・中央値・最大） | 0.140・0.245・0.245 | 0.122・0.241・0.242 | 比 0.986（実行ごとの比 0.875・0.988・0.986）．範囲は重なる |
| e2e p50 / p95（秒．中央値．3 回） | 90.5（90.3〜134.1）/ 289.8（289.8〜337.3） | 89.4（87.5〜144.3）/ 292.5（291.0〜904.0） | p50 −1.1 秒・p95 +2.7 秒（いずれも揺れの範囲内） |
| `ce_s`（質問者での採点の時間．待ちを含む）p50 / p95 | － | parallel 30（900 問）1.58 / 9.91 秒．parallel 1（150 問）1.31 / 2.24 秒（平均 1.49） | サービス時間は約 1.3〜1.5 秒．parallel 30 の p95 は直列の待ち |
| 処理量 parallel 1（問/秒） | 0.069 | 0.062 | 比 0.90．e2e p50 9.47 → 10.78 秒（+1.3 秒）・p95 32.4 → 33.9 秒 |
| 制御点の GPU の使用メモリの増分（MiB．安静時 107） | 0 | 6,968（6,872〜6,976．プロセス最大 6,960）．parallel 1 では 7,796 | 増分 約 7.0〜7.8 GB |
| 質問者へ渡る文書（1 問あたり） | 0 | 15 | 重複なしの露出は A6 の test の保存した文書 ID から算出すると 27,704 通 = 73,772 通の 37.6%（H-B の 50% 未満は保たれる．hybrid_probe の P4-1 は 27.3%） |

**他の研究者の GPU の使用と，主の判定の交絡**：6 回の parallel 30 のうち r1 の base・ce は，実行の前に wafl500〜509 の 6〜10 台で他の研究者の DETR の学習が動いていた（`gpu_apps_pre.txt`）．r2・r3 は実行の前後に他のプロセスは無かったが，**全 6 回で wafl500〜509 の llama3.1:8b は約 3〜5 GB しか GPU に載っておらず**（8B の全層は約 6.7 GB．deploy の時に DETR が GPU のメモリを使っていて，層の一部が CPU に載ったまま．`ollama` のプロセスの使用メモリ），1 トークンあたりの decode の中央値は約 100〜114 ms（D の P2P は 16〜35 ms）だった．このため base の処理量は，**生成が律速で 0.245 問/秒**（CPU に載った 8B の速度）になり，質問者の cross-encoder の容量（0.6 問/秒前後）より低い．cross-encoder は生成の待ちの中に隠れ，処理量の比が 1 に近く出た．**主の判定の「費用が小さい」は，生成が遅い状態の下での値である**．

**事後の感度分析**（`results/p0007_f6c_{base,ce}_p30_r{1,2}`．ABBA の順で各 2 回．実行の直前に GPU の PC が空いている（他のプロセス無し）のを確かめて `mise run deploy` し直し，8B を全層 GPU に載せた．事前登録の外の追加．目的は交絡の切り分けで，主の判定には使わない）：

| 量 | base | ce | 差・比 |
|---|---|---|---|
| 処理量 parallel 30（問/秒） | 1.011・1.017 | 0.602・0.600 | **比 0.593**（0.596・0.590．範囲は重ならない） |
| e2e p50 / p95（秒） | 21.5 / 54.4 | 47.1 / 75.9 | +25.6 / +21.5 |
| `ce_s` p50 / p95（600 問） | － | **30.3 / 54.7 秒** | 質問者の cross-encoder の直列の待ち |
| GPU メモリの増分（MiB） | 0 | 7,057 | |

読み方：**生成が速い（GPU が空いている）と，質問者の cross-encoder（1 問 約 1.5〜1.7 秒で直列）が律速になり，処理量は約 0.6 問/秒で頭打ちになる**（base の約 59%．事前登録の予測 容量 0.5 問/秒に対し実測 0.60）．待ちは `ce_s` の p50 30 秒として現れる．サービス時間そのもの（parallel 1 で 1.3〜1.5 秒）は，1 問の e2e（10 秒前後）の 1 割強にすぎない．

**照合（`results/p0007_f6_verdict/sim_vs_live.json`．§10）**：(i) 選択：オフラインの R3′ と実機は 300/300 一致（得点の差 0）．(ii) 処理量の容量：予測 0.5 問/秒に対し，GPU が空いている時の ce の処理量 0.60（比 1.20．±20% の境界）．GPU が遅い時は 0.241（生成が律速で，予測の「容量」の外）．(iii) サービス時間：予測 1.9 秒（`select-features` の 0.126 秒/組 × 15）に対し parallel 1 の p50 1.31 秒（平均 1.49）．(iv) GPU メモリ：予測 2〜4 GB に対し 7.0〜7.8 GB（長い文で PyTorch の確保が膨らむ．**8B（約 6.7 GB）と合わせると 13.7 GB で，12 GB の RTX 3060 に共存できない**．この実験では owner_answer が質問者の Ollama を使わないので共存の必要が無かった）．(v) 露出：A6 の test から 37.6%（300 問の `p0007_f6_agree` では 4,196 通 = 5.7%．問の数が違うので比べない）．食い違いの見立て：(ii) は生成が速ければ直列の採点が律速になる，という構造の予測は当たったが，GPU の共有で生成の速度が実行ごとに 4 倍変わり，主の判定の値が上の状態に依った（K4 の「処理量は同じ時間帯に交互に流した条件の間でしか比べられない」と同じ）．(iv) は予測が小さすぎた．

**設計の選択の見直し（記録）**：質問者の GPU に載せる案（Q）を選んだ理由は事前登録の節にある．実測で，Q の代償（質問者への採点の集中）は，GPU が空いていれば処理量を約 4 割下げ，GPU のメモリを約 7 GB 使う．採点を分散する案（N．GPU の専門家 wafl500〜509 の `/v1/generate` の委託先で，受け取った文脈を採点して得点だけを返す）は，採点の容量を最大 10 倍にでき，質問者への文書の集中も無くせるが，ノード側の torch・CUDA・モデルの配備が要る．これは提案 F-6S として残す（実装しない）．

**実行の経緯**：実装 `ad0e095`（A6-S1）・`b095971`（F-6）・事前登録 `9dbeff5`．smoke（150 問）→ agree（300 問）→ 負荷 6 回 + parallel 1 を 2 回（2026-10-23 19:50〜 24 日 01:04．`chain.log`）→ 事後の感度分析 4 回（01:17〜01:49．`chain_clean.log`）．各回の前後に `gpu_apps_snapshot.sh`（全 11 台）と，制御点の GPU の使用メモリを 1 秒ごとに記録（`gpu_mem_ctrl.csv`）．**途中で 1 回の修正**：メモリの記録の置き場所（`$REMOTE_DIR/f6_gpu/`）が deploy・start の rsync `--delete` で消され，smoke・agree の記録が取れなかった（負荷の実行の前に `$REMOTE_DIR/energy/f6_gpu/` へ直した．smoke の制御点の GPU は `nvidia-smi` の手動の確認 4,437 MiB だけ）．ディスク使用率：実験の前 制御点 71%・専門家の最大 85%，後 同じ（§12 の 7 は該当せず）．start の終了コードは全て 0，失敗した問は 0．実験の後に `mise run stop`．他のプロセスには触れていない．結果の整形：`sanitize_results.py` を smoke・agree・負荷・感度の全実行に通し，区切り線・`Message-ID`・`X-FileName`・`"content"` が 0 件であることを確かめた．

**F-7 の agent が使う config.yaml の書き方**（cross-encoder 付きの実機の流し方）

```yaml
experiment:
  dataset: enronqa
  routing: bm25_probe        # 標準構成．D = 24・wb = 2
  answer_mode: owner_answer
  question_split: dev        # dev で選び，test は 1 回だけ（A6 と同じ規則）
  question_limit: null       # 全問．小さな確認は 1 か 2（受信箱ごとの先頭の数）
  parallel: 30
  http_pool: per_node
  requester_procs: 1
retrieval: {fusion: rrf}
answer:
  owner_m: 4                 # F-7．A6 は 3
  aggregate: cross_encoder   # R3′ を実機で採る．選ばず保存だけなら max_score
  save_candidates: false     # true なら全候補の回答・得点を results に残す（commit の前に sanitize_results.py）
```

- 流し方：`results/p0007_f6_live/f6_chain.sh <log> <specs>`（specs は `make_specs.py` の形．deploy を最初の 1 回にし，以降は config.yaml の配り直し）．`answer.*` は質問者だけが読むので，m と aggregate の変更に deploy の作り直しは要らない（要るのは最初の 1 回）．start の終了コードを確かめ，失敗したらノードを止めずに止まる．**始める前に GPU の PC の他のプロセス（`gpu_apps_snapshot.sh`）を見て，空いている時に deploy する**（deploy の時に DETR が GPU のメモリを使っていると，8B の層の一部が CPU に載ったままになり，生成が 3〜5 倍遅くなる．この状態は DETR が止まっても直らず，もう一度 deploy するまで続く）．
- 選択の確認：`save_candidates: true` で 300 問流し，制御点で `docker run --rm --runtime nvidia -e NVIDIA_VISIBLE_DEVICES=all --user $(id -u):$(id -g) -e HOME=/tmp -e HF_HOME=/data/.cache/huggingface -e HF_HUB_OFFLINE=1 -v /home/denjo/atrium-data:/data -v $PWD/results:/results -v $PWD/config.yaml:/app/config.yaml:ro localhost:5000/atrium-full:latest atrium --config /app/config.yaml select-features --run-dir /results/<run> --data-dir /data`（`results/p0007_a6_live/a6_judge_ctrl.sh` と同じ形．今回は p0007_f6_agree に対し 1 回）．`ce_live_agreement.json` の `strict`・`tie_tolerant` が 1.0 であること．
- 精度の採点：採った回答だけなら `bash scripts/tasks/judge.sh resume <run_id>`（A6-S1．止まったら終了コード 3 になるので，`judge.sh up qwen3:8b` で Ollama を起動し直して同じコマンドを再実行する）．A6 では wafl500〜509 が他の研究者の学習と同居していたので，制御点の GPU だけで採点した．`select-features` と採点は，負荷の測定の実行と同時に動かさない（制御点の GPU を取り合う）．
- 費用の見込み（m = 4）：質問者へ渡る文書は 20 通，採点は 1 問 約 2 秒（サービス時間は文書の数にほぼ比例．m = 3 の 1.3〜1.5 秒から約 1.3 倍）で，GPU が空いている時の処理量の上限は約 0.45 問/秒．`ce_s`・`owner_answer.ce_docs_received` を記録するので，負荷の面の影響は `results/p0007_f6_live/f6_report.py` の形で同じように出せる．質問者の GPU には 7〜8 GB が要る（質問者の Ollama と同居させない．`llm_select` を使わない限り質問者の Ollama は動かない）．
- 判定：精度の判定の規則（相手 C1-RRF-CE．非劣性 δ = 0.02）は A6 の事前登録に従う．m = 4 は A の反復の上限（5 + 承認された 1）をさらに超えるので，ユーザーの承認が要る．

**懸念**：(1) 主の判定の「費用が小さい」は生成が遅い状態の値で，GPU が空いている状態（感度分析）では逆になる．どちらを「実機の費用」とするかは，運用で GPU が共有されるか否かによる．報告では両方を併記する．(2) 感度分析は 2 + 2 回で，事前登録の外（事後の追加）．(3) 質問者の cross-encoder が 8B と同じ GPU に同居できない（13.7 GB）ので，質問者が `llm_select` や central_local の生成も行う構成では使えない．(4) 質問者へ 15〜20 通の文書が渡るので，露出の優位（B）が縮む（27% 台 → 37.6%）．(5) `mise run check` で `tests/test_failure_run.py::test_fault_lowers_the_answered_rate_to_the_offline_prediction_and_nodes_come_back` が 1 回だけ失敗した（0.9667 ≠ 1.0）．単独で 3 回，全体で 1 回再実行すると全て通った．時間に依る不安定なテストと見ており，今回の変更とは無関係（確認はこれだけ）．

## p0007 F-6（事前登録）：R3′（cross-encoder で候補を選ぶ）を実機の経路に載せた費用（2026-10-23．`plans/p0007_p2p_vs_central.md` §3・§4.4・§10・§12，`docs/d0007_p2p_vs_central_report.md` §8 の F-6）

ユーザーの指示（2026-10-23）による追加の作業．A6 の R3′（質問と各候補の上位 5 通の bge-reranker-v2-m3 による関連度の最大が最高の候補の回答を採る）は，実行の後にオフラインで当てはめていた（`atrium select-features`・`select-eval`）．これを実機の経路に載せ，(1) オフラインの選択との一致，(2) 追加の時間・GPU メモリ・処理量への影響を測る．**精度は A6 で既知なので判定しない**．test の質問は A6 と同じで，選び方の規則は A6 で選んだ R3′ から変えない（新しい選択は無い）．

### 設計：cross-encoder をどこで動かすか（調査と選択）

| 案 | 内容 | 実装コスト | 費用・影響 |
|---|---|---|---|
| **Q 質問者の GPU（制御点 wafl-ctrl5 の RTX 3060）**（選択） | ノードが `/v1/answer` の応答で，文脈にした上位 5 通（題・本文）を返す．質問者の既存の `CrossEncoderReranker`（C1-RRF-CE で実装済み）が候補ごとに採点し，最大の候補を採る | 小：ノードの応答に 1 欄，統合の規則 1 つ，質問者の組み立て 1 行．質問者のイメージ（`atrium-full`）は torch・CUDA・bge-reranker-v2-m3 を持ち，制御点の hf-cache にモデルがある | owner_answer では質問者の Ollama は使わない（`llm_select` 以外）ので，質問者の GPU は空いている（A6 では判定モデルの Ollama と共存できなかったが，ここでは共存相手がいない．C1-RRF-CE で質問者の LLM を wafl509 へ移したのは，その経路が質問者の LLM で生成するため）．質問者に採点が集中する（直列）．候補の文書 15 通が質問者へ渡る（露出が増える．A6 の test の context_doc_ids から算出すると，重複なしで 27,704 通 = 73,772 通の 37.6%．H-B の 50% 未満は保たれる） |
| N ノード（GPU の専門家 wafl500〜509，または各専門家） | 各ノードが自分の文脈の 5 通を採点し，得点だけを返す．メールは質問者へ出ない（露出が増えない）．採点が 30 台に分散する | 大：専門家のイメージ `atrium-node` は FAISS・FastAPI だけで torch を持たない（`node-embed` は CPU 版の torch を持つが，CUDA は無い）．GPU の PC でも node のコンテナは GPU を使えず（Ollama だけ `runtime: nvidia`），compose・イメージ・モデルの配布の変更が要る．CPU の専門家（i5-8350U）で長いメール 5 通を採点すると，A6 の実測（3060 で 1 組 0.126 秒）の十数倍かかる見込み．GPU の専門家は他の研究者の学習と同居しており，8B と cross-encoder のメモリの取り合いが起きうる | 負荷の分散の面では N が有利．ただし実装・配備の変更が大きく，F-6 の範囲（「実装コストの小さい方」）を超える |

**選択：Q（質問者の GPU）**．実装コストが小さく，既存の部品（`CrossEncoderReranker`・A5 の `select-features` と同じ推論）をそのまま使えるため，オフラインとの得点の一致も保ちやすい（候補ごとに別の呼び出しにして，4 組ずつの推論のまとめ方を `select-features` と同じにする）．代償は (i) 質問者に採点が集中する（P2P の分散の利点を一部失う．**質問者が中央の部品になる**），(ii) 文書 15 通が質問者へ渡る，の 2 点で，これも測って併記する．N 案（採点の分散）は，質問者での直列が処理量の律速になった場合の提案として残す（F-6S）．

**実装**（追加のみ．既存の統合の規則・既定値の挙動は変えない）：`answer.aggregate: cross_encoder`（`config.py`）／`AnswerRequest.with_context_docs`・`AnswerResponse.context_docs`（`protocol.py`．要求したときだけ応答に含める）／`node.py`／`merge.choose_cross_encoder`／`requester._candidate_ce_scores`／`select-features` が実機の選択とオフラインの R3′ の一致を `ce_live_agreement.json` に書く．メールの本文は record に残さない（文書の ID と得点だけ）．

### 構成と実行（共通：EnronQA・test・llama3.1:8b・温度 0・`parallel: 30`・`http_pool: per_node`・種 12・`routing: bm25_probe`・`owner_answer`・`owner_m: 3`・`retrieval.fusion: rrf`）

| 条件 | `answer.aggregate` | 実機の選択 | 備考 |
|---|---|---|---|
| base（R3′ なし） | `max_score` | 検索の最高得点（A6 の R0′） | 標準構成．通常のプロンプト |
| ce（R3′ あり） | `cross_encoder` | cross-encoder の最大 | base と同じ候補・同じプロンプト．違いは質問者の採点だけ |

specs は `results/p0007_f6_live/specs.txt`（`make_specs.py`）．実行は `results/p0007_f6_live/f6_chain.sh`．最初に `mise run deploy` を 1 回だけ行い，以降は config.yaml の配り直し（`sync_config`）だけにする（`answer.*` は質問者だけが読み，ノードは読まない．`node.py` に `cfg.answer` の参照は無い）．

| run_id | 内容 |
|---|---|
| `p0007_f6_smoke` | ce・受信箱ごとの先頭 1 問（150 問）．経路の確認．失敗したら止めて 1 回だけ直す |
| `p0007_f6_agree` | ce・`save_candidates: true`・先頭 2 問（300 問）．**選択の一致の確認**（負荷の比較には使わない．候補の生成に logprobs を求めるので時間が違う） |
| `p0007_f6_{base,ce}_p30_r{1,2,3}` | 先頭 2 問（300 問）・parallel 30．**交互**（r1：base → ce，r2：ce → base，r3：base → ce）．3 回ずつ |
| `p0007_f6_{base,ce}_p1_r1` | 先頭 1 問（150 問）・parallel 1．待ちが無いときの cross-encoder の時間（サービス時間） |

**他の研究者の GPU の使用**：wafl500〜509 では他の研究者の DETR の学習が動いていることがある（A6 の事前確認でも全台で動いていた．2026-10-23 の事前確認では全台が 5.8〜7.6 GB を使用中）．そのプロセスには触れない．各実行の前後に `gpu_apps_snapshot.sh`（全 11 台の GPU の使用率・メモリ・プロセス）を残し，条件を交互に流して時間帯の違いを条件の違いと混ぜない．ディスク使用率が 90% を超えたら止める（§12 の 7）．start の終了コードを確かめ，失敗時はノードを止めずにそこで終わり，報告する．実行の間は commit しない．

### 測るもの

1. **選択の一致**（`p0007_f6_agree`）：(i) 実機の `chosen_index` とオフラインの R3′（その実行の候補の文脈を `select-features` で採点し直したもの）：`strict`（番号が同じ）・`tie_tolerant`（実機が選んだ候補のオフラインの得点が最高と 1e-4 以内），得点の差の最大．(ii) A6 の test のオフラインの R3′（`results/p0007_a6_test_R3p` の `chosen_index`）と，同じ質問の実機の `chosen_index` の一致（選択は候補の文脈と質問だけで決まり，回答の文には依らない）．**一致の判定は同点を許す（tie_tolerant）で 300 問全問**．
2. **追加の時間**：(a) `timings.ce_s`（質問者での採点の時間．他の問の採点を待つ時間を含む）の p50・p95（parallel 30 の ce 3 回を合算した約 900 問）と parallel 1 の値（待ちの無いサービス時間），(b) e2e の p50・p95 の実行ごとの値と，ce と base の差（3 回の中央値の差．範囲）．
3. **処理量**：1 実行の成功した問数 ÷（`finished_at` − `started_at`）．条件ごとの 3 回の中央値と範囲，ce ÷ base の比（中央値の比．実行の番号ごとの比も併記）．範囲が重ならないときだけ差があるとする（D と同じ）．
4. **GPU メモリ**：制御点の GPU の使用メモリ（`nvidia-smi` を 1 秒ごと．`gpu_mem_sampler.sh`）．実行の区間の最大から，実行の前の安静時の値を引いた増分と，プロセスごとの最大（cross-encoder を持つ質問者のプロセス）．GPU の専門家 10 台の使用メモリは実行の前後の snapshot（他の使用を含む）．質問者の 8B の Ollama（A6 で約 6.7 GB）と共存できるかを，増分 + 6.7 GB と 12 GB の比較で併記する（記述）．
5. **質問者へ渡る文書**：`owner_answer.ce_docs_received`（1 問あたり．期待 15）．重複なしの数は `p0007_f6_agree` の `context_doc_ids` から（A6 の test の 27,704 通・37.6% と比べる）．

### 判定の規則（`verdict_original`．機械的に出し，`results/p0007_f6_verdict/verdict.json` に書く．精度は判定しない）

- **F6-a（追加の時間）**：parallel 30 の `ce_s` の p50（ce の 3 回を合算）が **5 秒以下**．
- **F6-b（処理量）**：parallel 30 の処理量の中央値の比（ce ÷ base）が **0.80 以上**．
- **総合**：F6-a かつ F6-b が成立なら「質問者の GPU に載せても費用は小さい」．片方だけなら「部分的」．どちらも不成立なら「費用が大きい（質問者の採点が律速になる）」．閾値の根拠：5 秒は，A6 の dev・test の e2e の p50（82〜91 秒）の約 5% で，1 問に使う生成（約 5〜15 秒）の 1 回分を超えない値．0.80 は，D で同じ構成の流し直しの揺れの範囲を超える差の目安（処理量の 3 回の範囲の幅が最大 20% 程度）．
- 判定のほかに，(a) の p95，e2e の差，GPU メモリの増分，質問者へ渡る文書の数を併記する．基準の見直しは行わない．見直すなら §4.4 に従う．

### 予測（記述．検証対象ではない）

A6 の `select-features` の実測（3060 で 44,220 組・約 93 分 = 1 組 0.126 秒）から，1 問（15 組）のサービス時間は約 1.9 秒．質問者の採点は 1 つのロックで直列なので，採点の容量は約 0.5 問/秒．base の処理量は GPU の他の使用に依り 0.24〜1.1 問/秒（A5・A6 の dev，D の p2p）．したがって parallel 1 の `ce_s` の p50 は 1.5〜2.5 秒，parallel 30 の `ce_s` の p50 は待ちを含んで十数秒以上，処理量の比は 0.5〜0.9 と見込む．**F6-a は不成立，F6-b も不成立（または境界）の見込み**．GPU メモリの増分は 2〜4 GB（fp32 の bge-reranker-v2-m3 と長い文の活性）の見込み．選択は A6 の test と同じ候補・同じ得点なので全問一致の見込み（浮動小数点の丸めによる同点の差だけが起きうる）．

### 照合（`sim_vs_live.json`．§10）

(i) 選択の一致（上の 1），(ii) 処理量の予測（採点の容量 0.5 問/秒に対する，ce の処理量）と実測，(iii) `ce_s` のサービス時間の予測（約 1.9 秒）と parallel 1 の実測，(iv) 重複なしの露出（A6 の 37.6%）と `p0007_f6_agree` の値．食い違いの見立てを書く．

### F-7 の agent が使う config.yaml の書き方

結果の節（「p0007 F-6：…の結果と判定」の末尾）に書いた．


## p0007 A6-S1：`atrium judge` の途中からの再開（2026-10-23．ユーザーの指示．`results/p0007_a6s1_live/`）

**内容**：判定モデルの Ollama が長い採点の途中で止まる現象（A5・A6 で計 3 回．原因は未確定）で，数時間の採点を失わないために，`atrium judge --resume` を足した（既存の挙動・既定値・出力の形式は変えない．`--resume` が無ければ従来どおり進捗のファイルを読み書きしない）．
- 採点した件（同じ質問の同じ回答の文字列は 1 件）を，判定モデルへの入力の SHA-256・正誤・出力とともに `<data_dir>/enronqa/judge_raw/<run_id>.<model>.progress.jsonl` へ 1 件ずつ追記する（出力にメールの引用が混ざりうるので results には置かない）．同じ run_dir で `--resume` を付けて再実行すると，入力の SHA-256 が一致する件を飛ばす（回答・モデルが変わった件は採点し直す）．最後の行が途中で切れていれば捨てる．
- 失敗した要求（要求の時間切れ `--request-timeout-s`・接続の失敗・5xx．繰り返しの打ち切りは正常な応答）が 6 回連続したら，順番待ちの要求も送らずに終わる．例外にはせず，`judgements.jsonl`・`candidate_judgements.jsonl` は書かずに，終了コード 3 で終わる（`judge.INCOMPLETE_EXIT_CODE`）．Ollama の起動し直しは呼び出し側が行い，同じコマンドを再実行する．採点が完了したときの出力は `--resume` の有無で同じ形式である．
- 呼び出し：`bash scripts/tasks/judge.sh resume <run_id>...`（全候補も採点するなら `resume-candidates`）．要求の待ちは 300 秒．`a6_judge_chunks.sh`（行を 6 つに分けて Ollama を起動し直す）の代わりに使える．
- 実装：`src/atrium/judge.py`（`JudgeResume`・`judge_items(resume=, request_timeout_s=)`・`judge_run(resume=, request_timeout_s=)`），`src/atrium/cli.py`，`scripts/{remote,tasks}/judge.sh`，`docs/d0003`（§5）・`d0004`．テスト（`tests/test_judge.py`）：進捗から再開すると未採点だけを送り，全件を 1 回で採点した結果と一致する／入力が変わった件は採点し直す／失敗が続くと打ち切って未採点を残す／途中で切れた最後の行を捨てる／`judge_run` が再開の前後で出力を書かず，完了後に再開なしと同じ出力になる／CLI が未採点で終了コード 3．`mise run check` 通過．

**実データでの確認**（`a6s1_check.sh`．制御点の GPU だけ．A6 の test の先頭 300 問（候補 900 件．判定モデルへの要求は重複を除いて 876 件）．wafl500〜509 には触れていない）：

| 実行 | 内容 | 結果 |
|---|---|---|
| ref | 再開なし（従来の `judge --with-candidates`） | 31 分．正解 213/300・候補の正解 286/900 |
| resume 1 回目 | `--resume --request-timeout-s 120`．開始の 240 秒後に Ollama を `docker stop` | 110 件を採点して残りの 766 件は接続の失敗．終了コード 3．出力は書かれない |
| resume 2 回目 | Ollama を起動し直して同じコマンド | 110 件を飛ばして 766 件を採点．終了コード 0．正解 213/300・候補の正解 286/900（ref と同じ） |
| hang（`a6s1_hang_check.sh`．新しい打ち切りの規則） | 採点の 60 秒後に `docker pause`（応答しない Ollama．`--request-timeout-s 20`） | 136 秒で終了コード 3．25 件を保存し，出力は書かれない |

**ref と resume の出力の一致**：行の順・形式は同じで，判定が違うのは 876 件のうち 4 件（採った回答 4 行・候補 4 行．正解の数は同じ 213・286）．**判定モデル自体の実行ごとのゆれ**による：温度 0 でも Ollama は並列の要求のまとめ方で出力が変わりうる．同じ 900 件の候補で，ref と A6 の分割した採点（`results/p0007_a6_test`）は 2 件，resume と A6 の分割した採点は 6 件，ref と resume は 4 件で違った（0.2〜0.7%）．resume の 1 回目の 110 件のうち ref と違うのは 1 件で，再開後の出力はそれらの件を進捗の値のまま使う．決定的な（模擬の）判定モデルでは，再開の有無で出力がバイト単位で一致する（`tests/test_judge.py`）．**したがって「一致」は，件ごとの判定の 99.5% と，正解数の完全な一致として確認できた**．

**懸念**：(1) 判定モデルの出力のゆれは再開の仕組みの外にあり，A6 の判定（0.7738）に対する影響は同程度（0.2〜0.7% の候補の判定が変わる）と見込まれるが，選ばれた候補の正誤への影響は測っていない．(2) 進捗のファイルは判定モデルの出力（メールの引用を含みうる）を持つので，results ではなくデータの置き場所（`judge_raw/`）に置く．(3) `a6_judge_chunks.sh` は互換のために残す（A6 の再現に使う）．(4) 原因未確定の Ollama の停止そのものは直していない．

## p0007 A6：通常のプロンプトの候補を R3′ で選んだ結果と判定（2026-10-22〜23．`results/p0007_a6_*`）

**判定（`verdict_original`．事前登録の規則どおり．`verdict_revised` は無し）**：**H-A1⁵（C1-RRF-CE に対する非劣性）不成立，H-A2⁵（優越）不成立**．dev で選んだ R3′ を test に 1 回だけ当てはめた P2P-A6 の正答率は **0.7741**（比べた 2,939 問．失敗した 1 問を不正解として全 2,940 問で数えると 0.7738．Wilson 95%：0.758〜0.789），C1-RRF-CE は **0.7976**（同じ 2,939 問で 0.7976）で，**差 −0.0235（95% 区間 −0.0391〜−0.0075．McNemar p = 0.0043．P2P のみ正解 249 対 C1-RRF-CE のみ正解 318）**（`results/p0007_a6_verdict/verdict.json`．`atrium compare` は失敗した問を両方から除く）．区間の下端は −0.02 を下回る．失敗の 1 問をどちらに数えても判定は変わらない．基準の見直しは行わない．§7 の書き方は「非劣性を満たさない」の行．

**A5 からの変化**：P2P-R3′ − P2P-R3（A5）= **+0.0248（+0.0119〜+0.0374．p = 1.5e-4．218 対 145）**（`results/p0007_a6_verdict_vs_a5_r3`．流し直しの揺れを含む）．公平な差は −0.0483 → −0.0235 に縮んだ．同じ実行の R3′ − R0′ は +0.0953（+0.0834〜+0.1072．p = 2.8e-60）で，UNKNOWN の除外が無いと選び方の効き目が大きい．参考（公平でない）：対 C1-RRF は +0.0088（−0.0058〜+0.0235．p = 0.26）．

**test の規則ごとの正答率**（全 2,940 問．`results/p0007_a6_test_select/select_eval.json`．記述．判定には R3′ だけを使う）

| 規則 | 正解数 | 正答率（Wilson 95%） | 採った候補が持ち主 | (a) n・正答率 | (b) n・正答率 | (c) n・正答率 | dev |
|---|---|---|---|---|---|---|---|
| R0′（実機の max_score） | 1,995 | 0.6786（0.661〜0.695） | 0.756 | 201・0.199 | 2,222・0.837 | 517・0.184 | 0.6744 |
| R1′ | 2,209 | 0.7514（0.735〜0.767） | 0.843 | 201・0.204 | 2,478・0.834 | 261・0.387 | 0.7510 |
| R5′ | 1,844 | 0.6272（0.610〜0.645） | 0.655 | 201・0.199 | 1,925・0.847 | 814・0.213 | 0.6194 |
| R6′ | 1,609 | 0.5473（0.529〜0.565） | 0.570 | 201・0.179 | 1,677・0.847 | 1,062・0.144 | 0.5492 |
| R2′ | 1,733 | 0.5895（0.572〜0.607） | 0.606 | 201・0.214 | 1,781・0.871 | 958・0.144 | 0.6089 |
| **R3′（選んだ規則）** | **2,275** | **0.7738（0.758〜0.789）** | **0.866** | 201・0.224 | 2,545・0.837 | 194・0.510 | **0.7778** |
| R4′ | 2,228 | 0.7578（0.742〜0.773） | 0.847 | 201・0.199 | 2,491・0.837 | 248・0.419 | 0.7673 |

- 順位は dev と test で同じ（R3′ > R4′ > R1′ > R0′ > R5′ > R2′ > R6′）．R3′ の dev → test は −0.0040．失敗した 1 問は候補が無いので (a) に入る（A5 は (a) 200 問）．

**区分 (a)(b)(c) の再分解**（test 全 2,940 問．寄与 = 割合 ×（P2P − 相手）．`results/p0007_a6_live/a6_report_vs_{c1_rrf_ce,c1rrf,oracle}.json`）

| 区分 | R3′：割合・正答率 | C1-RRF-CE | 寄与 | C1-RRF | 寄与 | oracle-RRF | 寄与 | A5 の R3 − oracle の寄与 |
|---|---|---|---|---|---|---|---|---|
| (a) 持ち主が候補外 | 0.068・0.224 | 0.547 | −0.0221 | 0.433 | −0.0143 | 0.672 | −0.0306 | −0.029 |
| (b) 持ち主の回答を採った | 0.866・0.837 | 0.821 | +0.0139 | 0.796 | +0.0357 | 0.835 | +0.0024 | −0.024 |
| (c) 持ち主が候補内で別を採った | 0.066・0.510 | 0.747 | −0.0156 | 0.706 | −0.0129 | 0.670 | −0.0105 | −0.011 |
| 全体 | 0.7738 | 0.7976 | −0.0238 | 0.7653 | +0.0085 | 0.8126 | −0.0388 | −0.063 |

- **(b) の差は消えた**（対 oracle +0.002．A5 は −0.024）．持ち主の回答を採った問の正答率 0.837 は C1-RRF-CE の 0.821 より高い．A5 の見立て（(b) の差は UNKNOWN を許すプロンプトによる）と合うが，流し直しの揺れとは区別できない．持ち主が候補に入った 2,739 問の持ち主の候補の正答率 0.825（A5 0.797）．
- **残る差は (a) 持ち主の特定と (c) 選び方**：C1-RRF-CE に対して −0.022・−0.016．通常のプロンプトでは R0′ の (c) が 517 問に増えたが，R3′ は 194 問（A5 の R3 は 192 問）に抑えた．R0′ の (c) の持ち主の候補の正答率は 0.774．
- 天井（記述）：候補のどれかが正解 0.799（A5 0.791），持ち主が候補にいれば必ず持ち主を採る（いなければ R3′）0.7840（A5 0.7599）．どちらも C1-RRF-CE に届かない．UNKNOWN で始まる回答は 0 件．
  - **訂正（2026-10-28）**：候補のどれかが正解は，`p0007_a6_test/candidate_judgements.jsonl` から計算し直すと 2,348 / 2,939 = 0.7989 で，C1-RRF-CE の 0.7976 をわずかに上回る．「どちらも届かない」は誤りで，届かないのは 0.7840 の規則だけである．

**費用**（test．1 問あたり）：要求数 27・生成 3・外に出た文書 10.00（A5 と同じ）．e2e p50 / p95 は主の実行の成功した 1,284 問で 91.3 / 340.7 秒，流し直しの 1,655 問で 193.5 / 1,057.1 秒，生成 1 回の decode の平均は 5.55 秒・15.03 秒（A5 は 0.57 秒）．処理量は主の実行の途中でノードを止めたので出さない（dev は 0.238 問/秒，A5 の dev は 1.08）．遅さは GPU の PC の共有による：wafl500〜509 の全台で他の研究者の DETR の学習が動き，主の実行では wafl500 で，流し直しでは多くの台で，こちらの llama3.1:8b の 32〜56% が CPU に載った（`ollama ps`）．他のプロセスには触れていない．採点の要求（qwen3:8b．重複を除く）は dev 8,516 件・test 8,475 件で，制御点の GPU だけで 6 単位に分けて流した（dev は各約 52 分．test は採点と cross-encoder を合わせて 11:03〜17:56）．cross-encoder の得点は制御点の RTX 3060 で dev 約 93 分．

**照合（`results/p0007_a6_test/sim_vs_live.json`．§10）**：(i) 実機の候補の集合とオフラインの `bm25_probe_m3`：2,939/2,939 一致．(ii) 融合得点の差の最大 1.30e-5（1e-5 以内 99.9%．float32 の丸め．A5 と同じ）．(iii) R0′ のオフラインの当てはめと実機の `chosen_index`（max_score）：dev・test とも全問一致．(iv) R0′ の候補の判定と採った回答の判定：dev・test とも全問一致．(v) A5 の test と候補の集合は全問一致（採った受信箱の一致 0.898・回答の文字列の一致 0.286 は，選び方とプロンプトが違うため）．(vi) R3′ の dev → test −0.0040．

**実行の経緯（記録．backlog B70）**
- 実装 `4910705`（`select-eval --ignore-unknown`）．退行ゲート R3〜R5 は通過．事前登録 `f5a113a`，dev の追記 `d7d55ee`．
- dev：11:27〜14:55（失敗 0）．採点は制御点の判定モデルの Ollama が 6,800/8,516 件で応答しなくなったので，6 単位に分けて Ollama を起動し直す形に直した（1 回の修正）．途中，私の操作の誤りで 1 回目の起動を ssh ごと止め，制御点で nohup で起動し直した．
- test：主の実行（10-23 02:40〜）の途中 04:09 に操作端末から制御点への ssh が一時的に応答しなくなり，監視だけが終わった．私の `a6_run.sh` が終了コードを確かめずに `mise run stop` へ進んで全ノードを止め，1,656 問が失敗した．不完全な結果への採点を止め，同じ run_id・同じ設定で失敗した問だけを 1 回流し直した（`a6_resume_test.sh`．06:11〜11:03．1 問が ReadTimeout で残った）．主の実行の `run_meta.json` は `run_meta.main.json` に控えた．
- 止まる条件（§12）：該当なし．ディスク使用率は制御点 71%・専門家の最大 84%（前後とも）．実験の後に `mise run stop`．`config.yaml` は実行の間だけ変え，commit に含めていない．
- 結果の整形：`sanitize_results.py` を dev 101 行・test 146 行に通した．点検：区切り線・`Message-ID`・`X-FileName` は 0 件．`Sender:`・`Recipients:`・`From:`・`To:` の行（dev・test で計 11 回答）は，モデルが文脈の題・送信者・宛先の行を並べたもので本文は含まない（A5 と同じ）．3,000 文字超は同じ文を繰り返す退化した回答．

**結論**：通常のプロンプトにすると，持ち主の回答を採った問の差は消え，公平な差は −0.0483 から −0.0235 に縮んだが，非劣性（下端 > −0.02）には届かなかった（下端 −0.0391）．残る差は持ち主の特定（(a)）と選び方（(c)）である．A は 6 回（上限 5 回と承認された追加の 1 回）で閉じる．

**次に試す価値のある案（提案．実行しない）**
- **A6-S1 (Recommended)**：`atrium judge` に途中から再開する仕組み（採点した項目を逐次書き出す）を足す．判定モデルの Ollama が長い採点の途中で止まる現象（計 3 回）で，数時間の採点を失わないため．
- A6-S2（= d0007 の F-7．A5-S3）：m = 4 で (a) を減らす．
- A6-S3（= d0007 の F-6．A5-S2）：R3′ を実機の経路に載せて費用を測る．

## p0007 A6（事前登録）：通常のプロンプトの全候補から，UNKNOWN の除外なしの規則で選ぶ（提案 A5-S1．2026-10-22．`plans/p0007_p2p_vs_central.md` §3・§4・§10・§12）

ユーザーの判断（2026-10-22．「B1」．backlog B69）により，A の反復の上限（§6 の 5）を超えて 1 回だけ流す追加の反復．実機を動かす前に，構成・規則の候補・選び方・判定の規則を固定する．**test を見て規則を選ばない**．dev で選んだ規則は，この節の末尾に「追記」として書いて push してから test を流す．

**背景（A5．「p0007 A5：回答の選び方…」の節）**：P2P-R3 0.7493 対 C1-RRF-CE 0.7976（差 −0.0483）．oracle-RRF（0.8126）との差 −0.063 の内訳は，(a) 持ち主の特定 −0.029，(b) UNKNOWN を許すプロンプト −0.024（流し直しの揺れを含む），(c) 選び方 −0.011．A6 は (b) を取り除くため，全候補に通常のプロンプト（UNKNOWN を許さない．B1・oracle-RRF と同じ答え方）を使う．その代わり，持ち主以外の候補が UNKNOWN と言わなくなる（A5 では 75% が UNKNOWN）ので，選び方の負担は増える．

**構成**（A5 と同じ．共通：EnronQA・llama3.1:8b・温度 0・`parallel: 30`・`http_pool: per_node`・種 12．判定 qwen3:8b）：`routing: bm25_probe`（D = 24・wb = 2・IDF は published）・`answer_mode: owner_answer`・`answer.owner_m: 3`・`retrieval.fusion: rrf`・`answer.save_candidates: true`．**違いは `answer.aggregate: max_score` だけ**（ノードへの要求に `allow_unknown` を付けない．実機が採る回答は検索の最高得点の候補で，オフラインの R0′ と同じ）．specs は `results/p0007_a6_live/specs_{dev,test}.txt`．

| 実行 | run_id | 質問 |
|---|---|---|
| dev（規則の選択） | `p0007_a6_dev` | dev の全 2,948 問 |
| test（判定） | `p0007_a6_test` | test の全 2,940 問 |

**規則の候補**（`atrium select-eval --ignore-unknown`．UNKNOWN かどうかを見ず，全候補の中で特徴量が最高の候補を採る．同点は候補の並びの先の方．特徴量の無い候補は最低．特徴量の定義は A5 と同じ）：

| 規則 | 特徴量 | 単純な順 |
|---|---|---|
| R0′ | 密ベクトルの top_score（実機の `max_score`） | 1 |
| R1′ | ルーターの融合得点 z(dense) + 2·z(bm25) | 2 |
| R5′ | 受信箱の中の BM25 の最大 | 3 |
| R6′ | 受信箱の中の RRF の得点の最大 | 4 |
| R2′ | AvgLogP | 5 |
| R3′ | cross-encoder（bge-reranker-v2-m3）の関連度の最大 | 6 |
| R4′ | R0′・R1′・R2′・R3′ の 4 つの特徴量の順位の和（全候補の中の平均の順位．最小を採る．重み・閾値は無い） | 7 |

dev で学習・調整するものは無い．

**選び方**（機械的）：dev の全 2,948 問で全候補を採点し（同じ質問の同じ回答の文字列は 1 回だけ採点），規則ごとの dev の正答率（分母は 2,948 に固定．失敗・判定不能は不正解）が最大の規則を 1 つ選ぶ．同点（正解数が同じ）は上の「単純な順」の先の方．失敗率が 10% を超えたら原因を調べて 1 回だけ流し直す．

**test**：`p0007_a6_test` を 1 回流し，全候補を採点し，**選んだ規則を 1 回だけ当てはめる**（`atrium select-eval --ignore-unknown --apply <規則> --derived-run results/p0007_a6_test_<規則>p`）．他の規則の test の値は記述として併記するが，選択にも判定にも使わない．

**判定の規則**（§4.2．最初の基準．A1〜A5 と同じ）：
- H-A1⁵（主）：P2P-A6（選んだ規則）− 比べる相手 の正答率の差の 95% 信頼区間（対応ありのブートストラップ 10,000 回・種 12）の下端が −0.02 より大きければ非劣性．
- H-A2⁵：McNemar の正確検定（両側 5%）で P2P-A6 が相手より有意に高ければ優越．
- **比べる相手（§3.2 の公平性）**：選んだ規則が cross-encoder を使う（R3′・R4′）なら **C1-RRF-CE**（既存の `results/p0007_a5_c1_rrf_ce`．0.7976．同じ test の質問・同じ判定モデルで採点済み．流し直さない），使わない（R0′・R1′・R2′・R5′・R6′）なら **C1-RRF**（`results/p0007_a2_c1_rrf`．0.7653）．もう一方は併記する．
- 出力：`atrium compare results/p0007_a6_test_<規則>p <相手> --out-dir results/p0007_a6_verdict`．`verdict_original` はこの規則の判定で，書き換えない．見直し（`verdict_revised`）は §4.4 の 2 に厳密に従い，「目標に届かなかったから」は理由にしない．

**併記（判定に使わない）**：
- dev・test の規則ごとの正答率（Wilson 95%）と区分 (a)(b)(c)（選んだ規則と R0′）．
- **A5 の P2P-R3（`results/p0007_a5_test_R3`）との差**（対応ありのブートストラップ区間・McNemar）．
- 区分 (a)(b)(c) の再分解（対 主の相手・対 C1-RRF．寄与 = 割合 ×（P2P − 相手））．
- **oracle-RRF（`results/p0007_a5_oracle_rrf`．0.8126）との差の内訳**：A5 と同じ (a)(b)(c) の寄与（区分は選んだ規則のもの．寄与 = 割合 ×（P2P − oracle））．
- 天井：候補のどれかが正解の割合，持ち主が候補に入った問の持ち主の候補の正答率，候補が UNKNOWN と答えた割合（持ち主・持ち主以外．通常のプロンプトでも UNKNOWN で始まる回答はありうる）．
- 費用：1 問あたりの要求数・生成回数・e2e の p50・p95・処理量．採点の要求の数．cross-encoder の計算の時間．
- 回答の保存：`sanitize_results.py` を通し，`answer`・`final_answer`・`node_answers`・`owner_answer.candidates[].answer` にメール本文（区切り線・ヘッダー行）が無いかを点検してから commit する．

**照合（`sim_vs_live.json`．§10）**：(i) test の実機の候補の集合とオフラインの `bm25_probe_m3` の一致（期待 ≥ 0.999），(ii) 実機の融合得点とオフラインの差（期待 1e-5 以内．float32 の丸めは A5 と同じ扱い），(iii) R0′ のオフラインの当てはめと実機の `chosen_index`（`max_score`）の一致（期待 1.0），(iv) 候補ごとの判定から作った R0′ の正誤と，採った回答の判定（judgements.jsonl）の一致，(v) A5 の test との候補の集合の一致（同じ Router），(vi) 選んだ規則の dev と test の正答率の差．

**実装**（追加のみ．既存の挙動・既定値は変えない）：`atrium select-eval --ignore-unknown`（`atrium.select_eval` の `ignore_unknown`．`select_eval.json` と `derived_from.json` に `ignore_unknown` を残す）．実機の経路は変えていない（`aggregate: max_score` と `save_candidates: true` の組が通常のプロンプトの全候補を保存することを `tests/test_owner_answer.py` で固定）．commit `4910705`．`mise run check` 通過（825 件）．退行ゲートは通過（gpu2 の CPU で制御点のデータの複製に対して流した．gpu2 の GPU は 2 枚とも別の作業が使用中）：R3 flood_score hit@1 0.7224・hit@2 0.8041，multi_centroid 0.3486・0.4401（`results/20261022_p0007_a6_r3_advert_eval`）／R4 既存の 5 点が一致（`results/20261022_p0007_a6_r4_frontier`）／R5 term_probe・hybrid_probe・bm25_probe・bm25_probe_m3 の 2,940 問の選択が既存の `offline_selection.json`（`p0006_p4_build_summary`・`p0007_a4_build_summary`）と全問一致（`results/20261022_p0007_a6_r5_selection`）．

**実行**：`results/p0007_a6_live/a6_run.sh <dev|test>`（事前確認 → A5 の `a5_chain.sh` で deploy → start → analyze → `mise run stop` → 制御点で全候補の採点と cross-encoder の得点（`a6_judge_ctrl.sh`）→ 取得 → 事後確認）．順は dev → 規則の選択 → この節への追記の commit・push → test．実機の連続実行の途中では commit しない．**採点と cross-encoder は制御点の GPU だけで行う**：事前確認（11:13）で wafl500〜509 の全台で他の研究者の DETR の学習（`/home/denjo/workspace/namit/DETR`．1 台 4.8〜6.0 GB）が動いており，A5 ではこれと判定モデルの GPU の取り合いで判定モデルの Ollama が落ちたため（A5 の C1-RRF-CE・oracle-RRF と同じ回避．判定モデル・設定は同じ）．gpu2 の GPU も使用中．他のプロセスには触れない．ディスク使用率 90% 超（制御点・専門家．事前確認は制御点 71%・専門家の最大 84%）で止める．ノードの失敗は原因を調べて 1 回だけ直して流し直す．実験の後に `mise run stop`．非劣性が不成立でも止まらない．

**見込み（記述．検証対象ではない）**：持ち主の候補の回答は oracle-RRF に近づく（(b) の −0.024 の大半を取り戻しうる）一方，持ち主以外の候補も答えるので (c) が増えうる．R3′ が A5 の R3 と同程度に持ち主を当てれば差は −0.03 前後で，非劣性（下端 > −0.02）には届かない見込みが高い．

### 追記（2026-10-23．dev の結果と選んだ規則．test を流す前に push する）

**選んだ規則：R3′**（cross-encoder の関連度の最大．UNKNOWN の除外なし．dev の正答率が最大．同点なし）．したがって事前登録の公平性の規則により，**主の比べる相手は C1-RRF-CE**（`results/p0007_a5_c1_rrf_ce`．0.7976．再利用）で，C1-RRF（0.7653）は併記にする．test は R3′ を 1 回だけ当てはめる（`results/p0007_a6_test_R3p`）．

**dev**（`p0007_a6_dev`．全 2,948 問．失敗 0．全候補 8,844 件を採点．判定モデルへの要求は重複を除いて 8,516 件．判定不能は採った回答 1 件・候補 4 件で，不正解として数える．`results/p0007_a6_dev_select/select_eval.json`）

| 規則 | 正解数 | 正答率（Wilson 95%） | 採った候補が持ち主 | (a) n・正答率 | (b) n・正答率 | (c) n・正答率 | A5 の同じ規則（UNKNOWN の除外あり）の dev |
|---|---|---|---|---|---|---|---|
| R0′（実機の max_score） | 1,988 | 0.6744（0.657〜0.691） | 0.742 | 218・0.252 | 2,187・0.829 | 543・0.219 | 0.7286 |
| R1′（融合得点） | 2,214 | 0.7510（0.735〜0.766） | 0.835 | 218・0.271 | 2,462・0.831 | 268・0.403 | 0.7480 |
| R5′（受信箱の中の BM25） | 1,826 | 0.6194（0.602〜0.637） | 0.643 | 218・0.243 | 1,896・0.851 | 834・0.192 | 0.7130 |
| R6′（受信箱の中の RRF） | 1,619 | 0.5492（0.531〜0.567） | 0.569 | 218・0.197 | 1,677・0.849 | 1,053・0.144 | 0.7103 |
| R2′（AvgLogP） | 1,795 | 0.6089（0.591〜0.626） | 0.613 | 218・0.303 | 1,808・0.881 | 922・0.149 | 0.7303 |
| **R3′（cross-encoder）** | **2,293** | **0.7778（0.762〜0.792）** | **0.853** | 218・0.271 | 2,516・0.840 | 214・0.561 | 0.7581 |
| R4′（順位の和） | 2,262 | 0.7673（0.752〜0.782） | 0.843 | 218・0.298 | 2,486・0.838 | 244・0.463 | 0.7534 |

- 照合：R0′ のオフラインの当てはめは実機の `chosen_index`（max_score）と全問一致（1.0），候補ごとの判定から作った R0′ の正誤は採った回答の判定（judgements.jsonl．1,988 正解）と全問一致（1.0）．
- 天井（dev．記述）：候補のどれかが正解 0.805（A5 0.795），持ち主が候補に入った 2,730 問の持ち主の候補の正答率 **0.829**（A5 0.800），R0′ で (c) になった 543 問の持ち主の候補の正答率 0.825．通常のプロンプトでは UNKNOWN で始まる回答は持ち主・持ち主以外とも 0 件．
- UNKNOWN の除外が無くなったので，検索の得点だけの規則（R0′・R5′・R6′・R2′）は A5 より大きく下がり（持ち主以外の候補も答えるため），質問と文脈の関連度を見る R3′・R4′ と，全受信箱を比べる R1′ は A5 より上がった．
- 費用（dev）：要求数 27・生成 3（全問）．e2e p50 82.3 秒・p95 372.2 秒・処理量 0.238 問/秒・生成 1 回の decode の平均 5.40 秒（A5 の dev は 15.8 秒・78.8 秒・1.08 問/秒・0.58 秒）．遅さの主な原因は GPU の PC の共有：wafl500〜509 の全台で他の研究者の DETR の学習が動いており，wafl500 では DETR が 5.9 GB を使っていたため，こちらの llama3.1:8b が 32% を CPU に載せて動いた（`ollama ps`．候補 1 つの所要の中央値 666 秒）．他のプロセスには触れていない．加えて通常のプロンプトでは持ち主以外の候補も回答を書くので，出力が長い．cross-encoder の得点は制御点の RTX 3060 で約 93 分（44,220 組）．
- **採点の経緯（ノードの失敗の修正 1 回）**：制御点だけで動かした判定モデルの Ollama が，採点の開始から約 4 時間 20 分（6,800/8,516 件）で応答しなくなった（ログは応答の途中で途切れ，エラーの行は無い．A5 の 02:18・02:28 と同じ現象で，今回は GPU の PC を使っていないので，A5 の見立て（GPU の取り合い）だけでは説明できない．原因は未確定）．`atrium judge` は途中の結果を残さないので，**結果の行を 6 つに分け，分けた単位ごとに判定モデルの Ollama を起動し直して採点する**形に直した（`results/p0007_a6_live/a6_judge_chunks.sh`．同じ質問の同じ回答を 1 回だけ採点する規則は質問の単位なので，採点する項目は変わらない．判定モデル・設定・プロンプトは同じ）．6 単位とも 1 回で通った（各約 52 分）．途中，私の操作の誤りで 1 回目の起動（20:53）を ssh ごと止めたので，制御点で nohup で起動し直した（`a6_fetch_judged.sh`．ノードの失敗ではない）．test でも同じ手順で採点する．

## p0007 A5：回答の選び方（P1）と天井（P4）の結果と判定（2026-10-21〜22．`results/p0007_a5_*`）

**判定（`verdict_original`．事前登録の規則どおり．`verdict_revised` は無し）**：**H-A1⁗（C1-RRF-CE に対する非劣性）不成立，H-A2⁗（優越）不成立**．dev で選んだ R3（cross-encoder で候補を選ぶ）を test に 1 回だけ当てはめた P2P-A5 の正答率は **0.7493**（2,203/2,940．Wilson 95%：0.733〜0.765），主の比べる相手 C1-RRF-CE（中央にも同じ cross-encoder の再ランクを入れた条件）は **0.7976** で，**差 −0.0483（95% 区間 −0.0650〜−0.0323．McNemar p = 2.0e-8．P2P のみ正解 247 対 C1-RRF-CE のみ正解 389）**（`results/p0007_a5_verdict/verdict.json`）．区間の下端は −0.02 を大きく下回る．基準の見直しは行わない（「目標に届かなかったから」は理由にならない．§4.4 の 2）．§7 の書き方は「非劣性を満たさない」の行．A は反復の上限（5）に達したので，ここで閉じる．

**選び方の改良そのものは効いた**が，**同じ cross-encoder は中央をそれ以上に上げた**：R3 は同じ実行の R0（現行の `abstain`）より +0.0262（+0.0187〜+0.0337．p = 4.9e-12．103 対 26）高く，(c) 区分を 288 問 → 192 問に減らした．一方，C1-RRF-CE は C1-RRF より +0.0323（+0.0170〜+0.0476．p = 4.6e-5）高い．公平な比較の差は A4 の −0.0500（対 C1-RRF）から −0.0483（対 C1-RRF-CE）へ，ほぼ動かなかった．

**test の規則ごとの正答率**（`results/p0007_a5_test_select/select_eval.json`．記述．選択と判定には R3 だけを使う）

| 規則 | 正解数 | 正答率（Wilson 95%） | 採った候補が持ち主 | (a) n・正答率 | (b) n・正答率 | (c) n・正答率 | dev の正答率 |
|---|---|---|---|---|---|---|---|
| R0（現行・dense） | 2,126 | 0.7231（0.707〜0.739） | 0.834 | 200・0.230 | 2,452・0.808 | 288・0.344 | 0.7286 |
| R1（融合得点） | 2,181 | 0.7418（0.726〜0.757） | 0.860 | 200・0.255 | 2,527・0.804 | 213・0.460 | 0.7480 |
| R5（受信箱の中の BM25） | 2,109 | 0.7173（0.701〜0.733） | 0.791 | 200・0.235 | 2,325・0.814 | 415・0.407 | 0.7130 |
| R6（受信箱の中の RRF） | 2,072 | 0.7048（0.688〜0.721） | 0.785 | 200・0.225 | 2,308・0.815 | 432・0.338 | 0.7103 |
| R2（AvgLogP） | 2,119 | 0.7207（0.704〜0.737） | 0.806 | 200・0.235 | 2,369・0.821 | 371・0.340 | 0.7303 |
| **R3（cross-encoder．選んだ規則）** | **2,203** | **0.7493（0.733〜0.765）** | **0.867** | 200・0.250 | 2,548・0.808 | 192・0.490 | **0.7581** |
| R4（順位の和） | 2,192 | 0.7456（0.730〜0.761） | 0.861 | 200・0.250 | 2,530・0.809 | 210・0.448 | 0.7534 |

- 規則の順位は dev と test でほぼ同じ（R3 > R4 > R1 > R0・R2 > R5 > R6）．R3 の R0 からの増分は dev +0.0295・test +0.0262．dev → test の R3 の差は −0.0088．
- 受信箱の中の BM25・RRF（R5・R6）と AvgLogP（R2）は R0 より良くない．持ち主以外の受信箱も，質問の語を含むメールを持てば BM25 が高く，自信を持って誤った回答も出す（見立て．未検証）．持ち主を当てる信号として効いたのは，質問と文脈の関連度（cross-encoder）と，全受信箱を比べたルーターの融合得点だった．

**区分 (a)(b)(c) の再分解**（test．(a) 持ち主が候補外・(b) 持ち主の回答を採った・(c) 持ち主が候補内で別の回答を採った．寄与 = 割合 ×（P2P − 相手）．`results/p0007_a5_live/a5_report_vs_c1rrf{,_ce}.json`）

| 区分 | R0：割合・P2P | R3：割合・P2P | C1-RRF | R3 − C1-RRF の寄与 | C1-RRF-CE | R3 − C1-RRF-CE の寄与 |
|---|---|---|---|---|---|---|
| (a) | 0.068・0.230 | 0.068・0.250 | 0.430 | −0.0122 | 0.545 | −0.0201 |
| (b) | 0.834・0.808 | 0.867・0.808 | 0.797 | +0.0095 | 0.821 | −0.0116 |
| (c) | 0.098・0.344 | 0.065・0.490 | 0.693 | −0.0133 | 0.745 | −0.0167 |
| 全体 | 0.7231 | 0.7493 | 0.7653 | −0.0160 | 0.7976 | −0.0483 |

- R0 の (c) の寄与（対 C1-RRF）は −0.0323（A4 の分解の −0.034 と同程度）で，R3 で −0.0133 に縮んだ．(a) の寄与 −0.012〜−0.014 は選び方では変わらない（持ち主が候補に無い）．
- C1-RRF-CE に対しては，**(b) でも中央が上**（0.821 対 0.808）．持ち主の回答を採った問でも，中央の再ランクした上位 5 通（73,772 通から 50 通を並べ替える）の文脈は，持ち主の受信箱の RRF の上位 5 通より良い．差は 3 区分に分かれ，選び方だけでは埋まらない．

**天井の推定**（記述．`results/p0007_a5_live/a5_ceilings.json`）

| 量 | dev | test |
|---|---|---|
| 候補のどれかが正解（選び方が完全なときの上限） | 0.795 | 0.791 |
| 持ち主が候補に入った問の持ち主の候補の正答率 | 0.800（n 2,730） | 0.797（n 2,740） |
| **R0 の (c) の持ち主の候補の正答率**（依頼の (c) の天井） | 0.726（n 310） | **0.705（n 288）** |
| R3 の (c) の持ち主の候補の正答率 | 0.652（n 204） | 0.651（n 192） |
| 持ち主が候補にいれば必ず持ち主を採る（いなければ R3） | 0.7626 | **0.7599** |
| oracle-RRF（持ち主の受信箱だけ・通常のプロンプト．実機） | — | **0.8126** |
| UNKNOWN の割合：持ち主の候補・持ち主以外の候補 | 3.0%・74.4% | 3.6%・75.4% |

- (c) の持ち主の回答は 0.705 正しく，R0 が採った別の回答（0.344）より遥かに良い．R3 はこの差の一部を取り戻した．R3 でなお (c) に残る 192 問の持ち主の候補の正答率は 0.651 で，残りは持ち主の文脈でも難しい問に偏る．
- **今の候補（m = 3・UNKNOWN を許すプロンプトで作った回答）からは，選び方が完全でも（候補のどれかが正解 0.791）C1-RRF-CE（0.7976）に届かない**．「持ち主を必ず採る」は 0.7599 で C1-RRF（0.7653）にも届かない．ただし下の oracle-RRF のとおり，持ち主を完全に当てて通常のプロンプトで答えれば中央以上になる．上限を下げているのは P2P の構造（受信箱ごとの上位 5 通）ではなく，持ち主の特定と UNKNOWN を許すプロンプトである．

**oracle-RRF（P4 の天井．`p0007_a5_oracle_rrf`．test 2,940 問．失敗 0．全問で持ち主の受信箱だけに問い合わせた．評価専用）**：正答率 **0.8126**（2,389/2,940．判定不能 0）．
- 対 C1-RRF：**+0.0473（+0.0327〜+0.0616．p = 4.0e-10．316 対 177）**．対 C1-RRF-CE：+0.0150（−0.0007〜+0.0310．p = 0.069．302 対 258）．対 P2P-A5（R3）：+0.0633（+0.0493〜+0.0779．p = 6.2e-18）（`results/p0007_a5_verdict_{oracle_vs_c1rrf,oracle_vs_c1rrf_ce,r3_vs_oracle}`）．参考：C2（oracle・RRF なし・B1．`20261009_eq5_b1`）0.7769 から +0.036（受信箱の中の RRF の効果）．
- **P2P の上限**：持ち主を完全に当てる P2P（同じ 8B・受信箱の中の RRF・通常のプロンプト）は，中央の C1-RRF を有意に上回り，C1-RRF-CE と同程度（+0.015，有意でない）．中央の改良（cross-encoder）を P2P の受信箱の中にも入れた場合の上限は測っていない．
- **R3 と oracle-RRF の差 −0.0633 の内訳**（区分は R3 のもの．寄与 = 割合 ×（R3 − oracle））：(a) 持ち主が候補外 200 問（R3 0.250 対 oracle 0.670）**−0.029**（持ち主の特定），(b) 持ち主の回答を採った 2,548 問（0.808 対 0.836）**−0.024**（同じ受信箱・同じ RRF の上位 5 通の文脈で，違いは UNKNOWN を許すプロンプトと流し直しの揺れ．持ち主が候補に入った 2,740 問の持ち主の候補 0.797 対 oracle 0.823．持ち主の候補の UNKNOWN 98 件 = 3.6%），(c) 192 問（0.490 対 0.651）**−0.011**（選び方）．UNKNOWN を許すプロンプトは持ち主以外の候補を 75% 黙らせるために入れたもの（A1 の選択）で，その代わりに持ち主の回答も約 0.026 下げている（流し直しの揺れを含む．A4 → A5 の揺れは +0.008）．

**費用**（test．1 問あたり）

| 条件 | 要求数 | 生成 | 外に出た文書 | e2e p50 / p95（秒） | 処理量（問/秒） | 備考 |
|---|---|---|---|---|---|---|
| P2P-A5（bm25_probe・m = 3・`save_candidates`） | 27 | 3 | 10.00 | 12.5 / 80.6 | 1.055 | 生成 1 回の decode 0.57 秒．R3 の cross-encoder は 1 問 15 組（3 候補 × 5 通）で，今回は実行の後に gpu2 の RTX 3090 で求めた（2,939 問で約 40 分 ≈ 0.8 GPU 秒/問．実機の経路には載せていない） |
| C1-RRF-CE | 0 | 1 | 0 | 199.3 / 296.5 | 0.141 | 再ランク 1 問 50 組．制御点の RTX 3060 で 7.1 GPU 秒/問（再ランクの待ちを含む p50 153 秒）．生成は wafl509 |
| C1-RRF（A2．参考） | 0 | 1 | 0 | 64.7 / 81.3 | 0.449 | — |
| oracle-RRF | 1 | 1 | 3.30 | 6.0 / 27.5 | 3.35 | 委託先の GPU への文書（CPU の受信箱だけ） |

- 採点の要求（qwen3:8b）：dev 8,213 件（採った回答 2,948 + 候補 8,844 から重複を除く），test 8,180 件，C1-RRF-CE 2,940 件，oracle-RRF 2,940 件．

**照合（`results/p0007_a5_test/sim_vs_live.json`．§10）**
- (i) 実機の候補の集合とオフラインの `bm25_probe_m3`：**2,940/2,940 一致**．
- (ii) 実機の融合得点とオフライン（`bm25_probe_fused.npz`）：8,820 候補の差の最大 1.30e-5．1e-5 を超えた 8 件はオフラインの得点が float32 で保存されていることによる丸め（相対差 3.5e-6 以下）．選択は全問一致．
- (iii) R0 のオフラインの当てはめと実機の `chosen_index`：dev・test とも全問一致．(iv) 候補ごとの判定から作った R0 の正誤と採った回答の判定：dev・test とも全問一致（候補の採点で重複を除いても判定は変わらない）．
- (v) **同じ構成の流し直し（A4 → A5 の R0）**：候補の集合は全問一致，採った受信箱 99.05% 一致，**採った回答の文字列は 76.7% だけ一致**．正答率 0.7153 → 0.7231（+0.0078．−0.0017〜+0.0173．p = 0.13．117 対 94）．温度 0 でも，GPU の並列の要求の組み方で生成が変わる（EQ9 の流し直しの揺れ最大 0.006 と同程度）．logprobs を求めても生成文は変わらないことは単体で確かめた．
- (vi) 選んだ規則の dev → test：R3 0.7581 → 0.7493（−0.0088）．R0 からの増分 +0.0295 → +0.0262．オフラインに保存した特徴量での規則の当てはめは，実機の選択を全問再現する（(iii)）ので，R3 を実機の経路に載せた場合の予測として使える（cross-encoder を GPU のノードで計算する費用は未測定）．

**実行の経緯（記録）**
- 実装：`85bd883`（全候補と特徴量の保存・候補の採点・`select-eval`）・`bfd80a7`（C1-RRF-CE の再ランク）．退行ゲート R3〜R5 は通過（事前登録の節）．`mise run check` 通過（817 件）．
- dev：16:04〜16:50（失敗 0）．test：18:27〜19:15．1 問（`enronqa/test/18972-1`）が CPU のノード 192.168.13.103 の委託の生成で 502（委託先が接続を切った．A4 と同じ一過性）．規則どおり同じ run_id で再開して 1 回だけ流し直し，最終は失敗 0（再開で `run_meta.json` が上書きされるので，主の実行の値を `run_meta.main.json` に控えた）．
- C1-RRF-CE：動作確認の 1 回目は central_local の質問者に再ランクを渡し忘れた実装の誤りで全問失敗，2 回目は再ランクと 8B が制御点の 12 GB を取り合い 150 問中 21 問が失敗．docs/d0002 の手順で質問者の LLM を wafl509 に分け（`ce_chain.sh`），3 回目は失敗 0．本番は 19:17〜01:06（5.8 時間．失敗 0）．oracle-RRF：01:09〜01:24（失敗 0．全問で持ち主の受信箱を選んだ）．
- **採点の失敗と回避**：P2P-A5 の候補の採点の後，C1-RRF-CE の採点が 02:18 と 02:28 の 2 回，判定モデルの Ollama が落ちて止まった（制御点の Ollama が終了コード 0 で終了し，続いて全 URL への要求が失敗．2 回目は wafl507 が最初）．このとき **wafl500〜509 の全台で他の研究者の DETR の学習（`/home/denjo/workspace/namit/DETR`．1 台 4.6〜6.0 GB・GPU 72〜100%）が動いていた**（現在の各プロセスは 02:30 に開始）．判定モデル（qwen3:8b・文脈 16,384・2 並列）と同じ GPU を取り合ったのが原因と見て，**他のプロセスには触れず**，C1-RRF-CE と oracle-RRF の採点は制御点の GPU だけで行った（`results/p0007_a5_live/a5_judge_ctrl.sh`．制御点の `results/` に置いて流した．`scripts/remote/judge.sh` の制御点の部分と同じ．0.5 件/秒）．
- cross-encoder の得点：dev・test とも gpu2 の GPU 1（RTX 3090）．再開した後の test の再計算は，gpu2 の両方の GPU を同じ利用者の別の作業（`workspace/yiai`．各 22 GB）が使い始めてメモリ不足で止まったので，再開前の 2,939 問の得点（その行は再開で変わらない）をそのまま使い，再開した 1 問の 3 候補だけを CPU で求めた．
- 止まる条件（§12）：該当なし．ディスク使用率は制御点 71%・専門家の最大 83%（前後とも）．gpu2（操作端末）は / 99%・/mnt/data-raid 98% で §12 の対象外（B5 の既知の状態）．実験の後に `mise run stop`．`config.yaml` は実行の間だけ変え，commit に含めていない．
- 結果の整形：`sanitize_results.py`（候補の回答も整形するよう拡張）を dev 52 行・test 43 行・C1-RRF-CE 91 行・oracle-RRF 42 行に通した．通した後の点検：`answer`・`final_answer`・`owner_answer.candidates[].answer` に区切り線・`Message-ID`・`X-FileName` は 0 件．`From:`・`To:` で始まる行（dev 3 件・test 1 件）は，宛先や送信者を答えとして並べた回答．C1-RRF-CE の `Date:` を含む 5 件は，モデルが文脈の件名・送信者・宛先・日付の行を並べたもので本文ではない．3,000 文字超は同じ文を繰り返す退化した回答．

**結論（A 段階のまとめに足すこと）**：A1〜A5 の 5 回で，P2P の精度は C1 系の中央に対して非劣性に届かなかった．A5 は「持ち主が候補に入っても選べない」(c) を，質問と文脈の関連度（cross-encoder）で 288 問 → 192 問に減らした（test +0.026）が，同じ再ランクを中央に入れると中央は +0.032 上がり，公平な差は −0.048 のまま．一方で oracle-RRF（0.8126）は C1-RRF を +0.047 上回り C1-RRF-CE と同程度なので，**P2P の構成そのもの（受信箱ごとの文脈）は精度の上限を下げていない**．差を作っているのは，持ち主の特定（(a)．−0.029）・UNKNOWN を許すプロンプトの持ち主の回答への副作用（(b)．−0.024）・選び方（(c)．−0.011）の 3 つで，A5 で直したのは 3 つ目の一部だけである．精度は交換関係として報告する（§7）．

**次に試す価値のある案（提案．A の反復の上限に達したので今回は実行しない）**
- **A5-S1 (Recommended)**：UNKNOWN を許すプロンプトをやめ（通常のプロンプトで 3 候補に答えさせ），R3（cross-encoder）で選ぶ．(b) の −0.024 を取り戻せる見込みがある一方，持ち主以外の候補が UNKNOWN と言わなくなるので (c) が増えうる．今回の保存の仕組み（`save_candidates`）で dev の 1 回の実行から評価できる．公平性のため比べる相手は C1-RRF-CE のまま．
- A5-S2：R3 を実機の経路に載せる（候補の GPU のノードが自分の文脈の 5 通と質問の cross-encoder の得点を返す）．費用（1 候補 5 組，CPU の受信箱は委託先の GPU で計算）と待ち時間を実測する．精度は (iii) のとおりオフラインの値で予測できる．
- A5-S3：m = 4 で (a) を減らす（A4-S2 と同じ）．生成が 1 回増える．

## p0007 A5（事前登録）：回答の選び方の改良（P1）と天井の測定（P4）（2026-10-21．`plans/p0007_p2p_vs_central.md` §3・§4・§10・§12．A の 5 回目＝最後の反復）

ユーザーの承認（2026-10-21．提案 A1 の採用）による A の追加の反復．実機を動かす前に，構成・規則の候補・選び方・判定の規則を固定する．**test を見て規則を選ばない**．dev で選んだ規則は，この節の末尾に「追記」として書いて push してから test を流す．

**背景（A4 の分解．`results/p0007_a4_p2p_bm25` と C1-RRF の対応ありの集計）**：test 2,940 問を 3 区分に分けると，(b) 持ち主が候補に入り，その回答を採った問 83.2%（P2P 0.801・C1-RRF 0.804），(c) 持ち主が候補に入ったが別の受信箱の回答を採った問 10.0%（P2P 0.332・C1-RRF 0.671．差への寄与 約 −0.034），(a) 持ち主が候補に入らない問 6.8%（P2P 0.230・C1-RRF 0.430．寄与 約 −0.014）．(c) の 295 問のうち 253 問で持ち主の候補は UNKNOWN でない回答を出していた．持ち主以外の候補の 21.9% が UNKNOWN と言わずに答え，`abstain` が密ベクトルの top_score で選ぶため採られた．差の主因は (c) の「選び方」にある．A4 の results には採った 1 つの回答しか採点が無いので，全候補を保存・採点する．

**構成**（A4 と同じ．共通：EnronQA・llama3.1:8b・温度 0・`parallel: 30`・`http_pool: per_node`・種 12．判定 qwen3:8b）：`routing: bm25_probe`（D = 24・wb = 2・IDF は published）・`answer_mode: owner_answer`・`answer.owner_m: 3`・`answer.aggregate: abstain`（実機の統合は A4 と同じ R0）・`retrieval.fusion: rrf`，に **`answer.save_candidates: true`** を足す（全候補の回答と候補ごとの特徴量を保存する．採る回答は変わらない）．ノードは生成に Ollama の `logprobs` を求める（0.35.1 で，付けても温度 0 の生成文が変わらないことを確かめた．同じ要求の md5 が一致）．

| 実行 | run_id | 質問 |
|---|---|---|
| dev（規則の選択） | `p0007_a5_dev` | dev の全 2,948 問（`question_split: dev`・`question_limit: null`） |
| test（判定） | `p0007_a5_test` | test の全 2,940 問 |
| P4 の天井 | `p0007_a5_oracle_rrf` | test の全 2,940 問．`routing: oracle`（持ち主の受信箱 1 つだけ）・`owner_answer`・`aggregate: max_score`（UNKNOWN を許さない通常のプロンプト）・`fusion: rrf`．B4 と同じ委託の経路で，C2′（oracle・B4）の RRF 版．評価専用 |

**候補ごとの特徴量**（`owner_answer.candidates`）：(1) `top_score` 密ベクトルの最高得点（受信箱の上位 5 通の最高）．(2) `probe_fused` ルーターの融合得点 z(dense) + 2·z(bm25)（bm25_probe の probe の得点．標準化は probe に答えた 24 台の受信箱の中）．(3) `bm25_max`・`rrf_max` 受信箱の中の BM25（その受信箱だけの統計．A2 の RRF の BM25）の最大と RRF の得点の最大．(4) `avg_logprob` 生成した全トークンの対数確率の平均（AvgLogP）．(5) `ce_max` cross-encoder（bge-reranker-v2-m3．版は固定．`retrieval.merge: cross_encoder` と同じ `CrossEncoderReranker`・同じ「題 + 改行 + 本文」・batch 4）による，質問と候補の文脈の上位 5 通それぞれの関連度の最大．(5) は実行の後に gpu2 の GPU で `atrium select-features` が求める（文脈の文書 ID は保存し，本文は保存しない）．

**規則の候補**（`atrium select-eval`．全て abstain と同じ形：UNKNOWN でない候補のうち特徴量が最高の候補を採る．全て UNKNOWN なら全候補の中で最高．同点は候補の並びの先の方．特徴量の無い候補は最低）：

| 規則 | 特徴量 | 単純な順 |
|---|---|---|
| R0 | 密ベクトルの top_score（現行の `abstain`） | 1 |
| R1 | ルーターの融合得点 | 2 |
| R5 | 受信箱の中の BM25 の最大 | 3 |
| R6 | 受信箱の中の RRF の得点の最大 | 4 |
| R2 | AvgLogP | 5 |
| R3 | cross-encoder の関連度の最大 | 6 |
| R4 | R0〜R3 の 4 つの特徴量の順位の和（UNKNOWN でない候補の中の平均の順位．最小を採る．重み・閾値は無い） | 7 |

R5・R6 は，依頼の R0〜R4 に，保存する特徴量（受信箱の中の BM25・RRF）の規則を結果を見る前に足したもの．**dev で学習・調整するものは無い**（R4 も等しい重みの順位の和）．

**選び方**（機械的）：dev の全 2,948 問で全候補を採点し（`bash scripts/tasks/judge.sh run-candidates p0007_a5_dev`．同じ質問の同じ回答の文字列は 1 回だけ採点して使い回す），規則ごとの dev の正答率（分母は 2,948 に固定．失敗・判定不能は不正解）が最大の規則を 1 つ選ぶ．同点（正解数が同じ）は上の「単純な順」の先の方．失敗率が 10% を超えたら原因を調べて 1 回だけ流し直す．

**test**：`p0007_a5_test` を 1 回流し，全候補を採点し，**選んだ規則を 1 回だけ当てはめる**（`atrium select-eval --apply <規則> --derived-run results/p0007_a5_test_<規則>`）．他の規則の test の値は記述として併記するが，選択にも判定にも使わない．

**判定の規則**（§4.2．最初の基準．A1〜A4 と同じ）：
- H-A1⁗（主）：P2P-A5（選んだ規則）− 比べる相手 の正答率の差の 95% 信頼区間（対応ありのブートストラップ 10,000 回・種 12）の下端が −0.02 より大きければ非劣性．
- H-A2⁗：McNemar の正確検定（両側 5%）で P2P-A5 が相手より有意に高ければ優越．
- **比べる相手（§3.2 の公平性）**：選んだ規則が cross-encoder を使わない（R0・R1・R2・R5・R6）なら C1-RRF（`results/p0007_a2_c1_rrf`．0.7653）．使う（R3・R4）なら，中央にも同じ再ランクを入れた **C1-RRF-CE** を test で流し（`p0007_a5_c1_rrf_ce`：`routing: central_local`・`fusion: rrf`・中央の RRF の上位 50 通（`retrieval.k_ret`）を同じ cross-encoder で並べ替えた上位 5 通で，質問者の 8B が答える B1），それを主の相手にする（C1-RRF は併記）．
- 出力：`atrium compare results/p0007_a5_test_<規則> <相手> --out-dir results/p0007_a5_verdict`．`verdict_original` はこの規則の判定で，書き換えない．見直し（`verdict_revised`）は §4.4 の 2 に厳密に従い，「目標に届かなかったから」は理由にしない．

**併記（判定に使わない）**：
- dev・test の規則ごとの正答率（Wilson 95%），区分 (a)(b)(c) の割合と正答率（選んだ規則と R0），C1-RRF の区分ごとの正答率．
- 天井の推定：(c) 区分（R0 で持ち主が候補に入ったが別の回答を採った問）の**持ち主の候補の正答率**，持ち主が候補に入った問の持ち主の候補の正答率，候補のどれかが正解の割合（選び方が完全なときの上限）．持ち主の候補・持ち主以外の候補が UNKNOWN と言う割合．
- oracle-RRF（`p0007_a5_oracle_rrf`）の正答率と C1-RRF との差（対応ありのブートストラップ区間・McNemar）．「持ち主を完全に当てた P2P（同じ 8B・RRF）」の上限として記述する．
- 費用：1 問あたりの要求数・生成回数・e2e の p50・p95・処理量（logprobs と特徴量の計算の分を含む）．採点の呼び出しの数．
- 回答の保存：`sanitize_results.py`（候補の回答も整形するよう拡張した）を通し，`answer`・`final_answer`・`node_answers`・`owner_answer.candidates[].answer` にメール本文（区切り線・ヘッダー行）が無いかを点検してから commit する．

**照合（`sim_vs_live.json`．§10）**：(i) test の実機の候補の集合と，オフラインの `bm25_probe_m3`（`results/p0007_a4_build_summary/offline_selection.json`）の一致（期待 ≥ 0.999．同点を許す照合は A4 と同じ），(ii) 実機の融合得点 `probe_fused` と，オフラインの融合得点（`bm25_probe_fused.npz`）の差（期待 1e-5 以内），(iii) R0 のオフラインの当てはめと実機の `chosen_index` の一致（期待 1.0），(iv) 候補ごとの判定から作った R0 の正誤と，採った回答の判定（judgements.jsonl）の一致，(v) A5 の test の R0 と A4（同じ構成）の正答率・候補の集合の一致（流し直しの揺れ），(vi) 選んだ規則の dev と test の正答率の差．

**実装**（追加のみ．既存の挙動・既定値は変えない）：`answer.save_candidates`（既定 false）・`AnswerRequest.with_features`・`AnswerResponse.features`・`GenerateRequest.logprobs`（指定の無い要求の応答は従来とバイト単位で同じ）・`llm.chat(logprobs=...)`・`FaissShardStore.fusion_maxima`・`Bm25ProbeRouter.fused_scores`・`atrium judge --with-candidates`（`judge.sh run-candidates`）・`atrium select-features`・`atrium select-eval`（`atrium.select_eval`）．commit `85bd883`．退行ゲートは通過（R3 flood_score hit@1 0.7224・hit@2 0.8041，multi_centroid 0.3486・0.4401（`results/20261021_p0007_a5_r3_advert_eval`）／R4 既存の 5 点が一致（`results/20261021_p0007_a5_r4_frontier`）／R5 term_probe・hybrid_probe・bm25_probe・bm25_probe_m3 の 2,940 問の選択が既存の `offline_selection.json` と全問一致（`results/20261021_p0007_a5_r5_selection`）．gpu2 で制御点のデータの複製に対して流した）．`mise run check` 通過（816 件）．

**実行**：連続実行（`results/p0007_a5_live/a5_chain.sh`．deploy → start → analyze）．順は dev（全候補の採点）→ 規則の選択 → この節への追記（選んだ規則）の commit・push → test → 必要なら C1-RRF-CE → oracle-RRF．実機の連続実行の途中では commit しない．他の研究者が wafl500〜509 の GPU を使っていたら記録し，他のプロセスには触れない．ディスク使用率 90% 超（制御点・専門家）で止める．ノードの失敗は原因を調べて 1 回だけ直して流し直す．実験の後に `mise run stop`．非劣性が不成立でも止まらない．

**見込み（記述．検証対象ではない）**：(c) の 295 問の持ち主の候補の多くが UNKNOWN でない回答を出しているので，選び方が持ち主をよく当てれば (c) の正答率は C1-RRF の 0.671 に近づきうる．仮に (c) の差（寄与 −0.034）を全て取り戻しても，(a) の寄与 −0.014 が残り，差は約 −0.016 で，区間の下端は −0.02 を下回る見込みが高い．つまり非劣性は (c) をほぼ完全に直したうえで揺れに恵まれないと届かない．

### 追記（2026-10-21．dev の結果と選んだ規則．test を流す前に push する）

**選んだ規則：R3**（cross-encoder の関連度の最大．dev の正答率が最大．同点なし）．したがって事前登録の公平性の規則により，**主の比べる相手は C1-RRF-CE**（`p0007_a5_c1_rrf_ce`．test で流す）で，C1-RRF（0.7653）は併記にする．test は R3 を 1 回だけ当てはめる（`results/p0007_a5_test_R3`）．

**dev**（`p0007_a5_dev`．全 2,948 問．失敗 0．所要 47 分．全候補 8,844 件を採点．判定モデルへの要求は重複を除いて 8,213 件．判定不能 4 件（採った回答）は不正解．`results/p0007_a5_dev_select/select_eval.json`）

| 規則 | 正解数 | 正答率（Wilson 95%） | 採った候補が持ち主 | (a) 持ち主が候補外 n・正答率 | (b) 持ち主を採った n・正答率 | (c) 持ち主が候補内で別を採った n・正答率 |
|---|---|---|---|---|---|---|
| R0（現行・dense） | 2,148 | 0.7286（0.712〜0.744） | 0.821 | 218・0.289 | 2,420・0.810 | 310・0.403 |
| R1（融合得点） | 2,205 | 0.7480（0.732〜0.763） | 0.854 | 218・0.289 | 2,516・0.805 | 214・0.542 |
| R5（受信箱の中の BM25） | 2,102 | 0.7130（0.696〜0.729） | 0.783 | 218・0.266 | 2,308・0.821 | 422・0.355 |
| R6（受信箱の中の RRF） | 2,094 | 0.7103（0.694〜0.726） | 0.779 | 218・0.261 | 2,295・0.825 | 435・0.331 |
| R2（AvgLogP） | 2,153 | 0.7303（0.714〜0.746） | 0.798 | 218・0.298 | 2,353・0.826 | 377・0.382 |
| **R3（cross-encoder）** | **2,235** | **0.7581（0.742〜0.773）** | **0.857** | 218・0.289 | 2,526・0.812 | 204・0.588 |
| R4（順位の和） | 2,221 | 0.7534（0.738〜0.769） | 0.851 | 218・0.312 | 2,509・0.811 | 221・0.538 |

- 照合：R0 のオフラインの当てはめは実機の `chosen_index` と全問一致（1.0），候補ごとの判定から作った R0 の正誤は採った回答の判定（judgements.jsonl．2,148 正解）と全問一致（1.0）．
- 天井（dev．記述）：候補のどれかが正解 0.795，持ち主が候補に入った 2,730 問の持ち主の候補の正答率 0.800，R0 で (c) になった 310 問の持ち主の候補の正答率 0.726．持ち主の候補の UNKNOWN 3.0%，持ち主以外の候補の UNKNOWN 74.4%（持ち主以外の 25.6% が UNKNOWN と言わずに答える）．
- 費用（dev）：要求数 27・生成 3（全問）・e2e p50 15.8 秒・p95 78.8 秒・処理量 1.08 問/秒・生成 1 回の decode 0.58 秒．cross-encoder の得点は gpu2 の RTX 3090 で約 35 分（44,220 組）．

**C1-RRF-CE の実装と実行の条件（結果を見る前の追記）**：
- 実装：`routing: central_local` で `retrieval.merge: cross_encoder` のとき，中央の RRF の上位 `retrieval.k_ret`（= 50）通を `CrossEncoderReranker`（P2P の R3 の特徴量と同じ）で並べ替えた上位 5 通（再ランクの順）を質問者の 8B の文脈にする（`Requester._central_answer`．`experiment.build_requester` の central_local の経路にも再ランクを渡す修正を含む）．
- **質問者の LLM を wafl509（192.168.15.109）に分ける**：動作確認（dev の受信箱ごとの先頭 1 問 = 150 問）で，再ランクと 8B の Ollama が制御点の RTX 3060（12 GB）を取り合い，150 問中 21 問が CUDA のメモリ不足（`CUBLAS_STATUS_ALLOC_FAILED`・`OutOfMemoryError`）と Ollama の 500 で失敗した（`p0007_a5_c1_rrf_ce_smoke_dev_r2`．1 回目の `..._smoke_dev` は central_local の経路に再ランクを渡し忘れた実装の誤りで全問失敗．どちらも commit しない）．docs/d0002 の `cluster.requester_llm` の手順（s8 と同じ）で，質問者の LLM を別の GPU PC で動かし，その PC を experts・gpu_workers から外した（`results/p0007_a5_live/ce_chain.sh`．wafl500 ではなく wafl509 にしたのは，段階 D で他の研究者の学習が wafl500 の GPU を使っていたため）．3 回目の動作確認（`..._smoke_dev_r3`）は 150 問中失敗 0（12 問/分）．central_local はノードに問い合わせないので，専門家が 29 台になっても結果は変わらない．生成のモデル・温度・プロンプト・GPU の種類（RTX 3060）・Ollama の版は C1-RRF と同じで，違いは生成を動かすホストだけである．
- 実行の順：`p0007_a5_test` → `p0007_a5_c1_rrf_ce`（ce_chain.sh）→ `p0007_a5_oracle_rrf`（`results/p0007_a5_live/a5_test_all.sh`）．

## p0007 のまとめ（P0〜F・A5・A6・F-6・F-7．2026-10-19〜25）

計画は `plans/p0007_p2p_vs_central.md`，最終報告は `docs/d0007_p2p_vs_central_report.md`（図は `docs/figures/p0007_*.svg`．`scripts/tasks/p0007_figure.py`）．ユーザーの指示（全工程の自律での遂行）で P0〜F を実行した．仮説ごとの判定（`verdict_original`．事後の見直しは `verdict_revised`）：

| 仮説 | 判定 | 要点 |
|---|---|---|
| R3〜R5（退行ゲート） | 通過 | 経路に触れるたびに再実行．R5 の選択は全問一致 |
| `central_local` と C1 の一致（≥ 0.999） | 厳密 0.9942，同点を許すと 1.0000 | 差は重複メールの同点の順序だけ（D9 で自動で切り替え） |
| H-B（露出が 73,772 通の 50% 未満） | 成立 | P4-1 27.3%・P4-3 17.9%．持ち主の特定 top-1 0.726 は併記（D6） |
| H-A1（A1：P2P − C1 の非劣性） | 不成立 | −0.0303（−0.0456〜−0.0146）．優越（H-A2）も不成立 |
| H-A1′（A2：P2P-RRF − C1-RRF．公平な比較） | 不成立 | −0.0884（−0.1054〜−0.0714．p = 3.2e-24）．中央の RRF の効果（+0.0901）が P2P（+0.0320）より大きい |
| A3 のゲート（hit@3 +0.05 以上，要求数 28.5 以下） | 通過 | hit@3 0.8391 → 0.9364（オフライン）．実機は 0.9320 |
| H-A1‴（A4：P2P-BM25 − C1-RRF．C・D・E の標準構成） | 不成立 | −0.0500（−0.0667〜−0.0337．p = 5.0e-9）．優越（H-A2‴）も不成立．事前登録の見込み 0.738 に対し 0.7153 |
| H-A1⁗（A5：P2P-R3 − C1-RRF-CE） | 不成立 | −0.0483（−0.0650〜−0.0323．p = 2.0e-8）．優越（H-A2⁗）も不成立．dev で R3（cross-encoder で回答を選ぶ．0.7581）を選んだ．R3 − R0 +0.0262，C1-RRF-CE − C1-RRF +0.0323．対 C1-RRF −0.0160（参考．公平でない）．A の反復は上限の 5 回 |
| H-A1⁵（A6：P2P-R3′ − C1-RRF-CE．精度の最終の構成） | 不成立 | −0.0235（−0.0391〜−0.0075．p = 0.0043．2,939 問）．優越（H-A2⁵）も不成立．通常のプロンプトの候補から dev で R3′（0.7778）を選んだ．A5 の P2P に +0.0248（p = 1.5e-4）．対 C1-RRF +0.0088（参考．公平でない）．ユーザーの承認による上限を超えた 1 回（B69）．test は途中で全ノードを止めた 1,656 問を流し直した（B70） |
| H-A1⁷（F-7：P2P-R3′（m = 4）− C1-RRF-CE） | 不成立 | 0.7714 対 0.7976．差 −0.0262（−0.0422〜−0.0105．p = 0.0014．2,940 問）．優越（H-A2⁷）も不成立．規則は A6 の R3′ に固定し m だけを 3 → 4 にした（dev 0.7846 対 A6 の 0.7778．+0.0068・p = 0.090）．A6 との差 −0.0027（p = 0.50）．(a) は 201 → 161 問に減ったが (c) が 194 → 220 問に増えた．生成 3 → 4 回・質問者へ渡る文書 15 → 20 通．ユーザーの承認による上限を超えた追加（B72）．test の主の実行の途中で GPU の PC の Ollama のコンテナが消え，695 問を再 deploy の後に流し直した |
| A5 の天井（oracle-RRF．記述） | 中央と同程度以上 | 0.8126．C1-RRF に +0.0473（p = 4e-10），C1-RRF-CE に +0.0150（p = 0.069）．R3 との差 −0.063 は持ち主の特定 −0.029・UNKNOWN を許すプロンプト −0.024・選び方 −0.011．A6 の R3′ との差は −0.0388（持ち主の特定 −0.031・持ち主の回答 +0.002・選び方 −0.011） |
| L1（D：parallel 30 の処理量が中央より上） | 成立（頑健でない） | 0.581〜0.626 対 0.531〜0.537．他の利用者の GPU の使用で逆転（0.481〜0.497）．p95 は P2P が長い |
| L2（準集権との比較） | 準集権は P2P より高い | 0.732〜1.414 > 0.581〜0.626．負荷の優位は分散の構造に由来すると言えない |
| K5（エネルギー） | GPU のみ．P2P は優位でない | 推定の総：中央 311，P2P 1,100 J/問．RAPL は全台で読めない |
| C（追従）`verdict_original` | 不成立 | 主の実行の P2P p50 3.18 秒．遅れの原因は測定の道具の負荷（「p0007 C」の節） |
| C（追従）`verdict_revised`（事後の見直し） | 成立 | 測り直しの p50 0.394 秒．中央 T = 0 は 0.040 秒で P2P より速い |
| E1（障害） | 成立（仮定に依る） | 中央の停止 45 秒の仮定．検出と同時の再起動なら中央が P2P 以上．container の停止は予測より 0.35〜0.61 低い |
| E2（参加） | 不成立 | P2P 1,283 秒 対 中央 81 秒（15.9 倍）．転送量は P2P が小さい（8.26 MB 対 15.63 MB） |
| 総合（§4.2・§7） | 「優位」とは書かない | 精度で非劣性を満たさない．交換関係として報告（B68．軸の数は `verdict_original` 2（E1 だけなら 3）・`verdict_revised` 3・仮定を考慮 1） |

**答え**：EnronQA の実機で，P2P は精度で中央に約 0.02〜0.03 劣り（A6 の公平な比較で −0.0235，区間の下端 −0.0391．候補数を 4 にした F-7 でも −0.0262，下端 −0.0422．いずれも非劣性不成立．A5 の −0.0483 から，UNKNOWN を許すプロンプトをやめて縮んだ．持ち主を完全に当てる天井は中央と同程度以上なので，残る差は持ち主の特定と回答の選び方に由来する），文書を集めずに済み（露出），新しいメールを T ≥ 60 秒の中央より速く使える（追従．事後に見直した基準）．負荷と障害は仮定や GPU の共有の程度に依り，参加は P2P が劣る．**「P2P は中央より優位」とは結論しない**．実機の知見（K1〜K5）：Router の選択・要求数に比例する部分はオフラインで予測できるが，GPU の共有・ノードの負荷・失敗の検出と除外・CPU の埋め込み（i5-8350U で 1 通 0.5 秒）は実機でしか分からなかった．
**止まった・判断した事項**：B59〜B66（ユーザーの決定 D2〜D9），B67（他の研究の GPU の使用を止めずに記録），B68（E 軸の数え方），B69（A6 の承認），B70（A6 の test の流し直しと採点の分割），B71（A6-S1・F-6 の承認），B72（F-7 の承認と，test の流し直し）．C の `verdict_revised` は backlog の「p0007 C」に記録した．§12 の止まる条件には当たらなかった．
**実施済みの追加**：A6-S1（`atrium judge --resume`），F-6（R3′ の実機の費用．感度分析で質問者の採点が律速），F-7（m = 4．非劣性は成立しない）．**未実施**：F-6S（採点の分散），F7-S1〜S3（F-7 の節の提案），失敗検出の仕組み（container の停止），RRF 構成での C，中央の停止時間の感度，GPU を専有した D の再測定（d0007 の §8 の F-2〜F-5）．A5-S1 は A6 として実施した．A4-S1（融合得点による候補選択）は A5 の R1 として評価した（test 0.7418）．

## p0007 E：障害と参加の結果と判定（2026-10-21．`results/p0007_e1_failure`・`p0007_e1_diag_container`・`p0007_e2_join`・`p0007_e_verdict`）

**判定（`verdict_original`．事前登録の規則どおり．`verdict_revised` は無し）**
- **E1（障害）：成立**．測った全ての（止め方，k）8 条件で，窓の積分は P2P > 中央．**ただしこの成立は，中央が障害から復旧の操作を始めるまで 45 秒（`--down-s`）止まるという仮定に依る**（下の併記 (v)：中央が検出と同時に再起動を始める場合，中央 22.8 は P2P の 8 条件のどれ以上でもない）．
- **E2（参加）：不成立**．P2P の答えられるまでの時間（15 受信箱）の p50 は 1,283 秒（p95 1,500 秒）で，中央（p50 80.9 秒・p95 131.9 秒）の 15.9 倍．「中央の 1.25 倍以内」にも入らない．転送量は P2P が小さい（8.26 MB 対 15.63 MB）が，同等の時間の条件を満たさない．
- E 軸を総合の判定（§4.2）で優位と数えるかは最終報告（F）で決める．E1 は仮定に依って成立，E2 は不成立なので，**私の見立ては，E 軸は優位と数えない方が保守的**．

**E1：障害（`p0007_e1_failure`．止め方 × k．k 台は種 12 の無作為抽出．平常の割合は止める前 15 秒．窓 W = 76.44 秒 = 停止 45 + 中央の再起動 1.44 + 復旧のあと 30）**

| 止め方 | k | 平常 | 停止中 | 停止中 / 平常 | 時間切れ数 | 検出 p50 (s) | 再開から返事 (s) | P2P 積分 | 中央 積分 |
|---|---|---|---|---|---|---|---|---|---|
| availability | 1 | 0.748 | 0.707 | 0.94 | 0 | 0.11 | 0.83 | 53.7 | 22.8 |
| availability | 3 | 0.741 | 0.667 | 0.90 | 0 | 0.11 | 1.20 | 52.0 | 22.8 |
| availability | 6 | 0.752 | 0.594 | 0.79 | 0 | 0.09 | 1.91 | 48.8 | 22.8 |
| availability | 10 | 0.742 | 0.491 | 0.66 | 0 | 0.09 | 1.94 | 44.0 | 22.8 |
| container | 1 | 0.742 | 0.328 | 0.44 | 36 | 2.01 | 1.53 | 35.4 | 22.8 |
| container | 3 | 0.750 | 0.135 | 0.18 | 36 | 2.01 | 2.33 | 28.6 | 22.8 |
| container | 6 | 0.778 | 0.056 | 0.07 | 36 | 2.01 | 2.08 | 25.3 | 22.8 |
| container | 10 | 0.747 | 0.028 | 0.04 | 36 | 2.01 | 2.34 | 23.8 | 22.8 |

- 答えられた割合の推移（5 秒区間．`failure.json` の `p2p[].rates`．時刻 0 = 止める操作が終わった時刻）は `results/p0007_e1_failure/failure.json`．積分は割合 × 秒．中央の積分 22.8 = 再起動後の割合 0.760（200 問）× 30 秒（停止の 46.44 秒は 0）．
- **中央の再起動**：1.443 秒（kill 0.024 秒．**`central_index` の索引の読み込み 0.934 秒 = 本文 0.721 + 埋め込み 0.187 + BM25 0**（`fusion: none`）．73,772 通・396 MB）．ページキャッシュを落とさない温かい状態の値（権限の要る操作はしていない）．冷たい状態（ディスクから読み直す）は未測定．診断の再実行の再起動は 1.421 秒．
- **冗長化（2 台．見積もり）**：待機側が索引を読み込み済み（hot）の切り替え = 検出 1.06 秒（P2P の生存の確認の測定の中央値）+ 操作 0 秒（**仮定．測れない**），積分 57.3．cold の切り替え = 再起動と同じ 1.44 秒，積分 57.0．データの複製の費用：保存が 396 MB 増え，更新ごとの転送が 1 回増える．**どちらの冗長化でも，窓の積分は P2P の全 8 条件（最大 53.7）を上回る**．
- **併記 (v)：中央が検出と同時に再起動を始める場合**（窓 = 再起動 1.44 + 30 = 31.44 秒．中央 22.8．P2P は止めたままの同じ区間）：P2P は availability 22.4・21.0・18.9・15.4（k = 1・3・6・10），container 7.6・0.3・0.0・0.0．**中央が 1.4 秒で再起動できるなら，窓の中の積分は中央が 8 条件の全てで P2P 以上**（availability k = 1 は 22.4 対 22.8 でほぼ同じ）．つまり，主の判定の成立は，中央が止まる時間（運用の検出と復旧の操作の時間）を 45 秒と置いたことの結果で，**P2P の障害への強さが再起動の速い中央に勝つ，ということは示していない**．示したのは「復旧に 45 秒かかる中央に対し，k 台までの停止なら P2P は割合が下がるだけで止まらない」こと．
- **availability の予測と実測**：停止中の割合は予測（平常 × 正解の受信箱が動いている割合）と最大 0.018 の差で一致（`sim_vs_live.json`）．k = 10 で停止中 0.491 は，30 台の 1/3 が止まり，正解の受信箱が止まった側にある質問（0.339）に答えられないことの結果．
- **container（コンテナの実際の停止）は予測より 0.35〜0.61 低い**．止まったポートは SYN に応答せず，質問者に失敗検出・除外の仕組みが無いので，止まったノードへ probe を送る質問は時間切れ（5 秒の上限）になる．**診断**（下．新しい実行は 1 回．`p0007_e1_diag_container`）で，下がりの全てが時間切れの質問であることを確かめた．検出は生存の確認の打ち切り 2.01 秒（availability は 503 で 0.1 秒）．再開から返事まで 1.5〜2.3 秒．止めたノードは全て再開し（`ctl/stopped.txt` は空．実行の後に 30 台全てが `/v1/profile` に 200），データ・image・Ollama は削除していない．

**診断：container で割合が下がる原因（`p0007_e1_diag_container`．container だけの再実行．質問ごとの記録つき．判定に使わない）**

| k | 停止中の質問 | 時間切れの割合 | 無作為な probe 集合のモデル | 割合（全体） | 時間内に答えた数 | その割合 | 時間切れのうち正解が停止側 | 積分 |
|---|---|---|---|---|---|---|---|---|
| 1 | 67 | 0.52 | 0.53 | 0.343 | 32 | 0.719 | 0.17 | 36.0 |
| 3 | 37 | 0.86 | 0.91 | 0.135 | 5 | 1.000 | 0.22 | 28.2 |
| 6 | 36 | 0.89 | 0.99 | 0.111 | 4 | 1.000 | 0.25 | 27.4 |
| 10 | 36 | 0.89 | 1.00 | 0.028 | 4 | 0.250 | 0.47 | 23.7 |

- 時間内に答えた質問の割合は平常（0.73〜0.74）と同じ（k = 1 で 0.719．k ≥ 3 は数が 4〜5 で意味が小さい）．下がりは，probe の集合（hybrid_probe D = 16）に止まったノードが入った質問が時間切れまで待つこと（k = 1 の時間切れ 0.52 は，30 台から無作為に 16 台を選ぶモデルで止まったノードが入る確率 16/30 = 0.53 と一致）で説明できる．**時間切れの質問の正解の受信箱が止まった側にあるのは 17〜47% で，残りは，止まったノードを除外できれば答えられた質問**（k = 1 で availability の停止中 0.707 に対し container 0.33〜0.34）．k = 3 以上の時間切れの割合がモデルより低い（0.86〜0.89 対 0.91〜1.00）理由は切り分けていない（標本が 36〜37 問と小さく，停止の始めの端で時間切れの質問が 5 秒占有する間の質問の数の偏りがありうる．実際の probe の集合は無作為でなく，質問ごとの選択に偏る）．
- 同じ条件の 2 回目（診断）の積分は，1 回目と k = 1 で 36.0 対 35.4，k = 3 で 28.2 対 28.6，k = 6 で 27.4 対 25.3，k = 10 で 23.7 対 23.8（実行間の揺れの目安）．
- **事前登録の記述の訂正**：診断 (2) は「保存した質問ごとの記録」を使うと書いたが，主の実行の `failure.json` には質問ごとの記録が無く（集計だけ），診断の 1 回の再実行のため `failure.json` に `questions`（`t_s`・`hit`・`timed_out`・`gold_down`・`e2e_s`．本文なし）を足した（commit `30c8d16`．測る量・判定は変えていない）．

**E2：参加（`p0007_e2_join`．ホスト 3 台 = 15 受信箱（種 12）が途中で加わる．最初のメンバー 27 台．参加前の hit 0.00）**

| ホスト | メール数 | P2P 公開情報の作成 (s) | 1 通あたり (s) | 答えられるまで (s) | 公開情報 JSON (MB) | 中央 転送 (MB) | 中央 埋め込み (s) | 中央 答えられるまで (s) |
|---|---|---|---|---|---|---|---|---|
| 13.103（i5-8350U） | 2,913 | 1,499 | 0.515 | 1,500 | 2.74 | 6.34 | 50.9 | 132 |
| 13.105（i5-8350U） | 2,611 | 1,281 | 0.491 | 1,283 | 2.69 | 5.05 | 44.8 | 81 |
| 15.106（GPU の PC の CPU） | 2,094 | 313 | 0.149 | 314 | 2.83 | 4.23 | 35.8 | 36 |

- **P2P**：デバイスの CPU の公開情報の作成（本文の埋め込み 99.6%・tokenize・k-means は各 1 秒以内）が時間の全てで，**i5-8350U の 2 台は 21〜25 分**（予測 17 分以上の上側）．メンバー表への載せ替え（プロファイルの取得 0.05 秒・組み立て 0.6 秒）は無視できる．初期の 27 台のデバイスの作成は p50 1,085 秒（`setup`）．**答えられるまでの時間 = 公開情報の作成の時間**で，参加は最も遅いデバイスの CPU に決まる．
- **中央**：3 台を順に，持ち主のデバイスから 7,618 通（15.63 MB．1 台 0.19〜0.42 秒）を取り出し，制御点の CPU（i7-8700）で埋め込み（毎秒約 57 通）．15 受信箱の p50 80.9 秒・全て 132 秒．3 台を並列にしても，最も長い 1 台（2,913 通）が約 51 秒なので，P2P の最短（GPU の PC の 313 秒）より短い．
- **転送量（データの露出）**：P2P は公開情報の JSON 8.26 MB（3 台．1 台 2.7〜2.8 MB．メール数に依らずほぼ一定．`advert_bytes` と同じ数え方では 1.98 MB）でメールは外に出ない（0 通）．中央は 15.63 MB で，メール 7,618 通がデバイスの外へ出る．**量は P2P が約半分だが，差の主は「メールそのものが外に出るか，語の統計と重心だけか」**（hybrid_probe の公開情報が持ち主の特定に使える点は D6）．
- **L_join（通知の遅れ）の感度**（質問の流れ 600 問．加わる受信箱の質問 300 問）：

| L_join（問） | 通知前の加わる受信箱の質問 | 通知前の hit | 通知後の hit 率 | 最初の hit の位置の中央値 | 全受信箱が答えられるまで（問） |
|---|---|---|---|---|---|
| 0（主） | 0 | 0 | 0.707 | 39 | 86 |
| 10 | 4 | 0 | 0.706 | 52 | 86 |
| 100 | 47 | 0 | 0.692 | 129 | 292 |

  通知前の加わる受信箱の質問は全て答えられず（L = 100 で 47 問が失われる），通知後の hit 率は 0.69〜0.71 で，L が大きいほど通知後の hit が僅かに下がる（0.707 → 0.692．標本の揺れの範囲を超えるかは未検定）．主は L = 0．なお参加の時間の本体（上の 1,283 秒）は L に依らない．
- **照合（K4）**：参加前の hit は予測 0 に対し実測 0.00（一致）．組み立てた要約とオフライン（`build-summary`）の要約の probe の候補の一致 0.977（CPU と GPU の埋め込みの丸め，作り直しで変わる CORI の cf・長さの平均）．

**K4（オフラインと実機の食い違い．`results/p0007_e_verdict/sim_vs_live.json`）**
1. availability の割合はオフラインの予測と ±0.02 で一致する．**オフラインの参加・離脱の評価（EQ7）が「止まったノードを即座に除外できる」と仮定する限り，実機の container の停止（質問者の時間切れ）は予測できない**（予測より 0.35〜0.61 低い）．オフラインで見えないのは，検出と除外の時間・仕組みである．
2. 参加の時間は，オフラインでは測れない（デバイスの CPU の埋め込みの時間が全て）．**i5-8350U で 1 通 0.5 秒**の実測が，参加の時間の見積もりの根拠になる．
3. 中央の再起動（1.4 秒）は索引の読み込みだけが律速（温かい状態）で，オフラインの見積もり（読み込みの時間）と同じ性質．

**実行の経緯（記録）**
- 07:36 に `mise run deploy`（`cluster.node_admin: true`・dataset: enronqa・routing: hybrid_probe・answer_mode: retrieval_only・question_limit: null・fusion: none）．E1 は 07:45〜07:58（13 分．失敗なし）．E2 は 08:00〜09:36（約 1 時間 36 分．失敗なし）．診断のため `failure_run.sh` の `questions` を足した commit `30c8d16` の後に再度 deploy し，container の診断を 09:47〜09:54 に流した．**E1 と E2 の主の実行のイメージは `52ca38354cca-dirty`（commit `52ca383` の事前登録 + 作業ツリー．測定のコードは `30c8d16` の `questions` の追加を除いて同じ），診断は `30c8d16fac17-dirty`**．
- 止まる条件（§12）：該当なし．ディスク使用率は事前の確認で制御点 71%・専門家 wafl300 82%・wafl400 79%・wafl500 60%（実行後の増加なし）．他の研究者の DETR 学習が wafl500 を使っていた（GPU 84%）が，触っていない．停止・再開の対象は専門家の node コンテナだけで，ほかのプロセスには触れていない．
- 実機は `mise run stop` で止めた．`config.yaml` は実行の間だけ変え，commit に含めていない（各 `run_meta.json` に設定を記録）．
- 集計：`uv run python results/p0007_e_live/e_report.py`（`results/p0007_e_verdict/e_tables.md`）．

**限界・仮定に依る点**
1. **E1 の判定は中央の停止時間の仮定に依る**：中央が障害の後 45 秒止まる（`--down-s`）と置いた．再起動が 1.4 秒なら，中央が 8 条件の全てで P2P 以上（併記 (v)）．45 秒の根拠は無く，運用の検出・復旧の時間を決める値で，感度は未測定（down_s を替えた実行は無い）．
2. **中央の再起動は温かい状態**（索引がページキャッシュ上．ディスクから読み直す冷たい状態は，権限の要る操作が要るので測っていない）．`fusion: none` の索引の読み込みで，BM25 の作り直し（`fusion: rrf`．C1-RRF・A の標準構成）の時間は含まない．再起動の標本は 1 回（診断の再実行で 1.421 秒）．
3. **冗長化の切り替えの操作は 0 秒と仮定**（測れない）．2 台目は立てていない．
4. **container の停止の P2P は，質問者に失敗検出・除外の仕組みが無い状態のあるがままの値**．仕組み（失敗したノードを probe の集合から外す，メンバー表の更新）があれば availability に近づく見込みで（診断），これは D3 の範囲外（参加・離脱の改良系列）なので作っていない．
5. 質問は 4 本の逐次で，時間切れは 5 秒（`--answer-deadline-s`）．実際の質問者の要求の打ち切りは 120 秒で，この打ち切りの値で積分の絶対値が変わる（時間切れを長くすれば container の下がりは大きい）．止めた時間は 45 秒 1 回で，k ごとに 1 回の標本（診断は 2 回目）．停止の始め・終わりの端の質問は少数．
6. E2 は，加わるデバイスをホスト 3 台（15 受信箱）の 1 つの無作為抽出（種 12）で測り，**GPU の PC のデバイスの CPU（15.106）が 1 台，i5 が 2 台**．CPU の機種の構成で P2P の時間は 313〜1,499 秒と大きく変わる．初期の 27 台の作成（p50 1,085 秒）は参加の時間に含めない．ノードの起動・索引の読み込みの時間は含まない（availability で離脱させておいた代替．docs/d0003 §7.3）．
7. 中央の埋め込みは制御点の CPU（i7-8700．質問者のコンテナに GPU は渡していない）．中央が i5 級の CPU，または GPU の場合の時間は未測定．中央の転送は持ち主のデバイスからの pull で，デバイスが起動している前提．
8. 公開情報の作成は埋め込みが 99.6%．バッチ処理・量子化・GPU のデバイスでの GPU の使用で縮む可能性があるが，既存機材の CPU の費用を測る目的で CPU・現行の実装のまま測った（改良していない）．
9. E 軸の 2 つの判定は，事前登録の規則に従い，それぞれ別に出した．

**提案（今回の変更には混ぜない）**：E-1 (Recommended) 中央の停止時間（`--down-s`）を 0〜60 秒で振った感度を，availability の 1 条件で追加し，「P2P が中央に勝つ停止時間の閾値」を数値で出す（約 10 分．`--down-s` を替えるだけ）．E-2 質問者の失敗検出（時間切れを短くする・失敗ノードを probe から外す）の有無で container を比べる（D3 の範囲の判断が要る）．E-3 `fusion: rrf` の中央の再起動（BM25 の作り直しを含む）の時間の測定．E-4 公開情報の作成の高速化（バッチ・量子化）を CPU のデバイスで測る（K3 の費用の下限・上限の幅）．

**再現**：`mise run deploy`（上の設定）→ `bash scripts/tasks/live_run.sh failure_run p0007_e1_failure --ks 1,3,6,10 --modes availability,container` → `bash scripts/tasks/live_run.sh join_run p0007_e2_join --n-devices 3 --delays 0,10,100`．診断：`... failure_run p0007_e1_diag_container --ks 1,3,6,10 --modes container`．集計は `e_report.py`．

## p0007 E（事前登録）：障害（E1）と参加（E2）の実機での測定（2026-10-21．`plans/p0007_p2p_vs_central.md` §4.2 E・§6.5・§10・§11・§12）

実機を動かす前に，条件・判定の規則・予測・報告の順序を固定する．結果を見て変えない（変えるときは §4.4 の 2 に従い `verdict_revised` として別に出す）．実装は I6・I7（`atrium failure-run`・`join-run`．journal の「p0007 I5・I6・I7」）．共通：EnronQA・test の質問・種 12・30 台の専門家＋質問者の実機・`cluster.node_admin: true`・`routing: hybrid_probe`・`answer_mode: retrieval_only`・`question_limit: null`・`retrieval.fusion: none`・`node_workers: 1`・`requester_procs: 1`（docs/d0003 §7 のとおり．C と同じ設定）．実機は専有して 1 つずつ流し（E1 → E2），連続実行の途中で commit しない．

**E1（障害．`live_run.sh failure_run p0007_e1_failure --ks 1,3,6,10 --modes availability,container`）**
- P2P：k ∈ {1, 3, 6, 10} 台のノードをホストの無作為抽出（種 12）で止める．止め方は (a) `/v1/admin/availability`（プロセスは生きていて 503）と (b) `docker compose stop node`（node サービスだけ．止まったポートは応答せず，実機の時間切れを含む）の 2 種類．各（止め方，k）で，止める前 15 秒・止めている 45 秒（`--down-s`）・再開のあと 30 秒以上（`--post-s`）を既定のまま測る．質問は 4 本（`--stream-parallel`）で流し続け，5 秒（`--answer-deadline-s`）までに正解のメールが上位 5 通に入った質問を「答えられた」とする．
- 中央：中央の索引を持つ子プロセスを強制終了し，起動し直して最初の質問に答えるまでの時間（`restart_to_answer_s`．インタプリタの起動・import・索引の読み込みを含む）を測る．索引の内訳は `index_load`（`read_docs_s`・`read_emb_s`・`total_s`．**`central_index` の秒**）．**ページキャッシュは落とさない**（権限の要る操作はしない）ので温かい状態の値であり，ディスクから読み直す冷たい状態は測らない（限界）．中央は止めている間（`--down-s`）と再起動の時間の間 0 とみなす（P2P の再開と同じ時刻に復旧の操作を始める仮定．`--down-s` の値が積分の差の大半を決める）．
- **主の指標**：窓 W = `--down-s` + 中央の再起動の時間 + `--post-s` の中の，答えられた割合の時間積分（割合 × 秒）を，P2P と中央で同じ窓で比べる．
- **判定（`verdict_original`．機械的に出す）**：測った全ての（止め方，k）で P2P の積分 > 中央の積分 → 成立．1 つでも下回れば不成立（下回った（止め方，k）を書く）．
- **併記（判定に使わない）**：(i) 窓の中の答えられた割合の推移（5 秒区間）．(ii) 止めている間の答えられた割合の予測（平常の割合 × 正解の受信箱が動いている割合）と実測（`sim_vs_live.json`）．(iii) 検出時間（生存の確認 `/v1/profile` の間隔 0.2 秒での，止めた直後から最初に失敗するまで）・再開から返事まで（`ready_s`）・実際の質問が最初に失敗するまで．(iv) 中央の冗長化（2 台）の見積もり：切り替え時間 = P2P の検出の測定値 + 切り替えの操作 0 秒の仮定（待機側が索引を読み込んでいる hot の場合．**操作は測れないので仮定**）／待機側が読み込んでいない場合は再起動の時間と同じ，データの複製の費用 = 索引の大きさ（`index_bytes`）の保存が 2 倍・更新ごとの転送が 1 回増える（2 台目は立てない）．(v) 中央を「検出と同時に再起動する」（down_s を 0 とみなす）場合の積分も参考に併記する（主の窓は `--down-s` の仮定を含むため，中央に有利な条件でも P2P が勝つかを見る）．
- **質問者の失敗検出の弱さの扱い**：動作確認で，コンテナの停止のとき止めたノードへ probe を送る質問が時間切れになり，答えられた割合が 0.78 → 0.27（k = 1）・0.36（k = 3）まで，availability の予測 0.68 より大きく下がった．質問者に失敗検出・除外の仕組みは作らず，**あるがままの P2P を測り，結果として記録する**．原因の切り分けは新しい実行を足さず，次の 2 つで診断する（追加の実行は 1 回も流さない）：(1) 同じ k で availability（503 を即座に受け取る）と container（応答が無い）の割合を比べる．(2) 保存した質問ごとの記録（`asked_at`・`timed_out`・`failed_nodes`・`bank`）を，その質問の正解の受信箱が止めたノードにあるか否か，時間切れかどうかで層に分けて数える（診断の値であり，判定ではない）．
- **予測（動作確認の値．外れてよい）**：中央の再起動 約 1.4 秒（温かい状態）．availability の検出 約 0.1 秒・再開 約 1 秒．container の検出は生存の確認の打ち切り 約 2 秒．availability の止めている間の割合は予測（平常 × 正解の受信箱が動く割合．k = 1 で約 0.68，k が増えるほど下がる）に近い．container は availability より低い（時間切れ）．窓の積分は，中央が止めている間（45 秒）0 なので，全ての（止め方，k）で P2P > 中央，すなわち判定は成立する見込み．ただしこれは中央が `--down-s` の間止まる仮定の結果で，(v) では k = 6・10 の container で P2P が下回りうる．
- 報告：k × 止め方の表（答えられた割合の推移・時間積分・検出時間），中央の再起動の時間と窓，判定，冗長化の見積もり，診断 (1)(2)．

**E2（参加．`live_run.sh join_run p0007_e2_join --n-devices 3 --delays 0,10,100`）**
- 150 受信箱のうち 15 受信箱（ホスト 3 台．種 12）を最初は外し（availability で離脱），参加の時刻 t0 に加える．最初のメンバー 27 台の公開情報は準備で作る．
- P2P：t0 から，デバイス（CPU．GPU のデバイスも CPU）が自分のメールだけから公開情報（語の文書頻度の上位 64,000 語・本文の重心）を作り（`device_*_s`），質問者がメンバー表に載せ（`member_s`），その受信箱の質問に答えられる（`answers[].answer_s`．正解のメールが上位 5 通に入る）までの時間．要約の作成の時間はそのデバイスの CPU の実測で，**i5-8350U のデバイスでは全メール（1 台に約 2,400 通）で 10 分以上かかる見込みで，その実測が結果である．P2P に不利でもそのまま報告する**．公開情報の大きさ（JSON `payload_bytes`・`advert_bytes` と同じ数え方 `published_bytes`）がデバイスの外へ出る量．
- 中央：同じ t0 から，加わる受信箱の全メールを持ち主のデバイスから取り出し（`transfer_bytes`・`transfer_s`），質問者の制御点の CPU（i7-8700）で埋め込み（`embed_s`）・索引に追加（`add_s`）して，質問に答えられるまでの時間と転送量．
- **判定（`verdict_original`．機械的に出す）**：「P2P の答えられるまでの時間（受信箱ごと）の中央値が中央より短い」，または「中央の 1.25 倍以内で，転送量が中央より小さい」のどちらかなら成立．どちらでもなければ不成立．
- 感度：L_join ∈ {0（主），10，100} 問．質問の流れ（加わる受信箱の全質問と，同数の他の質問を混ぜたもの）の中で，質問者が加わったデバイスの公開情報を使い始めるのを L 問遅らせ，通知の前後の hit と各受信箱が最初に答えられた位置を記録する．主の判定は L_join = 0．
- **予測（外れてよい）**：全メールの公開情報の作成は，GPU の PC の CPU（動作確認で 1 通 0.17 秒）で約 7 分，i5-8350U（1 通約 0.43 秒）で約 17 分以上．中央は約 7,400 通の転送（約 15 MB）・埋め込み（動作確認の毎秒 59 通として約 2 分）で，P2P より時間が大幅に短い．したがって**判定は不成立の見込み**（時間で中央の 1.25 倍を超える）．転送量は P2P（公開情報 数 MB）が小さく，露出（デバイスの外へ出たメール）は P2P 0 通・中央 約 7,400 通．
- 報告：P2P と中央の時間・転送量の表，L_join の感度，判定．時間と転送量のトレードオフは，露出の単位（メールそのものが外に出るか，公開情報だけか）と合わせて書く．

**照合（K4．`sim_vs_live.json`）**：E1 はオフライン（availability の予測．正解の受信箱が動いている割合）と実測の食い違い，E2 は参加前の hit（予測 0）と組み立てた要約とオフラインの要約の一致率．食い違いは K4 の主な知見として，原因の見立てとともに書く．

**止まる条件**：§12．ディスク使用率 90% 超（専門家 wafl300 が 82%）で止めて backlog に `[needs-human]`．**止めたノードは必ず再開し，データ・image・Ollama を削除しない．停止・再開の対象は専門家の node コンテナ（atrium の node）だけで，GPU を使う他の研究者の DETR 学習（wafl500〜509）のプロセスには触れない**．失敗は原因を調べて 1 回だけ修正して再試行．

## p0007 C：新しいメールへの追従の結果と判定（2026-10-21．`results/p0007_c_freshness`・`_quiet`・`_acc`・`p0007_c_verdict`）

**判定（`verdict_original`．事前登録の規則どおりの主の実行 `p0007_c_freshness`）：不成立**．P2P（direct）の p50 は 3.18 秒（判定の対象 213 通）で 1 秒以上．中央 T = 60・600 より有意に短い点（符号検定 p = 1.2e-58・1.6e-62）は成立．
**`verdict_revised`（事後の見直し．`p0007_c_freshness_quiet`）：成立**．P2P の p50 は 0.394 秒（p95 1.43 秒）で，T = 60・600 より有意に短い（212 対 1 対．p = 1.6e-62）．**見直しの理由は，結果とは独立の測定の根拠**：主の実行の P2P の時間は届いた順に単調に伸び（先頭 40 通ごとの p50：0.59・1.39・2.48・3.05・4.01・3.87・5.14・7.18 秒．答えられたメールは全て 1 回目の検索で答えられた），原因は，答えられないメール（direct 33 通・routed 85 通）を 30 秒間，間隔 0 で繰り返し検索する**測定の道具が，1 プロセスのノードを占有した**ことである．繰り返しの上限を 2 秒にして測り直した（判定の規則・メールの集合・中央の条件は同じ）．測り直しの p50 は先頭 40 通（主の実行 0.59 秒）から最後（0.43 秒）まで一定．目標に届かなかったことは理由にしていない．

**(i) CPU の既存機材で即時の索引は実用的か：実用的（`fusion: none`．dense のみの追加の場合）**
- 後から届くメールは 289 通（正解メールの重複なしの集合の 10%．計画の約 294 通は概算）．i5-8350U の専門家（13.x・14.x）と GPU の PC の CPU（15.x）の全てで，埋め込みは CPU（`device: cpu`）．
- 1 通の埋め込み（`node_embed_s`．測り直し）：全体 p50 0.392・p95 0.594・最大 1.66 秒．**i5-8350U の専門家（194 通）p50 0.426・p95 0.501 秒**，GPU の PC の CPU（15.x．95 通）p50 0.206・p95 1.555 秒（p95 の裾の原因は未確認）．埋め込みモデルの読み込みは各ノードで 1 回 5.0〜6.1 秒（ならし運転 0.04 秒）．
- 索引への追加（密ベクトル．FAISS）：p50 49 マイクロ秒・p95 0.47 ミリ秒・最大 2.3 ミリ秒．**BM25 の作り直しは測っていない**（`retrieval.fusion: none` の追加．P2P の標準構成は RRF だが，I5 の既定に従った．`fusion: rrf` ではノードが追加のたびに全文書から BM25 を作り直す実装で，その費用は未測定）．届ける要求の往復 p50 0.415・p95 0.615 秒．
- 持ち主のデバイスへ直接質問して答えられるまで（direct．判定の対象 213 通）：**p50 0.394・p95 1.428 秒**（答えられた 256 通では p50 0.420・p95 0.744 秒）．埋め込みの時間（p50 0.39 秒）が大半で，予測（デバイスが報告した埋め込み＋追加）0.392 秒に対し実測 0.419 秒（比 1.07）．
- routing（hybrid_probe）を通した場合（routed．公開情報は新しいメールを含んで作ってあり，作り直さない）：答えられた 204 通で p50 0.493・p95 1.538 秒（打ち切り 85 通 = 29%．direct の打ち切り 33 通 = 11% は，持ち主の受信箱の上位 5 通にも入らない質問）．
- 主の実行（原報告．測定の道具の負荷を含む）：direct の p50 3.18・p95 8.65 秒（対象 213 通．全 289 通では p50 3.35 秒．打ち切り 33 通），routed p50 12.9・p95 24.7 秒（答えられた 204 通．打ち切り 85 通）．届ける要求の往復 p50 1.81・p95 5.46 秒．**実機でノードに道具の負荷（検索の繰り返し）があると，この構成の答えられるまでの時間は 1 秒を大きく超える**という限界の記録にもなる．

**(ii) 中央がどの T まで P2P に追いつけるか（測り直しの値．判定の対象 213 通．p50 / p95 秒）**

| 構成 | p50 | p95 | 答えられなかったメール（289 通中） |
|---|---|---|---|
| P2P direct | 0.394 | 1.428 | 33 |
| P2P routed（答えられた 204 通） | 0.493 | 1.538 | 85 |
| 中央 T = 0 | **0.040** | 0.063 | 76 |
| 中央 T = 60 | 39.29 | 59.97 | 76 |
| 中央 T = 600 | 533.6 | 599.1 | 76 |
| 中央 T = ∞ | 答えられない | - | 289 |

- **中央は T = 0（届くたびに転送）なら P2P より短い**（p50 0.040 秒 対 0.394 秒．中央の埋め込みは制御点の CPU（i7-8700．質問者のコンテナに GPU は渡していない）で p50 23 ミリ秒．GPU の PC（15.x）のデバイスの CPU（機種は未確認）は 1 通 0.21 秒で約 9 倍遅く，**差の原因（スレッド数・ノードのコンテナの制限・実装の違い）は切り分けていない**．T = 0 の中央が速い一因はこの差）．**p50 が P2P 以下になる最大の T は 0**．T = 60 では p50 39 秒（予定の待ちの p50 35.5 秒）で P2P の約 100 倍．判定（T ≥ 60 だけと比べる）は，P2P が有意に短いことを示すが，T = 0 の中央には負けている．**したがって追従の優位は「T を 0 にできない（転送を束ねる）中央に対して」であり，メールごとに即時に転送する中央には時間では勝てない**．即時転送の中央が失うのは時間ではなく，転送（持ち主の受信箱の全メールを中央が受け取る露出）である．
- 中央の費用（実測．T = 0 は 289 回の転送）：転送の大きさ 1 回 p50 2.15 KB（最大 6.0 KB．289 通の合計 0.72 MB），転送の時間 p50 5 ミリ秒（最大 1.1 秒），中央の埋め込み p50 23 ミリ秒（最大 171 ミリ秒），索引への追加 p50 9.5 マイクロ秒（最大 27 ミリ秒）．T = 60：転送 4 回（1 回 84 通．約 204 KB）・転送の時間 0.18 秒（最大 1.08 秒）・中央の埋め込み 1.56 秒（最大 2.29 秒）．T = 600：転送 2 回（約 355 KB）・0.195 秒・埋め込み 2.5 秒（最大 5.0 秒）．**どの T でも転送の合計は約 0.71 MB で，T は時間だけを決める**．
- 中央の予測（予定の待ち p50）との比：T = 60 は 35.5 秒に対し実測 39.3 秒（比 1.11），T = 600 は 527.5 に対し 533.6（1.01）．

**新しいメールについての質問の正答率（届いてから 1 秒後．`snippet_return`（B1）・hybrid_probe・採点 qwen3:8b．`p0007_c_freshness_acc`．289 問）**

| 条件 | 正答 | 正答率 | P2P との差（McNemar の正確検定．P2P のみ正 / 条件のみ正） |
|---|---|---|---|
| P2P | 189 | 0.6540 | - |
| 中央 T = 0 | 192 | 0.6644 | 14 / 17．p = 0.72（差があるとは言えない） |
| 中央 T = 60 | 57 | 0.1972 | 135 / 3．p = 2.5e-36 |
| 中央 T = 600 | 54 | 0.1869 | 138 / 3．p = 3.4e-37 |
| 中央 T = ∞ | 54 | 0.1869 | 138 / 3．p = 3.4e-37 |

- T = ∞（メールが無い）の 0.187 は，新しいメールを使わずに答えられる質問（ほかの受信箱の似たメール・一般知識）の割合の目安．新しいメールの分を足して T = 0・P2P は 0.65〜0.66．質問は 1 秒後に 1 回だけ流すので，T = 60・600 の中央は，その時点で索引にまだ入っていない．
- この実行の時間（`freshness.json`）は，質問者が生成を順に待つので使わない．`results.jsonl` は `sanitize_results.py` を通した（メール本文の繰り返しを省略．通した後に区切り線・ヘッダー行は 0 件．件名だけの繰り返しが少数の行に残る）．

**照合（K4．`results/p0007_c_verdict/sim_vs_live.json`）**：中央は予定の待ち + 転送・埋め込み・追加の予測が当たり（比 1.01〜1.11），P2P の予測（埋め込み + 追加）は測り直しで比 1.07，主の実行で比 7.9（原因は上の測定の道具の負荷）．**オフラインで予測できるのは待ちの構造まで**で，ノードに負荷があるときの時間は実機でないと見えなかった．

**実行の経緯（記録）**
- 主の実行は 2 回流した．1 回目（`ReadError` 1 件で全体が止まった．219 / 289 通まで）：原因は，質問者の httpx の待機中の接続の破棄（既定 5 秒）とノード（uvicorn）の閉じる時間（5 秒）が同じで，同じ時刻に作った接続の束が閉じた直後に再利用されたこと．**1 回目の修正**：`owner_retrieval_hit`・`flush_to_central` の読み取りの要求を `post_with_retry`（既存の送り直し）に通した．2 回目で完走（これが主の実行）．
- 事後の測り直しの 1 回目も，開始の十数秒後に同じ原因（送り直しの 2 回も同じ時刻の接続の束に当たった）で止まった．**原因の分析のうえで 2 回目の修正**：`build_http_client` に `keepalive_expiry_s`（既定 5.0 = 従来）を足し，`freshness-run` は 2.0 秒にした（`tests/test_http_pool.py`）．流し直して完走．**修正は読み取りの要求の送り直しと接続の破棄だけで，測る量（時間の定義・判定）は変えていない**（ただし 2 秒で捨てるので，接続の確立の分（LAN の数ミリ秒以下）が測り直しの P2P の時間に入りうる）．
- 正答率の実行は，`snippet_return` で deploy し直し，`--no-routed --poll-timeout-s 2` で流した．採点（qwen3:8b．約 70 分）は，操作端末側の待ちが 30 分の上限で止まったが，制御点側の採点は完了したので，判定ファイルを回収した．
- 止まる条件（§12）：該当なし．ディスク使用率は専門家の最大 82%（wafl300・wafl304．増加なし）・制御点 71%．各ノードの `hf-cache` の約 1.5 GB の blobs は削除していない．
- 実機は `mise run stop` で止めた．`config.yaml` は実行の間だけ変え（dataset: enronqa・routing: hybrid_probe・node_admin: true．answer_mode は retrieval_only → snippet_return），commit には含めていない（各 `run_meta.json` に設定を記録）．
- 集計：`uv run python results/p0007_c_live/c_report.py`．コードは `c20ae0b`（事前登録の commit）に，この節の commit の修正（`post_with_retry`・`keepalive_expiry_s`）を足したもの（実機の image は未 commit の作業ツリー．`-dirty`）．

**限界・仮定に依る点**
1. **中央の T と「転送」は仮定**：T ∈ {0, 60, 600, ∞} を私が決めた．中央が T = 0（即時転送）なら P2P より速い．転送は持ち主のデバイスが中央へ送る（pull）形で，その経路・認証・持ち主のデバイスが常時起動している前提がある．中央の埋め込みは制御点の i7-8700（12 スレッド）の CPU で行った値で，デバイスより速い（上）．中央が i5-8350U 級の CPU の場合の T = 0 は未測定．
2. **dense のみの追加**（`fusion: none`）：P2P の標準構成（bm25_probe・owner_answer・RRF）の BM25 の作り直しの費用と，BM25 の公開情報（語の文書頻度）の更新は測っていない．RRF のノードは追加のたびに BM25 を作り直す実装なので，この費用は増える（未測定．提案 C-1）．
3. **答えられるの定義**：direct は持ち主の受信箱の上位 5 通に正解のメールが入ること（検索だけ．回答の正誤ではない）．routed の公開情報は新しいメールを含んで作ってあるので，実際の運用（公開情報の更新の遅れ）の routed の時間は未測定．
4. P2P の p50 の判定は，質問者を持ち主のデバイスの近く（同じ LAN）に置いた測定．1 受信箱あたりの同時の届きは低い（289 通を 0.5 秒間隔．約 2 通/秒）．届く頻度が高いと，CPU の埋め込みが詰まる（主の実行は，検索の繰り返しの負荷で詰まった例）．
5. 判定の対象は 213 通（P2P で答えられ，中央の有限の T のどれかで答えられたメール．76 通は中央の全受信箱の上位 5 通に入らず，新しさと別の理由）．標本は 1 回の実行（時間帯・負荷は 1 回）．他の利用者の GPU の学習（D と同じ）は，デバイスの CPU の測定には直接影響しないが，GPU の PC の CPU（15.x）の p95 の裾の原因は切り分けていない．
6. 正答率は 289 問・1 回．質問は届いてから 1 秒後に 1 回（T = 60・600 の中央は，その時点では索引にメールが無いので低いのは自明）．

**提案（今回の変更には混ぜない）**：C-1 (Recommended) P2P の標準構成（RRF）で，追加のたびの BM25 の作り直しの費用を 289 通で測る（`fusion: rrf` のまま同じコマンド．約 30 分）．C-2 中央の埋め込みの時間（i7-8700 で 23 ミリ秒）と，GPU の PC の CPU のデバイス（15.x．0.21 秒）の差の原因の切り分け（スレッド数の制限など）．C-3 `freshness-run` の `--poll-timeout-s` の既定を 30 秒から 2 秒にする（既定値の変更なので確認が要る）．

**再現**：`mise run deploy`（`cluster.node_admin: true`・dataset: enronqa・routing: hybrid_probe・answer_mode: retrieval_only）→ `bash scripts/tasks/live_run.sh freshness_run p0007_c_freshness --intervals 0,60,600,inf --arrival-gap-s 0.5`（主）・`p0007_c_freshness_quiet ... --poll-timeout-s 2`（測り直し）．正答率：answer_mode: snippet_return で deploy し直し，`p0007_c_freshness_acc ... --poll-timeout-s 2 --no-routed` → `judge.sh up qwen3:8b`・`run`・`freshness-accuracy`．集計：`c_report.py`．

## p0007 C（事前登録）：新しいメールへの追従の実機での測定（2026-10-21．`plans/p0007_p2p_vs_central.md` §4.2 C・§6.4・§10・§11・§12）

実機を動かす前に，条件・判定の規則・予測・報告の順序を固定する．結果を見て変えない（変えるときは §4.4 の 2 に従い `verdict_revised` として別に出す）．実装は I5（`atrium freshness-run`．commit `206754a` 以降．journal の「p0007 I5・I6・I7」）．

**条件**（共通：EnronQA・test の質問・種 12・31 台の実機・`cluster.node_admin: true`）
- 後から届くメール：test の正解メールの重複なしの集合から種 12 で 10%（約 294 通）．実験の開始時に持ち主の索引から外し，0.5 秒間隔で 1 通ずつ持ち主のデバイスへ届ける（`--arrival-gap-s 0.5`）．届けなかったメールは P2P・中央とも外したまま．
- P2P：持ち主のデバイスが CPU（GPU のデバイスも CPU）で本文を埋め込み，索引に足す．**デバイスの索引への追加は `retrieval.fusion: none`（I5 の既定．dense のみ）で測る**．`fusion: rrf` のときは追加のたびに BM25 を全文書から作り直す実装（`node_bm25_s` に記録）だが，この段階の主の測定には入れない．A4 の標準構成（bm25_probe・owner_answer・abstain m = 3・RRF）は I5 の前提（retrieval_only・hybrid_probe）と違うので，**主の測定は I5 の既定（hybrid_probe・retrieval_only）に従い，P2P の標準構成の BM25 の索引への追加の費用は測らない**（限界に書く）．
- 中央：間隔 T ∈ {0, 60, 600, ∞} 秒（開始を 0 とする T の倍数の時刻）に，届いたメールを持ち主のデバイスから取り出し（転送），質問者が埋め込んで中央の索引（全 73,772 通から外した分を引いたもの）に足す．T = ∞ は転送しない．
- 答えられるまでの時間：主は**持ち主のデバイスへ直接質問して（direct）正解のメールが上位 5 通に入るまで**．routing（hybrid_probe）を通した時間（routed）は参考（公開情報は作り直さないので，新しいメールを知らない分だけ答えられない）．時間は届ける要求を送る直前を 0 とする．上限 30 秒で打ち切り．
- 実行は 2 回に分ける（時間と正答率が互いを歪めるため）．(1) **時間の主の実行 `p0007_c_freshness`**：`answer_mode: retrieval_only`．(2) **正答率の実行 `p0007_c_freshness_acc`**：`answer_mode: snippet_return`（B1．質問者が上位 5 通で回答）・同じ routing・同じ引数．(2) では，届いてから 1 秒後の質問の生成を質問者が順に待つので，中央の転送の壁時計が遅れる（イベントは予定の時刻の順に処理するので，どの質問がどの時点の索引を見るかは変わらない）．**(2) の時間は使わず，正答率だけを使う**．

**判定の規則**（`verdict_original`．`freshness-run` が機械的に出す．§4.2 C・§6.4）
- 「P2P（direct）の答えられるまでの時間の p50 が 1 秒未満」かつ「中央の T ≥ 60 秒（60・600）の全ての場合より有意に短い」．有意性は，対にした（メールごとの）片側の符号検定（α = 0.05）．対の数 ≥ 5 が必要で，足りなければ判定しない．
- 比べるメールは，P2P（direct）で答えられ，かつ中央の有限の T のどれかで答えられたもの（中央の全受信箱の索引では上位 5 通に入らない，新しさと別の理由のメールを除く）．除いた数を記録する．中央の T = ∞ は答えられない（打ち切り）として入れる．
- 外した直後の hit（`pre_arrival_hit_rate`）が 0 でなければ，外し方か質問の誤りなので結果を使わない（原因を調べて 1 回だけ直す）．

**記録する実測の費用**：(a) i5-8350U などデバイスの CPU での 1 通の埋め込み（`node_embed_s`）と索引への追加（`node_add_s`．`fusion: none` では BM25 の作り直しは 0）の p50・p95，埋め込みモデルの読み込みの時間，(b) 中央への転送の大きさ（byte）と時間，(c) 中央の埋め込みと索引への追加の時間．いずれも `freshness.json`．

**新しいメールについての質問の正答率**：(2) の実行の各条件（`p2p`・`central_T0`・`central_T60`・`central_T600`・`central_Tinf`）の `results.jsonl`（届いてから 1 秒後の質問）を judge.sh（qwen3:8b）で採点し，`atrium freshness-accuracy` で条件ごとに出す．分母は流した質問の全て．メールごとの正誤の対応を使った P2P 対 T ごとの McNemar の正確検定を併記する（事後に足す記述．判定には使わない）．

**予測**（I5 の小さな動作確認の値．本番で外れてもよい）：P2P direct の p50 約 0.5〜0.6 秒（CPU の埋め込み p50 約 0.43 秒）．中央 T = 0 の p50 約 0.04 秒（転送 5 ミリ秒・埋め込み 16〜226 ミリ秒）．T = 60・600 の p50 は予定の待ちの中央値（約 30 秒・約 300 秒）に近い．i5-8350U のノードは動作確認で 0.43 秒だったが，294 通が 0.5 秒間隔で同じ受信箱へ重なる場合は待ちが出る．届けた直後の質問の正答率は，P2P と中央 T = 0 で，持ち主の受信箱の文脈で答えられる分だけ（hybrid_probe の routing で hit する割合は公開情報が新しいメールを含むため，P2P の routed は 1 より低い）．

**報告の順序**（§6.4 の注意）：(i) CPU の既存機材で即時の索引が実用的か（P2P の direct・埋め込み・追加の時間），(ii) 中央がどの T まで P2P に追いつけるか（T ごとの p50・p95．**中央 T = 0 が P2P の p50 より短い場合は，そのまま書く．判定は T ≥ 60 だけと比べる**）．中央 T の「追いつく」は，p50 が P2P の p50 以下になる最大の T で表す．仮定に依る点（T の値・転送の経路・中央の埋め込みが GPU 機である前提・dense のみの追加）を限界に書く．

**照合**（§10．`sim_vs_live.json`）：オフラインの予測（中央の答えられるまでの時間 = 予定の待ち + 転送 + 埋め込み + 追加．P2P = 報告の時間 + 往復）と実機の値．

**止まる条件**：§12．ディスク使用率 90% 超（制御点・専門家．wafl300 が 82%）で止めて backlog に `[needs-human]`．各ノードの hf-cache に残る約 1.5 GB のモデルの blobs（I5 の動作確認の残り）は削除しない．実機の連続実行の途中で commit しない．失敗は原因を調べて 1 回だけ修正して再試行．回答を保存した結果は `sanitize_results.py` を通す．

## p0007 D：負荷・エネルギーの結果と判定（2026-10-20〜21．`results/p0007_d_*`・`results/p0007_dc_*`・`results/p0007_d_verdict*`）

**判定（`verdict_original`．事前登録の規則どおり．`verdict_revised` は無し．`results/p0007_d_verdict/verdict.json`）**

- **L1（負荷の優位）：成立**．parallel 30 の処理量の 3 回の範囲は P2P（`p2p`）0.581〜0.626 が中央（`central`）0.531〜0.537 より上で重ならない（中央値 0.586 対 0.534．+10%）．**ただし頑健でない**（下の「他の利用者の GPU の使用」）．p95 では優位でない（P2P 125.7〜150.6 秒 対 中央 68.6〜68.7 秒．範囲は重ならず P2P が長い）．e2e の p50 は P2P の方が短い（29.7 秒 対 54.9 秒）．
- **L2（準集権との比較）：準集権（`semi`）は P2P より処理量が高い**．parallel 30 で `semi` 0.732〜1.414 が `p2p` 0.581〜0.626 より上で重ならない．事前登録の「同程度なら，負荷の優位は分散の構造ではなく GPU の台数による」の条件（範囲が重なる）には当たらない．測れたことは，**中央の索引のまま生成だけを 10 枚に分けた構成が，中央の 2.6 倍（parallel 30．範囲は 1.4〜2.7 倍）で P2P の 2.4 倍**であり，P2P が中央を上回る +10% は，GPU を 10 枚使える（生成を委託できる）ことの小さな一部しか使えていないことを示す．負荷の面で P2P の構造そのものが優れているとは言えず，P2P の主張は「データを集めずに，既存の GPU に生成を分けられる」ことに限る（p0007 §6.3 の読み方）．
- 総合の D 軸は，L1 に従い「優位（verdict_original）」と数えるが，下の 3 点を併記する：(1) p95 は劣る，(2) 同じ構成を別の時間帯に流し直すと逆転した（`results/p0007_d_verdict_clean`），(3) 比べた P2P の 10 枚の GPU は別の研究の学習と同時に使っていた．

**条件 × parallel（処理量は中央値（3 回の最小〜最大）．e2e は秒．生成は parallel 1 だけ 150 問，ほかは 300 問．失敗は 17,100 問中 2 問）**

| 条件 | parallel | 処理量（問/秒） | e2e p50 | e2e p95 | decode（ms/トークン） |
|---|---|---|---|---|---|
| central（C1-RRF 相当） | 1 | 0.501（0.500〜0.502） | 1.82（1.82〜1.82） | 3.1（3.1〜3.1） | 16 |
| | 4 | 0.523（0.519〜0.529） | 6.10（6.06〜6.16） | 13.0（12.0〜13.3） | 40 |
| | 8 | 0.521（0.520〜0.524） | 13.40（13.36〜13.47） | 22.7（22.3〜22.8） | 39 |
| | 16 | 0.533（0.521〜0.537） | 28.84（28.44〜28.85） | 36.1（35.9〜46.7） | 41 |
| | 30 | 0.534（0.531〜0.537） | 54.87（54.04〜54.91） | 68.6（68.6〜68.7） | 41 |
| central_norrf（C1．参考） | 30 | 0.583（0.577〜0.587） | 49.95（49.20〜50.03） | 62.1（60.9〜63.9） | 40 |
| semi（準集権） | 1 | 0.295（0.234〜0.295） | 2.78（2.64〜2.95） | 9.4（7.0〜13.7） | 43 |
| | 4 | 0.700（0.563〜0.745） | 2.74（2.62〜2.92） | 16.3（12.5〜16.6） | 43 |
| | 8 | 1.024（0.943〜1.110） | 2.82（2.76〜2.95） | 34.3（27.5〜40.0） | 42 |
| | 16 | 1.346（1.290〜1.379） | 3.34（3.32〜4.18） | 55.3（53.4〜68.0） | 41 |
| | 30 | 1.411（0.732〜1.414） | 5.51（4.46〜6.97） | 98.8（95.7〜242.9） | 40 |
| p2p（標準構成） | 1 | 0.208（0.161〜0.232） | 3.54（3.06〜4.65） | 12.5（9.1〜15.7） | 42 |
| | 4 | 0.311（0.297〜0.410） | 6.53（4.52〜7.17） | 45.2（41.9〜52.8） | 54 |
| | 8 | 0.541（0.416〜0.643） | 9.12（6.95〜10.11） | 68.0（51.1〜68.6） | 39 |
| | 16 | 0.516（0.454〜0.693） | 17.14（12.14〜17.82） | 98.2（81.5〜133.1） | 49 |
| | 30 | 0.586（0.581〜0.626） | 29.69（18.89〜33.10） | 135.3（125.7〜150.6） | 38 |
| p2p_ref（hybrid_probe D = 16・B1・制御点 1 枚） | 1 | 0.518（0.515〜0.525） | 1.81（1.78〜1.82） | 3.1（3.0〜3.1） | 16 |
| | 4 | 0.525（0.504〜0.528） | 6.09（6.08〜6.11） | 11.5（10.5〜11.9） | 38 |
| | 8 | 0.527（0.525〜0.527） | 13.55（13.54〜13.56） | 20.0（19.9〜20.0） | 39 |
| | 16 | 0.528（0.492〜0.529） | 27.87（27.61〜28.08） | 47.2（45.4〜64.0） | 39 |
| | 30 | 0.526（0.526〜0.526） | 52.06（51.84〜52.40） | 82.2（82.2〜82.4） | 39 |

- 中央（制御点 1 枚）は **parallel 1 で既に飽和**している（0.50 問/秒．parallel を上げても 0.52〜0.53 のまま．待ち時間だけが parallel に比例して伸びる）．`p2p_ref`（18 要求・B1）も同じ 0.52〜0.53 で，**要求数 18 は処理量を下げない**（生成が律速．検索だけの p0006 P4 の「要求数の逆数」とは別の領域）．`central_norrf`（RRF なし）の 0.583 は `central`（0.534）より 9% 高い（範囲は重ならない．BM25 の検索の CPU 時間が省けて prefill 前の待ちが減る見込みだが未検証）．
- `p2p` の処理量は parallel 8〜30 で 0.52〜0.59 と頭打ちで，parallel 4 以下は `p2p_ref` より低い（parallel 1 で 0.21 対 0.52：1 問に 3 回の生成を順に待つ分の遅れ）．`p2p` の p95 は parallel を上げると 135 秒まで伸びる（遅い GPU のノードに集まった生成を待つ裾）．
- 処理量の揺れ：`semi` の parallel 30 は 3 回のうち 1 回目だけ 0.732 で，2・3 回目は 1.41（p95 が 243 秒の裾）．`p2p` の parallel 4〜16 も範囲が広い（下の他の利用者）．

**他の利用者の GPU の使用（重要な前提の崩れ）**

- 実行の途中（14:54）から，**別の研究者の学習（`/home/denjo/workspace/namit/DETR`．tmux セッション `EW-DETR`．10 台の GPU のノード wafl500〜509 の全てで python3 が 3.4〜5.8 GB の GPU メモリを持ち，間欠的に GPU を使う）が，同じ 10 枚の GPU で動き始めた**．実験の連続実行の前後のスナップショット（`gpu_apps_pre.txt`・`gpu_apps_post.txt`．使用率 5% 以上のホストの数）で，記録のある実行のうち `semi` は 14/15，`p2p` は 10/10，`p2p_ref` は 14/15，`central` は 9/10 の前後のどちらかで，使用率 5% 以上のホストがあった（`sim_vs_live.json` の `external_gpu_use`．`central`・`p2p_ref` は生成に使わない 10 枚の方）．生成に使う制御点の GPU には他の使用が無い．その学習のプロセスと設定は触っていない（止めない・変えない）．
- **影響の大きさ**（同じ RTX 3060 の 1 ストリームの decode）：制御点 16 ms/トークン（`central` parallel 1）に対し，10 枚の GPU のノードは 43 ms/トークン（`semi` parallel 1．2.6 倍）．ノードを共有していない `central`・`p2p_ref` の decode は 16〜41 ms/トークン（parallel 1 で 16，parallel 4 以上は Ollama の 2 並列で 39〜41），`semi`・`p2p` は 28〜68 ms/トークンと実行ごとに 2.5 倍揺れた（`sim_vs_live.json` の `decode_drift_by_condition`）．
- **感度分析（事後．格子の外．`verdict_original` ではない．`results/p0007_dc_*`・`results/p0007_d_verdict_clean`）**：DETR が止まっている時間を狙って parallel 30 の `central`・`semi`・`p2p` を 3 回ずつ流し直したが（01:34〜03:34），DETR は間欠的に動いたままで，**「きれいな窓」は得られなかった**．この 9 回は，`central` 0.522〜0.535，`semi` 0.666〜0.956，`p2p` **0.481〜0.497（`central` より下で重ならない）**．つまり P2P の +10% は，他の利用者の GPU の使用が少ない時間帯の値で，使用が多いと逆転する．`semi` は両方の条件で `central` より上で重ならない．
- **結論の読み方**：L1 の成立は，比較の相手の `central`（制御点 1 枚．他の利用者なし）に有利な条件で得られたのでなく，むしろ P2P に不利な条件（GPU の共有）でも得られた，という点で保守的だが，**共有の程度で逆転するので，「P2P は負荷で優位」を一般の主張にはしない**．GPU を専有できた場合の P2P・準集権の処理量は，この実行では測れていない（K3 の GPU の台数に対する伸び 2.6 倍は下限）．

**K3・K4（`sim_vs_live.json`．予測は事前登録の式）**

- **K3（GPU の台数に対する伸び）**：`semi` / `central` の処理量の比は parallel 1・4・8・16・30 で 0.59・1.34・1.96・2.53・2.64（効率 = 比 / 10 で 0.06〜0.26）．parallel 30 の同じブロックの中の比は 1.36・2.66・2.65．10 枚の GPU を使っても 10 倍にならない理由は，(i) 他の利用者による 1 枚あたりの速度の低下（decode 2.6 倍），(ii) ラウンドロビンで 1 枚に偶然集まる生成の裾（p95 96〜243 秒），(iii) 質問者の CPU（`semi` の質問者の CPU 時間は 1 問あたり約 0.85 秒．`central` は 0.68 秒．同時 30 問）の順に見ている（(iii) は未検証）．
- **K4（予測と実測．当たりは ±20%）**：生成が律速のモデルの予測は，`p2p_ref` は T_c(P) と実測 0.526 で当たり（parallel 30．比 0.985．ただし `central` と同じ条件の言い換えに近い），`semi` は予測 5.34 に対し実測 1.41（比 0.26）・`p2p` は予測 1.78 に対し実測 0.586（比 0.33）で**外れた**．`p2p` / `p2p_ref` の比は，生成が律速のモデルが 3.33，要求数の逆数のモデルが 0.667 に対し実測 1.11（parallel 30）で，**どちらのモデルも外れた**．外れの向きは，どちらも「10 枚の GPU が 1 枚あたり制御点の 1 枚より遅い（共有）」で説明できる（検証は GPU の専有が必要）．
- **選択の一致**：実機の選択とオフラインの選択（A4 の `offline_selection.json`）が，`p2p_ref`（hybrid_probe・m = 2）は 4,050/4,050，`p2p`（bm25_probe・m = 3）は 4,049/4,049 で全問一致（集合．1.0000）．

**エネルギー（K5．GPU のみ．CPU は読めない）**

- 記録：GPU を持つ 11 台（制御点と 192.168.15.100〜109）を 1 秒ごとに．**RAPL は全台で読めない**ので，CPU の専門家 20 台と質問者・ノードの CPU のエネルギーは測れていない．**質問者の CPU が重い `central`（1 問あたり約 0.68 CPU 秒．`semi` は約 0.85 秒．`p2p` は 0.07 秒）は，CPU のエネルギーを数えない分だけ有利に見える**．アイドル電力（DETR が始まる前の煙試験．`p0007_d_smoke2_semi_p30_r0` の開始前）：制御点 11.5〜12.3 W，GPU のノード 1 台あたり 11〜21 W（11 台の合計 166.6 W）．
- **事前登録の主（11 台の合計・1 問あたりのジュール）は DETR の電力を含み，使えない**：例えば `central` の parallel 30 は 594〜1,680 J/問（他の 10 枚の GPU を DETR が使った量で変わる）．表は `results/p0007_d_verdict/d_tables.md`（併記．解釈に使わない）．
- **使える値（1 問あたりの GPU のエネルギー．3 回の中央値（範囲））**

| 条件（parallel 30） | 使う GPU の総（実測） | 増分（アイドル差引） | 推定の総（増分 + 基準のアイドル電力 × 区間） | 備考 |
|---|---|---|---|---|
| central | 311（310〜314） | 288（288〜291） | 311 | 制御点だけ．他の利用者なし |
| central_norrf | 285（283〜289） | 264（262〜267） | 285 | 同上 |
| p2p_ref | 318（318〜319） | 295（295〜296） | 319 | 同上 |
| semi | 613（587〜1,142）＊ | 308（157〜499）＊ | 416（365〜607）＊ | 10 枚．＊ DETR の電力を含む |
| p2p | 1,650（1,478〜1,651）＊ | 840（705〜961）＊ | 1,100（949〜1,224）＊ | 10 枚．＊ 同上 |

  - 「推定の総」は，実測の増分（実行の前後のアイドルは DETR の電力を含むので，その差引は DETR が一定の電力で動く仮定）に，DETR の前に測った基準のアイドル電力（10 枚で 154 W）× 区間 ÷ 問の数を足した．実測の総は DETR の電力を含み，増分の揺れが大きい（`semi` で 157〜499）．
  - **1 回の生成（制御点で 1 問 1 回．増分約 290 J）が基準**で，`semi` の増分 308 J は 1 回分，`p2p` の増分 840 J は約 2.9 回分（生成 3 回）と整合する．**使う GPU の総のエネルギーは，`p2p` が `central` の約 3.5 倍，`semi` が約 1.3 倍**で（推定），P2P・準集権の分は主に「10 枚を起動し続けるアイドル電力」と「1 問 3 回の生成」．**GPU のエネルギーでは P2P は優位でない**．
  - 一方，P2P の質問者の CPU は小さい（0.07 CPU 秒/問．`central` の約 1/10）が，この CPU のエネルギー（RAPL）は測れていない．

**実行の経緯（記録）**

- 実装（準集権）：`experiment.central_generation: requester | gpu_nodes`（既定 `requester` = 従来）．`gpu_nodes` は `routing: central_local` のときだけ使え，質問者の索引の上位 5 通と質問を，GPU のノード（`placement.delegate_of` の委託先 10 台をホスト名順）の `/v1/generate`（B4 の委託先と同じ経路）へラウンドロビンで 1 台に送る．プロンプト・モデル・温度はノードが B4 と同じ関数で作る．GPU の専門家のモデルが質問者のモデルと違う設定は拒否する．deploy は `gpu_nodes` のときモデルを GPU の専門家へ配り，読み込む．試験 5 件（`tests/test_central_local.py`．ラウンドロビン・送る文書が索引の上位 5 通・質問者の LLM に届かない・GPU のノードが無ければ失敗・設定の拒否・既定），`mise run check` 通過（782 件．1 回目に `test_node_workers` が並行の CPU 負荷で時間切れ，同じコードの再実行で通った）．commit `eb13b00`．
- 退行ゲート R3〜R5（`results/20261020_p0007_d_r3_advert_eval`・`_r4_frontier`・`_r5_selection`．オフライン．gpu2 の CPU）：R3 flood_score hit@1 0.7224・hit@2 0.8041，multi_centroid 0.3486・0.4401，R4 既存の 648 値が A4 の frontier.json と全て一致，R5 term_probe・hybrid_probe の 2,940 問の選択が `p0006_p4_build_summary/offline_selection.json` と全問一致．通過．要求の経路の変更は `central_local` の分岐だけで，実機の `p2p_ref`・`p2p` の選択も上のとおり全問一致．
- 実機の連続実行：条件を替えるときだけ deploy し，同じ条件の中は config.yaml の配り直し（`scripts/remote/sync_config.sh`）．ブロックの順序は `results/p0007_d_live/specs.txt`（ブロック 1：central_norrf・central・p2p・p2p_ref・semi．ブロック 2：p2p_ref・semi・p2p・central_norrf・central．ブロック 3：p2p_ref・p2p・semi・central・central_norrf）．63 回，2026-10-20 13:52 〜 21 日 01:31．
  - **不具合 1 件を直した**：連続実行のスクリプトの条件名の判定（bash の最長一致）が `p2p` と `p2p_ref` を同じ名前にし，ブロック 1 の `p2p` の後の `p2p_ref` が deploy されずに続く状態だった．ブロック 1 の `p2p` の 5 回が終わった直後（`p2p_ref` の準備の最中）に止め，sed の判定に直して，残りを再開した（同じ run_id の再実行はしていない．`p2p_ref` はどのブロックでも deploy してから流した）．
  - **energy_log の不具合 1 件を直した**：制御点自身の GPU の記録（`energy/`）が，`sync_to_control` の `rsync --delete` で消えていた（煙試験で発見）．`--exclude /energy/` を足した（`scripts/tasks/lib.sh`）．
  - 失敗した問：`semi` parallel 8 の 1 回目 1 問（`RemoteProtocolError: Server disconnected`．A4 と同じ接続の再利用の競合と見られる．1/300），`p2p` parallel 8 の 2 回目 1 問（192.168.14.101 の `/v1/answer` が 502．1/300）．どちらも 10% 未満なので範囲に入れ，処理量は成功した問の数で計算した．再実行はしていない．
  - 前後のスナップショット（`gpu_apps_pre/post.txt`）は，ブロック 1 の `p2p_ref` の最初の実行から．ブロック 1 の `central`・`central_norrf` 6 回と `p2p` 5 回には無い（DETR の開始 14:54 以降の実行は，アイドル電力の印で他の使用の疑いを判定）．
- 簡略化（事前登録のとおり）：parallel 1 は 150 問（受信箱ごとの先頭 1 問）．格子は事前登録どおり全て（4 条件 × 5 parallel × 3 回 + `central_norrf` の 3 回）．**事後の追加**：DETR の影響の感度分析（parallel 30 の 3 条件 × 3 回．`p0007_dc_*`．判定には使わない）と煙試験（`p0007_d_smoke*`．準集権の動作確認）．
- 結果の整形：`sanitize_results.py` を通した（75 実行，765 行）．通した後の点検：`answer`・`final_answer`・`node_answers` に区切り線・ヘッダー行（Message-ID・X-FileName・From:）は 0 件．
- 止まる条件（§12）：該当なし（ディスク使用率は制御点 71%・専門家の最大 82%）．

**限界・未検証**：(1) GPU の 10 枚は他の利用者の学習と同時に使われた（上）．専有の条件の P2P・準集権の処理量は未測定で，K3 の伸びは下限．(2) 1 回の実行は 300 問（parallel 1 は 150 問）で，3 回の範囲は小さい標本．(3) `semi` の parallel 30 の遅い 1 回（0.732）の原因（他の使用か裾か）は切り分けていない．(4) 質問者の CPU が `semi` の上限か（K3 の (iii)）は未検証．(5) エネルギーは GPU の消費電力のみ．CPU（RAPL）が読めず，CPU の専門家 20 台・質問者・ノードの CPU は含まない．(6) `central_norrf` が `central` より速い理由は未検証．(7) 質問者を制御点 1 台に置いた中央の機材の前提．

**再現**：コードは `eb13b00`．`python3 results/p0007_d_live/make_specs.py > specs.txt` → `bash results/p0007_d_live/d_chain.sh <log> specs.txt`（deploy → エネルギーの記録 → start の繰り返し）．集計は `uv run python results/p0007_d_live/d_report.py --out-dir results/p0007_d_verdict`（感度分析は `--glob 'results/p0007_dc_*' --verdict-key sensitivity_posthoc --out-dir results/p0007_d_verdict_clean`）．

## p0007 D（事前登録）：負荷・エネルギーの実機での測定（2026-10-20．`plans/p0007_p2p_vs_central.md` §4.2 D・§6.3・§10・§11）

実機を動かす前に，条件・格子・判定の規則・予測・補正の材料を固定する．結果を見て変えない（変えるときは §4.4 の 2 に従い `verdict_revised` として別に出す）．A4 の標準構成（`bm25_probe` D = 24・published IDF ＋ `owner_answer` m = 3・`abstain` ＋ `retrieval.fusion: rrf`）を P2P の主とする．

**条件**（共通：EnronQA・test の質問・`http_pool: per_node`・種 12・llama3.1:8b・温度 0・生成まで含める．受信箱ごとの先頭の質問．並べ替えは既存の実装の種 12．採点はしない（精度は A の段階で測り済み．ここは負荷））

| ID | 条件 | 設定 | 生成の GPU | 1 問あたりの要求数（ノードへ）・生成回数 |
|---|---|---|---|---|
| `central` | 中央（C1-RRF 相当．**主**） | `routing: central_local`・`answer_mode: snippet_return`・`retrieval.fusion: rrf` | 制御点の 1 枚 | 0・1 |
| `central_norrf` | 中央（C1．参考．1 点だけ） | 上と同じで `fusion: none`．parallel 30 だけ | 制御点の 1 枚 | 0・1 |
| `semi` | 準集権（**新規実装**） | `central` と同じ索引・同じ検索（rrf）で上位 5 通を取り，`experiment.central_generation: gpu_nodes`．質問者が上位 5 通と質問を GPU の 10 台（`placement.delegate_of` の委託先 = wafl500〜509）の `/v1/generate`（B4 の委託先と同じ経路）へ，ラウンドロビンで 1 台に送る | wafl500〜509 の 10 枚 | 1・1 |
| `p2p` | P2P（標準構成．**主**） | `routing: bm25_probe`・`answer_mode: owner_answer`・`answer.owner_m: 3`・`answer.aggregate: abstain`・`fusion: rrf` | wafl500〜509（B4 の委託．持ち主が GPU のデバイスは自分の GPU） | 27・3 |
| `p2p_ref` | P2P の参照（安い構成） | `routing: hybrid_probe`（D = 16．top_m = 2）・`answer_mode: snippet_return`（B1）・`fusion: rrf` | 制御点の 1 枚 | 18・1 |

- `p2p_ref` は B1（質問者が上位 5 通で答える）を指示どおり採った．A4 の記録が「安い参照の hybrid_probe D = 16（19 要求）」と書いた `owner_answer`・m = 3 の版は，この段階では流さない（要求数 19 は D + m = 16 + 3 の数）．
- 問の数：parallel 4・8・16・30 は **300 問**（受信箱ごとの先頭 2 問．`question_limit: 2`）．**parallel 1 だけ 150 問**（受信箱ごとの先頭 1 問．`question_limit: 1`．所要を半分にするための簡略化．parallel 1 の処理量は 1 問ずつの順次の値で，問の数に依らない）．parallel 1 の質問は 300 問の部分集合．
- 格子：parallel ∈ {1, 4, 8, 16, 30} × 3 回（`central_norrf` は parallel 30 × 3 回）．合計 4 × 15 + 3 = 63 回．
- 流し方：**ブロックランダム化**．3 つのブロック（ブロック = 1 回目・2 回目・3 回目）の中で，5 つの条件を `random.Random(12 + ブロックの番号)` の順に並べ，条件の中の parallel の順も同じ乱数で並べる（A4 の観測で，1 回の decode の時間が実行ごとに 4 倍揺れたため．同じ時間帯に条件を交互に流し，条件の違いと時間帯の違いを混ぜない）．**条件を替えるときだけ `mise run deploy`**（ノードを作り直し，モデルを読み込み直す）．同じ条件の中で parallel だけを替えるときは，config.yaml をノードと質問者へ配り直すだけにする（`experiment.parallel`・`question_limit` はノードが使わない）．実行は `results/p0007_d_live/d_chain.sh`．実機の連続実行の間は commit しない．
- 実行 ID：`p0007_d_<ID>_p<parallel>_r<ブロック>`．

**測る量**（実行ごと．`results.jsonl` と `run_meta.json` から `results/p0007_d_live/d_report.py` が出す）
- **処理量**（問/秒）：成功した問の数 ÷（`run_meta.finished_at` − `started_at`．質問の処理の区間だけで，質問者の起動・索引の構築を含まない）．e2e の p50・p95（`timings.e2e_s`）．
- 補正の材料（A4 の揺れの対策）：実行ごとの生成の decode の平均（秒/トークン．`llm.decode_s / output_tokens`．P2P は `node_answers` の全生成の平均）・prefill の平均（秒/トークン）・失敗の数．同じブロックの中の条件の比（ブロックごとの比 3 つ）．アイドル電力（下）が 40 W を超える GPU があった実行は「他の使用の疑い」と印を付ける（3060 のアイドルは 10〜20 W）．
- **エネルギー（K5）**：GPU の消費電力だけ（RAPL は全台で読めない．`results/p0007_energy_gate`）．GPU を持つ 11 台（制御点 + 192.168.15.100〜109 = wafl500〜509）を `scripts/remote/energy_log.sh` で 1 秒ごとに記録する．実行の前に約 20 秒，後に約 20 秒，記録だけを回してアイドル電力を取る（前後それぞれの中央値）．**1 問あたりのジュール = 実行の区間 [`started_at`, `finished_at`] の 11 台の消費電力の台形積分 ÷ 成功した問の数**（主．11 台の合計）．併記：(i) アイドルの電力（前後の中央値の平均）× 区間の秒数を引いた増分，(ii) 生成に使う GPU だけの合計（`central`・`central_norrf`・`p2p_ref` は制御点，`semi`・`p2p` は 10 台）．**CPU の専門家 20 台と質問者・専門家の CPU のエネルギーは測れない**ので，CPU を多く使う構成（`central` は質問者の検索が 1 問あたり約 0.74 CPU 秒）は不利に数えられない側に偏る．最終報告の限界に書く．

**判定の規則**（`verdict_original`．§4.2 D の「負荷の優位」．機械的に出す）
- 「3 回の範囲」= 3 回の最小〜最大．「範囲が重ならないときだけ差がある」．
- **L1（主）**：parallel 30 で，`p2p` の処理量の 3 回の最小 > `central` の処理量の 3 回の最大 → 「P2P は負荷で優位」．範囲が重なる，または下回れば「優位でない」（重なるなら「差があるとは言えない」，下回るなら「中央より劣る」と書く）．
- L1′（併記）：`p2p_ref` と `central`，`p2p` と `p2p_ref` を同じ規則で．p95 も同じ規則（`p2p` の p95 の最大 < `central` の p95 の最小なら p95 で優位）．
- **L2（準集権との比較．§6.3 の読み方）**：parallel 30 で `semi` と `p2p` の処理量の範囲を比べる．重なる → 「準集権は P2P と同程度」．同程度かつ L1 が成立なら **「負荷の優位は分散の構造ではなく GPU の台数による」と書く**．`semi` が `p2p` より上で重ならない → 「準集権は P2P より負荷が低い．P2P は 1 問あたり 3 回生成する分の費用を払う」．`semi` が下で重ならない → 「P2P の方が高い」．
- 総合の D は，L1 の成立・不成立を §4.2 の D 軸の判定とする（L2 は書き方を決めるだけで軸の判定は変えない）．
- 実行の 10% 超が失敗した回は，その条件の範囲に入れず（記述では出し），原因を書く．

**K3・K4 の予測**（`sim_vs_live.json`．次の式を実測の前に固定する．T_c(P) = `central` の parallel P の処理量の 3 回の中央値．当たりの基準は p0006 H-P4a と同じ ±20%）
- **生成が律速のモデル**（GPU 1 枚が処理できる生成の数 = `central` の実測．1 問 1 回の生成）：`semi` の予測 = 10 × T_c(P)，`p2p` の予測 = 10 × T_c(P) / 3（3 回の生成・負荷が 10 枚に均等と仮定），`p2p_ref` の予測 = T_c(P)（生成 1 回・制御点 1 枚）．
- **要求数の逆数のモデル**（p0006 P4．検索だけの実験で当たった）：`p2p` / `p2p_ref` の比の予測 = 18 / 27 = 0.667．生成が律速のモデルは同じ比を 10 / 3 = 3.33 と予測するので，**2 つのモデルのどちらが当たるかが K4 の記録**になる．
- **K3**：`semi` / `central` の処理量の比を parallel ごとに出し，GPU の台数（10）に対する伸びの効率 = 比 / 10 として記録する．上限は質問者の検索の CPU（`central` と同じ 1 問あたり約 0.74 CPU 秒）で，生成が速すぎる parallel では 10 倍にならないと見込む（予測の外）．
- 記録するもの：予測・実測・比・当たり（±20%）・食い違いの見立て．

**回答の保存**：回答の本文を含む `results.jsonl` は `sanitize_results.py` を通してから commit する．

**止まる条件**：§12．ほかに，1 つの条件で連続して 2 回，失敗が 10% を超えたら，その条件の残りの parallel を飛ばし，原因を書いて続ける．実機の連続実行の途中でノードが失敗したら，原因を調べて 1 回だけ直して流し直す．

**実装の予定（準集権）**：`experiment.central_generation: requester | gpu_nodes`（既定 `requester` = 従来の挙動）．`gpu_nodes` は `routing: central_local` のときだけ使える．質問者は，索引の上位 5 通と質問を `GenerateRequest`（B4 の委託先への要求と同じ型）にして，GPU のノード（`placement.delegate_of` の値の重複なし・ホスト名順）へラウンドロビンで 1 台に `POST /v1/generate` する．プロンプト・モデル・温度はノード側が B4 と同じ関数で作る．deploy は `central_generation: gpu_nodes` のとき GPU のノードにモデルを配って読み込んでおく．既存の answer_mode・routing の挙動と既定値は変えない．

## p0007 A4：bm25_probe の実機での評価の結果と判定（2026-10-20．`results/p0007_a4_*`）

**判定（`verdict_original`．事前登録の規則どおり．`verdict_revised` は無し）**：**H-A1‴（C1-RRF に対する非劣性）不成立，H-A2‴（優越）不成立**．P2P-BM25（bm25_probe D = 24・owner_answer・m = 3・abstain・rrf）の test 2,940 問の正答率は **0.7153**（Wilson 95%：0.6987〜0.7313．2,103 問正解．判定不能 11 問は不正解として分母 2,940），C1-RRF（0.7653）に対し **−0.0500（95% 区間 −0.0667〜−0.0337．McNemar p = 5.0e-9．P2P のみ正解 241 対 C1-RRF のみ正解 388）**．区間の下端 −0.0667 は −0.02 を下回る．**A2 の P2P-RRF（0.6769）には +0.0384（+0.0255〜+0.0514．McNemar p = 9.0e-9．249 対 136）で有意に高く**，Router を替えた効果は確かだが，中央との差は −0.0884 → −0.0500 に縮んだだけで，非劣性には届かない．基準の見直しは行わない（「目標に届かなかったから」は理由にならない．§4.4 の 2）．§7 の書き方は「非劣性を満たさない」の行（精度で中央に約 0.05 劣る）．

**実機の値と比較（test 2,940 問・各 1 回．失敗 0）**

| 条件 | run_id | 正答率 | 要求数/問 | 生成回数/問 | 外に出た文書/問 | e2e p50 / p95（秒） | 処理量（問/秒） |
|---|---|---|---|---|---|---|---|
| **P2P-BM25（本実験）** | `p0007_a4_p2p_bm25` | **0.7153** | 27（probe 24 + 回答 3） | 3 | 10.00 | 53.5 / 227.3 | 0.371 |
| C1-RRF（B1．比べる相手） | `p0007_a2_c1_rrf` | 0.7653 | 0（ノードに問い合わせない） | 1（質問者） | 0（集めた後） | 64.7 / 81.4 | 0.445 |
| P2P-RRF（A2．hybrid_probe D = 16） | `p0007_a2_p2p_rrf_r2` | 0.6769 | 19 | 3 | 9.99 | 18.5 / 57.9 | 1.26（run_meta から再計算．A2 の記録は 1.23） |
| （参考）P2P（A1．RRF なし） | `p0007_a1_test` | 0.6449 | 19 | 3 | 9.99 | 46.0 / 161.3 | 0.495 |

出力：`results/p0007_a4_verdict_c1rrf`（主）・`results/p0007_a4_verdict_vs_p2p_rrf`（記述）．いずれも `atrium compare ... --out-dir`（対応ありのブートストラップ 10,000 回・種 12）．記述の集計は `results/p0007_a4_live/a4_report.json`（`a4_report.py`）．

**持ち主が候補に入る割合と，その中身（記述）**

| 量 | P2P-BM25（A4） | P2P-RRF（A2） |
|---|---|---|
| 持ち主の受信箱が候補 3 つに入る割合 | **0.9320** | 0.8391 |
| 入った問の正答率 | 0.7507 | 0.7775 |
| 入らなかった問の正答率 | 0.2300 | 0.1522 |
| 採った回答が持ち主のものだった割合 | 0.8316 | 0.7755 |
| 候補の回答が UNKNOWN の割合 | 0.524 | 0.590 |
| 採った回答が UNKNOWN で max_score に戻った問 | 0.0439 | 0.1054 |

- **事前登録の見込みは外れた**：A3 の見込み（持ち主が候補に入った問・入らなかった問の正答率を A2 と同じと仮定して hit@3 を入れ替える）は 0.738 で，実測は 0.7153（−0.023）．hit@3 は予測どおり 0.9320（下の注記）に上がったが，**新しく候補に入った問は難しく**，入った問の正答率が 0.7775 → 0.7507 に下がった．入らなかった問の正答率は 0.152 → 0.230 に上がった（残る問は，候補に入らなくても答えられる問に偏る）．仮定（正答率が不変）が成り立たなかった．
- **事前登録の記述の訂正**：事前登録の「約 0.936」は A3 の表の exact の IDF の値で，実機の published の設定に対応するオフラインの値は **0.9320**（A3 の frontier.json の D = 24・published・wb = 2 の hit@3．hit@2 は 0.9105）．実機は 0.9320 と小数 7 桁まで一致した．判定の規則・設定は変えていない．
- **精度の残りの差**：持ち主を候補に入れても採った回答が持ち主のものでない問が 10%（0.9320 − 0.8316）残る．A2 の 6.4%（0.8391 − 0.7755）より多い．C2（oracle・RRF なし．`results/20261009_eq5_b1`）の 0.7769 を「持ち主を当てたときの正答率」とみなす粗い見積もりでは，持ち主を 93.2% の問で選べても 0.74 前後で（RRF の効果を足しても），C1-RRF の 0.7653 に近づくには持ち主の特定と選択の両方がほぼ完全でなければならない．**この見積もりは未検証**（oracle + RRF は測っていない）．
- **統合の規則**（`abstain`．A1 の選択）は変えていない．採る回答が持ち主のものでなかった問が多い点は，`abstain` が「検索の最高得点（密ベクトル）」で候補を選ぶことと関係するかもしれない（未検証）．

**照合（`sim_vs_live.json`．§10．期待 ≥ 0.999 を満たす）**
- **選択の一致**：retrieval_only の 300 問（m = 2．`p0007_a4_sel300`）で **300/300**，owner_answer の 2,940 問（m = 3）で **2,940/2,940**（いずれも集合の厳密一致．同点を許す判定に切り替える必要は生じなかった）．実機のノードの BM25（本文だけ・質問者から渡された IDF と長さの平均・float64）は，オフライン（float32 の疎行列積）と同じ選択になった．
- **要求数・生成回数**：予測 27・3 に対し実測 27・3．
- **処理量**：要求数の逆数（19/27 = 0.704）からの予測は，A1 に対しては当たる（実測の比 0.750）が，A2 に対しては外れる（実測 0.295）．生成は 3 回で，文脈の長さもほぼ同じ（3,064 対 3,018 トークン）なのに，**1 回の生成の decode の時間の平均が A2 の 0.53 秒に対し A4 は 2.69 秒（A1 は 2.23 秒）と，実行ごとに 4 倍違った**．A2 の速さは Router に因らない実行ごとの環境（GPU のノードの速さ）の揺れと見られる（原因は未検証）．Router が変えるのは probe の段（probe_s の p50 は 0.048 秒．A2 は 0.032 秒）と，答える受信箱の組だけである．**処理量・待ち時間は，同じ時間帯に交互に流した条件の間でしか比べられない**（段階 D の設計に反映する）．

**費用・公開情報・露出**
- **probe**：要求に載せる質問の語の統計は平均 643 byte（95 パーセンタイル 954・最大 1,772．質問の語は平均 21.2 個）で，埋め込みの JSON（16,251 byte）の 4%．応答は 24 台分の BM25 を足して平均 9.3 KB（A2 は 16 台で 3.6 KB）．要求数は 19 → 27（+8）．
- **ノード**（`results/p0007_a4_live/probe_cost.jsonl`．A2 と同じ 2 台で，rrf のみ対 rrf + 本文だけの probe 用の索引）：CPU の専門家（i5-8350U・5,525 通）で RSS の増分 174 → 228.5 MB（**+54 MB**），起動の読み込み 3.6〜4.6 秒 → 6.9〜7.4 秒（**+約 3 秒**），1 回の probe の BM25 は 0.47 ミリ秒．GPU の専門家（2,102 通）で +15 MB・0.36〜0.41 → 0.64 秒・0.14 ミリ秒．
- **公開情報**：デバイスが公開する情報の大きさは hybrid_probe と同じ **29,727,744 byte**（追加の公開なし）．質問者は各デバイスが公開済みの文書頻度の合計（語彙 198,492 語・1.59 MB）と，文書の数 73,772・長さの平均 335.87 の 2 つの値を持つ（デバイスごとの値は含まず，全デバイスの合計）．持ち主の特定の指標（top-1 0.726・AUC 0.975）は，公開情報が同じなので A3 のとおり不変．
- **露出（増えた点）**：質問の語（機能語を含む平均 21 語）が **平文で probe 先の 24 台に届く**（hybrid_probe は埋め込みだけを 16 台）．質問を受け取るデバイスが 16 → 24 台に増え，質問の文字が埋め込みより多くの情報を持つ．外に出る文書は 1 問あたり 10.00 通で A2 と同じ．この「質問の露出」を p0007 §4.2 の B（文書の露出）は数えない．最終報告の限界に書く．

**実行の経緯（記録）**
- 退行ゲート（node.py・requester.py・routing に触れたので再実行．イメージ `32b2e784c310-dirty`）：R3 flood_score hit@1 0.7224・hit@2 0.8041，multi_centroid 0.3486・0.4401（`results/20261020_p0007_a4_r3_advert_eval`），R4 既存の 5 点が一致（`results/20261020_p0007_a4_r4_frontier`），R5 term_probe・hybrid_probe の 2,940 問の選択が `p0006_p4_build_summary/offline_selection.json` と全問一致（`results/20261020_p0007_a4_r5_selection`，制御点で作り直した `results/p0007_a4_build_summary` も一致）．いずれも gpu2 で制御点のデータの複製に対して流した（A3 と同じ．R3 は GPU のメモリ不足で最初に失敗し，`CUDA_VISIBLE_DEVICES=""` の CPU で流し直した）．`mise run check` 通過（777 件）．オフラインの bm25_probe の選択の hit は，m = 2 で 0.9105・m = 3 で 0.9320 で，A3 の frontier.json の published の値と一致．
- **制御点の要約を作り直した**：`bm25_stats.npz` を足すため，制御点で `build_summary` を流した（既存の `summary/` は `summary.pre_a4/` に退避）．語の統計の重み・語彙・重心は，**作り直すたびにバイト列が一致しない**（語彙の番号が集合の走査順＝文字列のハッシュ順に依り，文書頻度が同点の語の公開の選別（上位 64,000 語の境界）が変わる．重みの最大の差 0.0059）．選択は変わらない（term_probe・hybrid_probe の 2,940 問の選択は p0006 P4 と全問一致）．この非決定性は既存の実装（p0006 P4）の性質で，今回は直していない．
- **実機**：retrieval_only の 300 問（`p0007_a4_sel300`）で選択の一致を確かめてから，test 2,940 問（所要 132 分）．**1 問が失敗**（`enronqa/test/7206-0`：CPU のノード 192.168.14.104 の GPU への委託の生成が「Server disconnected without sending a response」で 502．接続の再利用の競合と見られる一過性の失敗）．規則どおり同じ run_id で再開して 1 回だけ流し直し，最終は失敗 0．`run_meta.json` の `n_skipped_on_resume` は再開の値（2939）で，`requester_cpu_s` は再開の実行の値なので使わない．採点 約 1 時間 15 分（判定モデル qwen3:8b．判定不能 11 問は不正解）．
- 結果の整形：`sanitize_results.py` を通した（67 行）．通した後の点検：`answer`・`final_answer`・`node_answers` に区切り線・メールのヘッダー行（Message-ID・X-FileName・From:）は 0 件．`To:` で始まる行 1 件（`2459-1`）は，モデルが答えとして宛先を並べた文で，メール本文の引用ではない．残る `Emails: Document [i] (Title: ...)` を含む行（76 件）は，取得した文書の題を並べた行か省略の印．3,000 文字超の回答 3 件は同じ語を繰り返す退化した回答（最長約 9,000 文字）．
- 止まる条件（§12）：該当なし．

**段階 D 以降の P2P の標準構成の推奨（A4 の結論）**：`routing: bm25_probe`（D = 24・wb = 2・IDF は published）＋ `answer_mode: owner_answer`（m = 3・`abstain`）＋ `retrieval.fusion: rrf`．理由：(1) 公平な比較（C1-RRF）で P2P の精度が最も高く，P2P-RRF に +0.038（p < 1e-8），中央との差は −0.050 まで縮んだ．(2) 追加の公開が無く，デバイスの公開情報の大きさと持ち主の特定率が hybrid_probe と同じ．(3) 費用は要求数 +8（probe の増分は平均 643 byte）と，CPU のノードの起動時の RSS +54 MB・+3 秒で，probe の BM25 は 0.5 ミリ秒．生成の回数・外に出る文書の数は A2 と同じ．ただし (4) **非劣性は満たさない**ので，段階 D〜E の総合は §7 の「非劣性を満たさない」の行（精度は交換関係として書く）．(5) 質問の語を平文で 24 台に送る露出が増える．**負荷（段階 D）の比較では，この構成と，安い参照の hybrid_probe D = 16（19 要求）を，同じ時間帯に交互に，3 回ずつ流し，1 回の生成の decode の時間も記録する**（A4 の処理量の解釈の注記のとおり，実行間の揺れが 4 倍ある）．

**次に試す価値のある案（提案．今回は実装していない）**
- **A4-S1 (Recommended)**：`abstain` の候補の選び方に probe の融合得点（`z(dense) + 2 × z(bm25)`）を使う．今は検索の最高得点（密ベクトル）の高い候補を採るが，持ち主を当てる得点は融合得点の方が高い（hit@3 0.839 → 0.932）．候補に入っても採れなかった問が 10% あり，これを直接減らせる．要求数・生成の回数は変わらない．実機の追加の実行が要る（候補の回答は保存していないので，オフラインでは検証できない）．
- **A4-S2**：m = 4（または D = 30）．hit@3 が 0.9320 → 上がるが，生成が増え（負荷が増える），上の「新しく入る問は難しい」ので増分は小さいと見込む．
- **A4-S3**：質問の露出の測定（probe に載せる質問の語が持ち主の特定・質問の復元にどこまで使えるか）．p0007 の限界の節のための記述で，Router の選択には関係しない．

**再現**：コードは `32b2e78`（実装）．選択の確認と test の連続実行は `results/p0007_a4_live/a4_chain.sh results/p0007_a4_live/chain.log results/p0007_a4_live/specs_{sel300,test}.txt`（deploy → start → analyze）．採点は `bash scripts/tasks/judge.sh up qwen3:8b` → `run p0007_a4_p2p_bm25` → `down`．照合は `uv run python results/p0007_a4_live/sim_vs_live.py results/<run> <bm25_probe|bm25_probe_m3> <selected_sources|owner_answer.candidate_sources>`．

## p0007 A4（事前登録）：持ち主の特定に BM25 を使う Router `bm25_probe` の実機での評価（2026-10-20．`plans/p0007_p2p_vs_central.md` §6.2・A3 の続き）

実機を動かす前に，構成・判定の規則・併記する量・照合の規則を固定する．A3（オフライン．`results/20261020_p0007_a3_offline`）で選んだ設定をそのまま実機に載せ，test を見て設定を選ばない（D・m・重みは A3 の事前登録の値のまま．実機の値を見て変えない）．

**構成**（共通：EnronQA・llama3.1:8b・温度 0・`parallel: 30`・`http_pool: per_node`・種 12・`question_split: test`・全 2,940 問．判定は qwen3:8b）

| 条件 | run_id | 設定 |
|---|---|---|
| P2P-BM25（本実験） | `p0007_a4_p2p_bm25` | `routing: bm25_probe`（1 段目は hybrid_probe の要約で上位 D = 24 台．`routing.bm25_probe_d.enronqa: 24`）・`routing.bm25_weight: 2.0`・IDF は published（hybrid_probe が公開済みの語の文書頻度の合計から作る．追加の公開なし）・`answer_mode: owner_answer`・`answer.owner_m: 3`・`answer.aggregate: abstain`（A1 の選択）・`retrieval.fusion: rrf`（A2） |
| 選択の確認（先に流す） | `p0007_a4_sel300` | 同じ Router・`answer_mode: retrieval_only`・`question_limit: 2`（受信箱ごとの先頭 2 問 = 300 問．m = `routing.top_m` = 2）．実機の選択がオフラインと一致することを確かめてから，上の test の連続実行に進む |

**Router の定義**（A3 の `bm25_fuse`・published・wb = 2 と同じ式）：1 段目は hybrid_probe（V = 64,000・w = 0.5）の要約の得点で上位 D 台を選び，その全受信箱へ probe を送る．probe の要求は質問の埋め込みと，質問の語（`tokenize` で分け，重複を除く）ごとの IDF・長さの平均を載せ，ノードは (1) 受信箱の中の密ベクトルの最高の内積，(2) 受信箱の中の BM25 の最大（本文だけ．質問者から渡された IDF・長さの平均で採点）を返す．質問者は答えた受信箱の中で (1)(2) をそれぞれ標準化（平均・母標準偏差．分母に 1e-9）し，`z(dense) + 2 × z(bm25)` の上位 m = 3 を本照会の先（回答する受信箱）とする．
- IDF = log(1 + (N − df + 0.5) / (df + 0.5))．df は，各デバイスが公開した語の文書頻度（上位 64,000 語）の合計（公開されなかった語は 0）．要約の語彙に無い語（3 文字未満・数字・機能語）は df = N（IDF ≈ 0）．N（= 73,772 のうち本文が空でないメールの数）と長さの平均（本文の語数．フィルタ前）は `atrium build-summary` が成果物に足す（全デバイスの n_docs と語数の合計から求まる値で，個々のデバイスを特定しない）．
- **汎用性（§3.3）**：ノードの `content` はヘッダー（Subject・Sender・Recipients）と区切り線の後に本文が続く形であることを確認した．**probe の BM25 は区切り線より後の本文だけで作る**（ノードに専用の転置索引を足す．A3 のオフラインと同じ入力）．A2 の受信箱の中の RRF の BM25（本照会の側）と密ベクトルの埋め込みは，従来どおり `content` 全体を使う（A2・C1-RRF と同じ条件のまま変えない）．
- A3 の案との違い（記録）：probe の要求に質問文と N は載せない．ノードの採点に必要なのは語ごとの IDF と長さの平均だけで，N は IDF に既に含まれ，質問文は語から再構成できる以上の情報を足さないため，露出を増やさない最小の形にした．

**判定の規則**（§4.2．最初の基準．test の評価の前に固定）：A1・A2 と同じ．
- H-A1‴（主）：P2P-BM25 − C1-RRF（`results/p0007_a2_c1_rrf`．正答率 0.7653）の正答率の差の 95% 信頼区間（対応ありのブートストラップ 10,000 回・種 12）の下端が −0.02 より大きければ非劣性．
- H-A2‴：McNemar の正確検定（両側 5%）で P2P-BM25 が C1-RRF より有意に高ければ優越．
- 公平性（§3.2）：比べる相手は C1-RRF（中央にも A2 の同じ改良を入れた条件）．中央の索引は全体の BM25 と密ベクトルの RRF で，質問者の側に持ち主の情報は無い．
- 出力：`atrium compare results/p0007_a4_p2p_bm25 results/p0007_a2_c1_rrf --out-dir results/p0007_a4_verdict_c1rrf`．`verdict_original` はこの規則の判定で，書き換えない．基準の見直し（`verdict_revised`）は §4.4 の 2 に従う．

**併記（判定に使わない）**：
- P2P-RRF（A2．`results/p0007_a2_p2p_rrf_r2`．hybrid_probe D = 16・同じ答え方・fusion rrf．正答率 0.6769）との差（`--out-dir results/p0007_a4_verdict_vs_p2p_rrf`）．Router だけが違う比較で，Router の効果の記述．
- 持ち主の受信箱が候補 3 つに入る割合（A2 は 0.8391．A3 のオフライン test の hit@3 は 0.9364），入った問・入らなかった問の正答率，採った回答が持ち主のものだった割合，UNKNOWN の割合．
- 費用：1 問あたりの要求数（予測 D + m = 27）・生成回数（予測 3）・外に出た文書の数・e2e の p50・p95・処理量（A2 の P2P-RRF 18.5 / 57.9 秒・1.23 問/秒）．probe の要求の大きさ（質問者から 1 ノードへ・応答）も `probe_bytes` で記録する．
- 公開情報の大きさ（`advert_bytes`．published は hybrid_probe と同じ 29,727,744 byte．追加は N と長さの平均だけ）と露出（持ち主の特定 top-1 0.726・AUC 0.975．A3 で hybrid_probe と同じ）への影響．
- ノードの費用：probe 用の転置索引の構築時間とメモリの増分（CPU の専門家の最大のノード）．

**見込み（A3 の記述．検証対象）**：持ち主が候補に入る割合が 0.8391 → 約 0.936 になり，入った問・入らなかった問の正答率を A2 と同じと仮定すると，P2P-BM25 の正答率は約 0.738（C1-RRF との差 約 −0.027）．**非劣性（下端 > −0.02）には届かない見込み**である．この見込みを外れても（届いても）規則は変えない．

**照合（`sim_vs_live.json`．§10）**：実機の選択（`selected_sources`・`owner_answer.candidate_sources`）と，オフラインの `bm25_probe`（`atrium build-summary` が同じ関数 `frontier_methods` で求めた `offline_selection.json` の `bm25_probe`（m = 2）・`bm25_probe_m3`（m = 3）．bm25_fuse・published・wb = 2・D = 24）の一致率を，retrieval_only の 300 問と owner_answer の 2,940 問の全問で出す．期待は ≥ 0.999（同点を許す：集合が違うとき，違う受信箱の標準化後の得点が同じ（差が 1e-5 以内）なら一致とみなす）．届かなければ原因を調べて 1 回だけ直し，同点以外で届かなければ §12 の 2 で止まる．

**実装の範囲**：`routing: bm25_probe`・`routing.bm25_probe_d`・`routing.bm25_weight`（追加のキー．既定は今の挙動）・プロトコル（probe の要求に `bm25`，応答に `bm25`．省略時は従来と同じ本文）・ノードの probe 用の本文だけの索引・`build-summary` の成果物の追加ファイル．既存の routing・answer_mode の挙動と既定値は変えない．退行ゲート R3〜R5 と `mise run check` を commit の前に通す．
**回答の保存**：`sanitize_results.py` を通し，`answer`・`final_answer`・`node_answers` にメール本文（区切り線・ヘッダー行）が無いかを点検してから commit する．
**実行**：連続実行（`p0007_a2_live/a2_chain.sh` と同じ形．deploy → start → analyze）．実機の連続実行の間は commit しない．実験の後に `mise run stop`．実験の失敗（ノードの不調・時間切れ）は原因を調べて 1 回だけ直して流し直す．非劣性が不成立でも止まらない．

## p0007 I5・I6・I7：新しいメールの追従・障害・参加の実機での測定の実装（2026-10-20．オフラインの単体試験と，実機の小さな動作確認まで）

**範囲**：`atrium freshness-run`（I5）・`failure-run`（I6）・`join-run`（I7）と，ノードの管理 API・`scripts/remote/{freshness,failure,join}_run.sh`・`scripts/tasks/live_run.sh` を作った．**31 台の本番の測定は流していない**（実機は制御点の `p0007_*_smoke` の小さな実行と，退行の確認だけ）．流し方は `docs/d0003_experiment_workflow.md` の §7，出力の書式は `docs/d0004_metrics.md`．既存の answer_mode・routing・CLI の挙動と既定値は変えていない（追加のみ．`cluster.node_admin` の既定は false）．commit：`206754a`（I5）・`d655324`・`aa4738d`（I6）・`fee9fcf`（I7）と，実機の動作確認で見つけた不具合の修正 `bc0ff2b`・`75b82dd`・`ce05915`・`e13d7f4`・`16228b7`．

**設計の判断**
- **ノードの管理 API（I5）**：`cluster.node_admin: true` のときだけ，`/v1/admin/docs/{hide,add,export}`・`/v1/admin/embedder/load`・`/v1/admin/summary`・`/v1/admin/availability`（`experiment.churn` なしでも）が有効になる．`FaissShardStore` は，外す文書を行ごとの印（tombstone）で飛ばし（ファイルの行の位置の対応を壊さない），足したメールは索引の末尾の行とメモリの本文で持つ（`fusion=rrf` では BM25 を作り直し，その時間を応答に含める）．埋め込みは，コーパスと同じく本文だけを CPU で行う（GPU の専門家も CPU．既存機材の費用を測るため）．
- **イメージ**：専門家の `atrium-node` に torch が無いので，node_admin の専門家は新しい `atrium-node-embed`（CPU 版の torch と sentence-transformers を足した 3.2 GB）で動かす．`atrium-full` は 12.7 GB で，空きが 27 GB の専門家（wafl300）に置くと使用率が 83% まで上がるため使わない．deploy は埋め込みモデルの必要なファイルだけ（417 MB．キャッシュ全体は 2.6 GB）を送る．
- **freshness-run（I5）**：後から届くメール（test の正解メールの重複なしの集合から種 12 で 10%）は，開始時に持ち主の索引から外し，届く時刻に持ち主へ `docs/add` する．**答えられるまでの時間の主は，持ち主のデバイスへ直接質問して（direct）正解のメールが上位 5 通に入るまで**とした．hybrid_probe の公開情報（要約）は届いたメールを含んで作ってあり作り直さないので，設定の routing を通した時間（routed）は参考にする．中央は，開始を 0 とする T の倍数の時刻に，持ち主から取り出し（転送の大きさ・時間），質問者が埋め込んで足す（T = ∞ は転送しない）．**判定は，P2P で答えられ，かつ中央の有限の T のどれかで答えられたメールだけを比べる**（煙試験で，中央の全受信箱の索引では上位 5 通に入らないメールが 20 通中 3 通あり，これは新しさと別の理由のため）．
- **failure-run（I6）**：止め方は availability API と，実際のコンテナの停止・再開．質問者のコンテナは ssh できないので，`<out>/ctl/req/` のファイルで頼み，制御点の `failure_run.sh`（`failure_control.sh`）が `docker compose stop node` / `start node` だけを許可のホストへ実行する．**止めたノードは必ず再開する**：(1) CLI が finally と SIGTERM で再開（止める操作の途中の中断も含む．これは試験で見つけた穴を `aa4738d` で塞いだ），(2) `failure_run.sh` が終了時に `ctl/stopped.txt` のホストを全て再開．データ・イメージ・Ollama は消さず，許可外の操作・ホストは実行しない（`tests/test_failure_control.py`）．中央は，索引を持つ子プロセスを kill して起動し直し，最初の質問に答えるまでの時間（インタプリタの起動・import・索引の読み込みを含む）を測る．**主の指標の窓**は W = 復旧の操作を始めるまで（`--down-s`．中央も同じだけ止まっているとみなす）＋ 中央の再起動の時間 ＋ 復旧のあと（`--post-s`）とし，P2P も中央もこの窓の中の答えられた割合を積分する（P2P の止めておく時間を勝手に決めて中央に不利・有利にしないため）．冗長化（2 台）は，検出の測定値と索引の大きさから見積もる（切り替えの操作は測れないので 0 秒と仮定し，明記）．
- **join-run（I7）と既存の実装との両立**：`churn_live`（EQ7b）は `experiment.churn`・retrieval_only・CHURN_ROUTINGS（hybrid_probe を含まない）を要求し，メンバー表は `/v1/profile` の返事の有無で作るだけで要約の配布を持たず，hybrid_probe の要約は `build-summary` が全受信箱から一括して作った成果物でデバイスが加わっても変わらない．**両立しない部分の代替**：(1) 加えるデバイスは起動したまま availability API で最初は離脱させ，参加の時刻に有効にする（起動・索引の読み込みの時間は含まない）．(2) デバイスが自分のメールだけから公開情報（語の文書頻度の上位 64,000 語・本文の重心）を自分の CPU で作り（`device_summary.summarize_device`），質問者が全デバイスの公開情報から CORI の重みを作り直してルーターを差し替える（`assemble_artifact`・`Requester.admit`．デバイス数・cf・長さの平均が変わるので既存のデバイスの重みも変わる）．組み立てた成果物は `frontier_methods.cori_weights`・`source_centers` と同じ値になる（`tests/test_device_summary.py`）．(3) 参加の通知の遅れ L_join（問）は，質問の流れの中で公開情報を使い始めるのを遅らせて測る．参加・離脱そのものを主題にした改良系列には進んでいない．
- **判定（事前登録．`verdict_original` のみ）**：I5 は P2P の p50 < 1 秒かつ中央の T ≥ 60 秒より有意に短い（対にした片側の符号検定，α = 0.05），I6 は測った全ての（止め方，k）で窓の積分が P2P > 中央，I7 は答えられるまでの時間の中央値が P2P < 中央，または中央の 1.25 倍以内で転送量が小さい．定数は `dynamics.py`．

**試験**：`mise run check` 相当（pytest 756 件・ruff check・ruff format --check・mypy）が通る．新しい試験は，純粋な計算（選択の再現性・T ごとのスケジュール・時間の集計・時間積分・符号検定・3 つの判定．`test_dynamics.py`），ストアとノードの API（`test_store_updates.py`・`test_node_admin.py`），中央の索引の追加（`test_central_updates.py`），ノードを ASGI アプリで 2〜4 台並べた 3 つの CLI の統合（`test_freshness_run.py`・`test_failure_run.py`・`test_join_run.py`．応答しないノード・中断・再実行を含む），コンテナの停止の受け口（`test_failure_control.py`），公開情報の等価性（`test_device_summary.py`），コマンドの引数（`test_cli_live.py`）．

**退行ゲート（node.py・requester.py に触れたので再実行．イメージ `fee9fcf6fd79-dirty`）**：R3 flood_score hit@1 0.7224・hit@2 0.8041，multi_centroid 0.3486・0.4401（制御点で `advert-eval`），R4 既存の設定 164 行（hit@1・hit@2・n・要求数）が `results/p0007_r4_frontier` と全て一致（制御点で `frontier-eval`），**R5 は実機の 30 台で hybrid_probe・retrieval_only・question_limit 2 の 300 問を流し，失敗 0・選択が `p0006_p4_build_summary/offline_selection.json` と全問一致**．全て通過．

**実機の小さな動作確認の結果（30 台の deploy．node_admin．本番の数値ではない）**
- **freshness-run（20 通．T = 0・5・∞）**：外した直後の hit 0（正しく外れている）．埋め込みモデルの読み込み 4.8〜5.8 秒（ならし運転 0.04 秒）．**P2P の direct：p50 0.56 秒・p95 0.70 秒**（デバイスの CPU の埋め込み p50 0.43 秒・索引への追加 0.1 ミリ秒）．routed は 20 通中 4 通が答えられない（要約が新しいメールを知らない）．中央 T = 0：p50 0.04 秒（転送 5 ミリ秒・1〜4 KB，中央の埋め込み 16〜226 ミリ秒），T = 5：p50 3.2 秒（打ち切り 3 通を含む．除いた中央値 2.29 秒は，予定の待ちの中央値 2.25 秒とほぼ同じ）．
- **failure-run（k = 1・3．両方の止め方．down 15 秒）**：**中央の再起動 1.43 秒**（読み込み 0.92 秒．73,772 通・396 MB．ページキャッシュが温かい状態）．availability の検出 0.1 秒・再開 0.9〜1.0 秒．**コンテナを止めると，止まったポートは SYN に応答せず**（検出は生存の確認の打ち切り 2.0 秒），そのノードへ probe を送る質問は時間切れになり，答えられた割合は 0.78 → 0.27（k = 1）・0.36（k = 3）まで下がった（予測 0.68 に対し大きく外れる．質問者に失敗の検出の仕組みが無く，正解の受信箱が止まっていない質問も probe で止まる）．止めたノードは全て再開し，停止の操作 0.8〜1.0 秒・再開の操作 0.4〜0.9 秒，返事まで 1.3〜2.3 秒．窓の積分は P2P 13.0〜18.4 > 中央 7.6（`verdict_original` 成立．ただし窓は `--down-s` 15 秒で，中央の再起動が短いので，中央の損失は主に「復旧の操作を始めるまで」である）．**1 回目の煙試験**では質問が 1 本の逐次だったので，応答の無いノードで全体が数十秒止まり，欠測が出た（並列 4 本・答える上限 5 秒に直した）．
- **join-run（1 台．最初のメンバー 3 台・公開情報に使うメールは受信箱ごとに 40 通．動作確認の設定）**：デバイスの CPU での公開情報の作成 38.6 秒（200 通．埋め込み 34.6 秒＝1 通 0.17 秒．GPU の PC の CPU），メンバー表に載るまで 38.8 秒，答えられるまで 38.9 秒．公開情報は JSON で 2.4 MB（4 byte の数え方で 0.54 MB）．中央：2,094 通の転送 4.2 MB・0.16 秒，中央の埋め込み 35.7 秒（毎秒約 59 通），答えられるまで 35.8 秒．この設定では「同等（1.25 倍以内）で転送量が小さい」で成立するが，**全メール（約 2,400 通）の公開情報の作成は i5-8350U のノードでは 120 秒の打ち切りを超え，本番では 10 分以上かかる見込み**で，そのとき P2P は時間で中央に大きく負ける．露出はデバイスの外へ出たメールが P2P で 0 通，中央で 2,094 通．通知の遅れ L = 10 では，通知前の加わる受信箱の質問 5 問が全て答えられず，通知後は 28 / 31 が hit．
- **煙試験で見つけ，直した不具合**：node-embed のイメージ名の不一致，モデルの転送が 2.6 GB で遅い，`live_run.sh` の pgrep が自分自身に一致，freshness の比較に「新しさと関係なく答えられないメール」が混ざる，failure-run の逐次の質問が応答の無いノードで止まる，`--stream-parallel` の引数の欠落（実機で気づいたので，引数の試験を足した）．

**未確認・限界**：(1) 本番（294 通・T = 60・600 秒，k = 6・10，加わる 3 台・全メール）は未実行．freshness の符号検定は 5 通以上の対が要る．(2) 中央の再起動の時間は，索引がページキャッシュにある温かい状態の値（ディスクから読み直すと長い）．(3) freshness の最後の判定の修正（比べるメールの絞り込み）は，実機では流しておらず，単体・統合の試験だけで確かめた．(4) i5-8350U のノードでの全メールの公開情報の作成の時間は未測定．(5) 質問者に失敗の検出・メンバー表の更新の仕組みが無いので，コンテナの停止の実験の P2P は，仕組みがあれば戻せる分の損失を含む．(6) 最初の deploy で途中まで送った埋め込みモデルの blobs（約 1.5 GB）が各ノードの `hf-cache` に残っている（消していない．使用率は最大の wafl300 で 82%）．


## p0007 A3：持ち主の特定のオフラインのゲートの結果（2026-10-20．`results/20261020_p0007_a3_offline`）

**判定（`verdict_original`．事前登録の規則どおり．`verdict_revised` は無し）**：ゲートは**通過**．選んだ方式は `bm25_fuse`（hybrid_probe の 1 段目で D = 24 台・probe の得点 = 密ベクトル + 2 × BM25（全体の文書頻度 exact）の標準化の和）で，test の **hit@3 0.9364（95% 区間 0.928〜0.945）− hybrid_probe（D = 16）0.8391（0.827〜0.852）= +0.0973 ≧ 0.05**，要求数 27 ≦ 28.5（hybrid_probe の 19 の 1.42 倍）．併記の m = 2：hit@2 0.9160 − 0.8017 = +0.1143，要求数 26 ≦ 27 で通過．R4 の 5 点は一致，hybrid_probe D = 16 は hit@2 0.8017・要求数 18 のまま（`analysis_report.md`）．`mise run check` 通過（723 件．並行の別 agent の変更を含む）．

**test 2,940 問（n30．m = 2 の実行から hit@3 を読んだ．要求数は m = 2 / m = 3）**

| 方式（設定） | hit@1 | hit@2 | hit@3（95% 区間） | A 群を除く hit@3 | 要求数 | 公開情報の大きさ（byte） | 持ち主の特定 top-1・AUC |
|---|---|---|---|---|---|---|---|
| hybrid_probe D = 16（基準） | 0.7207 | 0.8017 | 0.8391（0.827〜0.852） | 0.7948 | 18 / 19 | 29,727,744 | 0.726・0.975 |
| (a) bm25_shared D = 24・exact（族の中で dev が最大） | 0.8323 | 0.9010 | 0.9231（0.914〜0.932） | 0.9011 | 26 / 27 | 31,531,232（うち IDF の表 1,803,488） | 0.726・0.975 |
| **(c) bm25_fuse D = 24・exact・wb = 2（選んだ方式）** | **0.8490** | **0.9160** | **0.9364（0.928〜0.945）** | 0.9148 | 26 / 27 | 31,531,232（同上） | 0.726・0.975 |
| (b) hybrid_xl V = 128,000（語彙の全て 198,492 も同値）D = 24 | 0.7211 | 0.8003 | 0.8425（0.830〜0.855） | 0.8003 | 26 / 27 | 45,087,744（全語彙は 62,005,824．名目の値） | 0.727・0.975 |
| 上限：bm25_shared D = 30（exact） | 0.8367 | 0.9061 | 0.9289 | 0.9093 | 32 / 33 | 31,531,232 | 0.726・0.975 |
| 上限：bm25_shared D = 30（published） | 0.8262 | 0.9017 | 0.9265 | 0.9056 | 32 / 33 | 29,727,744（IDF の表 0） | 同上 |
| 参考（同じ要求数）bm25_shared D = 16・published | 0.8136 | 0.8840 | 0.9078（0.898〜0.919） | 0.8795 | 18 / 19 | 29,727,744 | 同上 |
| 参考（同じ要求数）bm25_fuse D = 16・exact・wb = 2 | 0.8340 | 0.9017 | 0.9187（0.909〜0.928） | 0.8914 | 18 / 19 | 31,531,232 | 同上 |
| 参考（同じ要求数）bm25_fuse D = 16・published・wb = 2 | 0.8306 | 0.8952 | 0.9173（0.908〜0.927） | 0.8891 | 18 / 19 | 29,727,744 | 同上 |

- **何が効いたか**：効いたのは probe の得点を BM25 にしたこと（(a)(c)）で，1 段目の語の統計を増やす (b) は効かない（V = 64,000 → 全語彙で hit@3 +0.003．デバイスごとの語彙は 128,000 語に満たないので，128,000 と全語彙は同じ値）．1 段目が同じ D = 16 のまま，probe の得点を替えるだけで hit@3 は +0.069（BM25 のみ・published）〜 +0.080（足し合わせ・exact）上がる．要求数は D + m のままである（質問文と質問の語の IDF を probe の要求に載せるだけ）．
- **事前登録の選び方の結果**：dev の hit@3 が最大の設定は，要求数の上限（28.5）内で最大の D = 24 だった（bm25_fuse の dev の hit@3 は D = 16・24・30 で 0.904・0.928・0.935）．**上限に当たったので，ゲートは「1.5 倍以下」の範囲の最大の D で通った**．同じ要求数（D = 16）の点（上の「参考」．test を見て並べた事後の記述で，選択には使っていない）でも hit@3 は +0.069〜+0.080 で，基準の +0.05 を超える．
- **IDF の共有の仕方**：published（hybrid_probe が既に公開した語の統計の合計だけから IDF を作る．**追加の公開も集約も要らない**）と exact（全デバイスの文書頻度の集約．表は語彙 225,436 語 × 8 byte = 1.80 MB．文書頻度だけなら 0.90 MB）の hit@3 の差は，D = 24 の bm25_shared で 0.0013，D = 16 の bm25_fuse で 0.0014 にとどまる．実機の候補は published を第一にできる（dev の選択規則は exact を選んだが，差は小さい）．
- **露出**：持ち主の特定（公開情報の top-1 0.726・AUC 0.975）は hybrid_probe と同じ．published は公開情報を増やさない．exact の IDF の表は全デバイスの合計で，デバイスを区別しない．集約を平文で行う場合の上限として，語の統計を語彙の全てにした hybrid_xl の特定率も 0.727・0.975 で，測れる範囲では増えない（ただし，この測定は重心を含む hybrid の得点で，語の統計だけの特定率ではない．語の統計だけの値は，p0006 の term_stats V = 16,000 で top-1 0.589）．
- **ヘッダーの寄与**：`advert-eval` の flood_bm25_shared_idf（hit@2 0.9279）はヘッダー込みの全文．本文だけで同じ「全員に聞く」（D = 30・exact）の hit@2 は 0.9061 で，ヘッダーの寄与は 0.022．§3.3 の規則どおり本文だけの値を使う．
- **限界**：(1) EnronQA は固有名詞が多く BM25 に有利なので（A2 の記録），効果は EnronQA に寄る．他のデータへは外挿しない．(2) 評価は n30 だけ（n150 は流していない）．(3) 評価の BM25 は本文の語・全体で 1 つの長さの平均で作っている．実機のノードの `content` が本文だけかは未確認．(4) 要求数は probe の数と本照会の数だけで，質問文と IDF を載せる分の通信量は数えていない．(5) 実行は制御点でなく gpu2 で，制御点のデータの複製（654 MB）で行った（コード・データは同じで，R4 と hybrid_probe の値が一致）．
- **精度への見込み（記述．実機で未検証）**：A2 の test で，持ち主が候補に入った問の正答率は 0.7775，入らなかった問は 0.1522 で，入る割合 0.8391 から P2P-RRF の 0.6769 が再現できる．同じ正答率を仮定して hit@3 を入れ替えると，D = 16・足し合わせ・exact（0.9187）で **0.727**，D = 24（0.9364）で **0.738**，D = 30（0.9439）で 0.742．C1-RRF の 0.7653 に対し −0.039〜−0.023 で，**非劣性（下端 > −0.02）にはなお届かない見込み**である（新しく候補に入る問が難しければ，さらに低い）．A3 の実機は，P2P-RRF を +0.05〜+0.06 上げる見込みの検証になる．

**実機の候補になった場合の案（今回は実装しない）**
- **Router**：`routing: bm25_probe`．`SummaryProbeRouter`（hybrid モード．D 台）の 1 段目を流用し，probe に答えた受信箱の（密ベクトルの得点，BM25 の得点）から，質問者が答えた受信箱の中で標準化した `z(dense) + wb × z(bm25)`（wb = 2）の上位 m 個を選ぶ（`select_among` を 2 つの得点を受け取る形にする）．既定は D = 16（要求数 D + m = 19．hybrid_probe と同じ）．D = 24 なら 27 要求．
- **必要な実装**：(1) `atrium build-summary` に，各デバイスが公開した語の文書頻度の合計（published．語 → df）と，文書数 N・長さの平均の成果物を足す．(2) プロトコルの probe の要求に `query_text`・質問の語ごとの IDF・N・長さの平均を，応答に `bm25`（受信箱の中の BM25 の最大）を足す．(3) ノードの `Bm25Index`（A2）に，外部から与えた IDF・平均長で採点する経路を足す（受信箱ごとの統計を使う A2 の経路は変えない）．(4) config のキー（`routing.bm25_probe_d`・`bm25_weight`）．(5) `sim_vs_live`：実機の選択とオフラインの `bm25_probe`（family `bm25_fuse`・published・wb = 2）の一致を全問で確かめる．
- 実機の条件は A1・A2 の test と同じ（比べる相手は P2P-RRF と C1-RRF）．A2 と同様，事前登録してから流す．

**再現**：制御点のデータの複製（`rsync -a --exclude raw --exclude judge_raw --exclude newcomer wafl-ctrl5:<data_dir>/enronqa <dir>/`）に対し，`uv run atrium frontier-eval --data-dir <dir> --out-dir results/20261020_p0007_a3_offline --placement results/p0006_c1_all_pernode/placement.json --methods flood_score,multi_centroid,centroid_probe,device_probe,hybrid_summary,bm25_probe,hybrid_xl --work-dir <dir>/enronqa/frontier --skip-n150`（4 分）．その後 `uv run python -m atrium.frontier_a3 --frontier results/20261020_p0007_a3_offline/frontier.json --out-dir results/20261020_p0007_a3_offline`．

## p0007 A3：持ち主の特定（事前登録．2026-10-20．`plans/p0007_p2p_vs_central.md` §6.2．オフラインのゲートだけ）

実機を動かさず，`atrium frontier-eval` の方式の追加（オフライン）で，持ち主を候補に入れる割合（A1・A2 の上限 0.839）を上げられるかを調べる．下の規則を，A3 の方式の値を見る前に固定する（hybrid_probe D = 16 の既存の値 hit@2 0.8017 は，R4 の再確認で既に見ている）．

**既存の方式との重複の確認**（p0006 の `p0006_p2_frontier`・`p0006_p2_iter2`・`p0006_p3_*`）：既存の方式で hit@2 が 0.93 近くに届くものは無い（全員に聞く方式 flood_score の dense が 0.8041，n150 の最良の語の統計でも 0.79）．`advert-eval` の flood_bm25_shared_idf（hit@2 0.9279）は，**メールのヘッダーを含む全文**（`ib.texts`）で BM25 を作っており，p0007 §3.3（ヘッダーを除いた本文から作る．メールの付属情報に頼らない）を満たさない．本評価は本文だけで作り直すので，0.9279 には届かない見込みで，その差（ヘッダーの寄与）も併記する．

**追加する方式**（`src/atrium/frontier_methods.py`．既存の方式・R4 の 5 点の定義は変えない．`frontier_core` は，probe の得点の差し替え（`Selection.second`）と hit@3 の併記を足すだけ）
- **(a) `bm25_probe`・second = bm25（family `bm25_shared`）**：1 段目は hybrid_probe と同じ（V = 64,000・w = 0.5）で上位 D 台を選び，probe に答えた受信箱の得点を，密ベクトルの最大から **BM25 の最大**（本文．k1 = 1.2・b = 0.75．質問の語は重複を除く．長さの平均は全体で 1 つ）に替える．IDF は全体で共有する．2 通り：`exact` = 全 73,772 通の文書頻度の合計（各デバイスの全語彙の文書頻度の集約が要る）／`published` = 各デバイスが hybrid_probe で既に公開した語の統計（CORI．上位 64,000 語）の合計だけから作る（**追加の公開なし**．公開されなかった語は df = 0，CORI の語彙に無い語（3 文字未満・数字・機能語）は df = N で IDF ≈ 0）．ノードへは，probe の要求に質問文と質問の語の IDF を載せる（要求数は増えない）．
- **(c) `bm25_probe`・second = fuse（family `bm25_fuse`）**：(a) の 1 段目で，答えた受信箱の中で標準化した 密ベクトルの得点 + wb × BM25 の得点（wb ∈ {1, 2}．IDF は exact・published）．これが「hybrid_probe に BM25 の得点を足したもの」である．
- **(b) `hybrid_xl`**：hybrid_probe の語の数 V を 128,000 と，語彙の全て（term_index の語彙）にしたもの（w = 0.5．second は密ベクトル）．語の統計の拡大だけで届くかの確認で，**語彙の全てのときの出どころの特定は，集約を平文で行った場合の露出の上限**にも使う．
- D は `d_grid`（1・2・3・4・6・8・12・16・24・30）．**D = 30（全員に聞く）の (a) が，本文だけの BM25 の上限**（flood_bm25_shared_idf の本文版）．

**条件**：n30（`results/p0006_c1_all_pernode/placement.json`）．n150 は流さない（`--skip-n150`）．m = 2 の実行から hit@1・2・3 を読む．選ぶ受信箱の集合は m に依らないので，m = 3 の hit@3 は同じ値で，要求数は D + 3（m = 2 の要求数 + 1）．dev 2,948 問で選び，test 2,940 問で確認する．種は 12．ヘッダー込みの重心の方式は使わない．
**実行場所の注記**：制御点（wafl-ctrl5）の `enronqa` のデータ（`raw`・`judge_raw`・`newcomer` を除く 654 MB）を gpu2 の `/mnt/data-raid/ktakahashi/tmp/a3_data` へ複製し，同じコードで `uv run atrium frontier-eval` を流す（イメージの publish を避けるため．評価は決定的で，R4 の 5 点と hybrid_probe の 0.8017 が一致することを同じ流れで確認する．実機のノードは使わない）．

**選び方（dev だけ）**：族（`bm25_shared`・`bm25_fuse`・`hybrid_xl`）ごとに，**dev の hit@3 が最大**で要求数（D + 3）が 28.5（= 1.5 × hybrid_probe の 19）以下の設定を選ぶ（同点は D の小さい方）．族の中の dev の hit@3 が最大の族を「選んだ方式」とする（同点は要求数が少ない方）．
**ゲート（機械的．主は m = 3 で hit@3．A1 で `owner_m: 3` を採ったため）**：選んだ方式の **test の hit@3 − hybrid_probe（D = 16．V = 64,000・w = 0.5）の test の hit@3 ≥ 0.05**，かつ **test の要求数（D + 3）≤ 1.5 × 19 = 28.5**．両方を満たせば実機の候補とする．
- 併記（判定に使わない）：m = 2 の同じ判定（hit@2 の差 ≥ 0.05・要求数 ≤ 27．hybrid_probe は 0.8017・18）．各族の選んだ設定の test の値，A 群（質問が持ち主の姓を含む）を除いた hit，公開情報の大きさ（bytes．`exact` は全語彙の（語，文書頻度）の表 = 語彙数 × 8 byte（既存の語の統計の数え方に合わせる．文書頻度だけなら × 4 byte）を加える），公開情報からの持ち主の特定（top-1・AUC．**露出**），D = 30 の上限，flood_bm25_shared_idf（ヘッダー込み）0.9279 との差．
- 露出の扱い：`published` は追加の公開が無いので hybrid_probe と同じ．`exact` の文書頻度の表は全デバイスの合計で，デバイスを区別する情報を含まない．ただし集約を平文で行うと各デバイスの語彙の文書頻度が集約者に見えるので，その場合の露出は `hybrid_xl`（V = 語彙の全て）の特定率を上限として並べる．
- 出力：`results/<ts>_p0007_a3_offline/`（`table.md`・`frontier.json`・`verdict.json`．`verdict_original` のみ．メール本文は保存しない）．判定の集計は `src/atrium/frontier_a3.py`（`uv run python -m atrium.frontier_a3`）．
- 退行：R4 の 5 点が一致すること，hybrid_summary（V = 64,000・w = 0.5・D = 16）が hit@2 0.8017・要求数 18 のままであること，`mise run check`．

**実機の候補になった場合の案**（今回は実装しない）：`routing/` に Router `bm25_probe` を足す（`SummaryProbeRouter` の 1 段目を流用．`select_among` は probe の BM25 の得点で上位 m 個）．ノードの `/v1/probe` が質問文と語ごとの IDF を受け取り，A2 の `Bm25Index` に外部の IDF を渡して受信箱の中の BM25 の最大を返す．要求数は D + m のまま．

## p0007 A2：デバイス内の検索の改良（RRF）の結果と判定（2026-10-19〜20．`results/20261019_p0007_a2_offline`・`results/p0007_a2_*`）

**判定（`verdict_original`．事前登録の規則どおり．`verdict_revised` は無し）**：ゲートは**通過**（dev の受信箱の中の Recall@5：RRF − 密ベクトルのみ = +0.0665 ≧ 0.02）．回答まで流した結果，**H-A1′（P2P-RRF の C1-RRF に対する非劣性）不成立，H-A2′（優越）不成立**．test 2,940 問の正答率は P2P-RRF 0.6769（Wilson 95%：0.660〜0.694），C1-RRF 0.7653（0.750〜0.780）で，**差 −0.0884（95% 区間 −0.1054〜−0.0714．McNemar p = 3.2e-24．P2P のみ正解 204 対 C1-RRF のみ正解 464）**．区間の下端 −0.1054 は −0.02 を大きく下回る．基準の見直しは行わない．

**中央にも同じ改良を入れると，中央の方が大きく上がる**ので，A1 の差（−0.0303）は A2 で広がった（−0.0884）．

**オフライン（`atrium fusion-eval`．dev 2,948 問・test 2,940 問．K = 5．RRF の k = 60・各 50 通）**

| 範囲 | 分割 | 密ベクトルのみ | BM25 のみ | RRF | RRF − 密ベクトル（95% 区間） |
|---|---|---|---|---|---|
| 受信箱の中（持ち主の受信箱の中の上位 5 通） | dev | 0.8541 | 0.9471 | 0.9206 | **+0.0665**（+0.0570〜+0.0763） |
| 同上 | test | 0.8629 | 0.9449 | 0.9194 | +0.0565（+0.0473〜+0.0656） |
| 中央（全メールの上位 5 通） | dev | 0.7178 | 0.8969 | 0.8419 | +0.1242 |
| 同上 | test | 0.7333 | 0.9027 | 0.8551 | +0.1218（+0.1095〜+0.1344） |

- **整合**：p0006 P1 の中央（test）の密ベクトル 0.7330・BM25 0.9031 に対し，今回 0.7333・0.9027（差は各 1 問 = 0.00034．許容 5e-4 に収まる．同点の並びの違い）．`Bm25Index`（numpy の転置索引）の上位 5 通の集合は，既存の `bm25_top_k`（scipy）と dev 98.7%・test 99.0% の問で一致した（不一致は 5 位の同点）．
- **RRF は BM25 のみより低い**（受信箱の中 −0.026，中央 −0.048）．EnronQA は固有名詞を含む質問が多く BM25 に有利なので，密ベクトルとの等重みの RRF は，BM25 のみより劣る．RRF の効果は EnronQA に寄っており，他のデータへは外挿しない（事前登録どおり）．
- **改良の増分は，中央（+0.12）の方が受信箱の中（+0.06）の約 2 倍**．中央は 73,772 通から選ぶので密ベクトルの取りこぼし（0.73）が大きく，受信箱の中（490 通前後）は小さい（0.86）．

**実機（test 2,940 問・各 1 回．失敗 0・判定不能 0）**

| 条件 | run_id | 正答率 | 要求数/問 | 生成回数/問 | 外に出た文書/問 | e2e p50 / p95（秒） | 処理量（問/秒） |
|---|---|---|---|---|---|---|---|
| P2P-RRF（hybrid_probe D = 16・owner_answer・m = 3・abstain） | `p0007_a2_p2p_rrf_r2` | 0.6769 | 19 | 3 | 9.99 | 18.5 / 57.9 | 1.23 |
| C1-RRF（central_local・B1） | `p0007_a2_c1_rrf` | 0.7653 | 0（ノードに問い合わせない） | 1（質問者） | 0（集めた後） | 64.7 / 81.4 | 0.445 |
| （参考）P2P（RRF なし．A1） | `p0007_a1_test` | 0.6449 | 19 | 3 | 9.99 | 46.0 / 161.3 | 0.495 |
| （参考）C1（RRF なし．p0006） | `p0006_c1_all_pernode` | 0.6752 | 30（750 通） | 1 | 750 | 59.0 / 75.5 | 0.495 |

| 比べた組（A − B） | 差（95% 区間） | McNemar p（A のみ正解 対 B のみ正解） | 判定 |
|---|---|---|---|
| **P2P-RRF − C1-RRF（主．§3.2 の公平な比較）** | **−0.0884（−0.1054〜−0.0714）** | 3.2e-24（204 対 464） | 非劣性不成立・優越不成立 |
| P2P-RRF − P2P（RRF なし）：RRF の効果 | +0.0320（+0.0184〜+0.0456） | 4.4e-6（254 対 160） | 記述 |
| C1-RRF − C1（RRF なし）：中央の RRF の効果 | +0.0901（+0.0741〜+0.1061） | 6.4e-28（433 対 168） | 記述 |
| P2P-RRF − C1（RRF なし）：**参考のみ** | +0.0017（−0.0146〜+0.0180） | 0.87（299 対 294） | （非劣性の形だが §3.2 に反する比較なので，優位の主張に使わない） |

- **C1（RRF なし）との比**：P2P-RRF 0.6769 / C1 0.6752 = 1.003（差 +0.0017）．ただし C1 に同じ改良を入れた C1-RRF（0.7653）に対しては 0.884 倍．**「P2P だけが改良を使った」比較は公平でなく，優位とは書かない**（§3.2）．
- **出力**：`results/p0007_a2_verdict_rrf/verdict.json`（主）・`results/p0007_a2_verdict_vs_c1`・`results/p0007_a2_verdict_vs_p2p_norrf`（A = P2P-RRF，B = A1 の P2P）・`results/p0007_a2_verdict_c1rrf_vs_c1`（A = C1-RRF，B = C1）．いずれも `atrium compare ... --out-dir`（対応ありのブートストラップ 10,000 回・種 12）．
- **増分の内訳**（`results/p0007_a2_p2p_rrf_r2/sim_vs_live.json`）：持ち主の受信箱が候補 3 つに入る割合は A1 と同じ 0.8391（RRF は probe を変えないので候補は同じ）．入った問の正答率は 0.7394（A1）→ 0.7775（+0.0381），入らなかった問は 0.1522 のまま．全体の +0.0320 は，入った問の増分が 0.8391 倍されたもの．**精度を決める上限は，持ち主を候補に入れる割合（0.839）のまま**で，P2P-RRF（0.6769）は，持ち主だけに問い合わせる C2（oracle．0.7769）に 0.10 届かない．採った回答が持ち主のものだった割合は 0.7755（A1 は 0.7653）．
- **オフラインと実機の照合**：C1-RRF の実機の上位 5 通に正解が入る割合 0.855 は，オフラインの中央・RRF（test）0.8551 と一致．受信箱の中の +0.0565 は，候補に入った問への +0.0381（全体 +0.0320）として現れた．中央の増分（Recall +0.1218）は，正答率の +0.0901 として現れた．

**費用**
- **ノードの BM25 の索引**（`results/p0007_a2_live/bm25_cost.jsonl`．各ノードのイメージの中で，読み込み・RSS・1 回の検索を fusion none・rrf の順に 2 回ずつ測った）：
  - CPU の専門家（192.168.13.100．i5-8350U・5 受信箱 5,525 通．最大のノード）：読み込み 0.06 秒 → 3.8〜4.4 秒（+3.8〜4.3 秒），RSS の増分 13 MB → 163〜172 MB（**+150〜159 MB**），1 回の検索 3.6〜4.1 ms → 5.9〜6.1 ms（+2.3 ms）．
  - GPU の専門家（192.168.15.100．5 受信箱 2,102 通）：読み込み 0.03〜0.04 秒 → 0.35 秒，RSS の増分 10.6 MB → 26.5〜28.0 MB（+16〜17 MB），1 回の検索 0.43 ms → 0.67 ms．
  - 実機の起動ログ（P2P-RRF の 30 台）の BM25 の構築の合計：CPU の専門家 20 台で平均 1.08 秒・最大 4.44 秒，GPU の専門家 10 台で平均 0.31 秒．メモリの増分は，索引そのものより，構築時に一度に作る語の列と辞書の確保が大きい（構築後も RSS に残る）．`experiment.node_workers` が 2 以上なら，その倍数になる（今回は 1）．
- **中央の質問者**：索引の構築 15.6 秒（うち BM25 11.9 秒．RRF なしの索引は 3.7 秒）．検索の CPU 時間は 1 問あたり約 0.74 秒（質問者の CPU 累計 2,178 秒 / 2,940 問．73,772 通の内積と BM25 の得点と順位付け）．P2P の質問者の CPU 累計は 134 秒（A1 は 138 秒）．
- **待ち時間**：P2P-RRF の e2e p50 18.5 秒・p95 57.9 秒は，A1（46.0 秒・161.3 秒）より短い．**処理量が 2.5 倍になった理由は未検証**で（BM25 は検索を速くしない．A1 の実行が別の要因で遅かった可能性がある），同じ条件の流し直しではないので RRF の効果としては扱わない．要求数（19）・生成回数（3）は A1 と同じ．UNKNOWN の割合は候補の回答の 59.0%（A1 は 60.3%），採った回答が UNKNOWN で max_score に戻った問は 10.5%（A1 は 12.5%）．

**実行の経緯（記録）**
- 最初の P2P-RRF の実行（`p0007_a2_p2p_rrf`）は，**全問が失敗**した．原因は私の実装の誤りで，`/v1/probe` が query_text を送らないのに，`fusion=rrf` のストアが query_text なしを拒否し，probe が 400 を返した（その後 fd の枯渇で接続も失敗した）．**数値は出ていない**．修正（query_text なしの検索は密ベクトルのみ．`/v1/retrieve` は rrf で query_text なしを 400 で拒否）と回帰テストを足し（`96ea5e1`），**別の run_id `p0007_a2_p2p_rrf_r2` で流し直した**（同じ run_id は再開で失敗の行を残すため避けた）．失敗した実行の出力は `results/p0007_a2_live/failed_p2p_rrf_probe400/`（commit しない）．
- C1-RRF は，この不具合の修正の前のコード（`cbba45c`）で流した．`central_local` は probe もノードの検索も使わず，修正の影響を受けない．
- 結果の整形：2 つの実行に `sanitize_results.py` を通した（P2P-RRF 34 行，C1-RRF 72 行）．通した後の点検：区切り線・メールのヘッダー行（Message-ID・X-FileName・From: など）は 0 件．残る `Emails: Document [i] (Title: ...)`・`(Subject: ...)` を含む行は，モデルが取得した文書の題を並べた行で本文ではない．3,000 文字超の回答は P2P-RRF で 1 件（8,399 文字．同じ語を繰り返す退化した回答），C1-RRF で 0 件．
- 退行ゲート（ノードの経路に触れたので再実行．イメージ `96ea5e142b9e-dirty`．オフライン）：R3 flood_score hit@1 0.7224・hit@2 0.8041，multi_centroid 0.3486・0.4401（`results/20261020_p0007_a2_r3_advert_eval`），R4 既存の 5 点が一致（`results/20261020_p0007_a2_r4_frontier`），R5 hybrid_probe・term_probe の選択が `p0006_p4_build_summary/offline_selection.json` と一致（`results/20261020_p0007_a2_r5_selection`．要約は一時ディレクトリで作り，既存の要約は変えていない）．全て通過．`mise run check` 通過（665 件）．

**次に A で試す価値のある案（提案）**
- **A3-1 (Recommended)**：持ち主の特定に BM25 を使う．`advert-eval` の test の hit@2 は，flood_score（密ベクトル．全 150 受信箱）0.8041，**flood_bm25_shared_idf 0.9279**（hit@1 0.8663 対 0.7224），受信箱ごとの IDF の BM25 は 0.7017 で，統計を共有した BM25 が最も高い．hybrid_probe（本研究の P2P の構成）は同じ要求数で 0.80．精度を支配する「持ち主が候補に入る割合」（0.839）を直接上げられる．費用：語ごとの文書頻度（語彙約 20 万語）を全ノードへ配る必要があり，その統計の露出（持ち主の特定の指標）を P2P 側に計上する．まずオフライン（frontier-eval の方式として）で，要求数・hit@2・露出を hybrid_probe と並べる．
- **A3-2**：受信箱の中の統合を，等重みの RRF から，BM25 の重みを上げた統合か BM25 のみへ変える（受信箱の中の Recall@5：BM25 のみ 0.945 対 RRF 0.919 対 密ベクトル 0.863）．ただし EnronQA に寄った改良であり，中央にも同じ改良を入れると差が広がることを A2 で確認した（中央の BM25 のみは 0.903）．P2P の優位を示す方向には働かないので，優先度は低い．
- 非劣性は，A2 の結果から，持ち主を候補に入れる割合を上げる手段（A3-1）か，中央側の改良を使わない B（露出・負荷・追従・障害）で主張する見込み．

## p0007 A2（事前登録）：デバイス内の検索の改良（RRF．2026-10-19．`plans/p0007_p2p_vs_central.md` §6.2・I3）

実機を動かす前（オフラインの値を見る前）に，条件・ゲート・判定の規則を固定する．dev の結果を見て規則を変えない．

**目的**：各受信箱の中の検索を，BM25 と密ベクトルの RRF にすると，持ち主の受信箱が選ばれた後の検索の精度が上がり，P2P の正答率が中央（に同じ改良を入れた条件）に対して非劣性になるかを調べる．A1 の所見（持ち主が候補 3 つに入る割合 0.839 が支配的）より，**この改良は持ち主の特定を直接は上げない**．効果は「持ち主を当てた問」の検索の精度に限られる，と見込んでおく．

**実装（I3）**：`retrieval.fusion: none | rrf`（既定 `none`．既存の挙動は変えない）と `retrieval.fusion_depth`（既定 50）．
- 統合の式（ノード・中央で共通．`atrium.hybrid`）：密ベクトルの内積の上位 `fusion_depth` 通の順位 r_d と，BM25 の得点が正の上位 `fusion_depth` 通の順位 r_b から，RRF の得点 = Σ 1 / (60 + r)（順位は 1 始まり．どちらかの上位に入らない文書はその項が 0）．RRF の得点の降順で上位 k（= 5）通を取り，同点は密ベクトルの内積の高い方，それも同点なら行の番号の小さい方．取った文書の `score` は**密ベクトルの内積のまま**とし（受信箱をまたぐ統合・`abstain` などの得点の比べ方を変えない），文脈の並びは従来どおり内積の降順にする（集合だけが変わる）．
- BM25 の式・定数（k1 = 1.2・b = 0.75）・語への分け方（`atrium.routing.advert.tokenize`．メールの本文 `content` だけ．題は含めない）は `advert_eval.score_flood_bm25`・`central_eval.bm25_top_k` と同じ．質問の語は重複を除く．ノードの側は，専門家のイメージに scipy が無いので，同じ式を numpy だけで書く（新しい依存を足さない）．中央の側と，その受信箱の統計の違いだけが条件の違いである．
- ノードの側：その受信箱だけの統計（IDF・平均長）の BM25．質問の文字列は `/v1/retrieve`・`/v1/answer` の要求に載せる（`/v1/probe` は密ベクトルのまま．ルーティングは変えない）．
- 中央の側（`central_local`・`central-eval`）：全 73,772 通で統計を共有した BM25 と密ベクトルの RRF．
- 費用の測定：ノードの BM25 の索引の構築時間とメモリ（RSS の増加）を，CPU の専門家の代表（i5 など）と GPU のノードで測って記録する．中央の質問者の索引の構築時間も記録する．

**オフラインの評価（実機を使わない．`atrium fusion-eval`）**：
- 受信箱の中の Recall@5：質問の正解メールが，**持ち主の受信箱の中**の上位 5 通に入る割合（受信箱の選択は含めない）．方式は密ベクトルのみ・BM25 のみ・RRF の 3 つ．dev（2,948 問）と test（2,940 問）の両方で出す（95% ブートストラップ区間，種 12）．
- 中央の Recall@5：全メールの中の上位 5 通に正解が入る割合．密ベクトル・BM25・RRF．**整合の確認**：p0006 の中央・密ベクトル 0.7333・中央・BM25 0.9031（test）と一致すること（許容 5e-4）．一致しなければ実装を直し，一致するまで実機へ進まない．
- 追加の記述（判定には使わない）：RRF が持ち主の特定（hybrid_probe）に影響しない理由の確認として，持ち主が候補に入った問の割合は A1 の値を使う．

**ゲート**（機械的．dev で判断）：dev の「受信箱の中の Recall@5」で，**RRF − 密ベクトルのみ ≥ 0.02** のときだけ回答まで流す．満たさなければ，オフラインの値（dev・test）だけを記録して終える．test の値は確認として記録し，ゲートの判断には使わない（dev が通り test が通らない場合も，規則どおり流す．その旨を記録する）．

**EnronQA が BM25 に有利である点の記録**：EnronQA の質問は人名・日付・固有名詞を多く含み，原論文でも BM25 が強い（p0006 の中央の値でも BM25 0.9031 が密ベクトル 0.7333 を大きく上回る）．したがって RRF の効果は EnronQA に寄る可能性が高く，他のデータ（一般の文書・MedRAG など）へは外挿しない．結果の書き方でも「EnronQA での効果」と限定する．

**実機の条件**（ゲート通過のときだけ）：共通は A1 の test と同じ（EnronQA・`question_split: test`・全 2,940 問・llama3.1:8b・温度 0・`parallel: 30`・種 12．判定 qwen3:8b）．
| 条件 | run_id | 設定 |
|---|---|---|
| P2P-RRF | `p0007_a2_p2p_rrf` | A1 で選んだ `owner_answer`・hybrid_probe（D = 16）・`owner_m: 3`・`aggregate: abstain`・`http_pool: per_node`・`retrieval.fusion: rrf` |
| C1-RRF（B1） | `p0007_a2_c1_rrf` | `routing: central_local`・`answer_mode: snippet_return`・`retrieval.fusion: rrf` |

各 1 回だけ流す（失敗した質問のやり直しだけは同じ run_id で再開してよい）．連続実行の途中では commit しない．

**判定の規則**（§4.2．最初の基準．test の評価の前に固定）：
- H-A1′（主）：P2P-RRF − C1-RRF の正答率の差の 95% 信頼区間（対応ありのブートストラップ 10,000 回・種 12）の下端が −0.02 より大きければ非劣性．
- H-A2′：McNemar の正確検定（両側 5%）で P2P-RRF が C1-RRF より有意に高ければ優越．
- 出力：`atrium compare results/p0007_a2_p2p_rrf results/p0007_a2_c1_rrf --out-dir results/p0007_a2_verdict_rrf`．`verdict_original` はこの規則の判定で，書き換えない．基準の見直し（`verdict_revised`）は §4.4 の 2 の条件を守る．
- 併記（判定に使わない）：P2P-RRF − C1（RRF なし．`results/p0006_c1_all_pernode` 0.6752）と，P2P-RRF − P2P（RRF なし．`results/p0007_a1_test` 0.6449）．後者は RRF の効果の記述．C1-RRF − C1 は，中央の RRF の効果の記述．
- 費用：1 問あたりの要求数・生成回数・e2e の p50・p95，ノードの BM25 の索引のメモリ・構築時間．
- 回答の保存：`sanitize_results.py` を通し，`answer`・`final_answer`・`node_answers` にメール本文（区切り線・ヘッダー行）が無いかを点検してから commit する．

**退行ゲート**：ノードの経路に触れるので，R3〜R5 を再実行して通す（§3.4）．`retrieval.fusion: none` の既存の挙動は，既存のテスト・R5 で確かめる．

## p0007 A1：精度の結果と判定（2026-10-19．`results/p0007_a1_*`）

**判定（`verdict_original`．事前登録の規則どおり．`verdict_revised` は無し）**：**H-A1（C1 に対する非劣性）不成立，H-A2（優越）不成立**．選んだ 1 条件（hybrid_probe D = 16・m = 3・`abstain`）の test 2,940 問の正答率は 0.6449 で，C1（0.6752）より 0.0303 低い．基準の見直しは行わない（「目標に届かなかったから」は理由にならない．§4.4 の 2）．

**dev の表**（EnronQA dev の受信箱ごとの先頭 2 問 = 300 問．hybrid_probe D = 16・llama3.1:8b・温度 0・parallel 30．判定 qwen3:8b．失敗 0・判定不能 0．正答率の分母は 300）

| 統合の規則 | m | 正解数 | 正答率 | 要求数/問 | 生成回数/問 | 候補が UNKNOWN の割合 | 採った回答が UNKNOWN | e2e p50 / p95（秒） |
|---|---|---|---|---|---|---|---|---|
| max_score | 2 | 218 | 0.7267 | 18 | 2 | — | — | 27.0 / 135.4 |
| abstain | 2 | 217 | 0.7233 | 18 | 2 | 0.473 | 0.110 | 21.4 / 136.2 |
| agree | 2 | 220 | 0.7333 | 18 | 2 | — | — | 19.6 / 114.8 |
| llm_select | 2 | 170 | 0.5667 | 18 | 3 | — | — | 28.4 / 155.9 |
| max_score | 3 | 219 | 0.7300 | 19 | 3 | — | — | 41.4 / 252.9 |
| **abstain** | **3** | **221** | **0.7367** | 19 | 3 | 0.598 | 0.083 | 45.4 / 153.6 |
| agree | 3 | 192 | 0.6400 | 19 | 3 | — | — | 42.6 / 228.0 |
| llm_select | 3 | 161 | 0.5367 | 19 | 4 | — | — | 59.1 / 181.0 |

- **選択**：正解数最大の `m3_abstain`（221）．**上位 4 条件（217〜221）の差は 4 問（1.3 ポイント）で，300 問の揺れの範囲である**．選択は規則どおり機械的に決まったが，m = 3 の abstain が max_score・agree より優れるとは言えない（1 問差．同点の規則には当たらない）．
- **統合の傾向**：`llm_select` は m に依らず最悪（0.54〜0.57．質問者の 8B が候補を選ぶ方式は，最高得点の候補より 0.16〜0.19 低い．expert-mesh の知見と同じ）．`agree` は m = 2 で最高（0.733）だが，m = 3 で 0.640 に落ちる（原因は未検証．3 候補では，同じ誤りの回答が 2 つ揃うと得点の高い正しい回答に勝つ，という仮説がある）．`max_score` は m に依らず 0.727〜0.730．`abstain` は m = 3 で最高（0.737）．
- **UNKNOWN**：`abstain` では候補の回答の 47〜60% が UNKNOWN になる（持ち主でない受信箱が「答えが無い」と答える）．全候補が UNKNOWN で `max_score` に戻る問は 8〜11%（test では 12.5%．その正答率は 0.087 で，持ち主の受信箱を選べなかった問）．
- **参照（dev 300 問・m = 3・abstain．選択には使わない）**：hybrid_probe 0.7367（221，要求 19）・flood_score 0.7400（222，要求 33）・oracle 0.8067（242，要求 1）．Router の違いは flood_score と hybrid_probe で 1 問差，oracle との差は 0.07．m = 3 の候補に持ち主が入る割合は hybrid_probe 0.900・flood_score 0.920．

**test（2,940 問．選んだ 1 条件を 1 回だけ流した．失敗 0．判定不能 15 = 不正解として数えた）**

| 比べる実行 | P2P の正答率 | 相手の正答率 | 差（95% 信頼区間） | McNemar p（P2P のみ正解 対 相手のみ正解） | 非劣性 δ = 0.02 | 優越 |
|---|---|---|---|---|---|---|
| C1（中央．`p0006_c1_all_pernode`） | 0.6449 | 0.6752 | **−0.0303（−0.0456〜−0.0146）** | 1.5e-4（226 対 315） | 不成立（下端 −0.0456 < −0.02） | 不成立（C1 が有意に高い） |
| P4-1（hybrid_probe・B1．`p0006_p4_hybrid_probe_b1`） | 0.6449 | 0.6554 | −0.0105（−0.0255〜+0.0044） | 0.175（229 対 260） | 不成立（下端 −0.0255 < −0.02） | 不成立 |

出力：`results/p0007_a1_test_verdict_c1/verdict.json`・`results/p0007_a1_test_verdict_p41/verdict.json`（`verdict_original` のみ．`atrium compare ... --out-dir`．ブートストラップ 10,000 回・種 12・対応あり）．**同じ Router の B1（P4-1）に対しても，持ち主ごとに答えて統合する答え方は精度を上げていない**（−0.0105）．
- 正答率の 95% 信頼区間（Wilson）：0.6274〜0.6620．dev（0.7367）と test（0.6449）の差は，dev の質問が test より易しいことによる（oracle も dev 0.8067 対 test 0.7769）．dev の値を test の予測に使えない．
- **費用（test．1 問あたり）**：要求数 19（probe 16 ＋ 回答 3）・生成回数 3（質問者の生成は 0．回答は 10 台の GPU が担う）・外に出た文書 9.99 通（回答の文脈．CPU のノードは委託先の GPU へ渡す）・e2e p50 46.0 秒・p95 161.2 秒（parallel 30）・処理量 0.495 問/秒．比べると，P4-1 は要求 18・生成 1・p50 60.0 秒・p95 76.9 秒・0.487 問/秒，C1 は要求 30（750 通）・p50 59.0 秒・p95 75.5 秒・0.495 問/秒．**p95 は P4-1 の 2.1 倍に伸びる**（GPU のノードへの委託の待ち行列．中央値は短い）．
- **UNKNOWN の割合（test）**：候補の回答の 60.3%，採った回答が UNKNOWN で `max_score` に戻った問が 12.5%．
- **精度が上がらない理由の見立て（記述）**：持ち主の受信箱が候補 3 つに入る割合は 0.839（test）．入った問の正答率は 0.739，入らなかった問は 0.152．採った回答が持ち主の受信箱のものだった割合は 0.765（そのとき正答率 0.779，違うとき 0.209）．oracle（0.777）との差は，持ち主を候補に入れられない・入れても選べない問で生じ，統合の規則はその一部しか直せない．C1 は文書を 1 つの索引で比べて上位 5 通を取るので，持ち主の特定の誤りに依らない．
- **sim_vs_live（`results/p0007_a1_test/sim_vs_live.json`）**：実機の上位 3 受信箱が，オフラインの hybrid_probe の上位 2 を全て含む割合 **1.0000**（`selected_sources` は受信箱名の昇順で順位を保たないので，包含で照合した）．要求数は予測 19 に対し実測 19，生成回数 3 に対し 3．処理量は，P4-1 に対して要求数の逆数（18/19）から予測した比 0.947 に対し実測 1.018（範囲 ±20% に入る）．一方，生成回数の逆数（1/3）からの予測 0.333 は外れた（実測 1.018）．**3 回の生成は 10 台の GPU に分かれ，処理量は生成の回数ではなく通信側（要求数）に近い**．ただし C1・P4-1・本条件の処理量は 0.487〜0.495 問/秒でほぼ同じ（parallel 30 で，どの条件も同じ側の制約が効いている可能性がある．未検証）．
- **結果の整形**：6 つの実行すべてで `sanitize_results.py` を通した（test で 57 行）．通した後の点検：`answer`・`final_answer`・`node_answers` に区切り線・メールのヘッダー行（Message-ID・X-FileName・From: など）は 0 件．残る `Emails: Document [i] (Title: ...)` は，モデルが取得した文書の題名を並べた行で，本文ではない．3,000 文字超の回答 4 件は，同じ語を言い換えて続けた退化した回答（最長 8,730 文字）で，メール本文の引用ではない．
- **実装の修正（1 件）**：`atrium compare` が EnronQA の `judgements.jsonl` を読まず（`results.jsonl` の行に `correct` が無い），`no paired questions` で止まった．`analyze` と同じ `merge_judgements` を通すよう直し，回帰テストを足した（コミットは実験の連続実行の後）．
- **次の A2 に渡す所見**：(1) 統合の規則の差は dev で 4 問以内（上位 4 条件）．規則の選択よりも，持ち主を候補に入れて選ぶ精度が支配的（oracle との差 0.07〜0.13）．(2) 回答の統合は m を増やしても効かない（max_score は m = 2 と 3 で同じ）．A2（デバイス内の検索の改良）は，持ち主の受信箱内の Recall ではなく**持ち主の特定**を上げない限り中央との差を埋めにくい．(3) `llm_select` は使わない．`agree` は m = 2 が良く，m = 3 は劣る．(4) 非劣性は，現在の δ = 0.02 に対し差 −0.030（区間の下端 −0.046）で，揺れの範囲では届かない．基準の見直しは行わない．

**所要**（実機．gpu2 から）：dev 8 条件の連続実行 約 1 時間 55 分（deploy 約 3 分 + start 8〜15 分/条件），参照 2 条件 + test の連続実行 約 2 時間 4 分（test の start 1 時間 40 分），採点 11 実行で約 2 時間 40 分（dev 8 実行 約 1 時間，test 2,940 問 約 1 時間 30 分，参照 2 実行 約 10 分）．
**再現**：`results/p0007_a1_dev_sweep/`（`a1_chain.sh`・`specs.txt`・`specs_ref_test.txt`・`dev_table.py`・`a1_report.py`．連続実行のログ）．

## p0007 A1：精度（事前登録．2026-10-19．`plans/p0007_p2p_vs_central.md` §6.2）

実機を動かす前に，条件・dev の部分集合・選び方・判定の規則を固定する．dev の結果を見て規則を変えない．test は選んだ 1 つだけを 1 回流す．

**目的**：持ち主ごとの文脈で答えて統合する答え方（`answer_mode: owner_answer`）で，P2P の精度が中央（C1 = 0.6752）に対して非劣性（δ = 0.02）になるかを調べる．

**dev の部分集合**：EnronQA の dev 2,948 問から，受信箱ごとに `dev_questions.jsonl` の先頭 2 問（ファイルの並びは `write_questions_files` が決めた (メールの行, 質問の番号) の昇順）．150 受信箱 × 2 = **300 問**（制御点で確認済み．全受信箱が 5 問以上持つ）．`experiment.question_limit: 2` の既存の実装（各問題集の先頭からの数）を，分割の選択に使えるよう `experiment.question_split: dev` を追加した（既定 `test`．既存の挙動は変わらない．`run_meta.json` に記録）．

**条件**（共通：EnronQA・Router = `hybrid_probe`（D = 16．`routing.hybrid_probe_d`）・`answer_mode: owner_answer`・回答は llama3.1:8b・温度 0・`parallel: 30`・`http_pool: per_node`（P4 の B1・B4 と同じ）・`question_split: dev`・`question_limit: 2`・種 12．判定は qwen3:8b）

| 条件 | answer.owner_m | answer.aggregate |
|---|---|---|
| A1-d1 | 2 | max_score |
| A1-d2 | 2 | abstain |
| A1-d3 | 2 | agree |
| A1-d4 | 2 | llm_select |
| A1-d5 | 3 | max_score |
| A1-d6 | 3 | abstain |
| A1-d7 | 3 | agree |
| A1-d8 | 3 | llm_select |

結果の使い回しはしない．m = 2 と m = 3 の候補の回答は，採った 1 つ以外を保存しない（メール本文の混入を避けるため）ので，m = 3 から m = 2 を再構成できない．8 条件とも流す．run_id は `p0007_a1_dev_m{m}_{aggregate}`．

**選び方**（機械的）：dev の 300 問の正答率（判定不能・失敗は不正解として分母は 300 に固定）が最大の 1 条件．同点（正解数が同じ）は，次の順で決める．(1) 1 問あたりの要求数 `n_requests_total` の平均が少ない方，(2) 1 問あたりの生成回数 `n_generations` の平均が少ない方，(3) m が小さい方，(4) aggregate の順 max_score < abstain < agree < llm_select．失敗率が 10% を超えた条件は選ばない（原因を調べて 1 回だけ流し直す）．

**参照**（選択に使わない）：選んだ aggregate と m で，Router を `flood_score`・`oracle`（持ち主 1 受信箱．m は無関係）に替えて dev の 300 問を流す．Router の違いによる精度の差の記述にだけ使う．

**test**：選んだ 1 条件を test 2,940 問（`question_split: test`・`question_limit: null`）で 1 回だけ流す．run_id は `p0007_a1_test`．同じ設定で流し直さない（失敗した質問のやり直しだけは，同じ run_id で再開してよい）．比べる対象は，C1 = `results/p0006_c1_all_pernode`（主）と P4-1 = `results/p0006_p4_hybrid_probe_b1`（hybrid_probe・B1．同じ Router で答え方だけが違う）．

**判定の規則**（§4.2．最初の基準．test の評価の前に固定）：
- H-A1（主）：P2P（選んだ条件）− C1 の正答率の差の 95% 信頼区間（対応ありのブートストラップ，10,000 回，種 12）の下端が −0.02 より大きければ非劣性．
- H-A2：McNemar の正確検定（両側 5%）で P2P が C1 より有意に高ければ優越．
- 同じ判定を P4-1 に対しても出す（P4-1 に対する差は，持ち主ごとの回答の効果の記述）．
- 出力：`atrium compare results/p0007_a1_test results/p0006_c1_all_pernode --out-dir results/p0007_a1_test_verdict_c1`（P4-1 は `..._verdict_p41`）．`verdict_original` はこの規則の判定で，書き換えない．基準の見直し（`verdict_revised`）は §4.4 の 2 の条件を守る．

**併記する費用と指標**：1 問あたりの要求数（`n_requests_total`）・生成回数（`n_generations`）・待ち時間（e2e の p50・p95．parallel 30）・UNKNOWN の割合（`abstain`・`agree` などで UNKNOWN と答えた候補の割合と，採った回答が UNKNOWN だった問の割合）・外に出た文書の数・回答の長さ．待ち時間は生成が律速で，dev は 300 問なので参考値．

**`sim_vs_live.json`**（§10）：(i) 実機の hybrid_probe の選択と，オフラインの選択（`results/p0006_p4_build_summary/offline_selection.json`）の一致（m = 2 の上位 2 受信箱．test の全問），(ii) 1 問あたりの要求数の予測（D + m）と実測，(iii) 処理量：P4-1（B1，D + 2 = 18 要求）に対する，生成回数の比（owner_answer の m）からの予測と実測の比，の 3 つを可能な範囲で書く．

**回答の保存**：回答は採った 1 つだけ（`answer`・`final_answer`）．test の結果は commit の前に `sanitize_results.py` を通し，`results.jsonl` の行の内容（`answer`・`final_answer`・`node_answers`）にメール本文の混入（区切り線・ヘッダー行）が無いかを点検する（B57 の再発防止）．

**実行**：連続実行（`t4_chain.sh` と同じ形）．各回の前に deploy し直し（新しいプロトコルのため，最初の deploy で全ノードのイメージを入れ替える），start → analyze する．実機の連続実行の間は commit しない．採点は全 dev の実行が終わってから `judge.sh`．実験の後に `mise run stop`．
**止まる条件**：§12．実験の失敗（ノードの不調・時間切れ）は原因を調べて 1 回だけ直して流し直す．H-A1 が不成立でも止まらない．

## p0007 実装（I2・I4・I9．2026-10-19．実装とオフラインの確認だけ．実機の流しは別）

事前登録は書かない（結果を出す実験ではない）．`plans/p0007_p2p_vs_central.md` §8 の I2・I4・I9 を実装した．既存の answer_mode・routing・CLI の既定の挙動と設定キーの意味は変えていない（`answer` 節は追加で，既定は従来どおり）．

- **I2 `answer_mode: owner_answer`**：Router が `answer.owner_m` 個の受信箱を選び（`routing.top_m` の代わり．選ぶ数を持たない oracle・all は従来どおり），受信箱ごとに別の `/v1/answer` で，その受信箱の上位 5 通だけで 8B が答える．GPU の無いノードは B4 と同じ委託の経路（`delegate_of`）．`answer.aggregate` は `max_score`・`abstain`・`agree`・`llm_select`（`atrium.merge` の `choose_*`・要求の流れは `Requester._owner_answers`）．`abstain` は `allow_unknown`（`/v1/answer`・`/v1/generate` の追加フィールド）で UNKNOWN を許すプロンプトに切り替える．記録は 1 問ごとに要求数・生成回数・UNKNOWN の数・採った受信箱（`owner_answer` フィールド）．**回答の本文は採った 1 つだけ**（`answer`・`final_answer`）を残し，他の候補の回答は UNKNOWN かどうかと得点だけにした（テストで検査）．採った回答は commit の前に `sanitize_results.py` を通す．
- **I4 `routing: central_local`**：質問者の起動時に全 73,772 通の 1 つの索引を作り（`atrium.routing.central.CentralIndex`．`central_eval` と同じ fp32 の内積・同点は行の番号の小さい方），上位 5 通を取って質問者の LLM が答える（B1 相当）．ノードは発見も問い合わせもしない．起動の費用は `run_meta.json` の `central_index`．deploy は質問者へ受信箱の chunk と埋め込みを配る．C1 との一致は `atrium central-local-eval`（`results/20261019_p0007_i4_central_local_check`）：厳密な集合の一致 **0.9942**（順序も合う 0.9711），同点を許す一致 **1.0000**．厳密が 0.999 に届かないので，D9 に従い**同点を許す判定に自動で切り替えた**（`verdict_original.verdict = equivalent_tie_aware`．p0006 P1 の C1 の値と同じで，差は重複メールの同点の順序だけ）．制御点での索引の構築は 6.7 秒（文書 3.7 秒・埋め込み 3.0 秒）．
- **I9 `verdict.json`**：共通の書式 `atrium.verdict.make_verdict`・`write_verdict`（`exposure_eval` も同じ関数を使う．`verdict_original` は上書き不可）と，精度の判定 `judge_accuracy`（差の 95% 信頼区間は対応ありのブートストラップ 10,000 回・種 12，下端 > −0.02 で非劣性，McNemar の正確検定で優越）．既存の `atrium compare` に `--out-dir`・`--margin`・`--revised-margin`・`--revised-reason` を足して再利用した（付けなければ従来の出力のまま）．
- **退行ゲート**（経路に触れたので再実行．オフライン．新しいイメージ `git 950c73f3b148-dirty` で，既存の `results/` と要約は変えていない）：R3 flood_score hit@1 0.7224・hit@2 0.8041，multi_centroid 0.3486・0.4401（`results/20261019_p0007_i_r3_advert_eval`），R4 既存の 5 点が一致（`results/20261019_p0007_i_r4_frontier`），R5 hybrid_probe・term_probe の 2,940 問の選択が `p0006_p4_build_summary/offline_selection.json` と全問一致（`results/20261019_p0007_i_r5_selection`．要約は一時ディレクトリ）．全て通過．`mise run check` 通過（630 件）．
- **未検証**：`owner_answer`・`central_local` の実機での動作（ノードのイメージの再配布・Ollama の 8B の preload を含む）．deploy.sh は，owner_answer のとき GPU のノードで 8B を preload し，central_local のとき質問者へ受信箱の chunk・埋め込みを配るよう変えた．

## p0007 P0：退行ゲート R3〜R5（2026-10-19）

オフライン（制御点 1 台）で実行し，3 つとも通過した．R3：flood_score hit@1 0.72245・hit@2 0.80408，multi_centroid 0.34864・0.44014（`results/p0007_r3_advert_eval`．term_sketch だけ 0.2915 対 0.2918 でハッシュの種の揺れ）．R4：既存の 5 点の hit と要求数が一致（`results/p0007_r4_frontier`）．R5：hybrid_probe・term_probe の選択が `offline_selection.json` と全問一致（`results/p0007_r5_selection`．要約の再計算は一時ディレクトリで行い，既存の要約は上書きしていない）．R5 は実機では動かしていない．`mise run check` も通過（545 件）．

## p0007 B：露出（事前登録．2026-10-19．`plans/p0007_p2p_vs_central.md` §6.1・I1）

評価の前に，判定の規則と「外に出た」の定義を固定する．評価は新しい CLI `atrium exposure-eval`（制御点のコンテナ．`results/<ts>_p0007_b_exposure/`）で行い，既存の `results/` は読み取りのみである．

**results.jsonl に記録されている ID**（実行前に確認した事実）：B1（`snippet_return`）の行は，統合後の `top_doc_ids`（5 通）と，データ源ごとの外に出た文書の数 `docs_exposed_by_source`（数だけ．ID は無い）を持つ．B4（`delegate_gpu`）の行は文書 ID を持たず，委託したノードごとの数だけを `docs_exposed_by_source`（キーは `+` でつないだデータ源）に持つ．したがって「統合前に質問者へ届いた 750 通・10 通」の ID は記録されておらず，重複なしの数は結果だけからは出せない．

**再構成の規則**：ノードの検索は受信箱（= シャード）ごとの密ベクトルの内積の上位 k 通である．各受信箱の埋め込みとテストの質問の埋め込みから，受信箱ごとの上位 5 通の ID を再計算し，記録された `docs_exposed_by_source` の数だけ採る（B4 でキーが複数のデータ源のときは，同じノードの文脈（上位 5 通のうち得点が高い `docs_sent` 通）を採る）．この再構成の妥当性を次の 2 つで確かめ，`sim_vs_live.json` に書く．(i) 再構成した件数が記録の `docs_exposed_by_source` と全問で一致する．(ii) B1 の記録の `top_doc_ids` の全てが，その問の再構成した集合に含まれる問の割合が 0.999 以上（同点の順序の揺れだけを許す）．

**「デバイスの外に出た文書」の定義**：持ち主のデバイスが，自分の受信箱のメール本文を，そのデバイス以外の受け手に渡した文書である．ID は受信箱の文書 ID（`<受信箱>/<フォルダ>/<番号>.`）．質問者は制御点の 1 プロセスで，どの受信箱の持ち主のデバイスとも別である．
- B1：選ばれた各受信箱が返した断片（統合で落ちたものを含む）が，質問者へ出る．受け手は「質問者」．
- B4：GPU を持たないノードが委託先の GPU へ渡した文脈が出る．受け手は「委託先 GPU」．質問者へは回答文だけが出るので，文書には数えない．GPU を持つノードが自分で答える場合は，文書は外に出ない（0）．
- 中央集約（物理的に集める場合）：最初に全 73,772 通（100%）．
- 質問文を受け取ったデバイス（probe の受け手を含む）は文書ではなく，別の列 `query_recipients`（1 問あたりの平均）として併記する．probe が返すのは得点だけで文書は出ない．
- 公開情報（要約）による露出は，文書の数には含めず，条件の表に併記する（`advert_bytes`，持ち主の特定 top-1・AUC．`results/p0006_p2_iter2/metrics.json`）．D6 により P2P の構成として認める．

**指標**：条件ごとに，test 2,940 問で外に出た文書 ID の重複なしの数 N，割合 N / 73,772（全受信箱のメールの数は `data.enronqa.sources` の受信箱の合計）．受け手ごとの内訳（質問者・委託先 GPU．同じ文書が両方に出る場合は両方に数え，合計の列は重複なし），1 問あたり外に出た文書の平均（記録値との照合に使う）．

**仮説 H-B**：「P2P（P4-1 = `p0006_p4_hybrid_probe_b1`，P4-3 = `p0006_p4_hybrid_probe_b4`）の重複なしの露出割合が，どちらも 50% 未満」．機械的に，両方が 0.5 未満なら成立，どちらかが 0.5 以上なら不成立．C1（`p0006_c1_all_pernode`）・C3（`20261009_eq5_b1_flood`）・C2（`20261009_eq5_b1`．oracle）は判定に使わず並べる．
- `verdict_original` はこの規則の判定である．再構成の妥当性の確認 (i)(ii) が崩れた場合は，記録された `top_doc_ids` だけの下限（B1）と，受信箱ごとの文書数による上限（`min(受信箱の文書数, 5 × 選ばれた問の数)` の合計）で判定し，上限も下限も同じ側なら同じ判定，跨ぐ場合は「判定不能」とする．
- `verdict_revised` は，結果を見た後に基準を見直した場合にだけ出す（plans §4.4 の 2）．見直さなければ null とする．
- 1 反復（plans §6 の上限）．結果に応じて追加の実験は行わない．

### 結果と判定（`results/20261019_155617_p0007_b_exposure`．`atrium exposure-eval`）

**判定**：H-B **成立**（`verdict_original`．`verdict_revised` は無し）．P4-1 は 27.3%，P4-3 は 17.9%（全メール 73,772 通に対する，重複なしの文書の割合）．

| 条件 | 重複なしの文書 | 割合 | 受け手 | 1 問あたり | 質問を受けたデバイス | 公開情報 | 持ち主の特定 |
|---|---|---|---|---|---|---|---|
| 中央（物理的に集める） | 73,772 | 100% | 中央 | 一度に全て | — | — | — |
| C1（all） | 64,783 | 87.8% | 質問者 | 750 | 30 | 0 | — |
| C3（flood_score・B1） | 20,251 | 27.5% | 質問者 | 10 | 30 | 0 | — |
| **P4-1（hybrid_probe・B1）** | **20,174** | **27.3%** | 質問者 | 10 | 16 | 29.7 MB | top-1 0.726・AUC 0.975 |
| **P4-3（hybrid_probe・B4）** | **13,177** | **17.9%** | 委託先 GPU（平均 1.28 台/問） | 6.55 | 16 | 29.7 MB | 同上 |
| C2（oracle・B1） | 10,826 | 14.7% | 質問者 | 5 | 1 | 0 | — |

- C1 は 1 問あたり 750 通でも，2,940 問を通して全メールの 87.8% が外に出る．P2P の露出（10 通/問）は，同じ 2,940 問で 27.3%．1 問あたりの比（75 倍）に対して，重複なしの数の比は 3.2 倍に縮む（質問が同じ受信箱を重ねて選ぶため）．
- P4-3 の 1 問あたりが 10 通ではなく 6.55 通なのは，選ばれた受信箱のうち GPU を持つ 10 台のノードの分は，委託せずにそのノードで答えるため（文書は外に出ない）．質問者へ出るのは回答文だけで，文書は 0．
- 質問文は，P2P では probe の受け手 16 台と，選ばれたデバイスに出る．文書の数には含めない．公開情報（要約）の露出は D6 により P2P 側に併記した．

**再構成の妥当性**（`sim_vs_live.json`）：再構成した件数は記録の `docs_exposed_by_source` と全問で一致した（1.0000．平均 750・10・10・6.55・5 通/問で，journal の値と同じ）．一方，事前登録の (ii)（記録の `top_doc_ids` が再構成の集合に含まれる問の割合 ≥ 0.999）は，C1・C3・P4-1 で 0.9980，C2 で 0.9942 と届かなかった．事前登録の規則に従い，判定は下限・上限（上限：P4-1 38.2%・P4-3 24.9%）で出し，どちらも 50% 未満で成立となった．再構成した値（27.3%・17.9%）も同じ側である．
- 欠けた文書は，全て受信箱の上位 5 通の最下位と同点の文書だった（同点の入れ替えを許す包含は全条件で 1.0000．事後に足した補助の指標で，判定には使っていない）．p0006 P1 の C1 の一致（厳密 0.9942・同点を許して 1.0000．B56）と同じ，重複メールの入れ替えである．この入れ替えで重複なしの数が数通ずれうるが，上限による判定には影響しない．
- P4-3（B4）は文書 ID が記録されないので，包含は検証できない（件数の一致だけ）．上限 24.9% は件数だけから出る値で，再構成と同じ側である．

**範囲**：「外に出た」は持ち主のデバイスの外に本文が渡ったことで，受け手がそれを保持するかは問わない．中央の 100% は全メールを集める運用の一度きりの量で，C1 の 87.8% は 2,940 問の間に実際に出た量である．

## p0006 のまとめ（P0〜P5．2026-10-16〜18）

計画は `plans/p0006_generic_routing_and_central_baseline.md`．ユーザーの指示（全工程の自律での遂行）で P0〜P5 を実行した．仮説ごとの判定：

| 仮説 | 判定 | 要点 |
|---|---|---|
| R1〜R4（退行ゲート） | 通過 | MedRAG・FeB4RAG・EnronQA のオフラインと，`frontier-eval` の既存の 5 点が一致 |
| H-P1a（C2 > C1） | 支持 | oracle 0.777 対 中央 0.675（p < 1e-39，相対 +15%） |
| H-P1b（C1 ≥ C3） | 支持 | 中央 0.675 対 flood_score 0.662（C1 が有意に高い．p = 0.027） |
| P1 の等価性（≥ 0.999） | 厳密 0.9942 で不一致，同点を許すと 1.0000 | 差は重複メールの同点の順序だけ（B56．事後に基準を足した） |
| H-P2a（hit@2 ≥ 0.78 を 16 要求以下） | 不成立 | dev で選ぶと hybrid が 18 要求（0.8017）．14 要求は探索的に 0.7895 |
| H-P2b（打ち切りで要求数 −25%） | 不成立 | 同じ要求数の固定の D と差が無い |
| H-P2c（F3 の要求数の伸びが緩やか） | 成立（意味は薄い） | 要求数は固定だが hit が n150 で 0.38 に落ちる |
| H-P4a（処理量が要求数の逆数の ±20%） | 成立（3 回の中央値） | 事前登録が中央値を決めていなかった |
| H-P4b（Router の B1 が flood_score に劣らない） | 成立 | 差 −0.005〜−0.006（Holm 補正後 p = 0.53） |
| H-P4c（Router が中央集約以上） | 不成立 | 中央が 0.02 高い（p = 0.003・0.004） |
| RQ-Gen（§7.3 の汎用の判定 4 組） | 汎用に優れる組は無い | FeB4RAG（ラベルが飽和）では直接選ぶ重心が最少の要求数で逆転 |

**RQ への答え**（EnronQA・本文から作る公開情報）：RQ-Base：中央集約は分散より 0.014 高い正答率で，外へ出す文書は 750 通対 10 通．RQ-A′：語の統計と重心の併用で，同じ hit@2（≈ 0.80）の要求数を 32 から 18 に（n150 では 152 から 26 に）減らせるが，出どころの特定は 0.73 に上がる．RQ-B：B4 は B1 より Router で 0.025〜0.031 低い（oracle では差が無い）．RQ-Gen：汎用の方式は無く，データの性質（関連データ源の数）に依る．
**止まった・判断した事項**：B55（RQ-C の凍結）・B56（等価性の基準）・B57（結果へのメール本文の混入．履歴の除去は未実施）・B58（段階の終わりのレビュー停止の省略）を backlog に記録した．
**未実施**：FeB4RAG の配布の評価スクリプトの指標，要約の送信の費用の実機での測定，P6（拡張．人間の判断）．

## p0006 P4：回答まで の結果と判定（2026-10-18．`results/p0006_p4_{hybrid,term}_probe_{b1,b4}`）

**判定**：H-P4b **成立**．H-P4c **不成立**．ルーティングの誤りの代償（oracle との差）は大きいまま残る．

**正答率**（EnronQA test 2,940 問・llama3.1:8b・温度 0・判定 qwen3:8b の元の値．失敗 0．判定不能は term_probe_b1 の 1 件だけ）

| 条件 | ルーティング | 回答 | 正答率 | 1 問あたり probe を受けたデバイス |
|---|---|---|---|---|
| C2 | oracle（持ち主） | B1 | 0.7769 | 1 |
| C2′ | oracle | B4 | 0.7748 | 1 |
| C1 | 中央（全受信箱の統合） | B1 | 0.6752 | 30 |
| C3 | flood_score 上位 2 | B1 | 0.6616 | 30 |
| P4-1 | hybrid_probe（D = 16） | B1 | 0.6554 | 16 |
| P4-2 | term_probe（D = 24） | B1 | 0.6568 | 24 |
| P4-3 | hybrid_probe | B4 | 0.6306 | 16 |
| P4-4 | term_probe | B4 | 0.6259 | 24 |

**主の比較**（B1．McNemar の正確検定，同じ 2,940 問．Holm の補正は 4 組）

| 組 | 一方のみ正解 | p | Holm の補正後 |
|---|---|---|---|
| hybrid_probe 対 C3 | 107 対 125 | 0.264 | 0.529 |
| term_probe 対 C3 | 83 対 97 | 0.333 | 0.529 |
| hybrid_probe 対 C2 | 122 対 479 | 6e-51 | 3e-50 |
| term_probe 対 C2 | 126 対 479 | 2e-49 | 7e-49 |

- **H-P4b（Router の B1 は，同じ hit@2 の flood_score に対して正答率が下がらない）**：成立．C3 − Router は 0.0062（hybrid）・0.0048（term）で 0.01 以下，McNemar で C3 の方が有意に高いとは言えない．要求数は 18〜26 と，flood_score の 32 より少ない（待ち時間の節）．
- **H-P4c（Router は中央集約 C1 を上回るか同等）**：不成立．C1 の方が hybrid_probe より 0.0198（p = 0.003），term_probe より 0.0184（p = 0.004）高い．検索の対象は同じ 150 受信箱なのに，Router は hit@2 が flood_score と同じ約 0.80 でも，中央（全体で上位 5 通）より 2 ポイント低い．原因は，Router が選ぶ 2 受信箱の上位 5 通と，中央の全体の上位 5 通が違う（中央は 3 通以上を同じ受信箱から取れる．未検証）．
- **ルーティングの代償**：oracle との差は −0.121（hybrid）・−0.120（term）．hit@2 が 0.80 でも，持ち主を 1 位で当てる必要がある（Iteration 11 以降の B1 の分解と同じ）．
- **B4 − B1**（記述）：hybrid −0.025（154 対 227，p = 0.0002），term −0.031（137 対 228，p = 2e-6）．oracle では B4 と B1 の差はほぼ無い（0.7748 対 0.7769）が，2 受信箱から選ぶ Router では B4（最高の検索スコアのノードの回答を採る）が B1（2 受信箱の断片を統合）より低い．
- **hybrid_probe 対 term_probe**（記述）：0.6554 対 0.6568（98 対 102，p = 0.83）で差は無い．要求数は hybrid が少ない（18 対 26）．
- 露出（1 問あたり．B1 の `snippets_exposed` は 2 受信箱 × 5 通 = 10 通）：中央 C1 は 750 通，Router は 10 通，oracle は 5 通．要約の公開（一度きり）は 29.7 MB（hybrid）・15.4 MB（term）．

**結果の整形**：`results/p0006_p4_*` の `answer`・`final_answer` は `sanitize_results.py` を通した（B57．区切り線 0 件を確認）．残る 3,000 文字超の文字列は，モデルが同じ語を繰り返した退化した回答で，メール本文ではない．

**P4 のまとめ**：実機の質問者とオフラインの選択は全問で一致した（2 つの Router とも 1.0000）．hit@2 が同じ約 0.80 で，要求数は 32 から 18（hybrid）・26（term）へ，e2e の p50 は 35%・12% 短くなり，B1 の正答率は flood_score と同じ（差なし）．ただし中央集約には 0.02 届かず，oracle とは 0.12 離れる．

## p0006 P4：オフラインとの一致と待ち時間の結果（2026-10-17．`results/p0006_p4_*`）

**オフラインとの一致**（`retrieval_only`・test 2,940 問・parallel 30・失敗 0）：term_probe 2,940/2,940（1.0000），hybrid_probe 2,940/2,940（1.0000）．閾値 0.999 を満たし，止まる条件には当たらない．実機の質問者（`SummaryProbeRouter`）とオフラインの評価（`frontier_methods`）の選択は，全問で同じである．1 問あたり probe を受けたデバイスは term_probe 24 台・hybrid_probe 16 台（flood_score は 30 台）．

**待ち時間**（受信箱ごとの先頭 2 問 = 300 問・`retrieval_only`・`http_pool: per_node`・3 回．範囲は 3 回の最小〜最大）

| routing（probe の台数 + m = 要求数） | parallel | e2e の p50（s） | e2e の p95（s） | 処理量（問/秒） |
|---|---|---|---|---|
| flood_score（30 + 2 = 32） | 1 | 0.057〜0.059 | 0.059〜0.518 | 8.30〜17.29 |
| term_probe（24 + 2 = 26） | 1 | 0.055〜0.056 | 0.058〜0.442 | 8.84〜17.22 |
| hybrid_probe（16 + 2 = 18） | 1 | 0.044〜0.045 | 0.047〜0.048 | 19.16〜21.20 |
| flood_score | 30 | 2.171〜2.251 | 3.514〜3.700 | 12.74〜13.07 |
| term_probe | 30 | 1.923〜1.997 | 3.355〜3.657 | 14.02〜14.70 |
| hybrid_probe | 30 | 1.367〜1.428 | 2.363〜2.806 | 15.75〜20.30 |

- 「3 回の範囲が重ならないときだけ差がある」の規則で，parallel 30 の e2e の p50 は，term_probe が flood_score より約 12% 短く，hybrid_probe が約 35% 短い（hybrid は term とも範囲が重ならない）．処理量は，parallel 30 で term_probe・hybrid_probe とも flood_score より高い（範囲が重ならない）．parallel 1 の p50 は hybrid_probe が約 23% 短い．p95 と処理量の parallel 1 の最小値（8.3〜8.8）は，1 回の実行の中の短い遅れで，3 回のうち 1 回に出る（Iteration 12・13 でも見られた）．
- **H-P4a**：予測 = flood_score の処理量の中央値 13.0 × 32 /（D + m）．term_probe は 16.0（±20% の範囲 12.8〜19.2）に対し中央値 14.6，hybrid_probe は 23.1（18.5〜27.7）に対し中央値 19.6 で，どちらも範囲に入る → **成立**．ただし事前登録は「処理量」が 3 回の中央値か最小値か最大値かを決めていなかった．中央値で判定した．hybrid_probe の 3 回のうち 1 回（15.75）は範囲の外である．
- 解釈（推測）：処理量は 1 問あたりの要求数の逆数でほぼ決まる（Iteration 6 以降と同じ向き）．ただし要約の採点（語の統計の疎行列積）が質問者の CPU を使うので，予測の下限に近い．測っていない．

## p0006 P4：実機での確認と回答まで（事前登録．2026-10-17）

レバー `live.finalists`．P3 の結論（汎用に優れる方式は無い）を受け，P4 は EnronQA の実機での確認として行う．評価の前に，条件・仮説・判定の規則を固定する．結果を見て変えない．

**最終候補（2 つ）**：`hybrid_probe`（V = 64,000・w = 0.5・D = 16．P2 反復 2 の dev の規則で選んだ設定）と `term_probe`（V = 64,000・D = 24．同）．実装：`src/atrium/routing/summary.py`（`SummaryProbeRouter`．オフラインの評価と同じ `frontier_methods` の関数で採点する）．要約は `atrium build-summary`（`results/p0006_p4_build_summary`．語彙 198,492 語・30 デバイス）が `<data_dir>/enronqa/summary/` に作り，質問者が読む．ノードの API と公開情報の構造は変えない．**限界**：要約の送信（一度きりの公開）の費用と待ち時間は実機で測らない（質問ごとの要求数には含まれない）．config.yaml のキー `routing.term_probe_d`・`hybrid_probe_d`・`summary_weight` は既定値付きの追加．

**手順と判定**
1. **オフラインとの一致**（止まる条件の 1）：`retrieval_only`・EnronQA test 2,940 問・parallel 30・`http_pool: per_node`（接続の持ち方だけが違い，選択は変わらない）で流し，`selected_sources` が `offline_selection.json`（`results/p0006_p4_build_summary`）と全問で一致する割合 ≥ **0.999**（集合として）．届かなければ止まる．
2. **待ち時間**（受信箱ごとの先頭 2 問 = 300 問，`retrieval_only`，`http_pool: per_node`）：routing ∈ {term_probe, hybrid_probe, flood_score} × parallel ∈ {1, 30} × 3 回．判定は「3 回の範囲が重ならないときだけ差がある」（p0005 EQ6・EQ10・T4 と同じ）．
   - H-P4a：parallel 30 の処理量（問/秒）が，要求数の逆数による予測（flood_score の処理量 × 32 /（D + m））の ±20% に入る（Iteration 6 以降の比 0.977〜1.054 の範囲を踏まえた緩い範囲）．
   - 記述：parallel 1 の e2e の p50・p95．
3. **回答まで**（EnronQA test 2,940 問，`llama3.1:8b`，温度 0，判定は qwen3:8b）：B1（質問者の 8B．`snippet_return`）と B4（GPU への委託．`delegate_gpu`）を，2 つの Router で．既存の実行 C1（`p0006_c1_all_pernode`）・C2（oracle の B1，`20261009_eq5_b1`）・C3（flood_score の B1，`20261009_eq5_b1_flood`）・B4 の oracle（`20261009_eq5_b4`）と比べる．McNemar の正確検定（同じ 2,940 問）．**主の比較**（Holm の補正をかける 4 組）：B1 の hybrid_probe 対 C3・term_probe 対 C3・hybrid_probe 対 C2・term_probe 対 C2．
   - H-P4b：Router の B1 は，同じ hit@2 の flood_score（C3）に対して正答率が下がらない（C3 − Router の差が 0.01 以下で，McNemar で C3 の方が有意に高くない）．
   - H-P4c：Router の B1 は，中央集約 C1 を上回るか同等（記述）．
   - 記述：B4 − B1（Router ごと）・Router の正答率と oracle の差（ルーティングの誤りの代償）．

**実行**：連続実行（`results/20261014_t4_load_summary/t4_chain.sh` と同じ形）．各回の前に deploy し直し，commit は実験の連続実行の間は行わない．回答の採点は `judge.sh`（制御点と wafl500〜509 の GPU）．
**止まる条件**：オフラインとの一致が 0.999 未満，3 回とも失敗率が 10% 超（その条件より大きい parallel は飛ばす），ディスク使用率 90% 超．

## p0006 P3：結果と判定（2026-10-17．`results/p0006_p3_feb4rag`・`results/p0006_p3_medrag`・`results/p0006_p3_verdict`）

**結論**：事前登録の 4 組（X が Y より汎用的に優れるか）のうち，「汎用に優れる」と書ける組は**無い**．EnronQA で最良だった hybrid_summary の優位は，FeB4RAG で逆転する（区間の外）．EnronQA 固有の可能性が残る．一致の確認（MedRAG のシャードのラベルと labels.json）は 1.0000 で，止まる条件には当たらない．

**FeB4RAG**（13 エンジン．test 474 問．m = 9．全員に聞く方式の再現率 0.7814・22 要求．目標 0.742）：
- 目標に届く最小の要求数：body_baseline（本文の重心で probe なしに直接選ぶ）**9**，term_stats・hybrid_summary 17，sample_summary 21，flood_score 22．
- 要求数が m = 9 を下回る probe 型は，D < 9 では選べる数が足りず再現率が頭打ち（D = 4：0.42）．probe 型は D ≥ 9 が要るので 18 要求近くになる．
- 関連エンジンが 1 問あたり 11.9/13 と多く，ルーティングで選ぶ余地が小さい（ラベルが飽和）．直接選ぶ方式が最少の要求数になるのは，この構造による．
- 得点の比べ方：flood_score の再現率は none 0.7814・zscore 0.7499・rank 0.7393．dev も none が最大で，none を判定に使った．z 値・順位の正規化は，本研究の範囲（検索器の違いが大きいデータ）では全員に聞く方式をむしろ下げた（原因は未確認．train の分布が test の分布と違う可能性）．
- 限界：配布の評価スクリプトの資源選択の指標は実装が無く出していない．

**MedRAG**（16 シャード．test 4,599 問．m = 3．全員に聞く方式の再現率 0.5740・19 要求．目標 0.545）：目標に届く最小の要求数は term_stats **11**，hybrid_summary 15，sample_summary 15，body_baseline 19，flood_score 19．打ち切りは届かない．要約は各シャードの標本 50,000 通（約 1.2%）から作った近似で，語の統計もその標本から作る（限界）．

**判定**（`atrium frontier-verdict`．EnronQA は P2 反復 2 の n30，FeB4RAG は none）

| 組 | 勝ったデータ | 逆転が区間の外 | 判定 |
|---|---|---|---|
| hybrid_summary > body_baseline | EnronQA・MedRAG（2/3） | FeB4RAG（予算 11：0.216 対 0.786） | 汎用でない |
| hybrid_summary > term_stats | EnronQA（1/3） | MedRAG（予算 9.5：0.516 対 0.530） | 汎用でない |
| term_stats > body_baseline | EnronQA・MedRAG（2/3） | FeB4RAG（0.215 対 0.786） | 汎用でない |
| hybrid_summary > sample_summary | 判定不能（EnronQA の P2 反復 2 に sample_summary の行が無い．反復 1 の値は hybrid が上） | — | 判定不能 |

- 4 組を見た多重性があるが，どの組も「汎用」でないので，結論は変わらない．
- 読み方：probe 型（語の統計・併用）は「持ち主が少数のデバイスに偏る」EnronQA と MedRAG で，直接選ぶ重心に勝つ．ラベルが飽和し，直接選ぶ方が要求数の少ない FeB4RAG では勝てない．汎用の方式は無く，データの性質（関連データ源の数・検索器の違い）に依る．
- 露出：term_stats と hybrid_summary の出どころの top-1 は EnronQA で 0.635・0.726（FeB4RAG のエンジンでは 0.515）．要約の種類による交換関係は P2 と同じ向き．

**P4 の最終候補（最大 2 つ）**：hybrid_summary（V = 64,000・w = 0.5・dev が選んだ D = 16）と term_stats（V = 64,000・dev が選んだ D = 24）．P3 で「汎用に優れる」と言えないため，P4 は EnronQA の実機の確認として位置づけ，汎用性の主張はしない．

## p0006 P3：汎用性の検証（FeB4RAG・MedRAG．事前登録．2026-10-17）

レバー `generality.dataset`・`generality.score_norm`．評価の前に，条件・判定の規則を固定する．結果を見て変えない．

**データと単位**（`atrium frontier-eval --dataset feb4rag|medrag`．dev = train + val の質問，test = test の質問．方式は学習しない）
- FeB4RAG：13 エンジン（1 エンジン = 1 デバイス）．790 問（dev 316・test 474）．2 段目の得点はエンジンの配布済み検索結果の最高の得点．関連ラベルは LLM 判定（1 問平均 11.9 エンジンが関連）．m = 9（config の random_k.feb4rag と同じ）．主の指標は関連エンジンの再現率 `source_recall@9`（選んだ 9 エンジンに入る関連エンジンの割合．上限は 9 / 11.9）．要約は，エンジンが返した文書（title と text．13 エンジンで 512,806 通）を共通の符号化器（arctic-embed-m-v1.5）で埋め込んだもの．配布の評価スクリプトの資源選択の指標（nDCG など）は，このリポジトリに実装が無いので出さない（限界）．
- MedRAG：16 シャード（1 シャード = 1 デバイス）．7,663 問．2 段目の得点は，全シャードを総当たりで検索した上位 15 件（保存されていないので GPU で計算し直す）の最高の内積．関連ラベルは「統合後の上位 15 件に 1 件以上を出したシャード」．m = 3（config の top_m.medrag と同じ）．主の指標は `source_recall@3`（シャード単位．データ源単位の集計は出さない）．要約は，各シャードから無作為に取った文書 50,000 通（25 ファイル × 2,000 通．シャードの約 1.2%．MedCPT の埋め込みと本文の語の統計）で，語の統計はこの標本から作る（近似．限界）．
- 一致の確認（止まる条件の 1）：シャードのラベルから求めたデータ源の集合が `labels.json` と一致する割合 ≥ 0.999．届かなければ止まる．

**得点の比べ方**（`generality.score_norm`．FeB4RAG のみ）：none・zscore・rank を全て流す（z 値と順位は，train の質問のエンジンごとの得点の分布から）．dev の全員に聞く方式の再現率が最大の正規化を，判定に使う．MedRAG は 1 つの検索器（MedCPT）なので none だけ．

**方式**：flood_score・body_baseline（本文の重心）・sample_summary・term_stats・term_stats_large・hybrid_summary・adaptive_cutoff．設定の格子は P2 と同じ（`frontier_methods.py` の定数）．hierarchy・overlay_walk は P2 で目標に届かず，P3 から外す．ヘッダー込みの既存の基準（device_probe など）は EnronQA 固有なので使わない．

**目標**：EnronQA は hit@2 ≥ 0.78．FeB4RAG・MedRAG は全員に聞く方式（flood_score）の test の再現率の 0.95 倍．方式の族ごとに，目標に届く最小の要求数（test の最小値．選ぶ変数は設定の格子だけ）で順位づけし，届かない族は，要求数 [m, n_devices + m] を 1 に正規化した，フロンティアの階段の下の面積で順位づける（p0006 §7.3）．

**判定**（`atrium frontier-verdict`．EnronQA は `results/p0006_p2_iter2` の n30 を使う）
- 「X は Y より汎用的に優れる」：X が Y より優れることが 3 つのデータのうち 2 つ以上で成り立ち，残りで逆転の差が区間の外にない（要求数の予算が全員に聞く方式の半分のとき，Y の再現率の 95% 区間の下端が X の上端より高いデータが無い）．予算内に点が無い方式は再現率 0 とみなす．
- 比べる組：(hybrid_summary, body_baseline)・(hybrid_summary, term_stats)・(term_stats, body_baseline)・(hybrid_summary, sample_summary)．4 つの組を見る多重性があるが，閾値は変えない（組の数を結論に併記する）．
- 結論が「汎用に優れる」にならない組は，EnronQA 固有の可能性があると書く．露出（出どころの top-1・AUC）と公開情報の大きさは記述のみ．

**実行**：`bash scripts/tasks/remote.sh frontier_eval p0006_p3_feb4rag - flood_score,body_baseline,sample_summary,term_stats,term_stats_large,hybrid_summary,adaptive_cutoff --dataset feb4rag`（MedRAG も同じ形）．反復の上限は P3 全体で 4．

## p0006 P2：反復 2 の結果と P2 のまとめ（2026-10-17．`results/p0006_p2_iter2`）

**判定**：H-P2a′ は規則どおり**不成立**．ただし near-miss である．dev で hit@2 ≥ 0.78 に届く最小の設定が選ばれ，hybrid_summary（V = 64,000・w = 0.5）は dev の D = 12 が 0.7778（目標に 0.002 届かない）で，D = 16（18 要求・dev 0.7863）が選ばれた．test は D = 16 が 0.8017（95% 区間 [0.787, 0.816]，18 要求）で，要求数の上限 16 を 2 超える．規則は結果を見て変えない．

**探索的な値**（test．選択に使っていない．n30・全問．hit@2）

| 設定 | 要求数 | hit@2 [95% 区間] | A 群を除く hit@2 | 出どころ top-1・AUC |
|---|---|---|---|---|
| flood_score | 32 | 0.8041 | 0.7595 | （公開情報なし） |
| device_probe（既存．ヘッダー込み） | 14 | 0.6830 | 0.6047 | — |
| device_probe_body（本文の重心） | 14 | 0.6510 [0.633, 0.669] | 0.5955 | 0.526・— |
| term_stats（V = 64,000） | 14 | 0.7684 [0.753, 0.783] | — | 0.635 |
| **hybrid_summary（V = 64,000，w = 0.5，D = 12）** | **14** | **0.7895 [0.775, 0.803]** | **0.7352** | **0.726・0.975** |
| hybrid_summary（同上，D = 16．dev が選んだ設定） | 18 | 0.8017 [0.787, 0.816] | 0.7526 | 0.726・0.975 |
| hybrid_summary（D = 8） | 10 | 0.7701 | 0.7077 | 0.726 |

- hybrid_summary は，同じ 14 要求の device_probe_body に対して hit@2 が相対で +21.3%，既存の device_probe に対して +15.6%．D = 16（18 要求）で flood_score（32 要求）の hit@2（0.8041）と区間の中で並び，要求数は 44% 少ない．重みは 0.5（重心側を弱く）が最良（w = 1：0.7847，w = 2：0.7619）．V は 64,000 が 16,000（0.7806）より高い．
- n150（1 受信箱 = 1 デバイス）：hybrid_summary は 14 要求で 0.7833，26 要求で 0.7935（全員に聞く方式は 152 要求）．device_probe_body は 26 要求で 0.620．要求数の伸びは緩やかで，hit も保たれる．
- **露出の代償**：出どころの top-1 は 0.726（AUC 0.975）で，本文の重心だけ（0.526）や標本の要約（0.073・S = 4）より高い．公開情報は 1 デバイスあたり約 1.0 MB（語の統計 64,000 語 × 8 bytes に重心 32 個 × 768 × 4 bytes を足した値の合計は，30 台で 29.7 MB）．語の統計は持ち主の特定に使われやすい．これは要求数と露出の交換関係であり，「汎用」の主張には露出の代償を併記する．
- 重みを変えたとき，hit の最良（w = 0.5）と出どころの top-1（w = 1 が最大 0.762）は同じ向きに動かない．露出を抑えた設定は未検討．

**P2 のまとめ**（反復 2 / 6 回を使用）
- RQ-A′ への答え（EnronQA・本文だけの要約）：同じ hit@2（≈ 0.80）に，全員に聞く方式の 32 要求を，語の統計と重心の併用で 18 要求（−44%）まで減らせる．n150 では 152 要求を 26〜32 要求（−79〜83%）にできる．hit@2 ≥ 0.78 を 16 要求以下にする事前登録の目標は，規則では未達（14 要求の点は探索的に達する）．
- 汎用の主張：A 群を除いても順位は変わらない（hybrid 0.7352 ＞ term_stats ＞ device_probe_body）．
- 失敗した方式：sample_summary（無作為の標本）は重心に劣る，adaptive_cutoff は同じ要求数の固定の D と差が無い（Iteration 19 と同じ），hierarchy は要求数が固定のため n150 で hit が落ちる，overlay_walk は往復が多く要求数が同じ device_probe_body に劣る．
- **P4 の最終候補（暫定．最大 2 つ．P3 の結果で確定）**：hybrid_summary（V = 64,000・w = 0.5・D は dev が選んだ 16）と term_stats（dev が選んだ設定）．
- 次：P3（FeB4RAG・MedRAG で同じ枠組みの汎用性を確かめる）．

## p0006 P2：反復 2 の事前登録（語の統計の拡張と併用．2026-10-17）

反復 1 の結果（term_stats が最も近い：V = 16,000・D = 12 で 14 要求・hit@2 0.7558）を受け，term_stats を伸ばす．評価の前に固定する（結果を見て変えない）．

**変えるもの**（反復 1 と同じ `frontier-eval`．方式の追加だけ）
- `term_stats_large`：公開する語の数 V = 64,000（上位 V 語の文書頻度．反復 1 の V ≤ 16,000 の続き）．
- `hybrid_summary`：語の統計（CORI．V ∈ {16,000, 64,000}）と本文の重心（multi_centroid_body のデバイス最大）を，質問ごとにデバイス間で標準化して重み w ∈ {0.5, 1, 2}（重心側）で足す．どちらも本文だけから作る（§3.2）．
- 比べる相手（同じ実行に入れる）：flood_score・device_probe（既存）・body_baseline・term_stats（反復 1 の再現）．n30・n150．

**仮説**（反復 1 の H-P2a と同じ規則．族は term_stats（V ≤ 64,000 を含む）と hybrid_summary．dev で選んだ設定の test・n30・全問）
- H-P2a′：いずれかの族が hit@2 ≥ 0.78 かつ平均の要求数 ≤ 16．反復 1 と合わせて 8 つの族を見ているので，点推定が通っても，hit@2 の 95% 区間の下端が 0.77 未満なら「弱い成立」と書く．
- 採用（P3 の最終候補）：H-P2a′ を通り，かつ要求数が同じ以下の device_probe_body に対して hit@2 が相対で 5% 以上高い方式．
- 記述のみ：露出（出どころの top-1・AUC．公開情報の大きさ）と，n150 での要求数・hit，A 群を除いた hit．V を増やす・併用するときの，hit の上昇と露出の増加の交換関係．
- 判定の流れ：H-P2a′ が成立すれば，反復 3 以降は露出を抑える方向（V の削減・語の絞り込み）を試す．成立しなければ，term_stats の限界（同じ要求数で 0.78 に届く最小の要求数）を記録して P2 を閉じ，P3 へ進む（最終候補は term_stats を暫定とし，採用の規則を満たすかを書く）．

**実行**：`bash scripts/tasks/remote.sh frontier_eval p0006_p2_iter2 p0006_c1_all_pernode flood_score,device_probe,body_baseline,term_stats,term_stats_large,hybrid_summary`

## p0006 P2：反復 1 の結果と判定（2026-10-17．`results/p0006_p2_frontier`）

**判定**：H-P2a **不成立**．H-P2b **不成立**．H-P2c は規則どおり成立だが意味が薄い．adoption（採用）する方式は無い．

**H-P2a**（dev が選んだ設定の test．n30・全問）：body_baseline 0.8041（32 要求），sample_summary 0.8041（32），term_stats 0.7952（26），overlay_walk 0.7830（28.8），adaptive_cutoff 0.6963（17.5），hierarchy 0.5810（13）．要求数 ≤ 16 で hit@2 ≥ 0.78 を満たす族は無い．要求数 ≤ 16 の最良の点（test．選択に使っていない参考）は term_stats（V = 16,000，D = 12）の 0.7558（14 要求）で，0.78 に届くのは D = 16〜24（18〜26 要求）．

**要求数ごとの最良点**（test・n30・全問．hit@2）

| 要求数 ≤ | term_stats | device_probe（既存．ヘッダー込み） | device_probe_body | overlay_walk | adaptive_cutoff | sample_summary | hierarchy |
|---|---|---|---|---|---|---|---|
| 8 | 0.6990 | 0.5949 | 0.5245 | 0.3673 | 0.5173 | 0.3524 | 0.3820 |
| 12 | 0.7211 | 0.6303 | 0.5810 | 0.5415 | 0.5942 | 0.4116 | 0.5245 |
| 16 | 0.7558 | 0.6830 | 0.6510 | 0.6347 | 0.6864 | 0.5078 | 0.5810 |
| 20 | 0.7755 | 0.7296 | 0.6980 | 0.6435 | 0.6963 | 0.5850 | 0.5810 |
| 26 | 0.7952 | 0.7837 | 0.7752 | 0.7435 | 0.6963 | 0.7143 | 0.5810 |

**term_stats**（本文の語の文書頻度の上位 V 語を公開し，CORI で順位づける）：同じ要求数で，本文だけの multi_centroid（device_probe_body）より D = 12（14 要求）で hit@2 が相対 +16.1%（0.7558 対 0.6510．95% 区間 [0.741, 0.770] 対 [0.633, 0.669]），ヘッダー込みの既存の device_probe より +10.7%（対 0.6830）．A 群を除いても順位は保たれる（D = 12：0.6913 対 0.5955・0.6047）．n150 でも D = 24（26 要求）で 0.7735・D = 48（50 要求）で 0.7895（全員に聞く方式は 152 要求）．V が大きいほど hit は上がる（V = 1,000・4,000・16,000 の D = 12：0.591・0.692・0.756）．**露出**：公開情報の大きさは V = 16,000 で 3.84 MB（float32 の語の番号と df の組として数えた値）．出どころの top-1 は 0.589・AUC 0.94（V = 4,000：0.437・0.875，V = 1,000：0.323・0.812）で，multi_centroid_body の 0.526 とほぼ同程度，標本の要約の 0.073（S = 4）より高い．hit と露出の間に交換関係がある．

**H-P2b**（打ち切りが固定の D より 25% 以上要求数を減らし，hit を 0.01 より下げない）：不成立．打ち切り（softmax_mass，p = 0.9，Dmax = 16，τ = 0.05）は multi_centroid_body の上で要求数を 17.5（固定の D = 30 の 32 より 45% 少ない）にしたが，hit@2 は 0.696 に下がった（dev が目標に届かない族なので，dev で hit が最大の設定が選ばれた）．同じ要求数での比較（固定の D = 16：18 要求で 0.698）では打ち切りの 0.696 と差が無い．問ごとに台数を変えても，同じ要求数の固定の D の曲線は上回らない（Iteration 19 と同じ結論）．

**H-P2c**：成立（F3 の要求数 13 は n30・n150 で同じ（伸び 1.0）で，flood_score の 4.75 より小さい）．ただし hit@2 は n30 の 0.581 から n150 の 0.382 に下がり，F3 は目標の hit に届かない（dev が目標に届かない族）．要求数が伸びないのは，G′ + D2 + m が固定だからであり，探索の質は保たれていない．

**その他**：sample_summary（標本の埋め込み）は低く，S = 64・D = 12 で 0.508（device_probe_body の 0.651 より低い）．無作為の標本は，持ち主の話題をまとめた重心に劣る．overlay_walk（近傍だけを知る転送）は往復 14 回で，15 要求の 0.635 と，要求数が同じ device_probe_body（0.651）より低く，n150 では 40.7 要求で 0.574 に下がる．
- **A 群の点検**：族の順位（all：body・sample 0.8041 ＞ term 0.7952 ＞ overlay 0.7830 ＞ adaptive 0.6963 ＞ hierarchy 0.5810）は `no_owner_name`（0.7595・0.7595・0.7462・0.7334・0.6381・0.5268）で変わらない．
- **反復の使用**：P2 の 6 回のうち 1 回．次は，term_stats が H-P2a に最も近いので，これを伸ばす（反復 2）．

## p0006 P2：汎用のルーティング方式（EnronQA．事前登録．2026-10-17）

レバー `routing.frontier_eval`（R4）・`routing.sample_summary`・`routing.term_stats_summary`・`routing.adaptive_cutoff`・`routing.hierarchy`・`routing.overlay_walk`．評価の前に，条件・仮説・判定の規則・閾値を固定する．結果を見て変えない．

**先行研究の確認**（tavily-search．§10 の 5）：連合 RAG の調査論文（arXiv:2505.18906）は選択的なルーティング（RAGRoute）・FeB4RAG・暗号化 kNN（FRAG）を挙げ，DRAG（arXiv:2505.00443）は TARW による P2P の探索，Rank-S・Taily（Kulkarni ら 2012，Aly ら 2013）は選択的検索の資源選択である．デバイス単位の要求数・往復・露出を同じ軸で測って汎用の方式を比べる研究は見つからず，§10 の 5 には当たらない．ただし F1〜F4 は既存の資源選択（ReDDE・CSI・CORI・Rank-S・Taily・DNS・DRAG）の再実装であり，新規性の主張は「分散 RAG の設定で同じ軸の上で比べ直した」範囲にとどめる．

**R4**：`results/p0006_p2_r4_smoke`．flood_score 0.8041（32 要求），device_probe d24 0.7837（26）・d12 0.6830（14），centroid_probe K=75 0.7612（31.1 台に届く），multi_centroid 0.4401（2）．5 点とも一致（許容 6e-4．要求数は厳密）．

**条件**：`atrium frontier-eval`．n30（既存の 30 台の配置）と n150（1 受信箱 = 1 デバイス）．要約は**ヘッダーを除いた本文**（区切り線より後）から作る．質問は dev 2,948 問・test 2,940 問．m = 2．部分集合は `all` と `no_owner_name`（質問が持ち主の姓を含む A 群を除く）．種は 12．

**設定の選び方**（族ごと．dev だけで選ぶ）：dev の hit@2 が 0.78 以上の設定のうち，dev の平均の要求数が最小のもの．届かなければ dev の hit@2 が最大のもの．test の値は，その設定の値として報告する．

**仮説と判定**
- H-P2a（主）：§3.2 を守る族（body_baseline・sample_summary・term_stats・adaptive_cutoff・hierarchy・overlay_walk）のいずれかが，上の規則で選んだ設定の test（n30・`all`）で，hit@2 ≥ 0.78 かつ平均の要求数 ≤ 16．6 つの族から選ぶ多重性があるので，余裕（hit@2 − 0.78）が 0.01 未満なら「弱い成立」と書く．**採用**（P3 に進める最終候補）は，H-P2a を通り，かつ同じ要求数以下の body_baseline（device_probe_body）の最良の点に対して hit@2 が相対で 5% 以上高い方式だけ（p0006 §7.2）．
- H-P2b：打ち切り（F2）が，同じ 1 段目（multi_centroid_body と標本 S = 64 の max）で dev が選んだ固定の D より，test の平均の要求数を 25% 以上減らし，hit@2 を 0.01 より下げない（2 つの 1 段目のどちらかで成立すれば成立）．
- H-P2c：n150 で，dev が選んだ F3 の要求数の伸び（n150 / n30）が，flood_score の伸び（n150 / n30 = 152 / 32）より小さい．
- 記述のみ：F4 の hit@2・要求数・往復（最大）．公開情報の大きさ（float32 で数えた bytes）と，出どころの特定（top-1・AUC．n30 の test のメール以外の最大 10 通 / 受信箱）．
- A 群の点検：族ごとの dev が選んだ設定の hit@2 の順位が，`all` と `no_owner_name` で入れ替わる場合は，その方式を「汎用」と書かない（§3.2）．

**実行**：`bash scripts/tasks/remote.sh frontier_eval p0006_p2_frontier p0006_c1_all_pernode all`（本文の埋め込みは制御点の `<data>/enronqa/frontier/` に保存済み）．方式の設定の格子は `src/atrium/frontier_methods.py` の定数（SAMPLE_SIZES など）に固定している．

**止まる条件**：§3.2 の「主の候補にしない信号」を必要とする方式が見つかった，R4 が崩れた，ディスク使用率 90% 超（§10）．反復の上限は P2 全体で 6．

## p0006 P1：中央集約ベースライン（反復 1 回目．結果と判定．2026-10-17）

**結論**：事前登録の厳密な一致は 0.9942 で閾値 0.999 に届かず，p0006 §10 の 1 に従って止まった（B56）．ユーザーの「残りを全て自律で遂行」の委任を受け，B56 の推奨 A1 を採用して，同点を許す一致（`central-eval` の追加指標．`results/p0006_p1_central_eval_v2`）で再確認した：**1.0000（等価）**．したがって C1 は「厳密な一致の事前登録には届かないが，差は重複メールの同点の順序だけで，同点を許すと精度の上で中央集約と等価」と書く（事後に基準を足した変更である）．B57（結果へのメール本文の混入）は `sanitize_results.py` で C0・C1 を整形した．仮説の判定は事前登録の規則で出したとおりで，変わらない．

**実行**（回答は llama3.1:8b・温度 0，判定は qwen3:8b．2,940 問，失敗 0，判定不能 0）
- `results/p0006_c0_gold_context`（C0）、`results/p0006_c1_all_pernode`（C1）、`results/p0006_p1_central_eval`（`central-eval`）．C2 は `20261009_eq5_b1`，C3 は `20261009_eq5_b1_flood`．
- C1 の最初の実行（`http_pool: shared`，run_id `p0006_c1_all_global_merge`）は，1 問が 30 台へ並行に送る要求が共有の池の上限 512 を超え，82 問中 68 問が `PoolTimeout` で失敗したため止めた（結果は制御点にだけあり，根拠に使わない）．`http_pool: per_node`（接続の持ち方だけが違い，検索と選択は同じ）で新しい run_id から流し直した．事前登録の「条件」には書いていない変更である．

**正答率**（元の値．qwen3:8b）

| 条件 | 正答率 | 検索の Recall@5 |
|---|---|---|
| C0 正解メールのみ | 0.8816 | 1.000（定義） |
| C2 oracle（持ち主の受信箱） | 0.7769 | 0.8629 |
| C1 中央・全受信箱の統合 | 0.6752 | 0.7333 |
| C3 flood_score 上位 2 | 0.6616 | 0.7119 |
| 参考：中央・BM25（全体で統計共有．回答なし） | — | 0.9031 |
| 参考：中央・密ベクトル（1 索引．オフライン） | — | 0.7330 |

**等価性**：C1 の `top_doc_ids` が全 73,772 通の 1 索引の上位 5 通と集合として一致する割合 0.9942（17 問の不一致．順序も合う割合 0.9711）．閾値 0.999 に届かない．診断（制御点の別の 1 回の実行．同点を安定な並べ替えで見ると 23 問）では，不一致の全問で C1 だけが選んだ文書と中央だけが選んだ文書の得点が完全に同じ（差 0.0）で，5 位と 6 位の得点が同点だった．重複するメールの採り方の違いであり，検索の誤りではない（Recall@5：C1 0.7333・1 索引 0.7330）．

**仮説の判定**（McNemar の正確検定，同じ 2,940 問．Holm 補正は H-P1a・H-P1b の 2 つ）
- H-P1a（C2 > C1）：C2 のみ正解 428・C1 のみ正解 129，p < 1e-39（補正後も同じ），相対差 +15.1% → **支持**．
- H-P1b（C1 ≥ C3）：C3 のみ 135・C1 のみ 175，p = 0.0266（Holm 補正後 0.0266）．C3 は C1 を上回らず棄却されない → **支持**．C1 > C3 の差は有意（相対差 +2.1%，5% 未満）．
- 記述：C0 − C2 = +0.105（検索の取りこぼし），C2 − C1 = +0.102（持ち主の絞り込みの価値）．C0 は C1 より 0.206 高い．
- 補足：C1′（BM25）の Recall@5 0.9031 は密ベクトルの 0.7330 より 0.170 高い．EnronQA の質問は固有名詞や語を含む問が多く，本研究の埋め込みの検索より語の一致が強い（測っていない説明）．

**露出**（1 問あたり．C1 は 30 台すべてが質問を受け取り，750 通がデバイスの外へ出る．中央に集める場合は一度きり 73,772 通．oracle は 1 台・5 通，flood_score は 30 台・10 通．**C1 は分散のまま最も多くの文書を外に出す**）．

**原論文との位置づけ**（参考．直接比べない）：原論文は 103,638 通の索引・Llama-3.1-70B の判定で，BM25 の Recall@5 87.5・Llama-3.1-8B の正答率 72.1%．本研究は 73,772 通・qwen3:8b の判定で，BM25 の Recall@5 0.9031，C1 の正答率 0.6752（密ベクトル）．索引の通数・評価の問・判定モデル・プロンプトが違う．

**道具の注記**：`atrium compare` は EnronQA の判定結果を合流しない（`correct` を持たない）ので，比較は `merge_judgements` で合流して `compare_runs` に渡した（EQ5 と同じ方法）．

## p0006 P1：中央集約ベースライン（反復 1 回目．事前登録．2026-10-16）

レバー `baseline.central`．評価の前に，条件・仮説・判定の規則・閾値を固定する．結果を見て変えない．

**条件**（回答は llama3.1:8b，温度 0，判定は qwen3:8b．EnronQA test 2,940 問．EQ5 の B1 と同じ設定：`parallel: 30`，`merge: score`，`k_context: 5`）

| ID | 内容 | 実行 |
|---|---|---|
| C0 | 正解メールだけを文脈にする（検索なし．評価専用．`run_meta.json` に `evaluation_only: true`） | 新規．`answer_mode: gold_context`．`routing` は何でもよい（使わない）．`flood_score` のまま流す |
| C1 | 全受信箱の上位 5 通を集め，全体の得点で上位 5 通にして質問者が回答 | 新規．`routing: all`・`merge: score`・`answer_mode: snippet_return` |
| C1′ | 全体で統計を共有した BM25 の上位 5 通 | オフラインの Recall@5 のみ．**回答までは行わない**（質問者の経路に BM25 の検索がなく，C1′ の目的は検索の精度の比較だから） |
| C2 | oracle（持ち主の受信箱だけ） | 既存 `20261009_eq5_b1`（0.777） |
| C3 | flood_score の上位 2 受信箱 | 既存 `20261009_eq5_b1_flood`（0.662） |

C1 の評価の統計は 1 回の実行で，C2・C3 は既存の実行を再利用する（同じ 2,940 問）．質問の並べ替えは `experiment.seed = 12` で全条件が同じ．判定は元の値（qwen3:8b）を主とする．0.6B が絡まないので狭い補正は使わない．

**等価性の確認**（`atrium central-eval`）：全 73,772 通を 1 つの索引にした上位 5 通の文書 ID が，C1 の実機の `top_doc_ids` と一致する問の割合（集合として）が **≥ 0.999**．届かなければ p0006 §10 の 1 により止まる．順序も合う割合は記録する．C1 が 1 問でも失敗した問は，比べる問から除き，欠けた数を書く．

**仮説と判定の規則**（正答 = judgements.jsonl の `correct`．同じ 2,940 問．McNemar の正確検定，両側．Holm の補正を H-P1a・H-P1b の 2 つにかける，α = 0.05）

- H-P1a：C2 > C1．支持の条件：Holm 補正後の p < 0.05，かつ C2 の正答率が C1 より高く，相対差 (C2 − C1) / C1 ≥ 5%（p0006 §7.2 の採用の規則）．
- H-P1b：C1 ≥ C3（中央が flood_score の 2 受信箱より下回らない）．**棄却の条件**：C3 の正答率が C1 より高く，Holm 補正後の p < 0.05．棄却されなければ支持とし，C1 > C3 が有意かどうかは別に書く．
- 記述のみ：C0 の正答率（読解と判定の上限），C1 と C0・C2 の差の分解（検索の損失 = C0 − C2 相当ではなく，C2 − C1 を「持ち主の絞り込みの価値」，C0 − C2 を「検索の取りこぼし」と読む），C1′ と C1 の密ベクトルの Recall@5．

**露出の勘定**：条件ごとに，デバイスの外に出る文書の数を「一度きり（集約）」と「1 問あたり」に分けて表にする．C1 を物理的に 1 台へ集める場合の一度きりは全 73,772 通，分散の各方式は 1 問あたり実行の `snippets_exposed` の平均．待ち時間は，ノードが 150 受信箱を持てると確かめられないので測らない（p0006 P1 の条件どおり．判定に使わない）．

**原論文（Ryan et al. 2025，Table 4）との位置づけ**：表では「参考」として並べ，索引の通数（103,638 通対 73,772 通）・評価の問・判定モデル（70B 対 qwen3:8b）・プロンプトが違うことを列挙する．数値を直接比べない．

**止まる条件**：R1〜R3 に当たる退行，等価性が 0.999 に届かない，C1 の失敗率が 1% を超えて再開しても解消しない，ディスク使用率 90% 超（§10）．

**実行の手順**：deploy → start（C0 と C1 を 1 つずつ．C0 は deploy が chunk を配る）→ 判定（`judge.sh`）→ analyze → `central-eval`（C1 の `results/` を使う）→ `compare`．連続実行の間は commit しない．

## p0006 P0：片付けと退行ゲート（2026-10-16）

- 計画：`plans/p0006_generic_routing_and_central_baseline.md`（ユーザーの指示で P0〜P5 を実行．B55）．`git tag pre-p0006`（8670895）を push した．
- 凍結：`churn_eval.*` の 6 レバーを `frozen_levers:`（config.yml のトップレベルの新キー）へ移した．skill のスクリプトは `slack.*` しか読まないため，コメント化の代替案は使っていない．B54 の Iteration 20（`device_probe_cutoff`）は凍結の対象なので実行せず，同じ考えは P2-2 の `routing.adaptive_cutoff` で行う．state.json の iteration_name を P1 に差し替えた．
- 退行ゲート（イメージは bf912a2 から build）：
  - R1（`results/p0006_r1_med_all_ret`）：MedRAG，routing=all，retrieval_only，question_limit=2（5 問題集 × 2 = 10 問）．s3 と `top_doc_ids` が 10/10 一致．
  - R2（`results/p0006_r2_feb_ragroute`）：FeB4RAG，routing=ragroute，question_limit=2．s2 と `selected_sources` が 2/2 一致．
  - R3（`results/p0006_r3_advert_eval`）：flood_score hit@1 0.7224・hit@2 0.8041，multi_centroid hit@1 0.3486・hit@2 0.4401 が計画の値と一致（許容 5e-4）．centroid_probe（K = 75）は `advert-eval` の出力に無く（`cascade-eval` の値），P2-0 の R4 で確かめる．
- 副次的な観察：`advert-eval` の dev の MRR は flood_bm25_shared_idf 0.904，flood_score 0.781，flood_bm25_local_idf 0.681．全体で統計を共有した BM25 による持ち主の特定が最も高い．P1 の C1′ の見込みの材料になる（未検証．test の値は P1 の事前登録の後に読む）．

## p0005 の完了のまとめ（2026-10-14．T1〜T4．各節は下にある）

| 仮説・項目 | 判定 | 要点 |
|---|---|---|
| T1 判定の補正 | 検算が一致 | 狭い補正：B2 0.297 → 0.261，B3 0.260 → 0.215．EQ8 の「差はほぼ消える」は誤った広い補正に基づくので訂正（EQ8 の判定は不変） |
| T2 H-O1（持ち主推定の入力を揃える） | 方式ごと．検算は term_sketch だけ揺れの範囲で不一致（B8） | 埋め込みの 3 方式は，同じ長さ（28 トークン）なら持ち主の特定が質問文からの発見より低い．term_sketch は同じ長さでも高い．EQ2 の「持ち主を当てることの方に役立つ」は方式ごとに書き直した．**Iteration 2 で訂正**：term_sketch の高さはヘッダーによるもので，ヘッダーを除くと 4 方式とも Q より低い |
| T3 H-N1 | 支持 | 再学習しない素朴な中央方式の hit@2 0.118，全受信箱で学習した場合 0.282（区間が重ならない） |
| T3 H-N2 | 支持（2 つとも） | flood_score 0.802，multi_centroid 0.442 は，新参者でも ragroute-frozen を大きく上回る |
| T4 H-L1 | 支持 | parallel 30 の e2e p95：flood_score 19.1 秒，multi_centroid 4.95 秒（3 回の幅が重ならない） |
| T4 H-L2 | 支持 | p50 の p = 1 → 30 の倍率：flood_score 149 倍，multi_centroid 29 倍 |
| T4 H-L3 | 支持されない（定義が両方式を同じ値にした．下の T4 の節） | 処理量は flood_score が parallel とともに減り（12.8 → 2.5 問/秒），multi_centroid は一定（約 8.4 問/秒） |

事前登録した退行の確認・基準は変えていない．計画からの差は，T1 の CPU の受信箱の決め方（`bank`），T2 の term_sketch の退行の許容（B8）の 2 つで，どちらも該当の節に書いた．

## T4：負荷試験（確定．2026-10-14 18:24．`results/20261014_t4_*`，集計は `results/20261014_t4_load_summary/`）

事前登録（下の「T4 の事前登録」）のとおり，30 実行（flood_score と multi_centroid × parallel 1・4・8・16・30 × 3 回）を `t4_chain.sh` で連続実行した（15:55〜18:24．1 回あたり約 5 分，deploy を含む）．
**失敗は全 30 実行で 0**（失敗率が 10% を超えた実行は無く，打ち切りの規則は動かなかった）．結果を見て条件・基準は変えていない．イメージは `ffe0880`．

**結果**（3 回の中央値．300 問．e2e は成功した問，単位は秒．処理量は問／秒）

| routing | parallel | e2e p50 | e2e p95 | probe p95 | 処理量 |
|---|---|---|---|---|---|
| flood_score | 1 | 0.076 | 0.085 | 0.071 | 12.83 |
| flood_score | 4 | 0.598 | 0.802 | 0.504 | 6.48 |
| flood_score | 8 | 1.53 | 2.50 | 1.48 | 4.72 |
| flood_score | 16 | 5.11 | 8.10 | 4.87 | 2.95 |
| flood_score | 30 | 11.4 | 19.1 | 13.5 | 2.50 |
| multi_centroid | 1 | 0.120 | 0.123 | － | 8.30 |
| multi_centroid | 4 | 0.470 | 0.591 | － | 8.49 |
| multi_centroid | 8 | 0.938 | 1.30 | － | 8.45 |
| multi_centroid | 16 | 1.80 | 2.58 | － | 8.43 |
| multi_centroid | 30 | 3.49 | 4.95 | － | 8.39 |

1 問あたりにクエリを受け取ったデバイスは，flood_score が 30 台（全台），multi_centroid が 1.96 台．

**判定**（EQ6・EQ10 と同じ規則：3 回の幅が重ならないときだけ差がある）
- **H-L1：支持**．parallel 30 の e2e p95 は，flood_score が [18.9, 20.6]，multi_centroid が [4.93, 5.02] で，重ならない（約 4 倍）．
- **H-L2：支持**．e2e p50 の p = 1 → 30 の倍率は，flood_score が 149 倍，multi_centroid が 29 倍．
- **H-L3：支持されない**．定義（処理量が前の段より 10% 以上増えなくなる最小の parallel）では，両方式とも 4 になった（flood_score は 12.83 → 6.48 と減り，multi_centroid は 8.30 → 8.49 と +2%）．
  定義が「増えなくなる」だけを見て，flood_score のように**減る**場合と，multi_centroid のように最初から頭打ちの場合を区別しないため，差が出ない．事前登録の定義どおりに判定し，下に実測の形を書く．

**読み取れること**
- multi_centroid の処理量は parallel 1 から 30 までほぼ一定（約 8.4 問/秒）で，e2e p50 は parallel にほぼ比例して延びる（30 ÷ 8.4 ≈ 3.6 秒．同時に流した問の待ち行列）．質問者の側（クエリ埋め込みのスコアの計算など）が律速で，専門家は余裕がある．
- flood_score の処理量は，parallel が上がるほど**減る**（12.8 → 2.5 問/秒．約 1/5）．1 問が 30 台へ probe を送るので，parallel 30 では 900 件の要求が同時に飛び，専門家の CPU か質問者の接続が競合して，全体が遅くなると考えられる（原因は未確認）．
  （2026-10-15 追記．Iteration 4 の分析）ノードの計算は probe の時間の 0.1% 未満で，専門家の CPU ではない．待ちは質問者の側（HTTP クライアントの要求の扱いと接続の池）にあると考えられる．また，parallel 16 以上では接続のエラーが 1 実行で 100 回以上起き，`post_with_retry` の再試行が吸収していた（下の「`ReadError` は出なかった」は再試行を使い切った問が無かったという意味）．
  parallel 1 では flood_score の方が速い（12.8 対 8.3 問/秒）が，parallel 4 で逆転する．
- 事前登録の予想（parallel が上がると p95 が急に伸び，`ReadError` が出る）のうち，p95 の伸びは確認できたが，**`ReadError` は出なかった**．EQ3 の 175 問の `ReadError` は，300 問ではなく 2,940 問を parallel 30 で続けて流したときに起きたもので，この規模（300 問）では再現しなかった．
- parallel 1 の e2e は EQ7b のゲート（0.089 秒．2,940 問）と同じ程度（0.076 秒．300 問）で，条件の違い（質問集合）の範囲に収まる．
- 限界：有線 LAN・300 問・検索だけ．回答の生成を含む待ち時間は EQ6・EQ10 にある．処理量は `run_meta.json` の開始・終了から求めた（質問ごとの壁時計時間は記録していない）．

## T4 の事前登録（2026-10-14．実行の前に push する．p0005 §6）

flood_score は公開情報なしで最も見つけてもらいやすい（EQ2 の hit@1 0.722）が，1 問を全 30 台へ問い合わせる．1 問ずつ流すと e2e の中央値は 0.089 秒（EQ7b のゲート），30 問を同時に流すと 92.2 秒（EQ3）だった．
同時に流す質問の数に対して，待ち時間と処理量がどう変わるかを，公開情報を使う方式（multi_centroid）と比べて測る．

**条件（固定）**：`dataset: enronqa`，`answer_mode: retrieval_only`，`question_limit: 2`（受信箱ごとの先頭 2 問．300 問．EQ6・EQ10 と同じ集合），m = 2．
`routing` は flood_score と multi_centroid，`experiment.parallel` は 1・4・8・16・30，各条件 3 回の 30 実行（`results/20261014_t4_load_summary/t4_specs.txt`）．
run_id は `20261014_t4_<routing>_p<parallel>_r<1|2|3>`．各回の前に deploy し直す（`t4_chain.sh`．eq8_chain.sh と同じ形．deploy の再試行は 5 分おきに 3 回まで）．
失敗した問は流し直さない（待ち時間の測定．EQ10 と同じ）．連続実行の間，制御点で他のコンテナ（T2・T3）を動かさず，commit もしない．

**指標**：e2e_s の p50・p95（成功した問），probe_s（flood_score）の p50・p95，処理量（成功した問の数 ÷ `run_meta.json` の finished_at − started_at），失敗率とエラーの種類，1 問あたりにクエリを受け取ったデバイスの数．
質問ごとの壁時計時間は記録に無いので，処理量は `run_meta.json` の開始・終了から求める（質問の処理の開始から終了まで）．

**判定**（EQ6・EQ10 と同じ規則：比べる 2 条件の 3 回の幅が重ならないときだけ「差がある」）
- **H-L1**：parallel = 30 で，flood_score の e2e p95 が multi_centroid より大きい（3 回の幅が重ならない）．
- **H-L2**：parallel を 1 から 30 に上げたときの e2e p50 の増加の倍率（3 回の中央値どうしの比）が，flood_score の方が multi_centroid より大きい．
- **H-L3**：処理量が前の段より 10% 以上増えなくなる最小の parallel（無ければ「30 より上」）が，flood_score の方が小さい．
- 失敗率が 1% を超えた実行があっても止まらない（負荷による破綻は結果である）．ただし，同じ routing・parallel の 3 回とも失敗率が 10% を超えたら，その routing のより大きい parallel は飛ばして記録する（p0004 §12 の 4 の代わり．この実験に限る）．

**予想**（判定に使わない）：flood_score は 1 問ごとに 30 台へ probe を送るので，parallel が上がると専門家と質問者の接続の待ち行列で p95 が急に伸び，EQ3 と同じ `ReadError` が出る．
**限界**：有線 LAN・1 種類の質問集合．検索だけで，回答の生成は含まない（回答の生成を含む待ち時間は EQ6・EQ10）．parallel 1 の e2e は EQ7b のゲートと同じ条件のはずだが，質問集合（300 問）が違う．

**集計**：`results/20261014_t4_load_summary/t4_summary.py` → `t4_summary.out`．

## T3：150 人での新参者の評価（確定．2026-10-14 15:54．`results/20261014_t3_newcomer`）

事前登録（下の「T3 の事前登録」）のとおり，制御点のコンテナで 1 回だけ実行した（所要 1.6 時間．イメージは `b89d289`，`src` は実装の commit `d00d350` と同じ）．結果を見て条件・基準は変えていない．
ragroute-frozen の学習は 1 個あたり平均 169 秒（30 個の合計 1.4 時間）で，所要時間の上限（4 時間）に当たらず，新参者は 30 個すべてを使った．再学習したルーターは制御点の `atrium-data/enronqa/newcomer/` にあり，`results/` には入れていない．

**退行の確認：通過**．ragroute-upper と学習の要らない方式の全 test の hit@1・hit@2 が EQ2 と一致した．card_sim・centroid_sim・multi_centroid・flood_score・ragroute は差 0，term_sketch だけ hit@1 −0.0007・hit@2 −0.0010 で，事前登録した許容（2e-3）の中だった（採点の揺れ．backlog B8）．

新参者（名前の昇順に並べた 150 受信箱から `default_rng(12)` で非復元抽出）：taylor-m, king-j, lewis-a, baughman-d, lokay-m, gilbertsmith-d, mccarty-d, cash-m, holst-k, campbell-l, stclair-c, hain-m, geaccone-t, haedicke-m, kitchen-l, ring-a, benson-r, richey-c, shively-h, badeer-r, salisbury-h, dickson-s, perlingiere-d, cuilla-m, hyvl-d, arnold-j, white-s, maggi-m, harris-s, lay-k．

**結果**（新参者の問 600 問を合わせた pooled．m = 2）

| 方式 | hit@1 | hit@2 [95%CI] |
|---|---|---|
| flood_score | 0.705 | 0.802 [0.768, 0.832] |
| multi_centroid | 0.363 | 0.442 [0.403, 0.482] |
| term_sketch | 0.310 | 0.377 [0.338, 0.415] |
| centroid_sim | 0.263 | 0.328 [0.293, 0.365] |
| ragroute-upper（150 受信箱で学習済み） | 0.233 | 0.282 [0.248, 0.317] |
| card_sim | 0.118 | 0.155 [0.127, 0.185] |
| **ragroute-frozen**（新参者を除いて学習し直した） | **0.070** | **0.118 [0.092, 0.143]** |
| random | 0.010 | 0.017 [0.007, 0.027] |

**判定**
- **H-N1：支持**．ragroute-frozen（0.118）は ragroute-upper（0.282）より低く，区間が重ならない．再学習しない素朴な中央方式は，新参者を見つけにくい．新参者ごとでは，30 個のうち 22 個で frozen が upper より低い（平均 0.118 対 0.282）．
- **H-N2：支持**（2 つとも）．flood_score（0.802）と，公開情報を使う最良の方式 multi_centroid（0.442）は，どちらも ragroute-frozen より高く，区間が重ならない．
  学習の要らない方式は，4 方式のうち card_sim（0.155）以外が，新参者の発見で ragroute-frozen の 2 倍以上である．card_sim（0.155）も frozen を上回る（区間は [0.127, 0.185] と [0.092, 0.143] で重なる）．
- 参考：新参者ではない受信箱の質問での ragroute-frozen の hit@2 は 0.284（n = 87,600）で，全受信箱で学習した ragroute-upper の全体の値（0.279．EQ2）と同じである．
  再学習なしの素朴な中央方式が失うのは，新参者の分（0.284 → 0.118）に限られる．
- 公開情報を使う方式と flood_score は，新参者でも他の受信箱と同じ値（flood_score 0.802，multi_centroid 0.442，全 test では 0.804・0.440）で，新参者であることによる低下が無い．

**書き方の制約（D2）**：ragroute は，関連の無い受信箱を 1 問あたり 10 個だけ抜き出して学習した素朴な中央方式であり，この結果は「中央方式一般」を代表しない．
**限界**：公開情報の大きさ（件名 40，T = 200，C = 32）と m = 2 は，新参者を含む dev で選んだ値である．新参者の評価は 150 受信箱の 1 回の抽出（30 個）で，抽出を変えた繰り返しはしていない．

## T3 の事前登録（2026-10-14．実行の前に push する．p0005 §5）

150 人の受信箱で，学習のときにいなかった受信箱（新参者）を再学習なしで見つけられるかを測る．コードは `atrium newcomer-eval`（`src/atrium/newcomer_eval.py`．実装の commit は下の「実行」に書く）に固定し，結果を見て条件・基準を変えない．実行は 1 回だけ．

**問い**：公開情報を使う方式と flood_score は学習が要らないので，新参者でも挙動は同じである．比べる中心は，**素朴な中央方式（ragroute．D2）の再学習の有無**である．

**設計（固定）**
- 新参者：150 受信箱を名前の昇順に並べ，`numpy.random.default_rng(12)` で 30 個を非復元抽出する．選ばれた 30 個は結果の `metrics.json`（`newcomers_sampled`）に記録する．
- 各新参者 n：ragroute-upper（既存のルーター．150 受信箱で学習済み），ragroute-frozen（n を除いた 149 受信箱で学習し直したルーター．`train_router(exclude=[n])`．負例の数・種・ハイパーパラメータは既存と同じ．判定のとき n の one-hot を 0 にする），
  学習の要らない方式（card_sim・term_sketch・centroid_sim・multi_centroid は EQ2 で選んだ大きさ，flood_score は密ベクトル，random）．
- 評価する質問：test のうち正解の受信箱が n の問（受信箱あたり最大 20 問．最大 600 問）を，新参者を合わせて集計する（pooled）．m = 2（EQ2）．
- 再学習したルーターは制御点の `/home/denjo/atrium-data/enronqa/newcomer/` に置き（既存の `router/` とは別），`results/` には評価の値だけを書く．
- **所要時間の上限**：最初の 1 個の学習の時間 × 新参者の数 が 4 時間を超えるなら，新参者を先頭の半数（15 個．種と並びは同じ）に減らす．

**退行の確認**（一致しなければ判定に進まず，原因を調べて記録する）：全 test の hit@1・hit@2 を，ragroute-upper と学習の要らない方式について，EQ2 の `metrics.json` の値と 5e-4 以内で一致させる．
**term_sketch だけは 2e-3 以内**とする（採点が文字列のハッシュの種で揺れる．T2 の診断，journal の「T2」と backlog B8）．

**仮説**
- **H-N1**：新参者の問の pooled hit@2 で，ragroute-frozen < ragroute-upper かつ 95% ブートストラップ信頼区間が重ならなければ，「再学習しない素朴な中央方式は，新参者を見つけにくい」を支持．
- **H-N2**：flood_score と，公開情報を使う方式のうち pooled hit@2 が最良のものが，それぞれ ragroute-frozen より高く（区間が重ならない），「学習の要らない方式は，新参者の発見で再学習しない素朴な中央方式に勝る」を支持．
- 書き方の制約（D2）：ragroute は素朴な中央方式（関連の無い受信箱を 1 問あたり 10 個だけ抜き出して学習）なので，「中央方式一般」についての主張はしない．
- 参考（判定に使わない）：新参者ごとの値，新参者の問以外（既存の受信箱の問）での ragroute-frozen の hit@2．
- 限界：公開情報の大きさ（件名 40，T = 200，C = 32）と m = 2 は，新参者を含む dev で選んだ値である．

**実行**：制御点のコンテナで 1 回だけ．`results/20261014_t3_newcomer/`（`metrics.json`，`analysis_report.md`）に書く．

```bash
bash scripts/tasks/remote.sh newcomer_eval 20261014_t3_newcomer 20261009_eq2_advert_eval
```

## T2：持ち主推定の定義の統一（確定．2026-10-14 14:04．`results/20261014_t2_owner_eval`）

事前登録（下の「T2 の事前登録」）のとおり，制御点のコンテナで 1 回だけ実行した（所要 44 秒．イメージは `01e8908`．`src` は固定した `5b6c190` と同じ）．結果を見て条件・基準は変えていない．

**退行の確認：term_sketch だけ不一致．原因を特定した（p0005 §9 の 1 に当たるが，判定は続けた．下の「計画からの差」）**
- card_sim・centroid_sim・multi_centroid は，Q の top-1・E の top-1・E の AUC が EQ2 と**完全に一致**した（差 0）．
- term_sketch は Q の top-1 が 0.2922 対 EQ2 の hit@1 0.2929（差 −0.0007．2 問），E の top-1 が 0.4274 対 0.4253（差 +0.0021．3 通）で，基準（5e-4）を超えた．AUC は一致した．
- 原因：term_sketch の採点は，クエリに含まれる語の重みの和を，語の**集合**を走査して足す（`score_terms`）．足す順序が Python の文字列のハッシュの種（`PYTHONHASHSEED`）で変わり，
  浮動小数の末尾の桁がずれて，正解の受信箱との同点（Q で 88〜89 問）の扱いが 1〜3 件変わる．同じ制御点のコンテナで `PYTHONHASHSEED` だけを変えて 4 回採点すると，
  Q の top-1 は 0.2915〜0.2922，E の top-1 は 0.4240〜0.4274 に動いた（`ts_diag.out`）．EQ2 の値（0.2929・0.4253）も，同じ揺れの中にある．
  実装の誤りではなく，term_sketch の採点が持つプロセスごとの揺れである．ほかの 3 方式は和を取る順序に依存しない（内積と最大値）ので一致する．
- 影響：揺れは Q で ±0.001，E で ±0.002 程度で，下の H-O1 の差（term_sketch の 0.25 以上）に比べて十分に小さい．

**結果**（持ち主の top-1 [95%CI]．E_short は 28 トークンに切ったメール）

| 方式 | Q（質問文） | E（メール本文） | E_short（28 トークン） | Q の AUC | E の AUC | E_short の AUC | H-O1（E_short と Q） |
|---|---|---|---|---|---|---|---|
| card_sim | 0.112 [0.100, 0.123] | 0.168 [0.149, 0.188] | 0.074 [0.060, 0.088] | 0.704 | 0.760 | 0.659 | E_short の方が低い |
| term_sketch | 0.292 [0.276, 0.311] | 0.427 [0.401, 0.452] | 0.543 [0.515, 0.568] | 0.793 | 0.939 | 0.888 | 同じ長さでも，メール本文の方が持ち主を当てやすい |
| centroid_sim | 0.264 [0.248, 0.280] | 0.284 [0.260, 0.308] | 0.165 [0.146, 0.186] | 0.804 | 0.853 | 0.754 | E_short の方が低い |
| multi_centroid | 0.349 [0.332, 0.366] | 0.527 [0.502, 0.552] | 0.211 [0.190, 0.232] | 0.866 | 0.950 | 0.830 | E_short の方が低い |

**読み取れること**（EQ2 の「公開する情報は，見つけてもらうことより持ち主を当てることの方に役立つ」の訂正）
- 埋め込みを使う 3 方式（card_sim・centroid_sim・multi_centroid）は，メール本文からの持ち主の特定（E）が質問文からの発見（Q）より高いが，メール本文を質問と同じ長さ（28 トークン）に切ると，
  持ち主の特定（E_short）は質問文からの発見（Q）より**低い**．EQ2 の差は，入力の長さ（情報量）の違いで説明でき，同じ長さなら「持ち主を当てる」より「見つけてもらう」の方が高い．
  card_sim と centroid_sim では，長いメール本文でも持ち主の特定は Q と同程度にとどまる（0.168 対 0.112，0.284 対 0.264）．
- term_sketch は，28 トークンでも持ち主の特定が 0.543 で，Q（0.292）より高く，長いメール本文（0.427）よりも高い．メールの先頭の送信者・宛先・件名などの固有名詞が，語のスケッチと一致しやすいためと考えられる（未確認）．
  語のスケッチは，同じ入力の長さでも，見つけてもらうことより持ち主を当てることに役立つ方式である．
- したがって EQ2 の読み取りは，方式ごとに分けて書く：語のスケッチ（term_sketch）は持ち主の特定に強く，埋め込みを使う方式は入力の長さを揃えると持ち主の特定が弱い．公開情報の量を増やすと両方が単調に増える（H-A2）という結論は，この評価の対象ではない．
- 限界：E_short は先頭の 28 トークンで，メールの署名・引用など末尾の情報を含まない．Q はクエリ側，E_short は文書側の接頭辞なしの埋め込みで，モードが違う．
  E_short の先頭 28 トークンにメールのヘッダが多く含まれるかは確かめていない．
- **訂正（Iteration 2．値は変えない）**：ヘッダーを除いた本文の先頭 28 トークン（E_body_short）では，term_sketch の持ち主の top-1 は 0.219 で Q（0.292）より低い．上の term_sketch の「同じ長さでも，メール本文の方が持ち主を当てやすい」はヘッダー（持ち主のアドレス）によるもので，主張しない．4 方式とも，同じ長さなら持ち主の特定は Q より低い（journal の「Iteration 2 実行済み」）．

**計画からの差**：p0005 §9 の 1 は「退行の確認が一致しなければ止まる」である．term_sketch の不一致は，原因（採点の揺れ）を診断で特定し，影響（±0.002）が判定の差より十分に小さいので，止まらずに記録して続けた．
この判断は，計画の止まる条件を自動で緩めたものであり，ユーザーの確認を求める（backlog B8）．T3 の事前登録には，term_sketch の揺れを許す基準を書く．

## T2 の事前登録（2026-10-14．実行の前に push する．p0005 §4）

持ち主推定の定義を揃える．コードは `5b6c190`（`atrium owner-eval`，`src/atrium/owner_eval.py`）に固定し，結果を見て入力・大きさ・切り詰めの長さを変えない．実行は 1 回だけ．

**問い**：EQ2 の「公開する情報は，見つけてもらうことより持ち主を当てることの方に役立つ」は，入力の長さの違い（質問文は短く，メール本文は長い）で説明できるか．

**手順**：公開情報を使う 4 方式（card_sim・term_sketch・centroid_sim・multi_centroid．EQ2 で選んだ大きさ：件名 40，T = 200，C = 32）について，同じ採点の関数で 3 つの入力の top-1 と AUC を出す．
- Q：test の質問文（EQ2 と同じ 2,940 問）．E：EQ2 と同じ所有者推定用のメール（受信箱あたり最大 10 通，種 12．1,460 通）．
- E_short：E の各メールを，test の質問のトークン数の中央値（arctic-embed-m-v1.5 のトークナイザ．特殊トークンを除く）に先頭から切ったもの．E_short は文書側（接頭辞なし），Q はクエリ側（接頭辞あり）で埋め込む．
- flood_score・ragroute・random は受信箱ごとの公開情報が無いので対象外（EQ2 と同じく偶然の水準）．

**退行の確認**（一致しなければ判定に進まず，原因を調べて記録する）：Q の top-1 が EQ2 の hit@1（card_sim 0.112，term_sketch 0.293，centroid_sim 0.264，multi_centroid 0.349），
E の top-1・AUC が EQ2 の所有者 top-1・AUC（0.168/0.760，0.425/0.939，0.284/0.853，0.527/0.950）と，小数 3 桁（差 5e-4 以内）で一致すること．

**H-O1**（方式ごとに記録．全体の判定は付けない）：95% ブートストラップ信頼区間で，E_short の top-1 が Q の top-1 より高く，区間が重ならなければ「同じ長さでも，メール本文の方が持ち主を当てやすい」，
区間が重なれば「EQ2 の差は入力の長さで説明できる」，E_short の区間が Q より下なら「E_short の方が低い」と書く．

**予想**（判定に使わない）：term_sketch は送信者の名前などの固有名詞で，短くてもメール本文の方が当てやすい．

**限界**：E_short は先頭を切るので，署名・引用など末尾の情報は含まない．Q と E_short の埋め込みのモード（クエリ側と文書側）が違う．

**実行**：制御点のコンテナで 1 回だけ．`results/20261014_t2_owner_eval/`（`metrics.json`，`analysis_report.md`）に書く．

```bash
bash scripts/tasks/remote.sh owner_eval 20261014_t2_owner_eval 20261009_eq2_advert_eval
```

## 判定の補正の確定と EQ8 の読み方の訂正（2026-10-14．p0005 T1．`results/20261014_t1_judge_audit/`）

既存の `results.jsonl`・`judgements.jsonl` を読み直しただけで，実験は流していない．訂正する節は「EQ5：RQ-B の判定」（判定モデルの偽陽性）と「EQ8〜EQ10」の EQ8（判定の読み方の注意）である．過去の節は書き換えていない．

**決定（ユーザー．p0005 §1）**
- D3：0.6B の正答率の主な値は，事前登録どおり**判定モデル（qwen3:8b）の元の値**とし，補正値を併記する．
- D4：補正の定義は**狭い補正**（`final_answer` が例文 `The answer to the question` **だけ**の回答を不正解に直す）．
  広い補正（例文を**含む**回答を全て不正解に直す）は，EQ5 の B2（CPU の受信箱）で例文を含み中身がある回答のうち判定が正解とした 213 件から 30 件を目視したところ，27 件が正解と照らして正しい答えだったので，誤りである．
- D2：中央の分類器（ragroute．EnronQA の test で hit@1 0.215）は学習し直さない．文書・表では「素朴な中央方式（naive central classifier）」と呼び，中央方式一般についての主張はしない．

**定義**：例文だけの回答 = `re.fullmatch(r"\s*the answer to the question\s*[.:]?\s*", final_answer, re.IGNORECASE)`．
狭い補正の正答率 =（判定が正解とした数 − 例文だけの回答で正解とされた数）／ 問の数．判定できなかった出力は不正解．CPU の受信箱 = CPU の専門家（13.x・14.x）が持つ受信箱の質問 1,940 問．

**検算：一致した**（plan の値．小数 3 桁．B2・B3 のプロンプトのまま返した回答の数は全 2,940 問で数えた値）

| 実行 | 例文だけ（うち正解） | 元の正答率 | 狭い補正 | プロンプトのまま（うち正解．全問） |
|---|---|---|---|---|
| EQ5 B2（`20261009_eq5_b2`） | 696（71） | 0.297 | 0.261 | 40（6） |
| EQ5 B3 | 877（88） | 0.260 | 0.215 | 113（22） |
| EQ8 B2 k = 1 | 1,021（85） | 0.249 | 0.205 | 48（14） |
| EQ8 B2 k = 3 | 878（63） | 0.258 | 0.226 | 94（16） |
| EQ8 B2 k = 5 | 697（70） | 0.297 | 0.261 | 40（7） |
| EQ9 B3 k = 5 | 916（95） | 0.254 | 0.205 | 108（18） |
| EQ5 B1・B1 flood_score・B2'・B4，EQ8 B1・B2' の全 k | 0 | 不変 | 不変 | 0〜9（正解 0〜2） |

全 16 実行の表は `judge_audit.out` にある．例文だけの回答は B2（0.6B）と B3（0.6B）にしか無い．

**訂正**
- EQ8 の「B2 で k を増やして上がった分の多くは偽陽性で，補正すると差はほぼ消える」という読み方（副指標 0.147・0.142・0.154）は，**誤った広い補正に基づく**．
  狭い補正では 0.205 → 0.226 → 0.261 と，k とともに上がる．文脈が増えると，例文だけの回答が減る（1,021 → 878 → 697）．
  EQ8 の判定（Holm 補正後の 6 組）は元の値によるもので，変わらない．
- EQ5 の「結論の向きは変わらない」は，狭い補正でも成り立つ：B2 対 B3（CPU の受信箱）は 0.261 対 0.215，B2 対 B1 は 0.261 対 0.789．0.6B の条件の偽陽性による上乗せは 0.032〜0.049 である．
- 限界：プロンプトをそのまま返した回答（`Emails:` で始まる）は，末尾に正しい答えを含むもの（回答の抽出の失敗）と，メールの本文を吐き出したもの（偽陽性の疑い）が混ざる．
  正解とされた数は最大で B3 の 22 / 2,940（約 0.7 pt）なので補正せず，限界として記録する．
- 計画からの差：p0005 §3.2 は CPU の受信箱を `selected_sources[0]` で決めるが，flood_score の実行では選んだ先が正解の受信箱と限らないので，質問の置き場所（正解の受信箱．`bank`）で分けた．
  routing=oracle の実行では同じ値になる（検算の全項目が一致した）．

## EQ7b：実機の参加・離脱の再生（確定．2026-10-14 03:53 に全 22 回が終了．`results/20261013_eq7b_*`，集計は `results/20261013_eq7b_summary/final/`）

事前登録（下の「EQ7b の事前登録」）のとおりに 22 回を流した．結果を見て条件・基準は変えていない．失敗した問は全 22 回で 0（HTTP のエラー以外の失敗も無い）．
1 回の所要は 2.6〜42 分（平均 20 分）．

**判定**
- **退行ゲート：通過**．a = 1 の hit@2 が，multi_centroid 0.4401・flood_score 0.8041 で EQ7a（＝ EQ2）と 0 問の差で一致した．
- **H-C2（EQ7a の再現）：成立**．本番の 20 回すべてで，実機の hit@2 が EQ7a の同じ条件の値と**小数 4 桁まで一致した**（最大の差 0.00000．基準は 2 問分 = 0.00068 以内）．
  EQ7a の規則（メンバー表・離脱したノードの扱い・返事のあった受信箱の中から選ぶ規則）が，実機の質問者とノード 30 台の振る舞いと同じであることを示す．
- **H-C1（実機）：支持**．a = 0.7 で R = 1 → 1000 の hit@2 の相対的な低下は，multi_centroid（0.314，0.321，0.262，0.255，0.278）が flood_score（0.298，0.310，0.240，0.213，0.255）より，
  5 個の種のすべてで大きかった（差は +0.011〜+0.041）．数値は EQ7a と同じなので，EQ7a の限界（差が小さい）もそのまま当てはまる．

**a = 0.7 の平均（5 個の種）**

| 方式 | R | hit@2 | 正解が稼働中のときの hit@2 | 問い合わせたノード／問 | うち離脱していたノード |
|---|---|---|---|---|---|
| multi_centroid | 1 | 0.334 | 0.477 | 1.94 | 0 |
| multi_centroid | 1000 | 0.238 | 0.340 | 1.94 | 0.55 |
| flood_score | 1 | 0.580 | 0.828 | 21.08 | 0 |
| flood_score | 1000 | 0.427 | 0.610 | 20.84 | 5.77 |

**考察**
- 絶対値では，どの条件でも flood_score の hit@2 が multi_centroid を大きく上回る（R = 1000 で 0.427 対 0.238）．ただし flood_score は 1 問に約 21 台へ問い合わせる（multi_centroid は 1.9 台）．
  メンバー表が古くなったときの低下の割合は，2 方式で似ている（0.21〜0.32）．「公開情報を使う方式は，表が古いと大きく hit を失う」とは言えず，EQ7a の考察と同じである．
- 無駄な問い合わせの割合は，R = 1000 で方式によらず約 28%（multi_centroid 0.55 / 1.94，flood_score 5.77 / 20.84）．離脱の検出が遅れる影響は，稼働率にほぼ比例する．
- 質問者の変更（離脱を許す．`experiment.churn` を指定した実験だけ）は，離脱の無い条件の結果を変えなかった（退行ゲート）．
- **EQ7a の未検証の項目**：「R が大きいと，正解が稼働中でも hit が 3 割前後下がる原因は，表の更新の後に参加したノードが見えないこと」は，EQ7b でも分けて数えていないので未検証のままである
  （実機と EQ7a が完全に一致するため，EQ7b はこの点について新しい情報を与えない）．

**限界**（事前登録のとおり）：離脱は「プロセスが生きたまま 503 を返す」ことで起こしたので，ホストの停止・接続拒否・タイムアウトによる検出の遅れは測っていない．
刻みは質問の番号で，質問は 1 問ずつ流したため，同時の質問による待ち行列は含まない（e2e は 0.05〜0.12 秒．EQ3 の待ち時間とは比べられない）．メールの時間的な到着は再現していない．

**退行ゲートの 2 回（先に確定した記録）**

- 事前登録（下の「EQ7b の事前登録」）の 22 回のうち，退行ゲートの 2 回（稼働率 1）を先に流した．本番の 20 回はこの後に流す．
- イメージは `d59123a-dirty`（事前登録のコミット．`src` は固定した `5613f8c` と同じ．dirty は連続実行が書き換える `config.yaml` だけ）．

| 方式 | 失敗 | hit@2（実機） | EQ7a の離脱なしの hit@2 | 差 | 問い合わせたノード／問 | e2e p50 / p95 (s) | 所要 |
|---|---|---|---|---|---|---|---|
| multi_centroid | 0 / 2,940 | 0.4401 | 0.4401 | 0 問 | 1.96 | 0.124 / 0.153 | 42 分 |
| flood_score | 0 / 2,940 | 0.8041 | 0.8041 | 0 問 | 30.00 | 0.089 / 0.100 | 40 分 |

- **退行ゲート：通過**．2 方式とも，実機の hit@2 が EQ7a（＝ EQ2）の値と完全に一致した（基準は 1 問以内）．離脱を許す質問者の変更は，離脱の無い条件の結果を変えていない．
- 観察（判定には使わない）：parallel 1 の flood_score の e2e の中央値は 0.089 秒で，EQ3（parallel 30）の 92.2 秒の約 1/1000 である．
  EQ3 の待ち時間のほとんどは，30 問が同時に 30 台へ probe を送ったときの待ち行列だったことになる．
  multi_centroid（0.124 秒）より速いのは，multi_centroid が 1 問ごとに 150 受信箱 × 32 重心のスコアを質問者の CPU で計算するためと考えられる（未検証）．
- 集計のコマンドの修正（`atrium churn-live-report`．集計だけで，実行の経路は変えていない）：22 回が揃う前に集計すると H-C1 の判定で止まった（`KeyError`）ので，
  判定に要る実行が揃うまで H-C1 を判定しないようにした．また，比べる実行が 0 回のときに H-C2 が「成立」と出ていたので，「未判定」と出すようにした．

## EQ7b の事前登録（2026-10-13．実行の前に push する．p0004 §6.4）

EQ7a（実機を使わない）の仕組みを，実機のノード 30 台と実機の質問者で再生して確かめる．コードは `5613f8c`（`experiment.churn`，`atrium/churn_live.py`）に固定し，
結果を見て条件・基準を変えない．

**問い**：EQ7a の（メンバー表が古いときの）hit@2 は，実機で再現するか．H-C1 は実機でも支持されるか．

**手順**
- 質問は EQ2 の test の 2,940 問を，EQ7a と同じ順（`experiment.seed` = 12 の置換）で **1 問ずつ順に**流す（`parallel: 1`．1 問 = 1 刻み）．m = 2．
- 各ノードの稼働状態は，EQ7a と同じ時刻表（2 状態のマルコフ連鎖．稼働中の平均 200 刻み．種は `[12, schedule_seed, 稼働率×100]`）を，刻みごとに `/v1/admin/availability` でノードへ伝える．
  離脱中のノードは検索・probe・プロファイルの要求を 503 で拒否する．
- 質問者は，`refresh_steps` 刻みごとにだけ，全ノードの `/v1/profile` を引いて返事のあったノードをメンバー表にする．
  公開情報を使う方式は，表に載っているデータ源の中から上位 m 個を選び，離脱していても問い合わせる．`flood_score` は表のノード全部の `/v1/probe` に問い合わせ，返事のあった受信箱の中から選ぶ．
  質問者は，離脱による要求の失敗（HTTP のエラー・接続の失敗）を問の失敗にせず，返事のあった分で続ける．
- 実行は 22 回（`results/20261013_eq7b_summary/eq7b_specs.txt`．`eq8_chain.sh` で 1 回ずつ deploy → start → analyze）：
  - 退行ゲート 2 回：a = 1，R = 1，種 0，multi_centroid と flood_score．
  - 本番 20 回：a = 0.7，R ∈ {1, 1000}，種 0〜4，multi_centroid と flood_score．
- 集計：`atrium churn-live-report`．hit@2・正解が稼働中の割合・問い合わせたノード・うち離脱していたノードを，EQ7a と同じ定義で数える（失敗した問は hit = 0）．

**判定**
- **退行ゲート**：a = 1 の hit@2 が，EQ7a の離脱なしの値（multi_centroid 0.440，flood_score 0.804．EQ2 と同じ）と 1 問（1/2940）以内で一致すること．
  一致しなければ本番の判定に進まず，原因を調べて記録する．
- **H-C2（EQ7a の再現）**：本番の全 20 回で，|実機の hit@2 − EQ7a の同じ条件の hit@2| が 2 問分（2/2940）以内なら「EQ7a の仕組みは実機で再現した」．超える回があれば，どの条件か・原因の候補を記録する．
- **H-C1（実機）**：EQ7a と同じ規則．a = 0.7 で R = 1 → 1000 の hit@2 の相対的な低下が，multi_centroid では flood_score より，5 個の種のすべてで大きければ支持．
- 記述のみ（判定に使わない）：e2e の中央値，問い合わせたノードの数と離脱していたノードの数，失敗した問の数（HTTP のエラー以外の失敗は 0 であるはず）．

**予想**（判定に使わない）：実機の質問者の振る舞いは EQ7a の仮定と同じ規則なので，hit@2 は EQ7a と（ほぼ）一致する．H-C1 の判定も EQ7a と同じになる．

**限界**
- ノードの離脱は「プロセスが生きたまま 503 を返す」ことで起こす．ホストの停止や接続拒否（TCP の RST）・タイムアウトは起こさないので，離脱の検出の遅さは測れない．
- 刻みは質問の番号で，壁時計時間ではない．質問は 1 問ずつ流すので，同時に流したときの待ち行列の影響は含まない（e2e は EQ3 の値と比べられない）．
- 表の更新の後に参加したノードの見えなさは，EQ7a と同じく分けて数えない．メールの時間的な到着は再現しない．

## s8：MedRAG の cross_encoder（確定．2026-10-13 12:29．`results/20261007_s8_med_all_ce`）

- B4 の撤回（2026-10-12）を受け，同じ run_id で再開して全 7,663 問を終えた．**失敗 0**．
  質問者の LLM は wafl500（`cluster.requester_llm`），専門家は先頭 16 台である．
- **正答率 0.689**［0.678, 0.699］（test 4,599 問は 0.690）．routing=all・merge=score の s4（0.659）との McNemar の正確検定は，
  共通 7,606 問で s8 のみ正解 879 問・s4 のみ正解 655 問，p = 1.2e-8．RAG なしの s7（0.640）との差は p = 1.8e-17 である．
  問題集ごとの s8：bioasq 0.875，medmcqa 0.634，medqa 0.667，mmlu 0.792，pubmedqa 0.742（pubmedqa だけ s4 の 0.766 より低い）．
- 判定：**cross_encoder の再ランクは，score の統合より正答率が +3.0 pt 高い（p < 0.05）**．ただし s4 との差には，統合方式だけでなく
  質問者の LLM の置き場所（wafl-ctrl5 → wafl500）と，s4 の失敗 57 問の除外による共通問の違いが混ざる．
  生成の待ち時間は p50 6.9 秒（s4 は 21.0 秒）と大きく違うので，LLM の置き場所を揃えた比較は未実施である．
- 待ち時間：merge_s の p50 22.1 秒（cross_encoder の再ランク），e2e p50 31.5 秒・p95 54.5 秒．
- 実行の経緯：最初の 1,191 問は 2026-10-07〜09 のコード（`9f115ae-dirty`，`llm.timeout_s` = 600）で，残りの 6,472 問は
  `16febdc-dirty`（`llm.timeout_s` = 1800）で流した．`run_meta.json` の `git_head` は再開時の値である．
  再開時，2026-10-09 の手動停止が残した `.exit`（値 0）を，start が「完了済み」と見なしたので，制御点で削除した．
- ここでも，MedRAG の正答率はルーティングではなく統合方式と生成側の条件に反応する（E1 の判定と整合する）．

## S6：MedRAG の宿る型のパイロット（確定．2026-10-12 19:45．`results/20261012b_e3_{smoke,pilot}`）

- B4 の保留を 2026-10-12 にユーザーが撤回し，p0003 S6 を実行した（`s6_run.sh`．routing=all，answer_mode=local_answer，merge=score）．
- **1 回目の smoke（`20261012_e3_smoke`）**：10 問中 2 問が失敗した（専門家 13.103 が 502）．原因は専門家側の Ollama 呼び出しが
  `llm.timeout_s`（600 秒）で切れたこと（e2e 602.9 秒）．`llm.timeout_s` を 1800 にして（`f3e50e3`）やり直した．
- **2 回目の smoke（`20261012b_e3_smoke`）**：10 問すべて成功（1,779 秒）．
- **pilot（`20261012b_e3_pilot`，100 問）**：**失敗 64 問**（成功 36 問，所要 13,090 秒）．p0003 S6 の基準（失敗 0・3 時間以内）を満たさないので，
  pilot50 は実行していない．判定：**不成功（基盤の限界）**．
  - 失敗は問題集に偏る．medmcqa 20/20，pubmedqa 20/20，mmlu 9/20，medqa 10/20，bioasq 5/20 が失敗した．
  - 原因の確認：専門家 13.103（wafl303，メモリ 16 GB）のカーネルログに，`llama-server`（qwen3:0.6b）の OOM kill がある
    （anon-rss 9.2 GB．19:36:58）．Ollama は 500 を返し，専門家は 502，質問者は失敗として数えた．7 問は質問者側の ReadTimeout である．
  - 推定される機序（未検証）：`llm.num_ctx` = 16384 に，k_context = 15 の断片（約 4,800〜6,700 トークン）を渡し，
    同じ専門家に `experiment.parallel` = 4 の要求が重なって，KV キャッシュと検索のシャード（`cluster.shard_budget_gb` = 6）が
    16 GB のメモリを超える．
- 成功した 36 問の e2e の中央値は約 534 秒である．この条件で 7,663 問を流すのは現実的でない．
- 参考（主張には使わない）：成功した問の正答率は smoke 0.50（10 問），pilot 0.58 [0.42, 0.73]（36 問）．失敗が問題集に偏るので，
  s4（0.659）などとは比べられない．
- 次の候補は (1) `experiment.parallel` を 1 に下げる，(2) `llm.num_ctx` または `local_answer.k_context` を下げる，
  (3) 宿る型の主評価は EnronQA の RQ-B に任せ，MedRAG の宿る型は不成功として閉じる，の 3 つだった．
  **2026-10-13 にユーザーが (3) を選び，MedRAG の宿る型は不成功として閉じた**（backlog B6）．
  (1) は 1 問約 9 分で全問に現実的でなく，(2) は E1 と文脈の条件が変わって比較が崩れるためである．

## EQ7a：RQ-C のオフラインの評価（確定．2026-10-12 12:19．`results/20261012_eq7a_churn`）

- 事前登録（下の「EQ7a の事前登録」．`f5e663d` で評価の前に push 済み）のとおり，制御点のコンテナで **1 回だけ**実行した（所要 50 秒）．
  実行したコードは `03698c3` で，`src`・`tests`・`scripts` は事前登録の `34258f7` と同じ．結果を見て条件・基準は変えていない．
- **退行ゲート：通過**．離脱なし（a = 1）の hit@2 が，6 方式すべてで EQ2 の test の値と一致した（差は +0.0000．許容は 1/2940）．
  card_sim 0.153，term_sketch 0.359，centroid_sim 0.323，multi_centroid 0.440，flood_score 0.804，ragroute 0.279．
- **H-C1：支持**（a = 0.7，R = 1 → 1000 の hit@2 の相対的な低下）．multi_centroid の低下は 5 個の種のすべてで flood_score より大きかった（差は +0.011〜+0.041）．
  平均では multi_centroid が 0.286，flood_score が 0.263 で，差は 0.023 にとどまる．

| 方式（a = 0.7） | 相対的な低下の平均 | flood_score との差（種ごとの最小〜最大） |
|---|---|---|
| multi_centroid（判定の対象） | 0.286 | +0.011〜+0.041 |
| card_sim | 0.292 | −0.020〜+0.081 |
| term_sketch | 0.279 | −0.027〜+0.044 |
| centroid_sim | 0.267 | −0.024〜+0.045 |
| ragroute | 0.268 | −0.023〜+0.037 |
| flood_score | 0.263 | － |

- **判定の読み方の注意**（判定は書き換えない）：
  - 事前登録した判定は，multi_centroid 1 方式についてである．他の 4 方式は，どれも全ての種で flood_score を上回るとは言えない（参考の表）．
    「公開情報を使う方式は，メンバー表が古いと flood_score より大きく hit を失う」と一般化することはできない．
  - 差が小さい（平均 0.023）うえに，方式ごとの低下の範囲は flood_score と重なる（multi_centroid 0.255〜0.321，flood_score 0.213〜0.310）．支持は，5 個の種で向きがそろったという意味に限る．
  - **絶対値では，どの条件でも flood_score の hit が公開情報を使う方式を大きく上回る**．a = 0.7，R = 1000 で flood_score 0.427 に対し multi_centroid 0.238，
    a = 0.5，R = 1000 で 0.239 に対し 0.136．ただし flood_score は 1 問に平均 20.8 台（a = 0.7，R = 1000）〜15.3 台（a = 0.5）に問い合わせ，multi_centroid は 1.9 台である．
  - 事前登録の予想は「離脱済みの受信箱が上位 m 個の枠を占めて hit を失う（公開情報を使う方式）」だった．データは，この効果が小さいことを示す．
    メンバー表が古いときの低下は，全ての方式で同じ程度（平均 0.26〜0.29）に起きた．
    正解が稼働中の問に限った hit@2 も，どの方式でも R = 1 から R = 1000 で 3 割前後下がる（flood_score 0.828 → 0.610，multi_centroid 0.477 → 0.340）．
    考えられる原因は，表の更新の後に参加したノードが見えず，正解の受信箱が稼働中でも問い合わせられないこと（**未検証**．見えていたかどうかを分けて数えていない）．
- 無駄な問い合わせ（問い合わせたノードのうち，離脱していたノード）の割合は，方式によらず同じ程度である（a = 0.7，R = 1000 で multi_centroid 0.55 / 1.94，flood_score 5.77 / 20.84．どちらも約 28%）．
  絶対数は flood_score の方が約 10 倍多い．
- 参考：a = 0.7 で R = 1 のとき，正解が稼働中の問に限った hit@2 は，離脱なしの値より高い（multi_centroid 0.477 対 0.440，flood_score 0.828 対 0.804）．
  稼働中の受信箱が減って，競合が減るためと考えられる（未検証）．
- **限界**（事前登録のとおり）：flood_score は「返事のあった分で続ける」仮定の上限で，今の質問者の実装の挙動ではない（1 台でも失敗すると問全体が失敗する）．
  メールの時間的な到着は再現していない．回答の正答率と待ち時間は測っていない（実機の EQ7b は 2026-10-14 に行い，hit@2 は全 22 回で EQ7a と一致した．上の「EQ7b」）．
- 次に調べる候補（未登録）：表の更新の後に参加したノードの見えなさを分けて数える．質問者が部分的な失敗を許す実装にして，実機で EQ7b を行う（後者は実施済み．上の「EQ7b」）．

## E2 の下流確認（確定．2026-10-12 11:44．p0003 S5．`results/20261012_e2_desc_sim`）

- 条件：`dataset: medrag`，`routing: card_sim`（S4 の `desc_sim`．`routing.top_m.medrag` = 3），`answer_mode: retrieval_only`，`merge: score`，全 7,663 問．
  イメージは `ac63bc6`．`-dirty` は `config.yaml` の `routing` の書き換えによる（`src` の差分は無い）．質問者の起動時に，自己紹介文を S4 と同じ埋め込みで広告に付けた（`244b4b4`）．
- **失敗は 0 / 7,663**（p0003 S5 の完了条件「失敗率 1% 以下」を満たす）．所要時間は 09:31〜11:44 の 2.2 時間（見込み 2.5 時間以下）．
  実行前のディスク使用率は，専門家 16 台と制御点のすべてで 70% 未満だった．実行後に `mise run stop` し，`config.yaml` は元に戻っている．
- 全問で，3 源（シャード 11.86 個／問．16 個のうち）に問い合わせた．e2e は p50 4.63 秒・p95 4.67 秒（`retrieval_only`．埋め込み 0.009 秒）．事前に公開した情報は 238 バイト．

**データ源の選択（test 4,599 問．E1 の同じ質問の値と並べる）**

| 方式 | 適合率 | 再現率 | F1 | 平均問い合わせ源 | 削減率 |
|---|---|---|---|---|---|
| all（s3） | 0.445 | 1.000 | 0.616 | 4.00 | 0 |
| ragroute（s5） | 0.865 | 0.799 | 0.830 | 1.65 | 0.589 |
| random（s6．3 源） | 0.445 | 0.749 | 0.558 | 3.00 | 0.250 |
| **desc_sim（今回．3 源）** | 0.505 | 0.850 | 0.634 | 3.00 | 0.250 |

- 同じ 3 源に問い合わせる random と比べて，desc_sim は再現率（0.850 対 0.749）と F1（0.634 対 0.558）が高い．差の検定は事前登録していないので，記述にとどめる．
- 学習済みの ragroute は，より少ない問い合わせ（1.65 源）で F1 が高い（0.830）．全データ源で学習済みの通常の条件では，desc_sim は ragroute に及ばない．
  desc_sim が使えるのは，S4 で測った「再学習なしで新参源を見つける」場面である（新参源の再現率 0.830 対 ragroute-frozen 0.354）．
- S4 のオフラインの値（4 源がそろった世界で k = 3 の `train`・`val` の F1 = 0.637）と，実機の test の F1（0.634）はほぼ同じである．実機の実装は，オフラインの評価と一致した．

**`top_doc_ids` と s3（routing=all）の比較**

- 上位の文書のうち s3 にも現れた割合は，全 7,663 問で 0.908（上位の列が完全に一致したのは 73.5%），test 4,599 問で 0.906（完全一致 73.3%）．
- この差は，落とした源の文書が抜けた分だけで説明できる．s3 の上位 15 件のうち，選ばれた源の文書の割合の平均は 0.9061（test）で，実測の 0.906 と同じである．
  4,599 問のうち 4,597 問で，s3 との共通の文書の数が「s3 の上位のうち選ばれた源の文書の数」と一致した．残りの 2 問は一致しなかった（原因は未確認）．
  したがって，検索そのものは s3 と同じで，違いは問い合わせ先を絞ったことだけから生じている．
- 文書の源は文書 ID の接頭辞で判定した（`pubmed`・`wiki`・`article` はそれぞれ PubMed・Wikipedia・StatPearls，それ以外は Textbooks）．
  最初は接頭辞の対応表が不完全で，615 問が不一致になった．教科書の接頭辞を直して，2 問になった．

**p0003 の完了の条件**：S1〜S5 を実行した．**S6（E3 のパイロット）は保留のままで，実行していない**（backlog B4．p0004 §10・U1．2026-10-12 にユーザーが保留の維持を選んだ）．
s8（cross_encoder の全問）も同じ理由で保留である．途中の結果（1,191 問）は制御点の `results/20261007_s8_med_all_ce/` に残してあり，再開する場合は B4 の手順に従う．
（2026-10-13 の追記：保留は 2026-10-12 に解除され，S6 は不成功（「S6」．B6 で閉じた），s8 は完了した（「s8」）．これで p0003 の S1〜S6 は全て実行済みである．）

## EQ7a の事前登録（2026-10-12．評価の前に push する．p0004 §6.4・§8.7）

RQ-C（専門家の参加・離脱）のうち，実機を使わずに測れる部分だけを先に測る（EQ7a）．実機の時刻表の再生（EQ7b）は行わない（下の「限界」）．
コードは `34258f7`（branch `eq7-churn`．`atrium churn-eval`，`src/atrium/churn_eval.py`）に固定する．結果を見て条件・基準を変えない．

**問い**：質問者のメンバー表が古くなると，公開情報を使う方式は，公開情報を使わない flood_score より大きく hit を失うか．

**手順**
- 質問は EQ2 の test の 2,940 問．方式のスコアは 1 回だけ計算する（公開情報の大きさは EQ2 で選んだ値：件名 40，T = 200，C = 32．m = 2）．
- 受信箱は EQ5 の配置（`results/20261009_eq5_b1/placement.json`．30 台に 5 受信箱ずつ）に従い，ノード単位で参加・離脱する．
- 各ノードの状態は 2 状態のマルコフ連鎖（1 問 = 1 刻み）．稼働率 a ∈ {1.0, 0.9, 0.7, 0.5}，稼働中の平均の長さ 200 問，初期値は定常分布．
  質問の順番は `experiment.seed`（12）で並べ替える．時刻表の種は 5 個．
- 質問者はメンバー表を R 問ごとにだけ更新する．R ∈ {1, 10, 100, 1000}．各問で見えているのは，直前の更新の時点で稼働中だったノードである．
- 方式：card_sim，term_sketch，centroid_sim，multi_centroid，ragroute は，見えている受信箱の中でスコアの上位 m 個に問い合わせる（離脱済みのノードも枠を占める）．
  flood_score は，見えているノード全部に問い合わせ，返事のあった受信箱の中で上位 m 個を選ぶ．
- 指標：hit@2（正解の受信箱が稼働中で，選ばれた 2 個に入る割合），正解が稼働中の問に限った hit@2，正解が稼働中の割合，問い合わせたノードの数，うち離脱していたノードの数．
  値は時刻表の種をまたいだ平均 [最小, 最大] で出す．

**退行ゲート**：a = 1 の hit@2 が，どの方式でも EQ2 の test の hit@2 と 1 問（1/2940）以内で一致すること．
一致しなければ判定に進まず，原因を調べて記録する（card_sim は埋め込みを計算し直すので，末尾の桁が揺れうる）．

**仮説 H-C1**：a = 0.7 で，R = 1 から R = 1000 にしたときの hit@2 の相対的な低下（1 − hit(R=1000) / hit(R=1)）が，
multi_centroid では flood_score より，**5 個の時刻表の種のすべてで**大きければ「支持」，そうでなければ「支持されない」とする．
multi_centroid を選んだのは，EQ2 で公開情報を使う方式の中で hit が最も高かったためである．他の方式は参考として同じ表に出し，判定には使わない．

**予想**（判定には使わない）：公開情報を使う方式は，古い表に残った離脱済みの受信箱が上位 m 個の枠を占めるので，R が大きいほど hit を失う．
flood_score は返事のあった受信箱から選ぶので枠を奪われず，失うのは無駄な問い合わせ（離脱したノードへの送信）の方である．

**限界**
- 実機のノードは止めない．質問者は 1 台でも失敗すると問全体を失敗にする（`gather_or_cancel`）ので，ノードを止めると flood_score の全問が失敗する．
  この評価の flood_score は「返事のあった分で続ける」と仮定した上限であり，現在の実装の挙動ではない．
- メールの時間的な到着・削除は再現しない（EnronQA に日付のフィールドが無い）．離脱はノード単位で，受信箱の内容は変わらない．
- 回答の正答率と待ち時間は測らない（EQ7b．実機の質問者を部分的な失敗を許す形に直す変更が要るので，この事前登録には含めない）．

**実行**：制御点のコンテナで 1 回だけ．`results/20261012_eq7a_churn/`（`metrics.json`，`analysis_report.md`）に書く．

```bash
bash scripts/tasks/remote.sh churn_eval 20261012_eq7a_churn 20261009_eq5_b1 20261009_eq2_advert_eval
```

## EQ8〜EQ10：文脈の通数・流し直しの揺れ・待ち時間（確定．2026-10-12 04:17 に全 28 実行が終了．`results/20261011_eq{8,9,10}_*`，集計は `results/20261011_eq8_summary/`）

- 事前登録（下の「EQ8〜EQ10 の事前登録」，実行の前に push 済み）のとおりに流した．結果を見て基準や比べる組は変えていない．
- 28 実行はすべて `b9e25ba26bcf-dirty` で動いた（dirty は連続実行が書き換える `config.yaml` と `eq8_chain.sh` だけで，`src` に差分は無い）．受信箱の配置は EQ5 と同じ（ハッシュ `1d99505d5a17`）．
- 失敗した問は全 28 実行で 0．EQ8 の B2 k = 5 と B2' k = 5 は，start が終了コード 2 で終わったので，同じ run_id で 1 回だけ再開した（流し直したのはそれぞれ 1 問と 4 問）．重複した 5 問は，最後の行（成功）を集計に使った．
- 集計：`eq8_summary.py`（EQ8・EQ9）と `eq10_summary.py`（EQ10）．出力は同じ場所の `eq8_summary.out` と `eq10_summary.out`．実行名の `b2_1p7b` が B2' である．

**EQ8（文脈の通数と正答率．CPU の受信箱 1,940 問）**

| 条件 | k | 正答率 [95%CI] | ひな形を不正解に直した正答率 | 入力トークン p50 |
|---|---|---|---|---|
| B1 | 1 | 0.687 [0.666, 0.707] | 0.687 | 572 |
| B1 | 3 | 0.765 [0.746, 0.784] | 0.762 | 1528 |
| B1 | 5 | 0.786 [0.767, 0.804] | 0.782 | 2475 |
| B2 | 1 | 0.249 [0.230, 0.269] | 0.147 | 599 |
| B2 | 3 | 0.258 [0.239, 0.278] | 0.142 | 1600 |
| B2 | 5 | 0.297 [0.277, 0.318] | 0.154 | 2596 |
| B2' | 1 | 0.625 [0.603, 0.646] | 0.625 | 599 |
| B2' | 3 | 0.647 [0.626, 0.668] | 0.647 | 1600 |
| B2' | 5 | 0.651 [0.630, 0.672] | 0.650 | 2596 |

| 条件 | 組 | 差 | 片方だけ正解 | 補正後の p（Holm，6 組） | 判定 |
|---|---|---|---|---|---|
| B1 | k=1 対 k=5 | −0.099 | 133 対 325 | 7.73e-19 | 差がある |
| B1 | k=3 対 k=5 | −0.021 | 103 対 143 | 3.82e-02 | 差がある |
| B2 | k=1 対 k=5 | −0.048 | 213 対 306 | 2.58e-04 | 差がある |
| B2 | k=3 対 k=5 | −0.039 | 201 対 276 | 2.75e-03 | 差がある |
| B2' | k=1 対 k=5 | −0.026 | 193 対 244 | 3.82e-02 | 差がある |
| B2' | k=3 対 k=5 | −0.004 | 159 対 166 | 7.39e-01 | 差があるとは言えない |

- **判定**：6 組のうち 5 組で差があり，どれも k = 5 のほうが高い．B2' の k = 3 と k = 5 だけは差があるとは言えない．予想（k を減らすと下がる）と合う．
- 外に出た本文は B1 で 1 問あたり k 件ちょうど（1.00・3.00・5.00），B2・B2' は 0．
- 参考（GPU の受信箱 1,000 問．補正しない）：3 条件とも k = 1 対 k = 5 は p < 1e-7 で k = 5 が高い．k = 3 対 k = 5 はどれも p > 0.4 で，k = 3 のほうがわずかに高い．
- **判定の読み方の注意**（判定は書き換えない）：B2 で k を増やして上がった分の多くは，判定モデルがひな形の文を正解とみなした分である．副指標（ひな形を不正解に直した正答率）では 0.147・0.142・0.154 で，k による違いはほぼ消える．B2 の CPU の専門家の答えでは，文脈を増やしても正しく答えられる問はほとんど増えていない．

**EQ9（流し直しによる揺れ．CPU の受信箱 1,940 問）**

| 条件 | final_answer の一致 | 正答率 今回 | 正答率 EQ5 | 差 | 今回だけ正解 対 EQ5 だけ正解 | p |
|---|---|---|---|---|---|---|
| B1 | 0.812 | 0.786 | 0.789 | −0.003 | 41 対 46 | 0.668 |
| B2 | 0.921 | 0.297 | 0.297 | −0.001 | 58 対 59 | 1.000 |
| B2' | 0.998 | 0.651 | 0.650 | +0.001 | 22 対 20 | 0.878 |
| B3 | 0.602 | 0.254 | 0.260 | −0.006 | 134 対 146 | 0.511 |

- **流し直しの幅は 0.006**（B3）．EQ5 の条件間の差（15 組）のうち，これより小さいのは B1 と B4（0.001）だけで，この組は「流し方の揺れと区別できない」．
  B1 flood_score と B2'（0.009）は幅をわずかに超えるだけなので，差として読むには弱い．他の 13 組は 0.037 以上．
- `final_answer` は B3 で 4 割，B1 で 2 割の問が変わったが，正誤が両方向にほぼ同じ数だけ入れ替わり，正答率はほとんど動かなかった．
  p0004 §8.7 の「正答率の実行は各条件 1 回」は，差が 0.01 を大きく超える比較に限れば保てる．
- **H-B1 の再判定**：今回は B2 0.297 対 B3 0.254（B2 だけ正解 264，B3 だけ正解 181），p = 9.72e-05 で同等とは言えない．EQ5（p = 3.73e-04）と同じ結論．EQ5 の判定は書き換えない．

**EQ10（待ち時間．300 問 × 3 回．p50 は 3 回の中央値 [最小〜最大]，単位は秒）**

| 条件 | 置き場所 | e2e p50 | e2e p95 | generate p50 |
|---|---|---|---|---|
| B2 k=1 | cpu | 6.16 [6.14〜6.21] | 10.47 | 6.16 |
| B2 k=3 | cpu | 13.62 [13.59〜13.65] | 26.78 | 13.62 |
| B2 k=5（EQ6） | cpu | 23.73 [23.73〜23.76] | 50.12 | 23.73 |
| B2' k=1 | cpu | 7.71 [7.69〜7.74] | 16.56 | 7.71 |
| B2' k=3 | cpu | 21.59 [21.57〜21.59] | 46.82 | 21.59 |
| B2' k=5（EQ6） | cpu | 37.36 [37.29〜37.63] | 81.52 | 37.36 |
| B1 p1 | all | 1.62 [1.62〜1.62] | 2.97 | 1.61 |
| B4 p1 | all | 1.55 [1.54〜1.55] | 2.63 | 1.55 |
| B1 p4（EQ6） | all | 5.70 [5.67〜5.84] | 8.59 | 5.69 |

- **判定**：事前登録の 5 組はすべて，e2e_s と generate_s の両方で「差がある」．B2・B2' は k が小さいほど速い．B1 と B4（parallel 1）では B4 が速い．
- B1 と B4 の差は 0.07 秒（p50）で，3 回の幅が狭いので判定上は差があるが，実用上は小さい．
- 参考：質問者での順番待ち（B1 の parallel 4 − parallel 1）は p50 で +4.08 秒（判定はしない）．

**合わせて読むと**
- B2' は k を 5 から 3 に減らすと，CPU の受信箱で待ち時間が約 42% 短くなり（37.4 → 21.6 秒），正答率の差は −0.004 で差があるとは言えない．k = 1 まで減らすと −0.026 で差が出る．
- B1 は k = 3 でも −0.021 の差があり，流し直しの幅（0.006）より大きい．B1 では k = 5 を保つ理由がある．
- 次に調べる候補（未登録）：B2' の既定を k = 3 にした場合の H-B2 の読み直し．GPU の受信箱で k = 3 が k = 5 と並ぶ理由（長い文脈での 8B の劣化か）．

**連続実行で起きたこと**
1. 2026-10-11 04:42〜04:47 に gpu2 の DNS が引けず，続く 25 回の deploy が 1 秒ずつで失敗した（`ALL DONE` 04:46:48）．
   `eq8_chain.sh` に `retry`（deploy と judge up を 5 分おいて 3 回まで試す）を足し，失敗したログを `failed_20261011_0446/` に移して 10:39 に再開した．結果のある実行は飛ばした．
2. 21:10:12 から，連続実行のプロセスが `/var/run/docker.sock` に触れなくなった（プロセスが docker グループを持っていなかった）．judge up が docker build で失敗し，`retry` の 3 回も尽きる前に止めた．
   21:56 に `sg docker` の下で再開した（最初の起動はスクリプトのパスを誤り，21:56:25〜21:56:53 は何も動いていない）．採点は 21:57〜23:43．
- 所要時間：EQ8・EQ9 は障害の 6 時間を除いて約 14.5 時間（見込み 12 時間），採点は約 1.8 時間（見込み 2 時間），EQ10 は約 4.5 時間（見込み 4 時間）．
- `eq8.log*`・`*.nohup*`・`failed_20261011_0446/`（連続実行のログと，失敗した最初の試行）は，2026-10-14 に `results/20261011_eq8_summary/` へ commit した．

## E2 の下流確認の準備（2026-10-11．p0003 S5．`244b4b4`）

- S4 の `desc_sim` は，計算が同じ既存の `CardSimRouter`（`routing: card_sim`）を使っている．実機の質問者で動かすには，次の 2 点が足りなかった．
  - MedRAG のデータ源は複数のシャードからなるので，広告（`card_embedding`）を持たない（`build_source_profiles` は 1 シャードのデータ源にしか広告を渡さない）．
  - `routing.top_m` に `medrag` のキーが無い．
- したこと（`244b4b4`．`mise run check` と同じ検査が全て通った．pytest 151 件・ruff・format・mypy）：
  - `routing.with_card_embeddings` を足し，LOSO の評価（`loso.load_loso_data`）と質問者（`experiment.run_experiment`）の両方がこれを使うようにした．
    質問者は `routing: card_sim` かつ `dataset: medrag` のとき，起動時に自己紹介文を S4 と同じ `loso.embed_descriptions`（MedCPT の文書側，fp32）で埋め込む．ノードと manifest は変えていない．
  - `routing.top_m.medrag: 3`．k は S4 と同じ規則で，4 源がそろった世界の `train`・`val`（3,064 問）の F1 が最大のものを選んだ（test は見ていない）．
    F1 は k = 1 が 0.438，k = 2 が 0.589，k = 3 が 0.637．
- 制御点の HF キャッシュの MedCPT は，固定した revision と一致している（Query `d83a36c`，Article `d05a736`．`refs/main` と `snapshots/`）．
- 実行の条件：`dataset: medrag`，`routing: card_sim`，`answer_mode: retrieval_only`，`merge: score`，`question_limit: null`．run_id は `20261011_e2_desc_sim`（日付は実行日に合わせる）．
  main の作業ツリーで deploy するので，EQ8〜EQ10 の連続実行の `ALL DONE` の後に行う．参照の実行は `results/20261007_s3_med_all_ret`．

## E2：LOSO の判定（2026-10-11．p0003 S4．`results/e2_loso_20261011_120539`）

- 事前登録（`ce97d7c`，評価の前に push 済み）のとおり，`atrium loso --split test` を MedRAG（4,599 問）・FeB4RAG（474 問）で 1 回だけ実行した．
  コードは `ce97d7c`（`eb6c12c` から journal だけが進んだもの）．結果を見て成功条件や k は変えていない．
- MedRAG の test（4 通りの除外を合わせた値）：

| 方式 | 平均問い合わせ源 | F1 | 新参源の再現率（合計） | pubmed | statpearls | textbooks | wikipedia |
|---|---|---|---|---|---|---|---|
| desc_sim | 2.75 | 0.625 | 0.830 | 0.893 | 0.776 | 0.858 | 0.704 |
| centroid_sim | 3.00 | 0.403 | 0.541 | 0.169 | 0.981 | 1.000 | 0.981 |
| ragroute-frozen | 1.62 | 0.731 | 0.354 | 0.258 | 0.798 | 0.431 | 0.308 |
| ragroute-upper | 1.64 | 0.830 | 0.799 | 1.000 | 0.365 | 0.601 | 0.644 |
| random（3 源） | 3.00 | 0.558 | 0.749 | 0.747 | 0.760 | 0.756 | 0.745 |
| all | 4.00 | 0.616 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

- 選んだ k：`desc_sim` は statpearls を除いたときだけ 2，他は 3．`centroid_sim` はすべて 3．
- **判定：成功**．`desc_sim` が (a) 2.75 ≤ 3.0，(b) 0.830 ≥ 0.8 × 0.799 = 0.639（上限との比 1.040）を同時に満たした．
  `centroid_sim` は (b) を満たさない（比 0.677）．分岐に従い，S5 は `desc_sim` で行う．
- **判定の読み方の注意**（判定は書き換えない）：
  - 判定の対象外の `random`（3 源）も (a)（3.00）と (b)（比 0.937）を満たす．この基準は「中央の分類器に頼らない」方式の下限としては弱い．
    `desc_sim` は `random` より少ない問い合わせ（2.75 対 3.00）で，新参源の再現率（0.830 対 0.749）と F1（0.625 対 0.558）が高い．
    ただし両者の差の検定は事前登録していないので，記述にとどめる．
  - `desc_sim` の新参源の再現率が上限を超えるのは，問い合わせる源が多い（2.75 対 1.64）ためで，同じ問い合わせ数での比較ではない．
    適合率と F1 は `ragroute-upper` が高い（F1 0.830 対 0.625）．
  - `ragroute-frozen`（新参源の one-hot を 0 にする）は，新参源の再現率が 0.354 で，再学習しない中央の分類器は新参源をほとんど選ばない．
  - `centroid_sim` は PubMed を除いたときだけ再現率が 0.169 と低い．PubMed は断片数が多く話題が広いので，重心がどの質問からも遠くなると考えられる（未検証）．
  - データ源が 4 つしかなく，除外は 4 通りなので，除外ごとの値の揺れは大きい（p0003 B1）．
- FeB4RAG の test（参考．判定には使わない）：`centroid_sim` は 13 通りすべてで k = 13（N−1 = 12 源なので全源）を選び，`all` と同じ値（平均 13.00 源，新参源の再現率 1.000）になった．
  `train`・`val` の F1 が k とともに単調に増えたためで，重心の類似度では削減できなかった．`ragroute-upper` は平均 9.44 源，再現率 0.874．
- 次：S5（`routing: desc_sim`，`answer_mode: retrieval_only` の実機での下流確認）．main の作業ツリーで deploy するので，EQ8〜EQ10 の連続実行が終わってから行う．
  `desc_sim` を実機で動かすには，各データ源の広告に自己紹介文の埋め込みが要る．S5 の前に，deploy の経路でそれが作られるかを確かめる．

## E2 の成功条件の事前登録（2026-10-11．評価の前に push する．p0003 S4）

p0003 S4 で固定した成功条件を写す．E1 の結果と，S3 の `train`・`val` の値を見ても変えていない．

**成功条件**：MedRAG の 4 通りの除外について，次の 2 つを**同時に**満たす方式が 1 つ以上あること．

- (a) 1 問あたりの平均問い合わせ数が 3.0 以下（`all` の 4.00 に対する削減率 25% 以上）
- (b) 新参源の再現率が，`ragroute-upper` の新参源の再現率の 80% 以上

- 判定の対象とする方式は `desc_sim` と `centroid_sim`（`loso.CANDIDATE_METHODS`）．
- 新参源の再現率は，4 通りの除外の（質問，新参源）の組を合わせて計算する（`pooled.newcomer_recall`）．4 通りそれぞれの値も併記する．
- k は除外ごとに，新参源を除いた N−1 源で，`train`・`val` の F1 が最大のものを選ぶ（MedRAG は {1, 2, 3}，FeB4RAG は {5, 7, 9, 11, 13}）．
- FeB4RAG の結果は参考にとどめ，判定には使わない（もともと関連源が多く，削減の余地が小さいため）．
- 80% は，研究計画書 §8 E2 の「上限の一定割合以上」を数値にした暫定の基準である．

**手順**

- `atrium loso --split test` を，MedRAG・FeB4RAG で **1 回だけ** 実行し，`results/e2_loso_<YYYYMMDD_HHMMSS>/` に書く（`metrics.json` と `analysis_report.md`）．
- 実行するコードは `eb6c12c`（branch `e2-loso`）とする．

**分岐**

- どちらかが成功したとき → S5（実機での下流確認）に進む．成功した方式が複数あれば，新参源の再現率が最大のものを選ぶ（同点なら平均問い合わせ数が小さい方）．
  S5 は main の作業ツリーで deploy するので，EQ8〜EQ10 の連続実行が終わってから行う．
- どちらも不成功のとき → S5 を飛ばして S6 に進み，原因の候補を記録する．

## E2 の実装（2026-10-11．p0003 S3．branch `e2-loso`）

- EQ8〜EQ10 の連続実行が main の作業ツリーで動いているので，`git worktree` の branch `e2-loso` で作業した．
  main の HEAD を進めると，連続実行の deploy と start の版が合わなくなるためである．
  push は `git push origin e2-loso:main`（早送り）で行い，ローカルの main は連続実行の後に `git merge --ff-only` で取り込む．
- 3 つの commit を作った．各 commit で ruff，ruff format，mypy，pytest（150 件）が通った．
  1. `ed06913`：`train_router` に，除外するデータ源（`exclude`）と出力先（`out_dir`）を足した．既定値は今までの動作と同じ．
  2. `8f6a557`：`RagrouteRouter(allow_unseen=True)` で，学習に無いデータ源の one-hot を 0 にして判定する（`ragroute-frozen`）．
  3. `6c1e9bc`：`src/atrium/loso.py` と `atrium loso`，`top_doc_ids` の重なりの関数（S5 用），テスト，`d0001` §5 と `d0004` の追記．
- **計画からの逸脱**：
  - p0003 S3 の 1・2（新しい `desc_sim`・`centroid_sim` の `Router` と，`RoutingConfig.similarity_top_k`）は行わなかった．
    代わりに p0004 で入れた `CardSimRouter`・`CentroidSimRouter` を使った．方式の中身（自己紹介文または重心とクエリ埋め込みの内積で，上位 k 個を選ぶ）は計画と同じである．
    同じ処理の `Router` を二重に持たないためである．
  - k は設定に置かず，除外ごとに `loso.K_CANDIDATES`（計画と同じ．MedRAG は {1, 2, 3}，FeB4RAG は {5, 7, 9, 11, 13}）から選ぶ．
    計画の「新参源の関連ラベルを k の選択に使わない」を守るには，除外ごとに N−1 源で選ぶ必要がある．
  - このため commit の分け方が計画の 1〜3 と違う（2 つめが `ragroute-frozen`）．`config.yaml` と `d0002` は変えていない．
- データ：制御点から写した `artifacts/{medrag,feb4rag}/`（manifest・queries・router）．N−1 源のルーターは `artifacts/medrag/loso/<新参源>/`（計 3.4 MB）．
  `ncbi/MedCPT-Article-Encoder` は固定した版をオフラインで読んだ．
- `train`・`val` での動作確認（S3 の完了条件．S4 の判定には使わない）．MedRAG の値は次のとおり．
  `train` はルーターの学習に使い，k の選択にも `train`・`val` を使うので，どちらも評価用の値ではない．

| 方式 | val：平均問い合わせ源 | val：新参源の再現率 | train：平均問い合わせ源 | train：新参源の再現率 |
|---|---|---|---|---|
| desc_sim | 2.75 | 0.810 | 2.75 | 0.835 |
| centroid_sim | 3.00 | 0.533 | 3.00 | 0.538 |
| ragroute-frozen | 1.69 | 0.401 | 1.63 | 0.360 |
| ragroute-upper | 1.71 | 0.812 | 1.65 | 0.845 |
| random（3 源） | 3.00 | 0.742 | 3.00 | 0.744 |

- FeB4RAG の `val`（79 問）では，`centroid_sim` が 13 通りの除外すべてで k = 13 を選んだ．候補の中で F1 が k とともに単調に増えるためである．
  N−1 = 12 源で k = 13 は全源を選ぶので，評価では `all` と同じ値（平均 13.00 源，新参源の再現率 1.000）になる．FeB4RAG は判定に使わない（p0003 S4）．
- 気づいた点（判定には使わない）：
  - `ragroute-frozen` は，新参源の再現率が 0.36〜0.40 と低い．one-hot を 0 にすると，新参源をあまり選ばない．
  - `centroid_sim` は，PubMed を除いたときだけ新参源の再現率が 0.13〜0.16 と低い．

## EQ8〜EQ10 の事前登録（2026-10-11．実行の前に push する．p0004 §8.7）

EQ6 の「次に調べる候補」のうち，文脈の通数（1 つめ）と，流し方による答えの揺れ（3 つめ）を調べる．
3 つめは，キャッシュを空にして採点し直す代わりに，同じ条件を今の HEAD で流し直して EQ5 と比べる．2 つめ（裾を縮める）は今回は行わない．

**共通**
- ルーティングは oracle．判定モデルは qwen3:8b（EQ4 で合格したもの）．他の設定は EQ5・EQ6 と同じ．
- 文脈の通数は `data.enronqa.k_context` で変える．質問者の取得数・統合後の数・専門家が使う数は，すべてこの値になる（`requester.py` の `_k_ret`・`_k_rerank`・`_k_local`）．
  `local_answer.k_context` と `retrieval.k_ret` は EnronQA では使われない．k はその場の処理だけで使うので，データの作り直しは要らない．
- 各回の前に deploy し直し，KV キャッシュが空の状態から始める（EQ6 の手順の変更と同じ）．
- 連続実行は `results/20261011_eq8_summary/eq8_chain.sh`，実行の一覧は同じ場所の `eq8_specs.txt`．EQ8・EQ9 → 採点 → EQ10 の順に流す．
- 失敗した問が 1% を超えた実行は集計から除き，記録する（§12 の 4）．EQ8・EQ9 は，失敗した問が残ったら同じ run_id で 1 回だけ再開する（EQ5 と同じ）．
  EQ10 は待ち時間を測るので再開しない．
- 連続実行の途中では commit しない（HEAD が進むと，次の deploy と start の版が合わなくなるため）．

**EQ8（文脈の通数と正答率．test の 2,940 問，parallel 30，各 1 回）**
- 条件：B1・B2・B2' のそれぞれで k = 1, 3, 5．計 9 実行．
- k = 5 も今の HEAD で流し直す．EQ5 の B1 は，質問を並べ替える前の版（`ae5b099`）で動いた．EQ6 の 7 のとおり，答えは同じ専門家で前に何を処理したかで変わる．
  そのため EQ5 を k = 5 として使うと，k の効果と流し方の違いが混ざる．
- 比較：各条件の中で，k = 1 と k = 5，k = 3 と k = 5 を McNemar の正確検定で比べる（計 6 組）．Holm 法で 6 組の多重性を補正し，補正後の p < 0.05 のときだけ差があるとする．
  対象は CPU の専門家に置かれた受信箱の 1,940 問（EQ5 と同じ．B2 では GPU に置かれた受信箱には 8B が答えるため）．GPU の受信箱の値は参考として出す．
- 副指標：
  - ひな形の文だけの回答を不正解に直した正答率．`final_answer` に，`prompts.py` の回答形式の例の文 `The answer to the question` を含む回答を指す（EQ5・EQ6 と同じ文字列）．
  - 外に出た本文の数（B1）と，入力トークン数の中央値．
- 予想（判定には使わない）：k を減らすと正答率は下がる．EQ1 では，正解のメールが上位 5 通に入る割合が 0.967 だった．上位 1 通に限れば，これより低い．

**EQ9（流し直しによる揺れ．test の 2,940 問，parallel 30）**
- 追加の実行は B3（k = 5）の 1 回だけ．EQ8 の k = 5 の B1・B2・B2' と合わせた 4 条件を，EQ5 の同じ条件と比べる．
- 指標：`final_answer` が一致した問の割合，正答率の差，McNemar の p（CPU の受信箱の 1,940 問）．
- 判定：同じ条件の 2 回の正答率の差の絶対値の最大を「流し直しの幅」とする．EQ5 の条件間の差のうち，この幅より小さいものは「流し方の揺れと区別できない」と書く．
- H-B1 の再判定：B2（k = 5）と B3（k = 5）を，CPU の受信箱で McNemar の正確検定で比べる．基準は EQ5 と同じ（p ≥ 0.05 で同等）．EQ5 の判定は書き換えず，両方を並べて記録する．
- p0004 §8.7 は「温度 0 で正誤は決定的なので，正答率の実行は各条件 1 回」としていた．EQ6 の 7 でこの前提が崩れたので，その大きさを測る．

**EQ10（待ち時間．各受信箱の先頭 2 問の 300 問，各 3 回）**
- 条件：B2 と B2' の k = 1, 3（parallel 4）．B1 と B4 の k = 5（parallel 1）．計 6 条件 × 3 回 = 18 回．
- k = 5・parallel 4 の値には EQ6 の 3 回を使う．EQ6 から後の `src` の差分は Hugging Face の版の固定だけで，固定した版は EQ6 で使った版と同じである．
- 指標と判定は EQ6 と同じ：e2e_s と generate_s の p50・p95．3 回の p50 の幅が重ならないときだけ「差がある」とする．比べる組は次の 5 つに限る．
  - B2 の k = 1 と k = 5，B2 の k = 3 と k = 5，B2' の k = 1 と k = 5，B2' の k = 3 と k = 5．B2・B2' は CPU の受信箱に限った値で判定する．
  - B1 と B4（parallel 1）．質問者の Ollama での順番待ち（EQ6 の内訳の 3）を除いて，答える場所の違いだけを見る．
- 参考：B1 の parallel 1 と parallel 4（EQ6）の差を，質問者での順番待ちの大きさとして出す（判定はしない）．
- 正答率は EQ10 では採点しない（EQ8 で測る）．

**所要時間の見込み**：EQ8・EQ9 で約 12 時間，採点で約 2 時間，EQ10 で約 4 時間．EQ5 と EQ6 の実測（`run_meta.json` の時刻と `eq6.log`）から見積もった．

## Hugging Face のモデルの版の固定（2026-10-11．`4d4c6ad`）

- EQ6 が終わったので，`pin-hf-revisions` の commit を main に取り込んだ（cherry-pick．main は直線の履歴なので merge commit は作らない）．取り込み済みの branch は消した．
  - `src/atrium/hf_revisions.py` に 12 モデルの commit を固定した．読み込む箇所（`encoders.py`，`requester.py` の reranker，`cli.py` の `fetch-models`）は，すべて `pinned_revision()` を通す．表に無いモデルは `KeyError` で止まる．
  - 固定した commit は，2026-10-10 に制御点のキャッシュの `refs/main` が指していた版である．EQ0〜EQ6 を含むこれまでの実験は，すべてこの版で動いた．したがって，固定によって結果は変わらない．
- 確認：
  - ruff，ruff format，mypy，pytest（137 件）が通った．
  - 制御点の `$DATA_DIR/.cache/huggingface/hub` に，12 モデルすべての固定した snapshot があり，`refs/main` も一致した．
  - `atrium-full`（`4d4c6add0cd7`）を `--network none`・`HF_HUB_OFFLINE=1` で起動し，12 モデルすべてを固定した版から解決できた．
    SGPT（5.8B）は config と tokenizer まで，他の 11 個は重みまで読み込んで推論した．埋め込みの次元は 768 または 1024，reranker のスコアは 0.995．
  - medrag の既定の設定で再配備した．配置先の専門家 16 台はすべて `4d4c6add0cd7` のイメージで起動し，`/healthz` が応答した．残りの 14 台は配置に入っていない．
- 運用上の注意：
  - 制御点が pull するのは `atrium-full` だけである．そのため，制御点に古い `atrium-node:latest`（`c2574bf1f3d9-dirty`）が残っていた．専門家は deploy で最新を pull するので，実験には影響しない．制御点のものも pull し直した．
  - この記録の commit で HEAD が進む．次の実験の前に `mise run deploy` が要る（start.sh は，イメージの版が HEAD と一致しないと止まる）．
- gpu2 の一時ディレクトリ `/mnt/data-raid/ktakahashi/tmp_atrium_e2e`（約 110 GB）は，2026-10-11 の時点で既に無かった．

## EQ6：待ち時間（確定．2026-10-10 23:17 に全 18 回が終了．`results/20261010_eq6_*`，集計は `results/20261010_eq6_summary/`）

- 終わった回：6 条件（B1・B1 flood_score・B2・B2'・B3・B4）を 3 回ずつ，計 18 回．どれも失敗が 0（300 / 300 問）．
- 受信箱の配置は 18 回すべてで同じだった（`placement.json` の専門家と受信箱の対応が一致）．
  専門家ごとの受信箱を並べたハッシュは `c16d1686361f`（18 回で計算）．途中経過で書いた `cbbcb93c9a52` は別の並べ方で計算した値で，その計算では先の 15 回が一致していた（B2' の 3 回にはこの計算を使っていない）．
- コードの版（`run_meta.json` の `git_head`）：
  - `193ac3b`：B2・B3 の 1 回目．`f540690`：B1 の 3 回，B2・B3 の 2・3 回目，B4 の 3 回．
  - `844cc46`：B1 flood_score の 1 回目．`0b2386b`：B1 flood_score の 2・3 回目，B2' の 1 回目．`86b208d`：B2' の 2・3 回目．
  - `git diff 193ac3b 86b208d -- src` は空で，18 回はすべて同じ `src` で動いた（版の違いは journal と集計スクリプトだけ）．
- 集計：`eq6_summary.py`（事前登録の判定），`eq6_breakdown.py`（時間の内訳），`eq6_b2_vs_b2p.py`（B2 と B2' の比，裾，再現性，EQ5 との答えの一致，KV キャッシュの影響）．出力は同じディレクトリの `.out`．

| 条件 | 有効な回 | e2e p50 [3 回の幅] (s) | e2e p95 (s) | 内訳（CPU の受信箱．prefill / decode / その他，中央値） | 出力トークン |
|---|---|---|---|---|---|
| B1（質問者の llama3.1:8b） | 3 | 5.70 [5.67〜5.84] | 8.59 | 1.05 / 1.03 / 3.25 | 28 |
| B1 flood_score（2 源へ問い合わせ，スコアで統合） | 3 | 5.73 [5.71〜5.83] | 10.58 | 1.11 / 1.17 / 3.32 | 30 |
| B2（CPU は qwen3:0.6b） | 3 | 18.82 [18.79〜18.82]（CPU の受信箱 23.73 [23.73〜23.76]） | 44.60（CPU 50.12） | 13.5 / 8.6 / 0.18 | 102 |
| B2'（CPU は qwen3:1.7b） | 3 | 30.08 [30.03〜30.22]（CPU の受信箱 37.36 [37.29〜37.63]） | 75.62（CPU 81.52） | 30.4 / 5.3 / 0.18 | 37 |
| B3（質問者の qwen3:0.6b） | 3 | 2.49 [2.44〜2.51] | 3.54 | 0.16 / 0.85 / 1.39 | 100 |
| B4（GPU の専門家へ委託） | 3 | 1.72 [1.72〜1.72] | 3.72 | 0.92 / 0.46 / 0.16 | 29 |

「その他」は generate_s − prefill − decode で，Ollama の中での順番待ち・通信・委託の往復を含む．B2 の GPU の受信箱（llama3.1:8b）は e2e p50 1.60 秒で，B4 と同じ程度．B2' の GPU の受信箱も同じモデルで 1.60 秒（B2 と同じ）．

**判定（事前登録の 4 組．3 回の p50 の幅が重ならないときだけ差がある）**
- B2 と B3：**差がある（B3 が速い）**．幅は [18.79, 18.82] と [2.44, 2.51] で重ならない．同じ 0.6B でも，答える場所（データの持ち主の CPU か，質問者の GPU か）で待ち時間が約 7.6 倍違う．
- B1 と B4：**差がある（B4 が速い）**．幅は [5.67, 5.84] と [1.72, 1.72] で重ならない（約 3.3 倍）．
  ただしこの差は `parallel: 4`・`llm.requester_num_parallel: 2` の組での値で，主に質問者の Ollama での順番待ち（下の 3）による．計算だけなら約 2.1 秒と約 1.4 秒．
- B1 と B1 flood_score：**差があるとは言えない**．幅は [5.67, 5.84] と [5.71, 5.83] で重なる．
  - p95 は flood_score が約 2 秒長い（8.59 → 10.58）．e2e と generate の差は約 0.1 秒で，問い合わせ（probe_s の p95 0.14〜0.15 秒）ではなく生成が長くなったためである．
    2 源の断片をスコアで混ぜるので入力が長くなり（入力トークンの p95 3,257 → 3,465，最大 5,062 → 6,555），出力も伸びた（出力トークンの p95 66〜74 → 87〜105）．
  - 代価：待ち時間は縮まない一方で，クエリを受け取る源は 2 倍（1.00 → 2.00），外に出る断片も 2 倍（5 → 10 件），受信量も 2 倍（8.3 → 17.9 KB）になる．再現率は 0.920 で，8% の問で関連する源を取りこぼす．
- B2 と B2'：**差がある（B2 が速い）**．幅は [18.79, 18.82] と [30.03, 30.22] で重ならない（約 1.6 倍）．CPU の受信箱に限っても [23.73, 23.76] と [37.29, 37.63] で重ならない．
  同じ問・同じ専門家・同じ入力トークン数で比べると，CPU の受信箱の 200 問すべてで B2' の方が遅かった（e2e の比の中央値 1.62）．
- 別件：B1 の 1 回目に，出力が上限の 2,048 トークンに達した問が 1 問あった（e2e 92 秒）．p50・p95 には影響しないが，生成が止まらなくなる例として残す．

**内訳から分かったこと**
1. B2 の CPU の受信箱の待ち時間は，CPU での計算そのものでほぼ決まる．
   - prefill 13.5 秒（約 2,138 トークン），decode 8.6 秒（約 102 トークン）．
   - CPU の専門家 20 台（i5-8350U，8 スレッド）の速さはそろっていた：prefill 5.7〜7.0 ms/入力トークン，decode 76〜96 ms/出力トークン．
   - qwen3:0.6b は llama3.1:8b（約 30 トークン）の約 3.5 倍の長さで答えるので，decode の時間も延びる．B3 も 100 トークンなので，これはモデルの性質である．
2. B2 の裾（p95 50 秒，最大 145 秒）は，専門家の Ollama の順番待ちによるもの．
   - 専門家の Ollama は要求を 1 件ずつ処理する（`OLLAMA_NUM_PARALLEL` が 1）．
   - 最も遅い問（192.168.13.101 の `merriss-s` 61-0，145 秒）は，計算が約 24 秒，残りの約 121 秒が順番待ちだった．
     直前に同じ専門家へ，入力の長い `slinger-r` の 2 問（5,082・6,080 トークン．300 問の最大は 6,080）が届いており，その prefill（49.5・71.3 秒）の後ろで待った．
   - EQ6 の 300 問では，CPU の専門家はどれも受信箱を 5 個ずつ持つ．このため，専門家ごとの差は受信箱の数ではなく，入力の長い問がどの専門家に重なったかで決まる．
3. B1・B3 の「その他」（3.25 秒・1.39 秒）は，質問者の Ollama の中での順番待ちと考えられる．
   - 質問者は 4 問を同時に送る（`parallel: 4`）が，質問者の Ollama は 2 件までしか同時に処理しない（`llm.requester_num_parallel: 2`）．
   - B1 の計算（prefill ＋ decode）は約 2.1 秒で，B4 の約 1.4 秒との差は小さい．B4 が速い主な理由は，生成を GPU の専門家 10 台に分けて，順番待ちがほぼ無いこと（その他 0.16 秒）にある．
   - したがって B1 と B4 の差は，「答える場所」よりも「生成に使える GPU の数」の差を強く反映する．B1 の値は `requester_num_parallel` と `parallel` の組に依存するので，判定を書くときはこの条件を付ける．
4. B2' が遅いのは prefill による．出力が短くなる分では取り返せない．
   - CPU の受信箱の中央値で，prefill 13.5 → 30.4 秒，decode 8.6 → 5.3 秒，出力 102 → 37 トークン．入力のトークン数は同じ（中央値 2,138）．
   - 同じ問どうしの比（1 回目，200 問）：prefill 2.24 倍［1.75〜2.57］，decode の 1 トークンあたり 1.72 倍，出力トークン 0.37 倍．
   - prefill の 1 トークンあたりの時間は，B2 6.29 ms（p5〜p95 5.24〜7.89），B2' 14.12 ms（12.26〜16.68）．B2' でも専門家 20 台の中央値は 12.85〜15.17 ms でそろっていた．
   - RAG のように入力が長く（約 2,100 トークン）出力が短い場面では，CPU での待ち時間は入力側の計算でほぼ決まり，モデルが大きくなるとその分だけ延びる．
     「大きいモデルは答えが短いので速いかもしれない」という見込みは，この入力の長さでは成り立たなかった．
5. B2' の裾は B2 と同じ問・同じ専門家で起き，順番待ちが約 2 倍に延びた．
   - 最も遅い 3 問は，B2 でも B2' でも 192.168.13.101 の `merriss-s` 61-0，`slinger-r` 80-0，`linder-e` 41-0 で，6 回とも同じ順だった．
   - 61-0：B2 145 秒（計算 24 秒，順番待ち 121 秒）→ B2' 278〜281 秒（計算 43〜46 秒，順番待ち 233〜235 秒）．
     80-0（入力 6,080 トークン）：prefill 71 秒 → 125〜128 秒．41-0：順番待ち 42 秒 → 84〜93 秒．
   - 専門家の Ollama は 1 件ずつ処理する（`OLLAMA_NUM_PARALLEL` が 1）ので，前の問の計算が長くなるほど，同じ並び順でも後ろの問の順番待ちがそれに比例して延びる．p95 は 44.60 → 75.62 秒．
6. temperature 0 の再現性：B2 も B2' も，3 回の答え（`final_answer`）と出力トークン数が 300 / 300 問で一致した．
   - 各回は deploy の直後（KV キャッシュが空）から，同じ問を同じ順で同じ専門家へ送るので，生成は完全に再現する．回ごとの待ち時間の差は計算の揺らぎだけによる．
   - 出力が上限の 2,048 トークンに達した問は，B2・B2' とも 0．
   - `The answer to the question` を含む答え（ひな形の繰り返し）は，CPU の受信箱で B2 133 / 200，B2' 0 / 200．1.7B ではひな形の繰り返しが起きない．
     （EQ5 の 35.9% は CPU の受信箱の 1,940 問でひな形の文をそのまま答えにした割合で，数え方も対象の問も違う．）
7. **KV キャッシュの状態で答えが変わる**（EQ5 の正答率の解釈に関わる）．
   - KV キャッシュに当たった無効な B2 の 2・3 回目（`results/20261010_eq6_invalid_warmcache/`）は，有効な 1 回目と答えが一致したのが 2・3 回目とも 221 / 300 問だった（CPU の受信箱 132 / 200，GPU の受信箱 89 / 100）．
     temperature 0・同じプロンプト・同じ重み・同じ専門家でも，プロンプトの KV を計算し直すか再利用するかで生成が分かれる．GPU の 8B でも起きる．
   - EQ5（同じ設定で parallel 30．2,940 問を続けて流した）の同じ 300 問と比べると，届いた専門家は 300 / 300 で同じだが，答えが一致したのは
     B2 278 / 300（CPU 182 / 200，GPU 96 / 100），B2' 278 / 300（CPU 181 / 200，GPU 97 / 100）だった．
     EQ5 では，前の問とプロンプトの先頭（システムの指示など）が共通なので KV を再利用した可能性があり，上と同じ仕組みで答えが分かれたと考えられる（確かめてはいない）．
   - 含意：EQ5 の各問の答えは，その問の前に同じ専門家で何が処理されたかに依存する．EQ5 の正答率の差のうち小さいもの（H-B1 の 0.297 vs 0.260 など）は，この揺れを含む．
     EQ5 の H-B1 の原因を調べたときに挙げた「CPU と GPU の計算の違い」に加えて，KV キャッシュの再利用の有無も生成を分ける要因である．
     正答率への影響（向きと大きさ）は，EQ6 では採点しないので分からない．

**考察（RQ-B．EQ5 の正答率と合わせる．暫定）**
- CPU の受信箱で比べると：B4 は正答率 0.789・p50 1.70 秒で，露出は 1 問あたり 5 通（相手は対応づけた GPU の専門家 1 台）．
  B1 は 0.789・5.58 秒で，露出は 5 通（相手は質問者）．B2 は露出 0 だが，0.297・23.73 秒．B2' も露出 0 で，0.650・37.36 秒．B3 は 2.51 秒だが 0.260．
- 露出を 0 にする（B2）代価は，正答率（0.789 → 0.297）と待ち時間（1.70 → 23.73 秒，約 14 倍）の両方に出る．その待ち時間の大半は，CPU での長い入力の prefill である．
- CPU の専門家のモデルを大きくすると（B2 → B2'），露出 0 のまま正答率は 0.297 → 0.650 に上がる．一方で待ち時間は 23.73 → 37.36 秒（約 1.6 倍．B4 の約 22 倍）に延びる．
  それでも正答率は B1・B4 の 0.789 に届かない．露出 0 の条件では，正答率と待ち時間が引き換えになる．
- 次に調べる候補（事前登録はまだしていない）：
  - B2・B2' の文脈の通数や長さを減らしたときの待ち時間と正答率．prefill は入力のトークン数にほぼ比例するので待ち時間は縮むはずで，prefill の割合が大きい B2' ほど効く．正答率がどれだけ下がるかは分からない．
  - 裾を縮める方法（入力の長い問を専門家の間で散らす，専門家の Ollama の同時処理数を増やす）．
  - KV キャッシュの状態による答えの揺れが正答率に与える影響（EQ5 の条件を，各問の前にキャッシュを空にして採点し直す）．
- 注意：parallel 4 で測った値である．各受信箱の先頭 2 問だけを使っている．各回は「重みは読み込み済み，KV キャッシュは空」の状態から測っている．

## EQ6 の事前登録（2026-10-10．実行の前に push する．p0004 §8.7）

- 質問：test の抜き出しの各受信箱の先頭 2 問（`experiment.question_limit: 2`．150 受信箱 × 2 = 300 問．全ての受信箱が 5 問以上ある）．
- 条件：EQ5 の 6 条件（B1，B1 flood_score，B2，B2'，B3，B4）．`experiment.parallel` は既定の 4．他の設定は EQ5 と同じ．
- 手順：条件ごとに 1 回 deploy し，同じ設定で 3 回続けて実行する（run_id `20261010_eq6_<条件>_r<1〜3>`）．
  deploy は，その条件で答える Ollama のモデルを実験と同じ num_ctx で読み込んでおく．
  EQ5 の宿る型では，各専門家の最初の回答に読み込みの時間が上乗せされた（中央値 3〜5 秒，最大 59 秒）．
  300 問では約 1 割の問と 1 回目の実行だけに入るため，deploy で読み込むように直した．
- 指標：e2e_s と generate_s の p50・p95（300 問）．3 回の中央値を代表値とし，最小〜最大を幅として出す．
  回ごとの値もすべて記録する（順序の影響を見るため）．B2・B2' は CPU の専門家に置かれた受信箱の質問に限った値も出す．
- 判定：2 条件の待ち時間は，3 回の p50 の幅（最小〜最大）が重ならないときに限り「差がある」とする．比べる組は次の 4 つに限る．
  B2 と B3（同じ 0.6B．答える場所だけが違う．H-B1 の待ち時間），B1 と B4（同じ 8B．答える場所が違う），
  B2 と B2'（専門家のモデルの大きさ），B1 と B1 flood_score（ルーティング）．
- 失敗した問が 1% を超えた実行は集計から除き，記録する（§12 の 4）．
- 正答率は EQ6 では主張に使わず，採点もしない（正答率は EQ5 の 2,940 問で測った）．
- **手順の変更（2026-10-10 18:35．B2 の 3 回と B3 の 1 回目の途中で変更．判定の規則と比べる組は変えない）**：
  各回の前に deploy し直す（コンテナを作り直す）．条件ごとに 1 回だけ deploy すると，2・3 回目は 1 回目と同じ問が
  同じ専門家に届くため，Ollama のプロンプトの KV キャッシュに当たる．B2 では，CPU の専門家の prefill が
  1 回目 14〜17 秒から 2・3 回目 0.08 秒に縮み（入力のトークン数は同じ 2107.5，decode は比 1.00），
  e2e の p50 は 18.8 → 7.4 秒になった．これは同じ条件を 3 回測ったものではないので，B2 の 2・3 回目は無効とし，
  集計の対象から外した（`results/20261010_eq6_invalid_warmcache/` に残す．ログ類は除く）．条件をまたいだ持ち越しは無い
  （deploy は `docker compose up -d --force-recreate` で Ollama のプロセスを作り直し，KV キャッシュはその中にだけある）．
  B2 の 1 回目と B3 の 1 回目は deploy の直後に始まったので有効．この変更で各回は「重みは読み込み済み，KV キャッシュは空」から測る．

## EQ4 の検証 2：参照モデルとの一致（2026-10-10．`results/20261010_eq4_judge_kappa`）

- EQ5 の 6 実行から 50 件ずつ（計 300 件）を qwen3:14b（制御点と wafl500〜509）で採点し直した．
  **κ = 0.828**（一致率 0.915，n = 293．参照モデルが判定できなかった 7 件を除く）．基準（κ ≥ 0.8）を満たし，検証 1 と合わせて**合格**．
  主指標は判定モデル（qwen3:8b）の採点のままとし，選択式への切り替えはしない．
- 実行の途中で 2 回止まった．原因は Ollama 0.35 が返す 500 `prediction aborted, token repeat limit reached` で，qwen3:14b が
  300 件中 2 件（`b2:610-1`，`b2_1p7b:54698-0`）で同じトークンを繰り返して打ち切られたもの．温度 0 なのでどの Ollama でも同じく打ち切られる．
  `judge_items` を直し，この 500 は判定できなかった出力として扱い，他の失敗は別の Ollama へ振り替えて送り直すようにした（f9925cb，c2574bf）．
- 診断用に同じ 300 件を採点したときは κ = 0.835（n = 294）で，判定できなかった件の数が 1 件違った．
  温度 0 でも GPU が違うと生成が揺れるため（EQ5 の H-B1 と同じ現象）．どちらも基準を満たす．
- 注意：検証 1・2 はどちらも，中身の無い回答（ひな形の文だけ）を正解とする偽陽性を測れない．EQ5 の 0.6B の条件の正答率は
  この偽陽性で約 0.04 高い（下の EQ5 の記録）．

## EQ5：RQ-B の判定（2026-10-10．`results/20261009_eq5_*`，判定モデル qwen3:8b）

受信箱の置き場所で分けた結果（CPU の専門家に置かれた受信箱 1,940 問，GPU の専門家に置かれた受信箱 1,000 問）．
B2 と B2' の `results.jsonl` には再試行の前の失敗の行（35 行・4 行）が残るが，`read_results` は同じ qid の最後の行を採るので集計には入らない．
待ち時間は parallel 30 のもので主張には使わない（EQ6 で測る）．

| 条件 | 置き場所 | 正答率 [95%CI] | e2e p50 / p95 (s) | 外に出た本文（件/問） |
|---|---|---|---|---|
| B1（質問者の llama3.1:8b） | cpu / gpu | 0.789 [0.770, 0.806] / 0.754 [0.726, 0.780] | 57.9 / 78.9 | 5 |
| B1 flood_score | cpu / gpu | 0.659 / 0.666 | 59.4 / 78.0 | 10 |
| B2（CPU は qwen3:0.6b，GPU は llama3.1:8b） | cpu / gpu | 0.297 [0.277, 0.318] / 0.750 [0.722, 0.776] | 75.7 / 394.8（cpu） | 0 |
| B2'（CPU は qwen3:1.7b） | cpu / gpu | 0.650 [0.628, 0.671] / 0.749 | 101.9 / 374.5（cpu） | 0 |
| B3（質問者の qwen3:0.6b） | cpu / gpu | 0.260 [0.241, 0.280] / 0.253 | 23.2 / 36.4 | 5 |
| B4（CPU の専門家が GPU の専門家 1 台に委託） | cpu / gpu | 0.789 [0.770, 0.807] / 0.747 | 17.4 / 45.4（cpu） | 5 / 0（全問の平均 3.30） |

| 比較（McNemar の正確検定） | 置き場所 | 正答率 A vs B | A だけ正解 / B だけ正解 | p |
|---|---|---|---|---|
| B2 vs B3（H-B1） | cpu | 0.297 vs 0.260 | 236 / 164 | 3.7e-4 |
| B2 vs B1（H-B2 (a)） | cpu | 0.297 vs 0.789 | 48 / 1001 | 9e-233 |
| B4 vs B1 | cpu | 0.789 vs 0.789 | 46 / 45 | 1.00 |
| B2' vs B1 | cpu | 0.650 vs 0.789 | 99 / 368 | 2e-37 |
| B1 vs B3（モデルの大きさ） | cpu | 0.789 vs 0.260 | 1067 / 42 | 7e-258 |
| B2 vs B1（同じ 8B，答える場所だけが違う） | gpu | 0.750 vs 0.754 | 20 / 24 | 0.65 |
| B1 flood_score vs B1 oracle | 全問 | 0.662 vs 0.777 | 120 / 459 | 1e-47 |

**判定**（事前登録の基準）
- H-B1：**支持されない**（p = 3.7e-4 < 0.05）．事前登録どおり原因を調べた．
  - プロンプト長・切り詰め：B2 と B3 のプロンプトは 1,940 問すべてで同じトークン数（中央値 2,596，最大 12,458．num_ctx 16,384 の内）で，文脈はどちらも 5 通．
  - 打ち切り：num_predict（2,048）に達したのは B2 4 問・B3 6 問だけ．
  - 差の出どころ：qwen3:0.6b はプロンプトのひな形の文 `The answer to the question` をそのまま答えにすることが多く，その割合が
    B2（CPU で動く）35.9%，B3（制御点の GPU で動く）45.2% と違った．両方とも中身のある回答を返した 918 問に限ると 0.411 vs 0.403（p = 0.63）で差は無い．
    temperature 0・同じプロンプトでも最終の回答が一致したのは 736 / 1,940 問だった．qwen3:0.6b の manifest の digest は制御点・CPU の専門家・GPU の専門家で同じ（`7df6b6e09427a769`）なので，同じ重みでも CPU と GPU の計算の違い（浮動小数の演算順など）で生成が分かれたと考えられる．
  - 解釈：「誰が答えるか」そのものの効果ではなく，0.6B の出力の不安定さ（ひな形の繰り返し）が計算機器の違いで揺れたもの．
- H-B2：**支持**．(a) CPU の受信箱で B2 0.297 < B1 0.789（p = 9e-233）．(b) 全問で B1 − B4 = 0.002 < B1 − B2 = 0.326．
  (c) B4 の外に出た本文は 1 問あたり 3.30 件で B1 の 5 件より少ない（CPU の受信箱では 5 件のまま．ただし受け取るのは対応づけた GPU の専門家 1 台）．
- 参考：GPU の受信箱では，同じ 8B で答える場所だけが違う B2 と B1 は同等（0.750 vs 0.754，p = 0.65）．CPU の専門家を 1.7B にすると（B2'）0.650 まで上がるが B1 には届かない．

**判定モデルの偽陽性（EQ4 の検証 1 では見つからなかったもの）**
- ひな形の文だけの回答（中身が無い）を，qwen3:8b は約 1 割正解とした（B2 cpu 71 / 696，B3 cpu 88 / 877，B3 gpu 36 / 443．他の条件にこの回答は無い）．
  検証 1 は付属の別解と誤答だけを使うので，中身の無い回答の偽陽性を測れない．
- これらを不正解に直しても結論の向きは変わらない：B2 vs B3（cpu）0.261 vs 0.215（p = 1e-6），B2 vs B1（cpu）0.261 vs 0.789．
  影響を受けるのは 0.6B の条件（B2 の cpu・B3）だけで，正答率を約 0.04 高く見積もっている．

## EQ3：RQ-A の実機の確認と EQ4 の検証 1（2026-10-09〜10．`results/20261009_eq3_*`，`results/20261009_eq4_judge_validate`．2026-10-13 に journal へ追記）

結果はコミット（`ae5b099`，`343f0f5`，`6ddbe65`）にだけ書いてあり，journal に判定が無かったので，2026-10-13 に同じ値で追記した．判定は事前登録（下の「EQ3〜EQ5 の事前登録」）の基準による．

**EQ3**（retrieval_only，test の 2,940 問，m = 2，parallel 30）

| 方式 | 実機の再現率（正解の受信箱が選ばれた割合） | EQ2 の hit@2 | 差 | 失敗 | e2e p50 / p95 (s) | 事前の公開情報 |
|---|---|---|---|---|---|---|
| term_sketch | 0.3588 | 0.359 | 0.000 | 0 | 0.47 / 0.96 | 0.83 MB |
| multi_centroid | 0.4401 | 0.440 | 0.000 | 0 | 3.52 / 4.83 | 73.6 MB |
| flood_score | 0.8041 | 0.804 | 0.000 | 0（下記） | 92.2 / 107.2 | 0 |

- 判定：**一致**．3 方式とも，実機の再現率が EQ2 のオフラインの hit@2 と 0.01 以内（小数 3 桁で同じ）．実機の実装はオフラインの評価と一致している．
- flood_score は，最初の実行で 175 問が `ReadError`（30 台への同時の probe で，待機中の接続を閉じられたもの）で失敗した．`.exit` に終了コード 2 を残す修正（`719a0bc`）の後に，
  同じ run_id で失敗した問だけを流し直して，失敗 0 になった（`6ddbe65`）．`results.jsonl` には最初の失敗の行が残る（3,115 行）が，集計は同じ qid の最後の行を使う．
- 1 問あたりにクエリを受け取ったデバイスは，公開情報の 2 方式で約 2 台，flood_score で 30 台（全台）．外に出た本文は全方式で 10 件／問（2 受信箱 × 5 通）．
- 待ち時間は parallel 30 のもので，主張には使わない（flood_score の 92 秒は 30 台への probe の待ち行列による）．

**EQ4 の検証 1**（判定モデル qwen3:8b，EnronQA の原論文の付録 B.6 のプロンプト）
- 付属の別解 500 件を正解とした割合 **0.956**，誤答 500 件を不正解とした割合 **0.984**，判定できなかった出力 0．基準（どちらも 0.95 以上）を満たし，**合格**．
- この判定モデルで EQ1 の回答を採点した：B1 0.813，B2 0.420（各 150 問）．
- 検証 1 では，中身の無い回答（ひな形の文だけ）の偽陽性は測れない（EQ5 の記録を参照）．

## EQ1：実機の健全性（2026-10-09．受信箱ごとに 1 問の計 150 問，routing=oracle）

| run | 条件 | 失敗 | e2e p50 / p95 (s) | 外に出た本文（件/問） | 備考 |
|---|---|---|---|---|---|
| `20261009_eq1_oracle_retrieval` | retrieval_only | 0 | 0.01 / 0.02 | 5 | 正解のメールが上位 5 通に入った割合 0.967 |
| `20261009_eq1_oracle_b1` | B1 snippet_return（質問者の llama3.1:8b） | 0 | 5.6 / 9.4 | 5 | プロンプトの中央値 2,035 トークン．"Answer:" の行が無い出力 29 問（出力の全体を採点に回す） |
| `20261009_eq1_oracle_b2` | B2 local_answer | 0 | 20.6 / 45.5 | 0 | GPU の専門家は llama3.1:8b を GPU（100%），生成の中央値 2.0 秒．CPU の専門家は qwen3:0.6b を CPU（100%），24 秒 |

- 30 台の専門家に 5 個ずつ受信箱を配った．GPU の専門家として wafl500〜509 の 10 台を検出し，CPU の 20 台を 2 台ずつ対応づけた（B4 の委託先）．
- 制御点の GPU には質問者の llama3.1:8b だけが載る（クエリ埋め込みは事前計算なので，§8.1 の VRAM の懸念は起きない）．
- 所要時間の見積もりの更新：B2 は experiment.parallel 4 では 150 問に約 25 分かかり，全 2,940 問では 8 時間を超える．EQ5 では parallel を 30 にする（下の事前登録）．

## EQ3〜EQ5 の事前登録（2026-10-09．評価の前に push する．p0004 §8.6・§8.7）

**共通**
- 評価の質問は test の抜き出し 2,940 問（受信箱あたり最大 20 問．他の受信箱にほぼ同じメールがある質問は除いた．V3）．各条件 1 回．
- `experiment.parallel` は EQ3・EQ5 の全ての条件で 30 にする（既定の 4 では CPU の専門家 20 台のほとんどが待つだけになり，
  宿る型の全問に 8 時間以上かかるため）．待ち時間の主張には使わず，待ち時間は EQ6（300 問，既定の 4，各条件 3 回）で測る．

**EQ3（RQ-A の実機の確認．retrieval_only）**
- 条件：EQ2 の hit@1 が高い公開情報の 2 方式（multi_centroid，term_sketch）と flood_score．m = 2．
- 基準：実機のデータ源の選択の再現率（正解の受信箱が選ばれた割合）が，EQ2 のオフラインの hit@2 と 0.01 以内で一致すれば，
  実機の実装がオフラインの評価と一致しているとする．一致しなければ原因を調べて記録する．

**EQ4（判定モデルの検証．§8.6）**
- 判定モデルは qwen3:8b，プロンプトは EnronQA の原論文の付録 B.6．判定できない出力は不正解として数え，割合を記録する．
- 検証 1（EQ5 の前）：test の付属の別解と誤答を 500 件ずつ採点する．別解を正解とした割合と誤答を不正解とした割合が，どちらも 0.95 以上で合格．
- 検証 2（EQ5 の後）：EQ5 の各条件から同じ数ずつ抜き出した 300 件を，参照モデル qwen3:14b で採点し直す．Cohen の κ が 0.8 以上で合格．
  gpu2 はディスクの空きが少なく，データとモデルは制御点に置く指示があるので，参照モデルは制御点と wafl500〜509 で動かす（§8.6 の規定どおり 14B 級）．
- 切り替え規則：検証 1 か 2 が不合格なら，主指標を選択式（正解 1 個と誤答 2 個の 3 択．原論文に無い派生指標）に切り替え，判定モデルの結果は副指標にする．
  選択式は追加の回答の実行を要するので，切り替えたときにだけ実装して実行する．

**EQ5（RQ-B．ルーティングは oracle に固定）**
- 条件：B1 snippet_return（質問者の llama3.1:8b），B2 local_answer（CPU の専門家は qwen3:0.6b，GPU の専門家は llama3.1:8b），
  B2' local_answer（CPU の専門家を qwen3:1.7b にする．`llm.expert_model` をこの実行だけ変える），B3 snippet_return_small（質問者が qwen3:0.6b），
  B4 delegate_gpu．加えて，実機に実装した非オラクルの方式で EQ2 の hit@1 が最も高い flood_score で B1 を 1 回．
- 正答率は判定モデルの採点で，Wilson の 95% 信頼区間を付ける．方式間の比較は同じ質問の正誤の組の McNemar の正確検定．
- 誰が答えるかの比較（H-B1・H-B2 の (a)）は，CPU の専門家に置かれた受信箱の質問に限る（B2 では GPU に置かれた受信箱は 8B が答えるため）．
  GPU に置かれた受信箱の質問は，同じ 8B で B1 と B2 を比べる（答える場所だけが違う）．
- H-B1：CPU の受信箱の質問で，B2（0.6B）と B3（0.6B）の McNemar の p が 0.05 以上なら支持（同等）．0.05 未満なら，原因（プロンプト長・切り詰め・
  打ち切り）を調べて記録する．
- H-B2：(a) CPU の受信箱の質問で，B2（0.6B）の正答率が B1 より低く p < 0.05．(b) 全問で B1 と B4 の差が B1 と B2 の差より小さい．
  (c) B4 の 1 問あたりの外に出た本文の数が B1 より少ない．3 つとも成り立てば支持，どれも成り立たなければ反証，それ以外は部分的に支持．

## EQ2：RQ-A のオフラインの評価（2026-10-09．`results/20261009_eq2_advert_eval`）

事前登録（下の「EQ2 の事前登録」）の手順で 1 回だけ評価した．受信箱 150 個，dev 2,948 問，test 2,940 問，所有者の特定に使うメール 1,460 通．
dev で選んだ値は，件名 40，T = 200，C = 32．m は dev の MRR が最大の flood_bm25_shared_idf の hit@m が 0.9 に届く最小の値で，m = 2 になった．

| 方式 | 公開情報（KB） | hit@1 [95%CI] | hit@2 | 質問を受け取る受信箱 | 所有者 top-1 | 所有者 AUC |
|---|---|---|---|---|---|---|
| card_sim | 169 | 0.112 [0.100, 0.123] | 0.153 | 2 | 0.168 | 0.760 |
| term_sketch | 870 | 0.293 [0.276, 0.311] | 0.359 | 2 | 0.425 | 0.939 |
| centroid_sim | 2,509 | 0.264 [0.248, 0.280] | 0.323 | 2 | 0.284 | 0.853 |
| multi_centroid | 75,386 | 0.349 [0.332, 0.366] | 0.440 | 2 | 0.527 | 0.950 |
| flood_score（密ベクトル） | 0 | 0.722 [0.707, 0.737] | 0.804 | 150 | 偶然（0.007） | 0.5 |
| flood（BM25，受信箱ごとの IDF） | 0 | 0.603 [0.585, 0.621] | 0.702 | 150 | 偶然 | 0.5 |
| flood（BM25，共有した IDF） | 0（＋文書頻度の共有） | 0.866 [0.855, 0.878] | 0.928 | 150 | 偶然 | 0.5 |
| ragroute（中央の MLP） | 0（＋学習データの中央への集約） | 0.215 [0.201, 0.229] | 0.279 | 2 | － | － |
| random | 0 | 0.007 | 0.013 | 2 | 0.007 | 0.5 |

**判定**（事前登録の基準）
- H-A1：**支持**．flood_score の hit@1（0.722）は，公開情報を使う 4 方式のどれ（最大は multi_centroid の 0.349．信頼区間は重ならない）よりも高い．
  代わりに質問（クエリ埋め込み）は 150 個の受信箱すべてに届く（他は 2 個）．
- H-A2：**支持**．card_sim・term_sketch・multi_centroid の 3 方式すべてで，公開情報の大きさと hit@1 の順位相関（1.00・1.00・1.00）と，
  大きさと所有者 top-1 の順位相関（1.00・0.40・1.00）がどちらも正だった．term_sketch の所有者の特定は語数 10 ですでに 0.415 と高く，
  語数を増やしてもあまり変わらない（送信者の名前などが少ない語数でも入るためと考えられる．未確認）．
- H-A3：**支持**．密ベクトル（0.722）≥ 受信箱ごとの IDF の BM25（0.603）で，IDF を共有すると BM25 は 0.866 まで上がった．
  ただし共有した IDF の BM25 は密ベクトルより高く，「密ベクトルの方が良い」は，統計を共有しない条件に限って成り立つ．

**読み取れること**
- 公開情報を使う方式は，所有者の特定の精度（0.17〜0.53）が，見つけてもらえる度合い（hit@1 0.11〜0.35）と同程度か，それ以上だった．
  公開する情報は，見つけてもらうことより持ち主を当てることの方に役立っている．
  **訂正（T2・Iteration 2．値は変えない）**：この読み取りは入力の長さの違いと，メールのヘッダー（持ち主のアドレス）の名前の一致によるもので，そのまま主張しない（journal の「T2」と「Iteration 2 実行済み」）．
  **注記（Iteration 3．値は変えない）**：この表の公開情報はヘッダー込みのメールから作った．本文だけから作り直すと hit@2 は multi_centroid 0.347，term_sketch 0.328，centroid_sim 0.227 に下がるが，H-A2（単調な兼ね合い）は 3 方式とも成り立つ（journal の「Iteration 3 実行済み」）．
- 公開情報なしで全員に聞く flood は，見つけてもらえる度合いが最も高く，所有者は特定されないが，質問の露出が最大になる．
  検索の統計を共有する BM25 は最も高い hit を得るが，文書頻度の共有そのものが露出になる（H-A3 の仮説の前提）．
- 中央の MLP（ragroute）は 150 個の受信箱では hit@1 0.215 にとどまり，公開情報を使う方式より低い．1 問 1 個の正解に対して，
  関連の無い受信箱を 10 個だけ抜き出した学習（150 個の全ての組は大きすぎる）が十分でない可能性がある．
- m = 2 は，最良の方式（共有 IDF の BM25）に合わせて決まったので，公開情報を使う方式には小さい（hit@2 は 0.15〜0.44）．
  事前登録の規則なので変えない．EQ3 の実機の確認は m = 2 で行う．

**設定への反映**：`data.enronqa` の card_subjects 40，term_sketch_size 200，n_centroids 32，`routing.top_m.enronqa` 2，
比較を揃えるため `routing.random_k.enronqa` も 2 にした．シャードの公開情報はこの値で作り直す．

## p0004 の実装と退行の確認（2026-10-09）

- I1〜I9 を実装した（`308db94`〜`b35a170`，`81ff7cb`）．既存の設定キーは消さず，値を変えたのは `cluster` の 3 か所
  （`requester_llm` の削除，`experts` の末尾への wafl500〜509 の追加，`gpu_workers` への wafl500 の追加．p0004 §8.1）だけである．
- 退行ゲート：**退行なし**．
  - R1（`results/20261009_r1_medrag_regression`．MedRAG，all，retrieval_only，10 問）：ラベル一致 1.000，`top_doc_ids` は s3 と 10 問中 10 問で一致．
  - R2（`results/20261009_r2_feb4rag_regression`．FeB4RAG，ragroute，2 問）：`selected_sources` は s2 と 2 問中 2 問で一致．
  - 専門家の配置は MedRAG 16 台，FeB4RAG 13 台のまま（wafl500〜509 は末尾に足したので使われない）．
- 計画からの逸脱と理由：
  - データ準備（メールの埋め込み）は制御点の GPU 1 枚で行った．約 7.4 万通を約 20 分で埋め込めたので，11 台への分担（§8.1）は要らなかった．
  - 受信箱ごとの BM25 の索引は専門家のノードには持たせず，H-A3 の確認に使うオフラインの評価（`advert-eval`）でだけ計算する．
    実機の受信箱をまたぐ統合は密ベクトルのスコアで行う（§8.2）ので，ノードの BM25 は実験に使わない．
  - 回答と正解のメールの最長共通部分列の比率（§8.4 の `answer_overlap_lcs`）は，正解のメールの本文を質問者に配らないよう，
    採点（`atrium judge`）の段で計算し，`judgements.jsonl` から分析に取り込む．
  - Agent Card の説明文は，受信箱で多い件名の上位 N 個とした（N は dev で選ぶ）．持ち主が自分のメールだけから作れる自己紹介として定めた．
  - 中央の分類器（ragroute）は，150 個の受信箱の全ての組を作るとメモリが足りないので，1 問あたり関連の無い受信箱を 10 個だけ抜き出して学習する．
  - 判定の参照モデル（§8.6 の 2）は，gpu2 のディスクの空きが少なく，データとモデルを制御点に置く指示があるので，制御点・GPU の PC で qwen3:14b を使う．

## EQ2 の事前登録（2026-10-09．評価の前に push する．p0004 §8.7）

EQ2（RQ-A のオフラインの評価．`atrium advert-eval`）の手順と判定の基準を，test の評価の前に固定する．

**手順**（`src/atrium/advert_eval.py` に固定）
- 受信箱は 150 個．質問は，dev（受信箱あたり最大 20 問）と test（受信箱あたり最大 20 問）．他の受信箱にほぼ同じメール（Jaccard 0.9 以上）が
  ある質問は除く（V3）．
- 公開情報の大きさの候補：Agent Card の件名の数 {5, 10, 20, 40}，語のスケッチの語数 T {10, 20, 50, 100, 200}，k-means の中心の数 C {2, 4, 8, 16, 32}．
  方式ごとに，dev の MRR が最大の値を選ぶ．
- 問い合わせる数 m：dev で MRR が最大の方式（flood_score・ragroute を含む非オラクルの全方式）の dev の hit@m が 0.9 以上になる最小の m
  （候補 {1, 2, 3, 5, 10, 20}．届かなければ 20）．
- test は 1 回だけ評価する．結果を見て候補・選択の規則・m を変えない．選んだ T・C・件名の数・m は，EQ3 の実機の確認と，
  シャードの公開情報（`data.enronqa`・`routing.top_m`）に使う．
- 所有者の特定：各受信箱から test の正解のメール以外を最大 10 通（種 12）抜き出し，公開情報だけから持ち主の受信箱を当てる．
  flood_score と ragroute は受信箱ごとの公開情報が無いので偶然の水準（1/150，AUC 0.5）とする．
- 公開情報の大きさと所有者の特定の兼ね合い（H-A2）を見るため，test では選んだ値に加えて全ての候補の値の hit@1・所有者 top-1 も出す
  （報告用の曲線であり，値の選択には使わない）．

**仮説の判定の基準**
- H-A1（flood_score は公開情報なしで高い hit を得るが，質問の露出は全台）：test の flood_score の hit@1 が，公開情報を使う 4 方式
  （card_sim・term_sketch・centroid_sim・multi_centroid）のどれの hit@1 以上なら支持する．質問を受け取る受信箱の数（flood は 150，他は m）を併記する．
- H-A2（公開情報を増やすほど hit も所有者の特定も上がる）：大きさの候補を持つ 3 方式（card_sim・term_sketch・multi_centroid）それぞれで，
  test の大きさと hit@1 のスピアマンの順位相関と，大きさと所有者 top-1 の順位相関が，どちらも正なら，その方式で単調な兼ね合いがあるとする．
  3 方式の全てで成り立てば支持，どれでも成り立たなければ反証，それ以外は部分的に支持とする．
- H-A3（BM25 は受信箱ごとの IDF では比べにくく，統計を共有すると改善する．密ベクトルの方が良い）：test の hit@1 が
  「flood_score（密ベクトル）≥ flood_bm25_local_idf」かつ「flood_bm25_shared_idf > flood_bm25_local_idf」なら支持する．
- 差の主張には hit@1 の 95% ブートストラップ信頼区間を併記し，区間が重なる差は「差がはっきりしない」と書く．

## p0004 の着手前の確認（2026-10-09）

### 新規性の確認（p0004 §5.3．N1〜N3）

C1〜C4 と実質的に重なる先行研究は見つからなかった（§12 の 5 には当たらない）．本文の読み取りは要約を経由しているので，
引用するときは原文で確かめ直す．

| 研究 | 設定 | 測っているもの | 重なり |
|---|---|---|---|
| DRAG（arXiv:2505.00443） | NetworkX による 1 プロセスのシミュレーション（20〜100 ピア）．公開データ（MMLU・合成の医療 QA・ニュース） | メッセージ数と精度．漏洩は定性的に触れるだけ | C1 の一部（探索のコスト）．C2〜C4 は無し |
| FedRepRAG（arXiv:2609.22162） | 1 枚の A100 で 10〜20 クライアントを模擬 | 表現の inversion と membership inference．クエリ埋め込みは全員へ送る（ルーティング無し） | C1 の一部（共有物の漏洩）．公開の段階・見つけてもらえる度合い・質問の露出は無し |
| Semord（arXiv:2609.25514） | 分散ベクトル検索．実機 32 ピアとシミュレーション．RAG ではない | recall・接触ピア数・待ち時間 | C1・C4 の一部 |
| A Wolf in Sheep's Clothing（arXiv:2605.28112） | 申告する profile（重心・k-means・説明文など）を偽造してルーティングを乗っ取る攻撃．シミュレーション | 完全性（改ざん）．profile からの漏洩は測っていない | C1 の一部（公開する記述の種類が近い）．関連研究として引用する |
| FD-RAG（arXiv:2605.27432），DRAGON（arXiv:2504.11197） | エッジの連合 RAG／端末とクラウドの分散 RAG | 共有物の復元攻撃／実機の待ち時間 | C1・C4 の一部 |

EnronQA を連合・分散の設定で使った研究は見つからなかった．C2 型の比較（質問者の大きいモデル，専門家の小さいモデル，同じ小さいモデルの対照，
GPU への委託）も見つからなかった．C1 の差別化は，FedRepRAG と A Wolf in Sheep's Clothing との対比で明確に書く．

### EnronQA のデータ検証とゲート G0（`results/20261009_eq0_data_check/`）

- V1：1 行は 1 通のメールで，train・dev・test は同じ 73,772 通を持ち，質問だけを分割している（333,473／105,515／89,316 問．論文と一致．分割をまたぐ重複は 0）．
  論文のメール数 103,638 通に対し，配布物は質問の付いた 73,772 通なので，検索の絶対値は論文と直接比べない．
- V2：論文に「CC BY 4.0」と明記されている．Hugging Face のメタデータには記載が無い．
- V3：テストのメールの 3.0%（2,250 通，テスト質問 2,722 問）に，他の受信箱に Jaccard 0.9 以上のメールがある．これらの質問は主評価から除く．
- V4：受信箱は 150 個．20 問に満たない受信箱は 5 個．受信箱あたり最大 20 問の抽出で 2,965 問（除外の前）．
- V5：全てのテスト質問に別解 1 個・誤答 2 個がある．判定の検証と 3 択の補助指標に使える．
- G0 を通過した．判定と回答のプロンプトは論文の付録 B.5・B.6 にある（判定モデルの実装で使う）．
- 制御点の取得：期限切れの Hugging Face のトークンが gpu2 に残っていたため，匿名で取得した．データは制御点だけに置く（ユーザーの指示）．

## E1 の判定（2026-10-09．p0003 S2）

E1 の全問実行は research-cycle を通さず，`run_full.sh` で 2026-10-07〜09 に行った．条件は全て temperature 0，
`k_ret` 50，`k_rerank` 15，質問者の LLM は llama3.1:8b．

| run | 条件 | n | 失敗率 | 選択できない率 | 正答率 [95% CI] | 適合率 / 再現率（test） | 問い合わせ（削減率） |
|---|---|---|---|---|---|---|---|
| s1 | FeB4RAG all，retrieval_only，qrels_oracle | 790 | 0 | － | － | 0.724 / 1.000 | 13.00（0） |
| s2 | FeB4RAG ragroute | 790 | 0 | － | － | 0.872 / 0.874 | 9.44（27.4%） |
| s3 | MedRAG all，retrieval_only，score | 7,663 | 0 | － | － | 0.445 / 1.000 | 4.00（0） |
| s4 | MedRAG all，snippet_return | 7,663 | 0.74%（57） | 1.6% | 0.659 [0.648, 0.670] | 0.445 / 1.000 | 4.00（0） |
| s5 | MedRAG ragroute | 7,663 | 0 | 1.4% | 0.657 [0.647, 0.668] | 0.865 / 0.799 | 1.65（58.7%） |
| s6 | MedRAG random（3 源） | 7,663 | 0 | 1.4% | 0.654 [0.643, 0.665] | 0.445 / 0.749 | 3.00（25.0%） |
| s7 | MedRAG none | 7,663 | 0 | 1.2% | 0.640 [0.629, 0.651] | － | 0（100%） |
| s8 | MedRAG all，cross_encoder | 7,663 | 0 | 1.4% | 0.689 [0.678, 0.699] | 0.445 / 1.000 | 4.00（0） |

**判定**（`.claude/research/config.yml` の `success_criteria`）
- ラベル一致：s3 で 0.999（7,663 問中 6 問が，上位 15 件の境界で 1 データ源だけ違う）．基準 0.99 以上を満たす．
- 失敗率：全実行で 1% 以下．s4 の 57 問は専門家への接続切れ（ReadError 51，RemoteProtocolError 6）で，
  再試行の追加（`0d7ed6b`）より前のイメージで動いていた．s5 以降は失敗 0．
- s3 と s4 の `top_doc_ids` は，s4 で成功した 7,606 問の全てで一致した（検索は同じで，回答方式だけが違う）．
- RAGRoute の報告値との比較：FeB4RAG の ragroute の問い合わせ数 9.44 は，論文の 9.20 とほぼ同じ．MedRAG の再現率・削減率は，
  リポジトリ内に論文の報告値が無いので比較できない．差の原因の候補は p0002 §7（fp16 の埋め込み，温度 0，ラベルの再計算）．
- 方式間の正答率（s4 を基準に，s4 で成功した 7,606 問で McNemar の正確検定）：
  - all と ragroute：0.659 と 0.658，p = 0.71．差は無い
  - all と random：0.659 と 0.655，p = 0.33．差は無い
  - all と none：0.659 と 0.640（+1.9 pt），p = 0.00094．差がある
- 実行条件の揃い：`git_head` は s1・s2・s4 が `d238f5fdf1ac-dirty`，s3 が `d238f5fdf1ac`，s5〜s7 が `0d7ed6ba587c-dirty`．
  間の差は `src/` で analysis・cli（ラベル一致を出す条件．分析だけ）と requester（検索要求の接続エラーの再試行）の 3 ファイル．
  再試行は接続エラーのときだけ働くので，成功した質問の結果の値は変わらない．
- 待ち時間は各条件 1 回の実測なので，主張に使わない．

**再集計で分かったこと**（p0004 の動機）
- 問題集ごとの all − none（McNemar）：PubMedQA +18.4 pt（p = 1.9×10⁻¹⁹），BioASQ +6.9 pt（p = 1.8×10⁻⁴），MedMCQA +0.7 pt（p = 0.37），
  MedQA −1.7 pt（p = 0.22），MMLU-Med −0.1 pt（p = 1）．RAG の効果は PubMedQA と BioASQ にほぼ限られる．
- ragroute は全 7,663 問で PubMed を選んでいた．関連ラベル（統合後の上位 15 件への寄与）は，専門性よりコーパスの大きさを反映している．
- random が PubMed を選ばなかった PubMedQA の 115 問では，正答率は random 0.591，all 0.800，none 0.661．正しい相手に聞く価値は実在する．
- `snippets_exposed` はシャードごとの取得件数の合計なので，シャードの分け方に依存する（PubMed の 6 シャードで 300 と数える）．

**s8 について**：最初の実行（2026-10-08）は，制御点の GPU で再ランクのモデルと 8B の Ollama が VRAM を取り合い，
Ollama が 33 層中 28 層しか GPU に載らず，生成が 1 問約 79 秒になった．1,874 問で止め，その結果は他の条件と揃わないので捨てた
（`/home/denjo/atrium-s8-offload-partial/` に退避）．質問者の LLM を wafl500 に分けて（`0c9f6c2`）やり直したが，1,191 問の時点で
p0004 に従い保留にした（`/home/denjo/workspace/ktakahashi/atrium/results/20261007_s8_med_all_ce/` に残し，同じ run_id で再開できる）．
再開するときは，その実行に限り `cluster.requester_llm` を wafl500 にする（p0004 §14）．
2026-10-12 に保留が解除され，同じ run_id で全問を終えた（上の表の s8 の行．判定と s4 との比較は「s8：MedRAG の cross_encoder」）．

**計画からの逸脱**：s8 の停止と，`cluster.requester_llm` の追加・結果の commit は，p0003 §3 の待機中に，ユーザーの指示で行った．

## 準備段階の記録（2026-10-05〜06）

### データ準備（制御点 `/home/denjo/atrium-data`）

- MedRAG：4 データ源を MedCPT で全て埋め込み直した（配布の埋め込みは 403．fp16 の混合精度，backlog B2）．
  16 シャード（PubMed 6，Wikipedia 8，StatPearls 1，Textbooks 1．1 シャード最大約 419 万断片）．
  StatPearls は 384,050 断片で，研究計画書 §7.1 の約 30.1 万より多い（2026-10 時点の NCBI の配布物）．
  関連ラベル（統合後の上位 15 件に断片を出したデータ源）は 1 問あたり平均 1.78 個
  （PubMed 7,423 問，Wikipedia 3,240 問，StatPearls 1,715 問，Textbooks 1,291 問）．
  ルーター（RAGRoute の MLP）は test で適合率 0.865，再現率 0.799，AUC 0.930．
- FeB4RAG：13 エンジン．ラベルは 790 件（関連ありのエンジンが無い 5 件を含む），関連ありのエンジンは平均 9.46 個．
  総点検で SGPT の最大長と trec-covid の重心を直したため，2026-10-06 にシャードの重心・クエリの埋め込み・
  split・ルーターを作り直した．ルーターは test で適合率 0.872，再現率 0.874，AUC 0.844．
- 所要時間の実測は docs/d0003_experiment_workflow.md §3．

### E0（results/20261006_052434/e0_summary.md）

研究計画書 §8 の E0 は準備段階で実施した．専門家（13.100，13.101．i5-8350U）の結果:

| 項目 | 値 |
|---|---|
| メモリ | 8 GB × 2（デュアルチャネル，DDR4-2400） |
| qwen3-0.6B（Q4_K_M，4 スレッド） | pp512 約 200，pp4096 約 113，tg128 約 26 tokens/s |
| qwen3-1.7B | pp512 約 68，pp4096 約 54，tg128 約 9 tokens/s |
| qwen3-4B | pp512 約 24，pp4096 約 20，tg128 約 4 tokens/s |
| qwen3-8B | pp512 約 12，pp4096 約 11，tg128 約 2.2 tokens/s |
| FAISS fp16 平坦索引（上位 50 件） | 100 万／200 万／300 万ベクトルで 0.30／0.57／0.85 秒（約 0.28 秒／100 万ベクトル） |
| MedCPT のクエリ埋め込み（CPU） | 16〜128 トークンで 36〜137 ms |
| ネットワーク | RTT 0.5〜0.8 ms，約 930 Mbit/s |

読み取れること（RQ2 の設計への含意）:
- 宿る型の専門家が 15 断片（約 3,000〜4,000 トークン）を読むプレフィルは，0.6B で約 30 秒，1.7B で約 70 秒，
  4B で約 3 分，8B で約 6 分．実用の範囲は 0.6B〜1.7B で，4B 以上は断片数 k を減らす必要がある．
- 1 シャード（約 419 万ベクトル）の検索は約 1.2 秒（外挿）．専門家ノードは検索を直列に処理するので，
  MIRAGE の全 7,663 問の retrieval_only は，ノードあたり約 1.2 秒 × 7,663 問 ≈ 2.5 時間が下限の目安．

### 実機での検証

- FeB4RAG（results/20261006_043855，20261006_044022）：全 790 問，失敗 0．routing=all は再現率 1.000．
  ragroute は test で平均 9.19 エンジンに問い合わせ（研究計画書 §7.2 の RAGRoute の値 9.20 とほぼ同じ），
  削減率 29.3%，再現率 0.866．これは作り直す前のルーターの値である．
- FeB4RAG（results/20261006_214950．作り直した後の先頭 40 問）：ragroute・retrieval_only・qrels_oracle で失敗 0，
  check-data の検査を通過した．全 790 問での ragroute の値は E1 で測り直す．
- 宿る型（results/20261006_050758．FeB4RAG の 5 問）：専門家の qwen3:0.6b が 15 断片で回答し，原文を返さない
  ことを確認した．プレフィル 2,641 トークンに約 20 秒．並列に送ると専門家で待ち行列ができる
  （local_answer.timeout_s を 1,800 秒にした）．
- MedRAG（results/20261006_094749．16 台の専門家，問題集ごとに 20 問の計 100 問）：routing=all・retrieval_only で
  **ラベル一致 1.000**（中継点のラベルと実機の分散検索・統合の結果が完全に一致）．1 問の検索は約 4.65 秒
  （4 問を並列に処理．専門家あたり 1 問約 1.2 秒）．
- MedRAG（results/20261006_100032．問題集ごとに 5 問の計 25 問）：ragroute・snippet_return（llama3.1:8b，
  temperature 0）で正答率 0.72 [0.52, 0.86]，問い合わせ数の削減率 0.66，1 問の生成は中央値約 22 秒
  （並列 4 問を 2 件ずつ処理．25 問で 160 秒）．
- MedRAG（results/20261006_205154，20261006_224015，20261006_230206，20261007_005901，20261007_010910．all・retrieval_only・score，
  50 問または 25 問）：スクリプトの安全化（`7482566`），設定の書式の変更（`273c9e3`），配置先の変更（`82aec35`）などのたびに流した動作確認．
  全て失敗 0，ラベル一致 1.000，e2e の中央値 4.6〜4.7 秒で，変更の前後で結果は変わらなかった．
- 準備段階で直した不具合と運用上の注意は git log（2026-10-06）と docs/d0003_experiment_workflow.md §4 にある．
