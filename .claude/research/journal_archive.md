## Iteration 45: 持ち主の姓を含む質問を除いたときの中央との差

**位置づけ**：Iteration 44 の評価（backlog B144 [auto-decided]）が，config.yml の levers の d0010 節の順 2 `d0010.E1_surname_split`（値 `abc_groups`）を次のレバーに決めた（levers に登録済みを確かめた）．**既存の results の再集計**で，実機・GPU は使わない（運用ルール 13）．d0010 の E1 節と §G.1 の表に着手を書いた（運用ルール 16）．**この項目は記述であり，判定は無い**（d0010 E1「判定：なし」）．この節が事前登録である．rc-executor は集計の前に，この節と集計のスクリプトを同じ commit に入れる．

### 調査で分かったこと

**(1) repo の記録（事実．全て手元のファイルで確かめた）**
- 分類の関数：`src/atrium/header_eval.py` の `classify_question(question, surname, name_words)`．A＝持ち主の姓（受信箱名の `-` より前．`owner_surname`．3 文字以上の制限は `MIN_TERM_LENGTH`）を単語として含む（大文字小文字を問わない），B＝A でなく，大文字で始まる語が `address_words` の名前の語（全 150 受信箱の `Sender:`・`Recipients:` のアドレスの @ より前の語）に一致，C＝どちらでもない．
- Iteration 2 の test の群の大きさ（`results/20261014_iter2_header_eval/metrics.json` の `r2.group_sizes`）：**A 757・B 1,880・C 303**（計 2,940．A は 25.7%．d0010 のコメントの「26%」はこれ）．B は enron・energy・houston のような人名でない固有名詞を大量に拾う（journal_archive の Iteration 2 の分析）．→ 主の読みは **A と A 以外（B+C）** に置き，B・C の別は参考にとどめる．
- 同じ Iteration 2 の持ち主の発見（参考．ルーティングの方式は今の主構成ではない）：centroid_probe の hit@2 は A 0.939・A 以外 0.699，flood_score は 0.933・0.760（journal_archive の Iteration 2）．→ A 群は持ち主を見つけやすい．
- **test（p0007）**：P2P＝`results/p0007_a6_test`（A6．選択 R3′ は派生 `results/p0007_a6_test_R3p`），中央＝`results/p0007_a5_c1_rrf_ce`（C1-RRF-CE）．全体の差は `results/p0007_a6_verdict/verdict.json` で **−0.023477**（対応のある 2,939 問．P2P 0.774073・中央 0.797550，区間 [−0.0391, −0.0075]）．分解は `results/p0007_a6_live/a6_report_vs_c1_rrf_ce.json` の `segments_rule`（n 2,940．失敗は不正解）：(a) 持ち主が候補の外 6.84%・寄与 −0.0221，(b) 持ち主の候補を選んだ 86.56%・+0.0139，(c) 持ち主は候補にあるが選ばない 6.60%・−0.0156．数え方は `a6_report.py` の `segments`（`select_eval.apply_rule` の `owner_in`・`chosen_owner`）．
- **H（d0009 A3）**：P2P＝`results/d0009_a3_p{1,2,3}_R3p`（R3′．3 回），中央＝`results/d0009_a3_c{1,2,3}`（3 回）．全 6 回で成功し判定の付いた 2,860 問で **Δ −0.009790**，2 段のブートストラップの区間 [−0.02646, +0.00653]（`results/d0009_a3_rerun_variance/verdict.json`・`rerun_variance.json`）．実行ごとの正答率は P 0.7185・0.7182・0.7192，C 0.7248・0.7297・0.7308．区間の実装は `src/atrium/rerun_variance.py` の `build_matrices`・`two_stage_bootstrap`（問の列を群で絞って同じ関数に渡せる）．V2 は p1 にだけ派生がある（`results/d0009_a3_p1_V2`）．
- **Q（Iteration 41・42）**：V2 の両腕は `results/d0009_b3ic_q_{base,new}_V2`（Iteration 41．new＝ce50）と `results/d0009_b3ic42_q_{base,new}_V2`（Iteration 42．new＝bm25）．各 5,669 問（holdout 2,862・holdout2 2,807）．V2 の正答率：41 base 0.733110・ce50 0.765391，42 base 0.732581・bm25 0.766273（`results/d0009_b3_inbox_context{,_bm25}/inbox_context.json` の `accuracy.V2.Q`）．41 と 42 の base の正誤は 5,663 / 5,669 問で一致し，全く同じではない（42 の base の生成の一部が作り直されたため．別の腕として扱う）．
- **中央の Q の実行は無い**．中央の実行は H（`d0009_a3_c1〜c3`）だけで，H2 の中央は無い（`results/` を確かめた）．Q の qid のうち holdout の 2,862 問は H の qid と一致する．→ d0010 E1 の「中央の Q の実行が無ければ H だけ」に従い，**Q の P2P と中央の差は Q ∩ H（holdout の部分）だけ**で出す．群ごとの正答率・hit@3・分解は Q の全体でも出す（中央なし）．
- 問の本文と受信箱の名前は制御点 wafl-ctrl5 のデータディレクトリ（config.yaml の `data.data_dir`）にあり，gpu4 には無い．`results.jsonl` に質問の本文は無い（`gold` はある）．→ 分類は wafl-ctrl5 の CPU で `advert_eval.load_inboxes`・`load_questions`（`data_enronqa.QUESTION_FILES` の `test`・`holdout`・`holdout2`）を使って行い，qid → 群の表を results に保存してから，残りの集計は gpu4 で行ってよい．
- 既知の集計の落とし穴：B143 で，対応ありの集計を位置で組にしていたため値がずれた（X5）．Q の派生の実行は腕によって問の順が違いうるので，**全ての組は qid で作る**．

**(2) 外部の情報**
- 今回の phase 1 で tavily の検索（EnronQA の質問の作り方，部分集団の解析の報告の指針）を試みたが，自動の許可の判定で拒否され，実施していない（回避はしていない）．以下は過去の journal に出典付きで記録された事実だけを使う．
- EnronQA の質問は，1 通のメールを特定できるほど具体的に作られている（Ryan et al., 2025，"EnronQA"，https://arxiv.org/html/2505.00263v1 ．Iteration 41・42 の調査で確認済み．事実）．持ち主の姓が質問に入るのは，この作り方の帰結と読める（推測）．
- 部分集団の解析は，事前に群と量を決め，群の間の差を主張するなら交互作用の検定を使い，群ごとの区間だけで「この群では差がある・無い」と結論しない，というのが医学統計の一般的な指針である（Wang et al., "Statistics in Medicine — Reporting of Subgroup Analyses in Clinical Trials", NEJM 2007 が代表．**今回は原典を確かめていない**ので，報告書に引く前に原典で題・年を確かめる）．→ 本項目では群と量を事前に固定し，群の間の比較には判定を置かない．

### 仮説（記述の見込み．判定に使わない）

A 群（持ち主の姓を含む問）は P2P が持ち主を見つけやすい（hit@3 が高く，分解の (a) が小さい）ので，P2P と中央の差は A 群で小さく，A 以外（B+C）で大きい（より負）．したがって「A 群を除いた差」は全体の差（test −0.0235，H −0.0098）より負の側に寄る．見込み（推測）：test の A 以外の差は −0.03 前後，A 群は 0 〜 −0.01．A 群の hit@3 は 0.95 以上，A 以外は 0.90 前後．中央も A 群の方が正答率が高い可能性がある（質問が具体的なため）ので，差が群で変わらない可能性もある．

### 単一レバー

**P2P と中央の差の報告の単位** を **全問の 1 つの値（今）** から **`classify_question` の群（A・B・C と，A 以外＝B+C）ごとの値（値 `abc_groups`）** へ替える．新しい実行・採点・判定の呼び出しは無い．

### 固定する構成（全て既存の results のまま．作り直さない）

- 分類：`classify_question` をそのまま使う（引数の `name_words` は Iteration 2 と同じく全 150 受信箱の `address_words` の名前の語，`surname` は gold の受信箱の `owner_surname`）．関数・規則は変えない．
- test：P2P＝`p0007_a6_test`（R3′．差は `p0007_a6_verdict` と同じ対応のある問，分解は `a6_report.segments` と同じ数え方），中央＝`p0007_a5_c1_rrf_ce`．
- H：P2P＝`d0009_a3_p{1,2,3}_R3p`，中央＝`d0009_a3_c{1,2,3}`（`rerun_variance.build_matrices` の 2,860 問）．参考に V2（`d0009_a3_p1_V2` の 1 回と中央 3 回）．
- Q：V2 の 4 腕（`d0009_b3ic_q_{base,new}_V2`，`d0009_b3ic42_q_{base,new}_V2`）．中央との差は Q ∩ H の 2,862 問（中央は c1〜c3）だけ．
- 区間：H は `rerun_variance.two_stage_bootstrap`（10,000 回・種 12．問の列を群で絞る）．test と Q ∩ H の 1 回の P2P の比較は，問だけのブートストラップ（`verdict.paired_bootstrap_ci`．10,000 回・種 12）と明記し，H の再実行の揺れ（同じ設定の 2 回の差の絶対値の最大．`rerun_variance.json` の `same_config_pairs`）を併記する（d0010 §2.3）．Q ∩ H の中央は 3 回の平均の正誤（問ごとの 0〜1 の値）を使う，または `two_stage_bootstrap` に P 1 回・C 3 回を渡す（後者を主とする．P の 1 回は重み 1 のまま）．

### 出す量（群 ∈ {A, B, C, A 以外（B+C）, 全体}．全て記述）

1. 群の大きさ（問の数・割合）．test・H・H2・Q ごと．
2. P2P の正答率，中央の正答率，差（P2P − 中央）と 95% 区間（上の作り方）．**主の数値は「A 以外（B+C）の差」**（d0010 E1「A 群を除いた差を主の数値として報告書に入れる」）．
3. 持ち主の特定 hit@3：P2P の候補の 3 受信箱に持ち主が入る割合（`owner_in`．`owner_m` = 3 なので分解の 1 − (a) の割合と同じ）．H は 3 回の平均と幅，Q は腕ごと．
4. 分解：(a) `owner_in` でない，(b) 持ち主の候補を選んだ，(c) 持ち主は入るが選ばない，の割合・P2P と中央の正答率・差への寄与（割合 × 正答率の差．test は `a6_report.segments` と同じ式）．Q は選択 V2 の区分（`select_eval.segment_table`），中央との寄与は Q ∩ H だけ．
5. 参考：群の間の差の差（A − A 以外）の点推定と，問のブートストラップの区間（**判定には使わない**）．

### 成功条件（事前登録．記述の項目なので「完了・未完了」で判定する）

**H の 2 段のブートストラップの区間・test と Q の問だけの区間は全て記述であり，判定ではない．非劣性・優越の判定は行わない．** d0010 §2.2（運用ルール 19）の「d0010 の新しい判定には H・H2・Q を使わない」には，判定を置かないので当たらない．

完了の条件（全て満たして「完了」）：
- (G-CLS) test の群の大きさが Iteration 2 と完全に一致する（A 757・B 1,880・C 303）．一致しなければ分類の入力（名前の語・受信箱の名前）が違うので，集計に進まず原因を記録する．
- (G-TOT) 群の値を問の数で重みづけて合わせた値が，既存の全体の値と 1e-9 以内で一致する：test の差 −0.023477373（`p0007_a6_verdict`，2,939 問）と分解の寄与（`a6_report_vs_c1_rrf_ce.json` の `segments_rule`），H の Δ −0.009790210（2,860 問）と実行ごとの正答率，Q の 4 腕の V2 の正答率（0.733110・0.765391・0.732581・0.766273）．
- (G-QID) 全ての組（P2P と中央，腕どうし）は qid で作り，組にした問の数を記録する（位置で組にしない．B143 の X5）．
- (1) 上の「出す量」1〜4 が test・H・Q（中央との差は Q ∩ H）の全ての群で埋まる（群が空なら n 0 と書く）．
- (2) 出力：`scripts/d0010/e1_surname_split.py`（新規．冒頭に責務と使い方）と `results/d0010_e1_surname_split/`（`question_groups.jsonl`＝qid・split・群・一致した語，`e1_groups.json`，`analysis_report.md`）．既存の results・`src/` の関数は変えない（必要な関数は import して使う）．
- (3) `analysis_report.md` と journal の「実行済み」に，「A 以外の差」を test・H で並べ，全体の差との違いと，B 群が固有名詞を広く拾う限界，Q は中央が H だけであることを書く．
- (4) 新しいスクリプトに単体の試験は要さないが，`mise run check`（ruff・mypy・既存の試験）を通す．

ノイズの見積もり（記述の読み方の目安）：H の同じ設定の流し直しの差は最大で約 0.006（P の 3 回の幅 0.001，C の 3 回の幅 0.006）．test の全体の差の区間の半幅は約 0.016（2,939 問）なので，A 群（約 760 問）は約 ±0.03，A 以外（約 2,180 問）は約 ±0.019 と見込む（問の数の平方根で拡大した推測）．群の間の差の差がこの幅に収まるなら「群で差が変わるとは言えない」と書く．

### 期待効果

d0010 §J の主題 E の「回答の完成」の 1 つ（E1）が揃う．報告書には「A 群を除いた差」を主の数値として入れられる．所要は半日．wafl-ctrl5 の CPU で分類（データの読み込みを含め数分の見込み），残りは gpu4 の CPU．GPU・実機の経路は使わない．

### Iteration 45 実装・集計（rc-executor．2026-12-19）

- 新規 `scripts/d0010/e1_surname_split.py`（`classify`・`aggregate`）と `results/d0010_e1_surname_split/`（question_groups.jsonl 8,609 行・e1_groups.json・analysis_report.md）．既存の src・results・config.yaml は不変．分類は wafl-ctrl5 の CPU，集計はローカルの CPU（GPU・実機は不使用）．
- ゲート: G-CLS 通過（test の A 757・B 1,880・C 303 と完全一致），G-TOT 通過（15 項目で最大差 2.0e-16），G-QID 通過（正誤の不一致 0）．
- 差（P2P − 中央，記述）: test の A −0.0225・A 以外 −0.0238・全体 −0.0235，H の A −0.0222・A 以外 −0.0058・全体 −0.0098．hit@3 は test の A 1.0000・A 以外 0.9079．
- `mise run check` は 1 回目に `tests/test_node_workers.py` の 1 件が落ち，単独の再実行では通った（原因は未確認．今回の変更との関係は推測）．commit は未実施（事前登録の journal とスクリプトの commit が集計の実行より後になる．rc-evaluator が扱う）．

### Iteration 45 実行済み

**判定：完了**（記述の項目．非劣性・優越の判定は無い）．レバー `d0010.E1_surname_split`（値 `abc_groups`）を閉じた．

**変更**：新規 `scripts/d0010/e1_surname_split.py`（`classify`・`aggregate`）と `results/d0010_e1_surname_split/`（`question_groups.jsonl` 8,609 行・`e1_groups.json`・`analysis_report.md`）（rc-executor）．rc-evaluator は，スクリプトの mypy の指摘 3 件（`weighted_sum` の戻り値が Any，ループの中の lambda の型を推論できない 2 件）を直した（`float()` で包み，lambda を型付きの入れ子の関数にした．計算は同じ）．直した後に `aggregate` を流し直し，`e1_groups.json`・`analysis_report.md`・`question_groups.jsonl` が直す前と **バイト単位で同じ**であることを `cmp` で確かめた．加えて `docs/d0010_feedback_response.md` の E1 節に「完了」，§G.1 の状態，config.yml の E1 の note に完了を書いた．`src/`・既存の results・`config.yaml` は不変．

**成功条件の独立の確認（rc-evaluator．元の judgements と JSON を自分で読み直した）**：
- (G-CLS) 満たす．`question_groups.jsonl` の test は A 757・B 1,880・C 303（Iteration 2 と一致）．holdout は 690・1,856・316，holdout2 は 659・1,863・285．
- (G-TOT) 満たす．`e1_groups.json` の `gates.G_TOT` の 15 項目で最大の差 2.0e-16．期待の値の出所を確かめた：test の差は `p0007_a6_verdict/verdict.json` の `difference` −0.023477373256209595（スクリプトの定数と同じ），分解の寄与は `a6_report_vs_c1_rrf_ce.json` をその場で読む，H の実行ごとの正答率は `rerun_variance.json` をその場で読む，Q の 4 腕は `inbox_context.json` の `accuracy.V2.Q`（0.733110・0.765391・0.732581・0.766273 を確かめた）．
- (G-QID) 満たす．独立の計算（`judgements.jsonl` を qid の辞書で読み，群で分けて平均の差を取る）で，test は 2,939 問で A −0.022457・A 以外 −0.023831・全体 −0.023477，H は `rerun_variance.read_outcomes` の共通の 2,860 問で A −0.022222・A 以外 −0.005837・全体 −0.009790 となり，報告の値と全て一致した．なお H の judgements の共通部分は 2,861 問で，1 問は results.jsonl の失敗により `read_outcomes` で除かれる（A 以外の群．既存の 2,860 問の定義どおり）．
- (1) 満たす．出す量 1〜4 が test・H・Q（中央との差は Q ∩ H の 2,860 問）の全ての群で埋まる．H2 は群の大きさだけ（中央も P2P の R3′ も無い．事前登録の (1) は H2 の差を求めていない）．
- (2) 満たす．出力の場所と名前は事前登録どおり．スクリプトの冒頭に責務と使い方がある．
- (3) 満たす．`analysis_report.md` の「主の数値」と「読み方の限界」に，A 以外の差（test・H），全体の差，B 群が固有名詞を広く拾う限界，Q の中央は H だけであることがある．この節の「結果」にも並べる．
- (4) 満たす．rc-evaluator が `mise run check` を最初から通しで流し，ruff・format・mypy（85 ファイル）・pytest 1,243 件が全て通った（56 秒）．rc-executor の 1 回目の `tests/test_node_workers.py` の 1 件の失敗は再現しなかった．原因は未確認（今回の変更は `scripts/` と `results/` だけで，`src/`・`tests/` に触れていないので，今回の変更が原因である見込みは低い．推測）．`scripts/` は check の対象外だが，新しいスクリプトは個別に ruff・format・mypy を通した．

**事前登録の手順からの逸脱（事実と影響）**：事前登録は「集計の前に，この節と集計のスクリプトを同じ commit に入れる」としたが，集計の前に commit していない．journal・スクリプト・集計の結果は，この Iteration の 1 つの commit に一緒に入る．したがって「群・量・ゲートを集計の前に決めた」ことは git の履歴では示せず，journal の事前登録の節（群・出す量・ゲート・ノイズの目安）とスクリプトの内容（ゲートの期待の値は事前登録の値と同じ）に依る．影響は小さいと判断する：判定を置かない記述の項目であり，群の定義（`classify_question`）と比べる results は事前登録の前から固定されていて，集計の後に選べる自由度は「どの量を主に置くか」だけで，それは d0010 E1（2026-11-13 の commit 済みの文書）が「A 群を除いた差」と決めている．同じ逸脱を防ぐため，次からは rc-researcher の phase 1 の終わりに事前登録の節だけを commit する（下の学び）．

**結果（P2P − 中央．全て記述）**：

| 集合 | A（姓を含む） | A 以外（B+C．主の数値） | 全体 | 差の差（A − A 以外．参考） |
|---|---:|---:|---:|---:|
| test（R3′ 対 C1-RRF-CE．問だけの区間） | −0.0225 [−0.0542, +0.0092]（n 757） | **−0.0238 [−0.0431, −0.0055]**（n 2,182） | −0.0235 [−0.0391, −0.0075] | +0.0014 [−0.0346, +0.0375] |
| H（R3′ 3 回 対 中央 3 回．2 段の区間） | −0.0222 [−0.0556, +0.0106]（n 690） | **−0.0058 [−0.0244, +0.0128]**（n 2,170） | −0.0098 [−0.0265, +0.0065] | （R3′ は未出力．V2 の 1 回で −0.0164 [−0.0535, +0.0204]） |

- 持ち主の特定 hit@3：test の A 1.0000・A 以外 0.9079（B 0.9309・C 0.7657），H の A 0.9942・A 以外 0.9129．
- test の分解の寄与：A は (a) 0・(b) −0.0106・(c) −0.0119，A 以外は (a) −0.0298・(b) +0.0224・(c) −0.0169．H の A は (a) −0.0010・(b) −0.0082・(c) −0.0130，A 以外は (a) −0.0258・(b) +0.0266・(c) −0.0066．
- C 群（約 10%）が最も弱い：test −0.0297，H −0.0519（区間はともに 0 を含む．hit@3 は 0.766・0.765 で (a) が 23% ある）．
- Q ∩ H（V2．P 1 回・中央 3 回）の A 以外の差：41_base +0.0057・41_ce50 +0.0260・42_base +0.0052・42_bm25 +0.0292．ce50・bm25 は P2P だけに入れた改良であり，公平な比較ではない（d0010 E3 で扱う）．

**ノイズと信号**：H の同じ設定の流し直しの揺れは P 0.0010・C 0.0059．群の間の差の差は test で +0.0014（区間の半幅 約 0.036），H の V2 で −0.0164（半幅 約 0.037）で，いずれも区間の幅に比べて小さく，**群で差が変わるとは言えない**．事前登録の幅の見込み（A ±0.03・A 以外 ±0.019）は，実際の半幅（test の A 0.032・A 以外 0.019）とほぼ同じだった．

**仮説との一致・不一致**：
- 一致：A 群は持ち主を見つけやすい（hit@3 が test 1.000・H 0.994，A 以外 0.91 前後．見込みの 0.95 以上・0.90 前後どおり）．
- 不一致：「A 以外の差は全体より負に寄る（test −0.03 前後，A は 0〜−0.01）」は支持されない．test では A と A 以外の差はほぼ同じ（−0.0225・−0.0238），H では A 以外の方が 0 に近い（−0.0058．全体 −0.0098）．A 群は (a) が 0 になる代わりに (b) と (c) が負で，A 以外は (a) の損を (b) の得が打ち消す．「持ち主の姓を含む 26% の質問が P2P の差を小さく見せている」という懸念は，この 2 つの集合では当たらない（区間の幅の範囲で）．
- 想定外の挙動：なし（言語崩れ・発散などの実行の問題は無い．再集計のみ）．

**学び**：
- 持ち主が確実に見つかる A 群（test の hit@3 1.000）でも P2P は中央より −0.022 低く，その損は (b)（持ち主の候補を選んだのに中央より低い．0.808 対 0.819）と (c)（持ち主が候補にあるのに選ばない．3.0% の問で 0.261 対 0.652）から来る．つまり「本質的な代償（持ち主の特定．(a)）」が 0 の群でも「設計の代償（選択と文脈）」が残る．これは d0010 E4（代償の区別）の直接の材料になる（推測を含まない数値．E4 の着手時に引く）．
- A 以外では (b) の寄与が正（test +0.022・H +0.027）で，持ち主の受信箱だけの文脈が中央の全体の検索より良い．A 群ではこの得が無い（−0.011・−0.008）．質問が姓を含むと中央の検索も持ち主のメールに寄りやすい，という読みはありうるが，確かめていない（推測）．
- 事前登録の「集計の前に commit」は，phase 1（rc-researcher）が journal を書いた時点で commit しないと，phase 2 の rc-executor が集計を先に流してしまい守られない．事前登録を git で示したい項目は，phase 1 の終わりに journal の事前登録の節だけを commit する手順にする（backlog B145 (c)）．
- H の judgements の共通部分（2,861 問）と `read_outcomes` の共通部分（2,860 問）は 1 問違う．H の集計を自前で書くときは `read_outcomes` を使う．

**次**：d0010 §G.1 の順 3 `d0010.E2_decomposition_flows`（値 `flow_agnostic`．再集計）．backlog B145．

## Iteration 44: P2P 構成の脅威モデルを文書にまとめる

**位置づけ**：Iteration 43 の評価（backlog B143 [auto-decided]）が，config.yml の levers の d0010 節の順 1 `d0010.A1_threat_model`（値 `document`）を次のレバーに決めた（d0010 §G.1 の順 1．levers に登録済みであることを確かめた）．**文書の項目**であり，実験・GPU・ホストを使わない（config の note どおり）．d0010 の A1 節と §G.1 の表に着手を書いた（運用ルール 16）．この節が文書の作業の事前の取り決めである．

### 調査で分かったこと

**(1) repo の記録の確認（事実）**
- `docs/d0001_architecture.md` は §1〜§7（役割・データの流れ・API・1 問の処理・ルーティング・配置・容量）で，脅威モデルの節は無い．冒頭の説明は「どのホストで何をし，データがどう流れるか」だけである．
- d0010 A1 は報告書の「第 7 章（`docs/d0008` §7.4）」にも入れるとするが，**`docs/d0008_report_outline.md` に §7.4 は無い**（§7 は 7.1〜7.3．プライバシーは §4.4，妥当性への脅威は §8.2，露出の細部は付録 C.4）．§8.2 は既に「攻撃への耐性は測っていない」と書く．
- 境界を越えるものと既存の測定（引用元）：
  - 公開情報（語の統計 V = 64,000・重心・Agent Card．`bm25_stats.npz` は追加の公開なし．d0001 §5）．公開情報だけからの持ち主の特定 top-1：重心 0.526・語の統計 0.635・両方 0.726（d0008 §7.2，d0009 の §「改良の際は」，`results/20261014_t2_owner_eval` ほか．引用の際は元の results を確かめる）．
  - probe：質問の語（平均 21 語）と IDF・クエリ埋め込みが 1 段目で選んだ 24 台へ平文で渡る．**この露出は数えていない**（d0008 付録 C.4）．
  - 文脈：主構成（`owner_answer`・m = 3・k 5）で 1 問 15 通が質問者へ渡る（cross-encoder の採点のため）．委託先（GPU の PC）へ渡る 5 通は同じ候補の文書なので，委託先にだけ渡る文書は 0 通（d0009 A4．Iteration 32．`results/d0009_a4_exposure/`）．重複なしの露出は test 2,939 問で 37.6%，H ∪ H2 の 5,669 問で 55.0%（問の数とともに増える．d0009 §A4）．
  - 回答：持ち主（または委託先）の LLM の回答文が質問者へ返る．原文の断片を含めない経路は `/v1/answer` の宿る型（d0001 §3）だが，主構成は文脈も返す．
  - 中央（参照点）：全 73,772 通が 1 台に集まる（100%）．
- 通信路：ノードの API は平文の HTTP で，認証が無い（d0001 §3．TLS と認証の費用は d0010 F2 で測る予定）．

**(2) 外部の情報（tavily．出典付き．事実と推測を分ける）**
- **想定する相手の書き方**：連合の RAG・私的な検索の研究は「正直だが好奇心のある（honest-but-curious）」相手を置くのが一般的で，「手順は正しく守るが，見たデータは全て分析しうる」と定義する（PIR-RAG，arXiv:2509.21325，2025，§3.1，https://arxiv.org/html/2509.21325v1 ．事実）．連合の埋め込みの学習でも同じ前提を置く（arXiv:2504.19101，2025，https://arxiv.org/html/2504.19101v1 ．事実）．→ d0010 A1 の「想定する相手」と同じ形で書ける．
- **局所に置くだけでは保証にならない**：PACS-FedRAG（arXiv:2611.33890，2026，§2.2，https://arxiv.org/html/2611.33890v1 ）は「原文を手元に置いても，検索された文書・意味の要約（profile）・質問が何も漏らさないことは保証しない」と書き，C-FedRAG が脅威モデルの明示と，差分プライバシー・機密計算を補完の技術として挙げることを引く（事実）．→ 本研究の「保証しないこと」の根拠に使える．
- **抽出の攻撃（測るが防がない相手）**：Zeng et al., "The Good and The Bad: Exploring Privacy Issues in RAG"（arXiv:2402.16893，2024，https://arxiv.org/html/2402.16893v1 ）は，API だけで質問を作る黒箱の攻撃者を置き，Llama-7b-Chat で 250 の質問から **Enron Email の PII を 107 件**取り出した（Table 2．事実）．同じ Enron のメールであるが，本研究の構成（質問者へ文書そのものが渡る）では生成を介さずに文書が渡るので，抽出は質問の予算に対する受け取った文書の数で測るのが直接の量になる（推測．d0010 A3 の設計に合う）．
- **偽の公開情報（想定しない相手）**：Routing Hijacking（"A Wolf in Sheep's Clothing: Targeted Routing Hijacking in Federated RAG"，arXiv:2605.28112，2026，https://arxiv.org/html/2605.28112v2 ）は，侵害された参加者が自分の公開する profile を操作でき，サーバーは profile が手元のコーパスを正しく表すかを確かめられない，という脅威モデルを置く．防御なしで攻撃者の受信箱が上位 3 に入る割合（HR@3）は 84.2%（単一の攻撃者・標準の攻撃）で，防御（Rel など）で 14% 前後に下がる（事実）．→ 本研究の公開情報（語の統計・重心）も同じ形で偽れる．ルーティングの完全性は本研究の範囲外とし，文献を挙げる．
- **暗号技術の兼ね合い（文献の値．本研究で測らない）**：
  - 私的な情報検索（PIR）：PIR-RAG は検索と本文の取得を 1 回にまとめ，検索の段の所要時間が 16.84 秒（Graph-PIR 12.99 秒，Tiptoe 型 23.82 秒）で，文書の数に比例して延びる（§4，文書 5,000 件までの評価．事実）．守るのは**質問者の質問をサーバーから隠すこと**で，文書を質問者から隠すのではない（事実）．
  - 準同型暗号：GoldenRetriever（arXiv:2607.29019，2026，https://arxiv.org/html/2607.29019v1 ）は，候補 100 文書で平文 3.7 秒に対し 1,051.8 秒（順位に基づく暗号の検索は 16,579.9 秒），再現率・復元の正しさは平文と同じ（Table 1．事実）．候補 1,000 文書で 4,361.2 秒．PRAG（arXiv:2604.26525，2026）は非対話型と対話型の 2 方式を持ち，対話型で平文と同じ精度を狙う（要旨．事実．数値は未確認）．
  - 機密計算：C-FedRAG（Addison et al., arXiv:2412.13163，2024．d0008 の文献 [20]）は，集めた断片の再ランクと生成を機密計算の環境で行う．機密計算の環境を実験で実際に使ったかは本文に無い（d0008 付録 C.8 の既存の記述．事実）．
  - 差分プライバシー：DP-SynRAG（Findings of ACL 2026．d0010 §K）は質問ごとの雑音の予算の積み上がりを避けるため，差分プライバシー付きの合成データベースを先に作る（d0010 §K の要約．数値は phase 2 で原典から確かめる）．
  - → 本研究の規模（73,772 通・1 問 15 通の受け渡し・1 問の実機の所要が秒の桁）に準同型暗号の検索をそのまま当てはめると，所要時間が 2〜3 桁延びると見込む（推測．文献の条件は文書 100〜1,000 件で本研究と違う）．
- **調べられなかったこと**：RAG の所属推定の攻撃（membership inference．例：Anderson et al. 2024 の "Is My Data in Your Retrieval Database?"）と，半正直の相手の古典的な定義（Goldreich）の追加の検索は，自動の許可の判定で止められ，実施していない．phase 2 で文献に挙げる場合は，題・著者・年を原典で確かめてから書く（推測で書かない）．

### 仮説（文書の項目なので検証の対象ではなく，記述の到達点）

主構成で境界を越える経路（公開情報・probe の質問・質問者へ渡る文脈・委託先へ渡る文脈・回答）を，受け取る主体と「測ったか・どの結果か」と組にして表にすれば，輪講のコメント「どのような機密性を保証するのか」「悪意ある質問者の繰り返しの質問を想定しているか」「暗号技術で精度を保てるか」に，新しい実験なしで答えられる．同時に，未測定の経路（probe の質問の平文の送信・回答文）と，d0010 A2・A3・F1・F2 が埋める部分が明示される．

### 単一レバー

**`docs/d0001_architecture.md` の脅威モデルの記述** を，**無し（今）** から **新しい §8「脅威モデル」（値 `document`）** へ替える．他の文書は参照と要約の追記だけにする．

### 固定する構成

コード・設定（`config.yaml`・`src/`・`scripts/`）・results は一切変えない．主構成の記述は d0010 §2.1 のとおり（`bm25_probe` D = 24・`owner_answer` m = 3・`retrieval.fusion: rrf`・V2 の選択．受信箱の中の文脈は rrf と bm25 の両方を併記．U3 は未決）．中央は C1-RRF-CE．

### 書く内容（phase 2 の作業．事前に固定）

1. **`docs/d0001_architecture.md` §8「脅威モデル」**（新しい節．冒頭の文書の説明にも「脅威モデル（§8）」を足す）
   - §8.1 **表 A（d0010 A1 の 7 項目）**：守る対象（各受信箱のメール本文．公開情報と質問の内容も露出として数える）／主体（質問者・受信箱の持ち主の PC・生成を委託される GPU の PC・中央〔参照点〕）／想定する相手（組織内の正直だが好奇心のある参加者）／測るが防がない相手（多数の質問で中身を集める質問者．d0010 A3 で量だけ測る）／想定しない相手（ノードの改ざん，偽の公開情報〔Routing Hijacking〕，通信路の盗聴〔d0010 F2 は費用だけ〕，判定・生成モデルの侵害）／保証しないこと（暗号的な機密性，差分プライバシー〔d0010 A2 で公開情報にだけ付ける場合は範囲を明記〕）／目標（持ち主の手元に置く制約を守り，外に出る量を測り，減らす）．
   - §8.2 **表 B（経路ごとの露出）**：行＝経路（公開情報，probe の質問の語・埋め込み，質問者へ渡る文脈，委託先へ渡る文脈，回答文，中央への集約）．列＝送り手・受け手・中身・量（1 問あたり）・測ったか（値と results のパス，または「未測定」と埋める予定の d0010 の項目）．数値は上の「(1)」の値だけを使う．
   - §8.3 **暗号技術・防御の文献の整理**：機密計算（C-FedRAG），PIR（PIR-RAG），準同型暗号（GoldenRetriever，PRAG），差分プライバシー（DP-SynRAG，d0010 A2 の予定）の 4 つ以上を，「何を誰から隠すか」「精度・費用（文献の値と条件）」「本研究に当てはめた場合の推測」の 3 列で並べ，**文献の値であり本研究で測っていない**と明記する．実装は範囲外．
   - §8.4 **限界**：受信者を権限とみなす単純化（d0010 F1）は未導入，ノードの API は平文 HTTP・認証なし（d0010 F2）．
2. **`docs/d0008_report_outline.md`**：§7.4 は無いので新設しない（8 ページ・字数の枠を変えないため）．§8.2 の「攻撃への耐性は測っていない」の行に，想定する相手（正直だが好奇心のある参加者）と保証しないこと（暗号的な機密性・差分プライバシー）を 1 文で足し，詳細は新しい付録 **C.9「脅威モデル（質疑への備え）」** に d0001 §8 の要約と参照を置く．新しい文献は本文の 34 件を増やさず付録 D に置く．
3. **`docs/d0010_feedback_response.md`**：A1 節に「完了」（rc-evaluator），§G.1 の状態．§K の「権限を考慮した RAG の実務の解説」を学術の文献に置き換える作業は A1 に含まれるが，見つからなければ置き換えなかったと書く（F1 の着手時に再び探す）．

### 成功条件（事前登録．文書なので判定は「完了・未完了」）

(1) `docs/d0001_architecture.md` に §8 があり，表 A が d0010 A1 の 7 項目を全て行に持つ．
(2) 表 B が 6 経路を全て行に持ち，各行に「測った値と results のパス（または journal の Iteration）」か「未測定と埋める d0010 の項目」のどちらかがある（空欄 0）．
(3) 表 B・§8.3 の数値は全て出典（results のパス・journal の Iteration・文献の URL と表の番号）を持つ．出典の無い数値 0．本研究の値は，引用の前に元の results の JSON（`results/d0009_a4_exposure/verdict.json` ほか）で桁まで一致を確かめる．
(4) §8.3 が暗号・防御の 4 方式以上を，出典・文献の値・条件（文書の数など）付きで挙げ，「文献の値．本研究で測っていない」と明記する．推測は推測と書く．
(5) d0008 の §8.2 の 1 文と付録 C.9 が d0001 §8 と矛盾しない（数値が同じ）．本文の参考文献の件数（34）を変えない．
(6) 変更は `docs/`（d0001・d0008・d0010）と `.claude/research/` だけ（`git diff --stat` で確かめる）．相対リンクの先が存在する．`mise run check` は文書だけの変更なので必須にしないが，流せるなら流して結果を記録する．
(7) 文体は常体・「，．」・半角と全角の間の空白（CLAUDE.md）．

### 期待効果（見込み）

d0010 §J の主題 A の「回答の完成」の 3 条件のうち 1 つ（A1）が揃う．費用は半日（d0010 A1）．GPU・ホストは使わない．後の d0010 A2・A3・F1・F2 は，表 B の「未測定」の行を埋める形で位置づけられる．

### 実装・確認の記録（phase 2．実験なし）

変更：`docs/d0001_architecture.md`（冒頭の説明と §8．§8.1 表 A・§8.2 表 B・§8.3 文献・§8.4 限界），`docs/d0008_report_outline.md`（§8.2 に 1 文，付録 C.9，付録 D に 2 行．本文の文献 34 件は不変）．`docs/d0010_feedback_response.md` は phase 1 の着手の記載のみ（今回は未変更）．コード・config・results は不変（`git diff --stat -- src scripts config.yaml results` が空）．

数値の照合（元の results と桁まで一致）：
- 37.6%：`results/d0009_a4_exposure/exposure_total.json` の test `E_req` = 0.37553543349780405，`n_questions` = 2,939（`n_rows` 2,940 は失敗 1 行を含む）．
- 55.0%：Q（H ∪ H2．5,669 行）の `E_any_total` = 0.5497614270997127．
- 委託先にだけ渡る文書 0：`docs_deleg_not_in_req` = 0（H・H2・Q・test の全て）．`E_max_gpu` = 0.030919590088380414（3.1%），`E_pair_total` = 0.626308084368053，委託された候補 5,878 件．
- 持ち主の特定 top-1：重心 0.5257（`results/p0006_p2_frontier/metrics.json`，device_probe_body，n30 test），語の統計 0.6347（`results/p0006_p2_iter2/frontier.json`，term_stats V = 64,000），語の統計＋重心 0.7258（`results/d0009_b3_owner/owner_score.json` の `G_P_offline`）．**phase 1 の journal が挙げた `results/20261014_t2_owner_eval` の multi_centroid E は 0.5267（ヘッダー込み）で 0.526 と一致しない**ので，0.526 の出典に使わなかった．
- 平均 21 語・15 通：d0008 付録 C.4・d0001 §4 の記述（results の数値ではない）．

成功条件の確認：(1) 満たす（表 A は 7 項目）．(2) 満たす（表 B は 6 経路．probe・回答文は「未測定」，probe は d0010 に対応する項目が無いと明記，回答文は d0010 A3 の参考の構成）．(3) 満たす（本研究の値は上の照合）．外部の値は phase 1 の調査の記載をそのまま使い，この phase で原典の再取得はしていない．DP-SynRAG・PRAG の数値は未確認と明記．(4) 満たす（4 方式＋攻撃 2 件．「文献の値．本研究で測っていない」を明記）．(5) 満たす（C.9 と §8.2 の数値は d0001 §8 と同じ．本文の文献 34 件不変）．(6) 満たす（docs と .claude/research のみ．リンク切れ 0）．`mise run check` は未実行．(7) 満たす（句読点「，．」・半角と全角の間の空白を機械的に点検．違反 0）．

### Iteration 44 実行済み

**判定：完了**（文書の項目．数値の判定は無い）．レバー `d0010.A1_threat_model`（値 `document`）を閉じた．

**変更**：`docs/d0001_architecture.md` に §8「脅威モデル」（§8.1 表 A・§8.2 表 B・§8.3 文献・§8.4 限界）と冒頭の説明の 1 句，`docs/d0008_report_outline.md` に §8.2 の 1 文・付録 C.9・付録 D の 2 行（rc-executor）．rc-evaluator は `docs/d0010_feedback_response.md` の A1 に「完了」，§G.1 の状態，§K の置き換えをしていないことの注記と，config.yml の A1 の note に完了を書いた．

**成功条件の独立の確認（rc-evaluator．`git diff` と元の JSON を自分で読み直した）**：
- (1) 満たす．表 A の行は 守る対象・主体・想定する相手・測るが防がない相手・想定しない相手・保証しないこと・目標 の 7 行で，d0010 A1 の 7 項目と 1 対 1 に対応する．
- (2) 満たす．表 B は 公開情報・probe・質問者への文脈・委託先への文脈・回答文・中央への集約 の 6 行で，最後の列の空欄 0．probe は「未測定．d0010 に測る項目は無い」，回答文は「未測定．d0010 A3 の参考の構成」．
- (3) 満たす．本研究の値を JSON から読み直し，全て桁まで一致した．`results/d0009_a4_exposure/exposure_total.json` の `groups.test`：`E_req` 0.37553543349780405・`E_pair_total` 0.626308084368053・`E_max_gpu` 0.030919590088380414・`docs_deleg_not_in_req` 0・`total_docs` 73,772・`gates.p0007_a6_test.n_questions` 2,939・`n_delegated_candidates` 5,878．`groups.Q.E_any_total` 0.5497614270997127（`n_rows` 5,669）．持ち主の特定：`results/p0006_p2_frontier/metrics.json` の `hypotheses.chosen.n30.body_baseline.test.all.attribution_top1` 0.5257（method `device_probe_body`，n 2,940），`results/p0006_p2_iter2/frontier.json` の term_stats・n30・test の `attribution_top1` 0.6347，`results/d0009_b3_owner/owner_score.json` の `G_P_offline.attribution_top1` 0.7258．いずれも d0008 §7.2 の 0.526・0.635・0.726 と同じ．外部の文献の値（PIR-RAG・GoldenRetriever・Routing Hijacking・Zeng ら）は phase 1 の調査の記載と同じで，phase 2・3 とも原典を取り直していない．
- (4) 満たす．§8.3 は 機密計算・PIR・準同型暗号・差分プライバシー の 4 方式で，冒頭に「全て文献の値で，本研究では測っていない」「当てはめは推測」と書く．DP-SynRAG・PRAG の数値は「未確認」．
- (5) 満たす．d0008 §8.2 の 1 文と付録 C.9 の数値（0.526・0.635・0.726，15 通，37.6%・55.0%，0 通・3.1%，21 語，73,772 通，1,051.8 秒）は d0001 §8 と同じ．本文の参考文献は「34 件」のまま（新しい文献は付録 D）．
- (6) 満たす．`git diff --stat` は `docs/d0001`・`docs/d0008`・`docs/d0010` と `.claude/research/` だけ．追加した行に新しい相対リンクは無い（リンク切れの対象なし）．`mise run check` は文書だけの変更なので流していない．
- (7) 満たす．追加した行に「、。」・「です・ます」は無い．半角と全角の間の空白の機械的な点検で出た箇所は全て「・」「〜」との隣接で，文書の既存の書き方と同じ．

**気づいた小さな点（直していない．次に d0001 §8 を触るときに直す）**：§8.1 と §8.4 は「ノードの API は平文の HTTP で認証が無い（§3）」と §3 を根拠に引くが，d0001 §3 の本文は HTTP の API の表だけで，「認証が無い」とは書いていない．事実としては `src/atrium/node.py` に認証・TLS の処理が無いこと（grep で auth・tls・https の該当なし）で裏付けられる．

**学び**：
- 文書の項目でも，phase 1 の journal が挙げた出典を executor が JSON で照合したことで，0.526 の出典の誤り（`results/20261014_t2_owner_eval` の 0.5267 は別の量）が見つかった．引用する数値は「どの JSON のどのキーか」まで書くと，後の照合が 1 回の読み込みで済む（今回の表 B はキーまで書いた）．
- 露出の 37.6% は質問者へ渡る文書だけの値で，probe の質問の語と回答文は数えていない．報告書で「露出 37.6%」と引くときは，この範囲と質問の数（2,939 問．5,669 問では 55.0%）を必ず添える（§8.4 に書いた）．
- d0010 A1 が指していた d0008 §7.4 は存在しなかった．d0010 の作業の記述が参照する節番号は，着手時に実在を確かめる必要がある．

**次**：d0010 §G.1 の順 2 `d0010.E1_surname_split`（値 `abc_groups`．再集計）．backlog B144．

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

**docker の `insecure-registries` の追記（2026-12-19 16:08〜16:10．人間の決定 B142 `[Slack 返信] 2` の範囲内．rc-executor）**：
- 対象 40 台（専門家 13.100〜109・14.100〜109，wafl500〜509）．事前に全台でコンテナ 0 台・sudo 可・live-restore 無しを確認した（他者のコンテナが稼働中の台は無く，反映を見送った台は 0）．
- 変更前の `/etc/docker/daemon.json` を各台の同じディレクトリに `daemon.json.bak-rc-20261219-16xxxx` として退避した．JSON として妥当なのを `json.load` と `dockerd --validate` で確かめてから書き込み，`kill -HUP`（dockerd の reload．再起動なし）で反映した．`docker info` の IndexConfigs で `localhost:5000`・`127.0.0.1:5000` が Secure=false になったのを 40 台で確認した．
- 差分：専門家 20 台は `{"insecure-registries": ["192.168.1{3,4}.10:5000"]}` → 同じ値に `"localhost:5000"`・`"127.0.0.1:5000"` を足した（整形のみ変わる）．wafl500〜507 は `127.0.0.1:5000` が既にあり `"localhost:5000"` を足した．wafl508・509 は `["127.0.0.1:5000","192.168.11.10:5000"]` に `"localhost:5000"` を足した．他のキー（log-driver・runtimes 等）は不変．
- 戻し方：各台で `sudo cp -p /etc/docker/daemon.json.bak-rc-... /etc/docker/daemon.json && sudo kill -HUP $(cat /var/run/docker.pid)`．

**実験の実行と後処理（2026-12-19．rc-executor．数値の評価は分析フェーズ）**：
- `b3icl_chain.sh`（chain4.log）：deploy（16:13〜16:27．専門家 20 台の `localhost:5000` からの pull が通った）→ rrf 腕の失敗行・未着手 261 問の再開（16:27〜16:37．`start=0`）→ bm25 腕（deploy 16:40〜16:42，start 16:42〜17:37，`start=0`）．ALL DONE 17:37．config.yaml は連鎖が戻した（git の差分なし）．
- 後処理：wafl500〜509 の `atrium-scorer` container と `atrium-full` image が整理で無かったため，`scripts/tasks/remote.sh score_server start --dtype=float16 --max-length=1024`（既存の手順．image の pull・モデル確認・container 作成のみ）で 10 台に作り直した．以降 ce → judge → verify → derive → abstain → report を `b3icl_post.sh` で実行した（driver は /tmp の一時 script．監視は b3ic_monitor.sh．83 °C 以上で judge が 143 で止まり再実行で続きから，を繰り返した）．完了 22:16．終了後に tunnels-close・all-down（container の停止のみ）．
- ゲート：G-Q 通過．G-CTX rrf 8047/8052 = 0.99938・bm25 8052/8052 = 1.0（top_score の |差| 最大 1.79e−7）．G-S 2684/2684 = 1.0．G3 両腕とも失敗 0（行数 2684・error 0）．全て通過．
- 出力：`results/d0009_b3_inbox_context_live/{inbox_context_live.json,verdict.json,analysis_report.md}`．機械的な判定は `verdict_original.h_icl = undecided`（V2 の Δ = +0.00857，95% 区間 [−0.0123, +0.0302]，守りの作り話の増分 −0.00559 は範囲内）．解釈は分析・考察フェーズ．

### Iteration 43 実行済み：分析・考察（2026-12-19．research-cycle の phase 3．判定：**決まらない**〔H-ICL の区間が 0 を含む．守りは満たす．値 `bm25_h3` を記述で閉じる．既定の挙動は rrf のまま〕．`d0009.B3_inbox_context_live` の値は全て閉じた．次は `d0010.A1_threat_model`（backlog B143））

**変更**：ノードが候補の受信箱の中で生成へ渡す文脈 5 通を，RRF の上位 5 通（内積の降順）から受信箱の BM25 の上位 5 通（BM25 の降順）へ替えた（`retrieval.inbox_context: rrf → bm25`）．新しく分けた H3（2,684 問・138 受信箱）で主構成の P2P を実機に各 1 回流した（rrf 腕は 2026-11-16 に 2,423 問，2026-12-19 に残りの 261 問．bm25 腕は 2026-12-19）．

**集計の誤りの修正（事後．判定の規則と閾値は変えていない）**：`b3icl_verdict.py` の対応ありの集計（`b3ic_verdict.paired_accuracy`）は両腕の正誤を**位置で**組にしていた．Iteration 41・42 は両腕が同じ q-build から出て問の順が同じだった（Q の 5,669 問で一致を確かめた）が，今回の rrf 腕は中断の後の再開で流し直しの行が `results.jsonl` の末尾に付き，両腕の順が一致するのは 2,684 問のうち 54 問だけだった．このため最初の計算の bootstrap 区間と McNemar はほぼ対応の無い組の値だった（b : c = 431 : 408．b + c = 31% は正答率 0.8 の独立な 2 つの組の期待 32% と合う）．Δ の点推定（平均の差）は組に依らないので変わらない．`b3icl_verdict.py` に qid の順へ揃える `align_new_to_base` を足し（回帰の試験は `tests/test_b3icl_verdict.py`．`mise run check` 通過），`report --revised-reason` で計算し直した．`verdict.json` の `verdict_original` は書き換えず，計算し直した判定を `verdict_revised` に書いた（どちらも undecided）．作り話・CRAG 式の得点・区分・天井は元から qid で揃えており，値は変わっていない．

**結果**（`results/d0009_b3_inbox_context_live/{verdict.json,inbox_context_live.json,analysis_report.md}` で確かめた．区間は qid で組にした計算し直しの値．種 43・10,000 回）

| 規則 | n | acc(rrf) | acc(bm25) | Δ | 95% 区間 | b : c | McNemar p |
|---|---|---|---|---|---|---|---|
| **V2（主）** | 2,684 | 0.7984 | 0.8070 | **+0.0086** | **[−0.0052, +0.0224]** | 193 : 170 | 0.248 |
| R3′（記述） | 2,684 | 0.7884 | 0.7977 | +0.0093 | [−0.0045, +0.0231] | 187 : 162 | 0.199 |

- 分散の分解の区間（σ²_u,P を両側に足す．区間の作り方 2）：V2 [−0.0054, +0.0225]．最初の計算（位置で組にした値）：V2 [−0.0123, +0.0302]．どちらでも判定は同じ．
- ゲート（実ファイルで確かめた）：G-Q 通過（2,684 問．qid の重なりなし），G-CTX rrf 8,047 / 8,052 = 0.99938（集合は 8,052 / 8,052 一致．順だけ 5 候補違う）・bm25 8,052 / 8,052 = 1.0（`top_score` の |差| 最大 1.79e−7），G-S 2,684 / 2,684 = 1.0，G3 両腕とも 2,684 行・error 0．G-T は実行の前に通過（`47aa040`）．
- 守り：作り話の割合 0.1804 → 0.1747，増分 −0.0056 [−0.0194, +0.0082]（上限 +0.005）→ 満たす．判定モデルの「わからない」56 → 49．
- 併記（運用ルール 18）：**信頼性の得点（CRAG 式）** rrf +0.6183 → bm25 +0.6323，差 +0.0145 [−0.0123, +0.0417]（判定できない棄権を誤答に数えても同じ）．**露出**：質問者へ渡る重複なしの文書の割合 E_any 0.3590 → 0.3475，委託先へ渡る重複なしの文書 17,879 → 17,239 通（全体 73,772 通の 24.2% → 23.4%），1 問の文書の数の中央値は 15 通のまま．
- 併記（運用ルール 11）：最終回答の選択 V2・R3′ は保存した候補へのオフラインの当てはめ（V2 は Iteration 28 の重みのまま．学習し直していない）．
- 記述：持ち主の受信箱の中の Recall@5（持ち主が候補に入った 2,525 問．実機の文脈とオフラインの計算が一致）RRF 0.9299 → bm25 0.9517（+0.022）．持ち主の候補の正答率 0.8325 → 0.8428（+0.010）．天井（候補のどれかが正解）0.8133 → 0.8241，天井 − V2 は 0.0149 → 0.0171．区分（V2）：(a) 159 問・0.308 → 0.333，(b) 2,351 → 2,359 問・0.846 → 0.850，(c) 174 → 166 問・0.598 → 0.645（(c) の中の持ち主の候補の正答率 0.644 → 0.735）．`node_retrieve_s` の p50 は両腕 1.7 ms．
- 記述（実行の環境）：rrf 腕の 2026-11-16 の部分は wafl500 が最高 99 °C・SW Slowdown が標本の 947 / 959（e2e の p90 502 秒）．bm25 腕（2026-12-19）は wafl500 の最高 72 °C・Slowdown 0，wafl509 の 85 °C（83 °C 以上 15 標本）が最高（e2e の p50 20.2 秒・p90 88 秒）．所要時間は日と熱の状態が違い，両腕の比較に使わない．

**ノイズか信号か**
- Δ +0.0086 は同じ構成の流し直しの揺れ（0.006 以内．A3）と同じ桁で，事前登録の検出できる差（約 +0.014）を下回る．区間は 0 を含み，McNemar p = 0.25．**H3 では改善とも悪化とも言えない**．b + c = 363（13.5%）は事前の見込み（14.4%・約 390）どおりで，区間の半幅 0.014 も見込みどおりだった．
- 生成の環境は 2 日の間で揺れていない：両腕で文脈が順まで同じだった 25 候補（rrf は 11-16，bm25 は 12-19 の生成）は回答の文字列が 25 / 25 一致した．rrf 腕を日で分けても Δ は 11-16 の 2,423 問 +0.0091，12-19 の 261 問 +0.0038 で，日の効果は見えない．
- Q との違い：Δ の標準誤差を区間の半幅 / 1.96 で近似すると，Q（+0.0337）− H3 = +0.025（z ≈ 2.9），H2（+0.0435）− H3 = +0.035（z ≈ 3.5），H（+0.0241）− H3 = +0.016（z ≈ 1.5）．**H3 の Δ は Q より有意に小さいが，H だけとの差は揺れの中にある**．Iteration 42 の時点で H と H2 の差も z ≈ 1.9 で，3 つの集合の Δ のばらつき（H 0.024・H2 0.044・H3 0.009）は標本の揺れだけでは説明しにくい（異質性の χ² ≈ 12，自由度 2）．

**仮説との一致・不一致**
- 「Recall@5 が上がる」は合った（+0.022．Q は +0.024）．**「持ち主の候補の回答が正しくなる」は大きく縮んだ**（+0.010．Q は +0.041）．Recall の増分は Q と同じなのに，正答率への伝わり方が 1/4 になった．期待効果（Δ ≈ +0.015〜+0.030）の下限を下回った．
- 縮んだ理由の候補（推測．確かめていない）：(i) **H3 は基準の水準が高い**：rrf 腕の持ち主の候補の正答率 0.833（Q 0.772），V2 0.798（Q 0.733），候補ごとの正答率 0.327（Q の H 0.293・H2 0.298）で，Recall@5 は同じ（0.930 対 0.931）．同じ 138 受信箱に絞った H・H2 の base の V2 は 0.730・0.737 で，受信箱の構成の違いでは説明できない．各受信箱の中の 21〜40・41〜60・61〜80 番目は同じ種の並べ替えの区間で交換可能なはずなので，+0.06 の水準の差は集合の偏りより環境（Q の候補の判定は 2026-10〜11 月，H3 の判定・検証・ce は全て 2026-12-19 のホストの整理の後．判定モデル qwen3:8b と Ollama の版が同じかは確かめていない）の違いを疑うべき大きさである（未確認．backlog B143 (c)）．水準が高く「文脈で救える誤り」が少ないと，同じ Recall の増分でも正答率の増分は小さくなる．(ii) 調査 (2) の適応の偏り：Q は d0009 の多くの判定に使った集合で，H2 の +0.044 が大きく出た分を Q の値が含んでいた．(iii) Iteration 42 は base の多くが Iteration 41 の生成の写しで new が新しい生成という非対称があった（G-GEN の 28 / 30 一致では小さいと見たが，今回の両腕は同じ経路の新しい生成で対称）．(i)〜(iii) は今回の材料では分けられない．
- 想定外の挙動：言語崩れ・発散・OOM は無い．候補の判定が読めなかったのは rrf 1・bm25 4．wafl500 の熱は 11-16 に強く出て 12-19 には出なかった．

**判定**：**決まらない**．事前登録の成功条件 (1)（G-T・G-Q・G-CTX・G-S・G3 を通過）・(2)（H3 の全 2,684 問で両腕の V2 の選択と採点が揃い，失敗 0）・(3)（3 つの出力）を満たした．H-ICL は区間の下端 −0.0052 ≤ 0 かつ上端 +0.0224 ≥ 0 で「決まらない」，守りは満たす．事前登録の規則どおり「決まらない」として値 `bm25_h3` を記述で閉じる．閾値は動かしていない（`verdict_original` も undecided）．`config.yaml` の既定は rrf のまま．

**主張できる範囲**：EnronQA の H3（2,684 問．d0009 の設計に使っていない新しい集合）で，主構成の P2P の実機の経路（bm25_probe・m = 3・wafl500〜509 の委託）のまま受信箱の中の文脈を RRF から BM25 の上位 5 通に替えると，V2 の最終回答の正答率は 0.798 → 0.807（+0.009 [−0.005, +0.022]）で，+0.022 を超える改善と −0.005 を超える悪化は示されない．作り話の割合は 0.180 → 0.175，信頼性の得点は +0.618 → +0.632（差の区間は 0 を含む），委託先へ渡る文書は増えない．
**主張できない範囲**：Q の +0.034 が新しい集合でも成り立つとは言えない（区間の上端 +0.022 < +0.034 なので，Q と同じ大きさの改善はむしろ H3 では支持されない）．各腕 1 回の実行．V2 の選択はオフラインの当てはめ．ce50 との比較・中央との比較はしていない．H3 の水準が H・H2 より高い理由は分からない．

**学び**
- **対応ありの集計は qid で組にする**．中断の後の再開（同じ run_id で失敗行を流し直す）は `results.jsonl` の末尾に行を足すので，腕ごとの問の順は崩れる．位置で組にすると Δ の点推定は正しいまま区間だけが対応の無い値に広がり，誤りに気づきにくい（今回は b + c が見込みの 2 倍になったことで気づいた）．b + c の割合を事前の見込みと突き合わせるのは安い点検になる．`b3ic_verdict.paired_accuracy` 自体は位置で組にする作りのままなので，使い回すときは呼び出し側で qid の順に揃える（提案 X5．backlog B143）．
- **設計に使った集合での改善は，新しい集合で 1/4 になりうる**：Q の +0.034（区間の下端 +0.024）が H3 で +0.009 になった．運用ルール 10 の新しい集合での確かめは，今回のように「採用」の結論を変える．d0009 の他の Q での採用（Iteration 41 の ce50 など）も，主構成に入れる前に同じ確かめが要る．
- **Recall@5 の増分の再現は，正答率の増分の再現を保証しない**：Recall の増分は Q と H3 で同じ（+0.024・+0.022）なのに，持ち主の候補の正答率の増分は 1/4 になった．Iteration 42 の学び（Recall は規則の間の比較に十分でない）は，集合の間の比較にも当てはまる．
- **H3 の基準の水準は H・H2 より約 +0.06 高い**．H3 で測る d0010 E3 は全ての腕を H3 で流すので対応は保たれるが，H・Q の過去の値（中央 C の H 0.728 など）と H3 の値を並べて比べてはいけない．原因（判定・生成の環境の変化か集合か）を確かめるまで，集合をまたぐ絶対値の比較は避ける．
- wafl500 は 2026-12-19 の 10 台の負荷（約 55 分）で最高 72 °C・Slowdown 0 だった（11-16 は 93〜99 °C）．B120 の判断の材料になる（同じ日の 1 回の観測で，原因は確かめていない）．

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

## Iteration 39: cross-encoder の入力を 1,024 トークンで切ったときの速さと選ぶ候補の一致

**位置づけ**：レバー `d0009.B2_scoring_cost` の値 `max_length_1024`（backlog B126 (3)．levers の値の順）．設計の判断は backlog B127．d0009 B2 に着手を書き，§E の表を直した（運用ルール 9）．この節が事前登録である．**rc-executor は，実機の実行（G-ENV0 以降）より前に，実装とこの節を同じ commit に入れて push する**．wafl500・501・509 は使わない（B120・B122・B123）．土台の dtype は Iteration 38 で採用した fp16（Sigmoid は fp32）にする（B126 (a)）．

### 調査で分かったこと

**(1) 今の採点の経路（コードの確認．事実）**
- `CrossEncoderReranker`（`src/atrium/requester.py`）は `CrossEncoder(...)` に `max_length` を渡していない．sentence-transformers 3.4.1 の `CrossEncoder` は `max_length=None` のとき `tokenizer(*texts, padding=True, truncation="longest_first", max_length=None)` を呼び（`.venv` の `cross_encoder/CrossEncoder.py` の 152・171 行），transformers はこのとき tokenizer の `model_max_length`（bge-reranker-v2-m3 は 8,192）で切る．つまり今の最大長は 8,192 で，Iteration 38 の G-AT の「最大長 8,192」と合う．
- `max_length=1024` を `CrossEncoder` に渡すと，同じ呼び出しで 1 組（質問＋文書＋特殊トークン）が 1,024 トークンに切られる．`longest_first` は長い側から削るので，質問（H の 288 問で最大 79 トークン・中央値 30）は残り，文書の末尾が落ちる（transformers の切り方の定義から．事実）．
- batch 4 の中は最も長い組に合わせて詰める（`padding=True`）．1 候補 5 通の呼び出しは 4 通＋1 通の 2 batch になる．

**(2) H の 288 問の入力の長さ（phase 1 に CPU で数えた．事実．gpu4 の CPU・bge-reranker-v2-m3 の固定 revision の tokenizer・`atrium.score_bench.load_inputs` と同じ入力．GPU は使っていない）**
- 4,320 組の長さ（質問＋文書＋特殊トークン）：最小 214・中央値 443・p90 958・p95 1,133・p99 1,440・最大 19,349．
- 1,024 を超える組は **333 組（7.7%）**．2,048 超 14 組，4,096 超 6 組，8,192 超 4 組（この 4 組は今も 8,192 で切られている）．
- 1,024 を超える組を含む候補は 250/864，問は 178/288．このうち，Iteration 38 の同じ日の fp32 の 1 周（`results/d0009_b2_fp16_f32pass/scores.jsonl`）で**候補の最大の得点を取った文書が 1,024 を超える問は 83 問**，R3′ が選んだ候補の最大の文書が超える問は 5 問．`ce_top1`（候補の 1 位の文書の得点）の文書が超える候補は 37/864．83 問の上位 2 候補の `ce_max` の差は中央値 0.559・p10 0.070 で，0.05 未満は 7 問，0.01 未満は 1 問（288 問全体では 0.05 未満 37 問・0.01 未満 17 問）．→ 選択が変わりうる問は多くて 83 問前後で，差の小さい問は数問にとどまる見込み（推測．切った後の得点の動きは測っていない）．
- **速さの見込み（Iteration 38 の記録からの当てはめ．事実と推測を分ける）**：server は lock で直列なので，1 周（`--one-pass`．30 問の同時）の要求を終わった時刻で並べた間隔は要求ごとの GPU の時間に当たる．これを batch ごとの「詰めた長さ × 通数」の和（線形）とその 2 乗の和で回帰すると，fp16 の 1 周（`d0009_b2_fp16_f16pass`．863 個の間隔）で R² = 0.996，fp32 で R² = 1.000（事実）．この式で 288 問の全要求の時間を出すと，fp16 は最大長 8,192 で 125.9 秒 → 1,024 で 109.8 秒（**比 1.147**），fp32 は 433.3 → 361.3 秒（1.199）（当てはめの外挿で推測）．詰めた長さの合計は 0.896 倍にしかならず，短縮の大半は 2,048 を超える少数の組（2 乗の項）と，長い 1 通に合わせて詰めていた同じ batch の他の 3 通から来る（推測）．

**(3) 外部の情報（tavily．出典付き．事実と推測を分ける）**
- bge-reranker-v2-m3 の作者（BAAI の Shitao Xiao）は Hugging Face の議論 #9 "Document length for v2-m3?"（https://huggingface.co/BAAI/bge-reranker-v2-m3/discussions/9 ）で「最大長は 8,192 だが 1,024 で fine-tune したので `max_length=1024` を推奨する」と答えている（事実）．モデルカード（https://huggingface.co/BAAI/bge-reranker-v2-m3 ）の例の関数も `max_length=1024` を既定にしている．→ 1,024 は学習の条件に合わせる値で，切っても品質が下がるとは限らない（1,024 を超える部分は学習で見ていない長さ．推測）．
- Pinecone の bge-reranker-v2-m3 の文書（https://docs.pinecone.io/models/bge-reranker-v2-m3 ）は「短い質問と中くらいの長さ（1〜2 段落）の文に向く」とする（事実．定量の値は無い）．
- 長い文書の再ランクでは，先頭だけを使う切り方（FirstP）が情報を落とすことが知られ，文書を段落に分けて最大の得点を取る MaxP などが提案されている（Dai & Callan, SIGIR 2019 "Deeper Text Understanding for IR with Contextual Neural Language Modeling"．Padaki, Dai & Callan, ECIR 2020 "Rethinking Query Expansion for BERT Reranking"（https://www.cs.cmu.edu/~zhuyund/papers/ECIR_2020.pdf ）の MaxP の記述．Discover Computing 2023 "An in-depth analysis of passage-level label transfer for contextual document ranking"（https://link.springer.com/article/10.1007/s10791-023-09430-5 ）の「切ることは望ましくない情報の損失を招く」）．→ 今回は先頭 1,024 だけを見る形で，落とした末尾に正解の手がかりがある問では得点が下がりうる（推測）．段落に分ける形は別のレバーで，今回は扱わない．
- 調査の 2 回目・4 回目の `tvly search`（Pinecone の文書の上限・FirstP の別の検索）は権限の判定で拒否された（B119 (d) と同じ）．Pinecone の上限のトークン数は確かめていない．

### 仮説

bge-reranker-v2-m3（fp16）の 1 組の最大長を 8,192 から 1,024 にすると，RTX 3060 1 枚の採点の処理量は 1.08 倍以上になり（当てはめの見込み 1.147 より控えめに置く），得点の変化は選択を変えるほど大きくない（R3′ と V2 で選ぶ候補が同点を除いて 288 問のうち 2 問以下しか変わらず，正誤の純の変化は −1 問以上）．

### 単一レバー

**cross-encoder の 1 組の最大長（`CrossEncoder` の `max_length`）** を **8,192（今．tokenizer の上限で切る）から 1,024 へ**替える．
- 値の定義（事前に固定）：`CrossEncoder(..., max_length=1024)`．切り方は今と同じ `longest_first`（文書の末尾を落とす）．
- 変えないもの：dtype は両側とも fp16（Iteration 38 の定義のまま．Sigmoid は logits を fp32 に直してから），モデル・revision・`batch_size` 4・attention の実装（sdpa の見込み．両側で記録する）・文の作り（題 + 改行 + 本文）・候補ごとに 5 通ずつ 1 回の呼び出し・lock．
- 対照は**同じ日の fp16・最大長 8,192**（Iteration 38 の値そのもの）．fp32 の表との比較は fp16 と合わせた累積の効果として記述する．

### 固定する構成

- 採点の入力・負荷の形は Iteration 38 のまま：H の 288 問（`holdout`・`question_limit: 2`）の 3 候補 × 上位 5 通（`results/d0009_a3_p1/results.jsonl`．計 4,320 組），閉じた系・同時の問 C = 30，`atrium score-bench`（制御点 wafl-ctrl5 の CPU）→ `atrium score-server`．
- GPU は **wafl502 の 1 枚**．生成・取得・probe は流さず，30 台の専門家は deploy しない．wafl502 の自分たちの Ollama の llama3.1:8b は各実行の前に `keep_alive: 0` で降ろす．他の研究者のプロセスに触れない．gpu4 の GPU は使わない（運用ルール 14）．
- config.yaml の実験の経路（`atrium run`）は変えない（CLI の引数で最大長を渡す．B122 (7) と同じ扱い）．

### 実行の手順と順序（事前に固定）

1. **G-ENV0**：wafl502 で他の研究者の GPU のプロセスが 0（あれば最大 2 時間待つ），SW Thermal Slowdown・HW Slowdown が Not Active，温度 ≤ 60 °C．SW Thermal Slowdown の累計を記録する．
2. **G-F16（新しいコードの対照の経路の退行の確かめ．同じ日の対照）**：fp16・最大長 8,192（引数なし）の server で 288 問を 1 周（`--one-pass --dump-scores`）．全 4,320 組で Iteration 38 の fp16 の 1 周（`results/d0009_b2_fp16_f16pass/scores.jsonl`）との |差| ≤ 1e−3，R3′ と V2 の選択が 288 問で一致（同点の扱いは Iteration 38 と同じ）．不通過なら本番を流さない．
3. **最大長 1,024 の 1 周（H-L1 の材料）**：fp16・`--max-length 1024` の server で 288 問を 1 周してダンプする．**G-AT**：両側の `/healthz` で dtype（float16）と attention の実装が同じで，実際に効いている最大長が 8,192 と 1,024 であること．**G-TR**（切ることが効いているかの確かめ）：1,024 以下の組（3,987 組）の G-F16 との |差| の中央値 ≤ 1e−4，かつ 1,024 を超える組（333 組）のうち G-F16 との |差| > 1e−3 の組が 1 以上．不通過なら本番を流さず原因を記録する．
4. **smoke**：最大長 1,024・慣らし 10 秒・区間 30 秒で失敗の要求 0 件．
5. **本番（H-L2 の材料）**：3 ラウンド．各ラウンドで 8,192 と 1,024 を 1 回ずつ，順は種 39 の無作為で決める．最大長を替えるたびに server を起動し直す．各実行は**慣らし 60 秒 + 測る区間 600 秒**．各実行の前に温度 ≤ 60 °C・SW Thermal Slowdown が Not Active まで待つ（最大 15 分．冷ます時間を記録）．

### 測るもの

- **主（速さ）**：X_req＝測る区間に終わった採点の要求の数 ÷ 3 ÷ 600（問/秒に当たる）．同じラウンドの比 S_r = X_req(1,024) / X_req(8,192)．`x_period_qps` は判定に使わない（Iteration 38 の学び．B126 (d)）．
- 記述（速さ）：区間に終わった問の数で数えた X，server の `duration_s` の p50・p95，1 周の要求の終わった時刻の間隔（GPU の上の要求ごとの時間）の和と，1,024 を超える組を含む要求（250 個）とそれ以外に分けた和，問の待ち時間 p50・p95，GPU の使用率，**GPU メモリの最大**（生成の llama3.1:8b 約 6.7 GB と 12 GB の GPU に共存できるかの見込みの材料．共存は測らない），温度の最大，SW Thermal Slowdown の累計の差，制御点の CPU．(2) の当てはめの見込み 1.147 との比．
- **主（一致．対照は同じ日の fp16・8,192＝G-F16 のダンプ）**：(a) 4,320 組の |差| の中央値・p99・最大を，1,024 以下の組と超える組に分けて，(b) 非有限の組の数，(c) R3′ の選んだ候補の食い違い n_R3（対照の上位 2 候補の差 < 2e−3 の問は同点として数えず，別に数を記録），(d) V2 の選んだ候補の食い違い n_V2（`ce_max`・`ce_top1` だけを差し替え，他の特徴量と重みは `answer_verifier_selector.json` のまま．V2 の得点の上位 2 候補の差 < 1e−6 は同点として別に数える），(e) 選択が変わった問の正誤の純の変化 Δc_R3・Δc_V2（問の数．`results/d0009_a3_p1/candidate_judgements.jsonl` の印．新しい判定は行わない）．
- 記述（一致）：fp32 の表（`artifacts/enronqa/ce_table/holdout_owner.jsonl`）に対する同じ (a)〜(e)（fp16 と合わせた累積の効果），問ごとの 15 組の順位の Spearman，候補ごとの上位 1 通の一致の割合，選択が変わった問の文書の長さ．

### ゲートと有効な実行

- **有効な実行**：失敗の要求 0 件，区間の SW Thermal Slowdown の累計の差 0 秒・温度の最大 < 83 °C・他の研究者の GPU のプロセス 0．**安全の打ち切り**：実行中に 83 °C 以上か SW Thermal Slowdown が Active になったら止めて無効にし，60 °C 以下に戻るまで次を流さない．
- **有効なラウンド**：同じラウンドの 8,192 と 1,024 の両方が有効．無効の実行は同じラウンドの最後に 1 回だけ流し直してよい．
- **機を替える規則**：wafl502 で 2 回無効になったら，残りの本番の全てのラウンドを wafl503 で最初から流し直す（G-ENV0 も wafl503 で取り直す．G-F16・1,024 の 1 周は wafl502 のものを使う）．wafl503 でも 2 回無効なら判定不能．wafl500・501・509 では補わない．

### 判定の規則

- **H-L1（一致．主．対照は同じ日の fp16・8,192）**：
  - 「一致する」：非有限 0，n_R3 ≤ 2 かつ n_V2 ≤ 2，かつ Δc_R3 ≥ −1 かつ Δc_V2 ≥ −1．
  - 「一致しない」：非有限が 1 以上，または n_R3 ≥ 6，または n_V2 ≥ 6，または Δc_R3 ≤ −3，または Δc_V2 ≤ −3．
  - それ以外は「決まらない」．
- **H-L2（速さ．主）**：有効なラウンドの全てで S_r ≥ 1.08 なら「速くなる」，全てで S_r < 1.03 なら「速くならない」，それ以外は「決まらない」．

**閾値の根拠とノイズの目安**：一致の閾値は Iteration 38 の H-F1 と同じ（1 問 = 1/288 ≈ 0.0035．Iteration 23 の同等の幅 ±0.005 に収まるのは純 1 問まで．−3 問 ≈ −0.010 は d0009 A3 の流し直しの幅の最大 0.006 を超える）．速さは，Iteration 38 の同じ条件の S のラウンドの間の揺れが 0.2%（3.347〜3.353），fp16 の X_req の揺れが 0.2%（2.278〜2.282）で，区間 600 秒に約 4,100 要求が終わるので 1 要求の刻みは約 0.025%．1.03 はその揺れの 10 倍以上の差として，1.08 は当てはめの見込み 1.147 の効果（+14.7%）の約半分として置いた（見込みの外挿が過大でも検出できるように控えめにする）．

### 成功条件（事前登録）

(1) G-ENV0・G-F16・G-AT・G-TR・smoke を通過し，(2) 有効なラウンドが 2 以上あり，(3) H-L1・H-L2 を判定し，`results/d0009_b2_scoring_cost_maxlen1024/{verdict.json,maxlen_summary.json,analysis_report.md}` に書く．
- **採用**：(1)〜(3) を満たし，H-L2 が「速くなる」かつ H-L1 が「一致する」．値 `max_length_1024` を閉じる（後の反復で採点に fp16・最大長 1,024 を使ってよい根拠とする．既定の挙動は変えない）．
- **棄却**：(1)〜(3) を満たし，H-L2 が「速くならない」か H-L1 が「一致しない」．値を閉じる．
- それ以外の組み合わせは「決まらない」で，採用でも棄却でもない記述として値を閉じる（ラウンドを足さない）．
- (1) か (2) を満たさなければ判定不能で，値を閉じずに原因を backlog に残す．G-F16 か G-TR が不通過なら本番を流さない．

### 期待効果（見込み．検証対象ではない）

S ≈ 1.10〜1.20（X_req(8,192) ≈ 2.28，X_req(1,024) ≈ 2.5〜2.7 問/秒）．GPU メモリの最大は 4.3 GB から下がる見込み（最長の batch が 8,192 × 4 → 1,024 × 4 になるため．推測）．得点が動くのは 333 組だけで，選択の食い違いは 0〜3 問（推測．速さの効果が fp16 の 3.35 倍より 1 桁小さい代わりに，fp16 より選択を変えやすい）．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動は変えない）

- `src/atrium/requester.py`：`CrossEncoderReranker.__init__` に省略可能な引数 `max_length: int | None = None`．None のときは今と同じく `CrossEncoder` に渡さない（ビット単位で今と同じ），値があるときだけ `max_length=` を渡す．`describe()` に実際に効いている最大長（`self._model.max_length`．None なら tokenizer の `model_max_length`）を `max_length` として足す（既存の `tokenizer_max_length` は残す）．
- `src/atrium/score_server.py`・`src/atrium/cli.py`：`atrium score-server --max-length N`（既定なし＝今の挙動）．`scripts/remote/score_server.sh` に最大長を渡す引数か環境変数（既定は空）を足す．image の atrium-full を publish し直す（運用ルール 7）．
- phase 1 の長さの数え（上の (2)）は，追加だけの `scripts/d0009/b2l_token_lengths.py`（CPU・tokenizer だけ）で `results/d0009_b2_scoring_cost_maxlen1024/token_lengths.json` に出し直して記録に残す（組ごとの長さ．集計で 1,024 以下・超えるの分けに使う）．
- chain：`scripts/d0009/b2c_chain.sh` を元に，dtype の代わりに最大長を振る `scripts/d0009/b2l_chain.sh`（G-ENV0 → Ollama を降ろす → fp16・8,192 の server → G-F16 → fp16・1,024 の server → 1 周・G-AT → smoke → 本番 3 ラウンド〔種 39〕→ server の停止 → 後の nvidia-smi）．実行名は `results/d0009_b2_ml1024_{l8kpass,l1kpass,smoke,r<round>_{l8k,l1k}}/`．熱の待ち・打ち切り・記録は Iteration 38 のまま．
- 集計：`scripts/d0009/b2l_verdict.py` → `results/d0009_b2_scoring_cost_maxlen1024/`．`b2c_verdict.py` の一致・速さの関数を再利用し，対照を G-F16 のダンプに替え，長さで分けた |差| を足す．判定の規則（H-L1・H-L2）と G-TR は単体の試験で境界（2・3・5・6 問，1.03・1.08）を確かめる．
- B118・提案 X1〜X4 は混ぜない．

### 主張できない範囲（事前に書く）

- fp32 での最大長 1,024 の速さ（当てはめの見込み 1.199 だけ），512 など他の最大長，段落に分けて最大を取る形（MaxP），大きい batch・TEI・長さで並べ替えた batch の値．
- 生成と同じ GPU に共存させた場合の可否と速さ（メモリの最大は記述するが共存は測らない），複数の GPU の値．
- H の 288 問以外の質問集合での選択の一致，正答率の変化の検定（288 問の候補の上の記述で，McNemar は行わない）．長いメールの多い質問集合では効果も食い違いも大きくなりうる．
- RTX 3060（wafl502 か 503）以外の GPU の値，熱の減速の起きる状態の値．

### 実行の記録（phase 2．rc-executor．数値のみで評価は phase 3）

- **commit**：実装と事前登録を `915869d` に入れて push してから実機を流した．変更：`CrossEncoderReranker(max_length=None)`・`describe()` の `max_length`・`atrium score-server --max-length`・`scripts/remote/score_server.sh --max-length=N`・`scripts/d0009/b2l_{chain.sh,verdict.py,token_lengths.py}`・`tests/test_b2l_verdict.py`・`tests/test_score_split.py` の追加．image は chain の publish 段階で atrium-full を `915869d5384e` で publish し直した（運用ルール 7）．ruff・mypy・pytest 1,116 件は通過．
- **実行**：wafl502（chain.log は `results/d0009_b2_scoring_cost_maxlen1024/chain.log`）．G-ENV0 通過（他の GPU のプロセス 0・48 °C・SW/HW Not Active・SW Thermal Slowdown の累計 0 us）．各実行の前の冷ます待ちは 0 秒．実行は 04:32〜05:49 JST の 1 回で，無効な実行・流し直し・機の替えは無し．順は種 39：R1 は 1,024 → 8,192，R2 は 8,192 → 1,024，R3 は 8,192 → 1,024．
- **token_lengths.json**（CPU で再計算．(2) と一致）：4,320 組，最小 214・中央値 443・p90 958・p95 1,133・p99 1,440・最大 19,349，1,024 超 333・2,048 超 14・4,096 超 6・8,192 超 4．
- **G-F16 通過**：4,320 組の Iteration 38 の fp16 の 1 周との |差| は中央値・p99・最大とも 0.0，R3′・V2 の食い違い 0．
- **G-AT 通過**：両側 float16・attention の実装 sdpa，効いている最大長 8,192 と 1,024．
- **G-TR 通過**：1,024 以下の 3,987 組の |差| は中央値 0.0（p99 0.0・最大 1.17e-3．同じ batch の最長の組が変わり詰めの長さが変わった影響と見られる．推測），1,024 超の 333 組は中央値 2.40e-3・p99 0.299・最大 0.847，|差| > 1e-3 が 204 組．
- **smoke**：失敗 0 件で有効．
- **H-L1 の数値**（対照は G-F16 のダンプ）：非有限 0．n_R3 = 1（qid enronqa/holdout/3294-0．候補の最長の組 1,364 トークン．Δc_R3 = −1），ほかに対照の上位 2 候補の差 < 2e-3 の同点 1 問（4030-0）．n_V2 = 0・Δc_V2 = 0（同点 0）．機械判定 **「一致する」**．記述：fp32 の表に対しても同じ値（R3′ の食い違い 1・同点 1・Δc −1，V2 は 0）．表との Spearman（問ごと）の最小 0.871，候補ごとの上位 1 通の一致 0.9815．
- **H-L2 の数値**（X_req．問/秒）：R1 2.276 → 2.632（S = 1.156），R2 2.276 → 2.630（1.156），R3 2.278 → 2.626（1.152）．S の中央値 1.156（当てはめの見込み 1.147 の 1.008 倍）．機械判定 **「速くなる」**．記述：server の `duration_s` p50 4.126〜4.129 → 3.803〜3.811 秒・p95 7.32〜7.33 → 4.16〜4.18 秒，問の待ち時間 p50 12.47〜12.48 → 11.46〜11.48 秒・p95 16.75〜16.77 → 12.19〜12.22 秒，GPU の使用率の平均 94.8〜95.2 → 94.2〜94.5 %，**GPU メモリの最大 4,214〜4,240 → 1,950〜1,992 MiB**，温度の最大 78〜79 °C（83 °C 未満），区間の SW Thermal Slowdown の累計の差 0，制御点の CPU 0.012〜0.0126．1 周の要求の終わった時刻の間隔の和（288 問・863 個）125.81 → 109.06 秒（比 1.154），1,024 超の組を含む要求（8,192 側 249 個・1,024 側 250 個．先頭の要求は間隔が無いため）の和 56.62 → 39.97 秒，それ以外 69.19 → 69.08 秒．
- **事前登録の機械適用**：成功条件 (1)(2) を満たし，H-L1 一致・H-L2 速くなる → 機械的には「採用」（`verdict.json` の `mechanical_outcome`．採否の評価は rc-evaluator）．
- 結果：`results/d0009_b2_ml1024_{l8kpass,l1kpass,smoke,r{1,2,3}_{l8k,l1k}}/`，`results/d0009_b2_scoring_cost_maxlen1024/{verdict.json,maxlen_summary.json,maxlen_agreement.json,gat.json,gtr.json,token_lengths.json,analysis_report.md,chain.log}`．実行の結果は未 commit（phase 3 が commit する）．

### Iteration 39 実行済み：分析・考察（2026-11-10．research-cycle の phase 3．判定：**採用**〔H-L2 速くなる かつ H-L1 一致する．値 `max_length_1024` を閉じる．既定の挙動は変えない〕．レバー `d0009.B2_scoring_cost` は使い切り，次は新しいレバー `d0009.B2_colocated_scoring`（B128））

**変更**：cross-encoder（bge-reranker-v2-m3．両側 fp16・Sigmoid は fp32）の 1 組の最大長を 8,192 から 1,024 へ（`longest_first` で文書の末尾を落とす）．`atrium score-server --max-length 1024` の追加だけの引数（commit 915869d）．attention は両側 sdpa，効いている最大長は 8,192 と 1,024（G-AT）．

**結果**（wafl502 の 1 枚．無効な実行 0・失敗の要求 0・冷ます待ち 0 秒・SW Thermal Slowdown の累計の差 0．数値は `maxlen_summary.json`・`maxlen_agreement.json`・`gtr.json` から確かめた）

| ラウンド（順） | X_req 8,192（問/秒） | X_req 1,024 | S | server の 5 組の時間 p95 8,192 → 1,024（秒） | 問の待ち時間 p95（秒） | GPU メモリの最大 | 温度の最大 |
|---|---|---|---|---|---|---|---|
| 1（1,024 → 8,192） | 2.276 | 2.632 | 1.156 | 7.33 → 4.16 | 16.77 → 12.19 | 4,214 → 1,950 MiB | 78 / 78 °C |
| 2（8,192 → 1,024） | 2.276 | 2.630 | 1.156 | 7.33 → 4.17 | 16.77 → 12.20 | 4,214 → 1,980 MiB | 79 / 78 °C |
| 3（8,192 → 1,024） | 2.278 | 2.626 | 1.152 | 7.32 → 4.18 | 16.75 → 12.22 | 4,240 → 1,992 MiB | 78 / 78 °C |

- 1 周の要求の終わった時刻の間隔の和（863 個）：125.81 → 109.06 秒（比 1.154）．1,024 を超える組を含む要求は 56.62 → 39.97 秒，それ以外は 69.19 → 69.08 秒．
- 一致（対照は同じ日の fp16・8,192．G-F16 は Iteration 38 の fp16 の 1 周と |差| 0.0 で一致）：非有限 0．1,024 以下の 3,987 組の |差| は中央値 0・p99 0・最大 1.17e−3，1,024 を超える 333 組は中央値 2.40e−3・p99 0.299・最大 0.847（|差| > 1e−3 が 204 組）．R3′ の食い違い 1 問（enronqa/holdout/3294-0．候補の最長の組 1,364 トークン．正解の候補から不正解の候補へ，Δc_R3 = −1），同点として数えない食い違い 1 問（4030-0．正誤の変化 0）．V2 の食い違い 0・Δc_V2 = 0．fp32 の表に対しても同じ値．表との問ごとの Spearman の中央値 1.0・最小 0.871，候補ごとの上位 1 通の一致 0.981．
- 機械判定：H-L1 agree，H-L2 faster，`mechanical_outcome` adopt．`verdict.json` に `adoption` を足した．

**ノイズか信号か**
- 速さ：S のラウンドの間の揺れは 1.152〜1.156（0.4%）で，閾値 1.08 との差（約 7%）はその 15 倍以上ある．順の違うラウンド（r1 は 1,024 が先）でも同じ値で，順の効果も見えない．8,192 側の X_req 2.276〜2.278 は Iteration 38 の fp16 の 2.278〜2.282 と 0.2% 以内で合い，対照も再現している．server の側の時間（p95 で 1.76 倍短い）と 1 周の間隔の比 1.154 も S と合う．**有意な変化（信号）**．
- 一致：R3′ の 1 問（1/288 ≈ 0.0035）は Iteration 23 の同等の幅 ±0.005 の中で，事前登録の許容（n ≤ 2・Δc ≥ −1）の中だが，Δc_R3 = −1 は許容の境目にある．食い違った問の候補は 1,024 を超える組を含み，切ったことの効果と読める（GPU の違いや fp16 の丸めでは Iteration 37・38 で 0 問だった）．つまり「選択が全く変わらない」ではなく「1 問変わり，その大きさはノイズの幅に収まる」が正しい読みである．V2 は 0 問で，ce の得点の他に特徴量を持つ V2 の方が R3′（候補ごとの ce の最大だけで選ぶ）より切ることに鈍い．

**仮説との一致・不一致**
- 「処理量は 1.08 倍以上」は合う．大きさは当てはめの見込み 1.147 に対して 1.156（1.008 倍）で，期待効果 1.10〜1.20 の中にある．1 周の間隔の内訳で，短くなったのは 1,024 を超える組を含む要求だけ（56.6 → 40.0 秒）で，それ以外は 69.2 → 69.1 秒と変わらない．調査の (2) の推測（短縮は長い組と，それに合わせて詰めていた同じ batch の他の通から来る）と合う．
- 「選ぶ候補は同点を除いて 2 問以下・Δc ≥ −1」は合う（R3′ 1 問・Δc −1，V2 0 問）．期待効果の 0〜3 問の範囲．
- GPU メモリの最大は 4.2 → 2.0 GB で見込みどおり下がった．温度の最大 78〜79 °C は Iteration 38 と同じ．
- 想定外：1,024 以下の組にも最大 1.17e−3 の差が出た（中央値・p99 は 0）．同じ batch の最長の組が切られて詰めの長さが変わったことで，fp16 の計算が変わったと見られる（推測．確かめていない）．選択には効いていない．言語崩れ・発散・OOM・非有限は無い．

**判定**：**採用**．事前登録の成功条件 (1)（G-ENV0・G-F16・G-AT・G-TR・smoke の通過）・(2)（有効なラウンド 3）・(3)（H-L1・H-L2 の判定と 3 つの出力）を満たし，H-L2 が「速くなる」かつ H-L1 が「一致する」．値 `max_length_1024` を閉じる．後の反復で採点に fp16・最大長 1,024 を使ってよい根拠とする（`CrossEncoderReranker` の既定は fp32・最大長の指定なしのまま変えない）．

**主張できる範囲**：wafl502 の RTX 3060 1 枚で，H の 288 問の採点（15 組/問・batch 4・fp16）の最大長を 8,192 から 1,024 にすると，閉じた系 C = 30 の処理量は 2.276〜2.278 → 2.626〜2.632 問/秒（1.15 倍），GPU メモリの最大は 4.2 → 2.0 GB になり，R3′ の選ぶ候補は 288 問のうち 1 問（正解 → 不正解），V2 は 0 問変わる．Iteration 38 と合わせた fp32・8,192 からの累積は処理量 0.681 → 約 2.63 問/秒（約 3.86 倍．別の日の値どうしの比で記述），GPU メモリの最大 7.5 → 2.0 GB．
**主張できない範囲**（事前登録のまま）：H の 288 問以外の質問集合での選択の一致（1,024 を超える組は H で 7.7% で，長いメールの多い集合では速さの効果も食い違いも大きくなりうる），正答率の変化の検定（McNemar は行っていない），fp32 での最大長 1,024 の速さ，512 など他の最大長・MaxP・大きい batch・TEI，生成と同じ GPU に載せた場合の可否と速さ（2.0 + 約 6.7 GB で 12 GB に収まる見込みは出たが測っていない），複数の GPU，wafl502 以外の機．

**学び**
- **1 周の要求の間隔を「詰めた長さ × 通数」とその 2 乗で回帰した当てはめは，速さの比を 0.8% の誤差で当てた**（見込み 1.147・実測 1.156）．Iteration 38 の学び（公式の倍率では外す）への答えとして，入力の形を変えるレバーの速さは，同じ日の 1 周のダンプからこの当てはめで見込みを立てて閾値を置くのがよい．
- **最大長で切る効果は長い組の割合でほぼ決まる**：短くなったのは 1,024 を超える組を含む要求（全体の約 29%）だけで，それ以外は変わらなかった．H では 1,024 を超える組が 7.7% で 1.15 倍だったので，別の質問集合に当てはめるときは，先に組の長さの分布を数えれば速さも選択の変化の上限も見込める．
- **fp16 では，ある組の得点が同じ batch の他の組（詰めの長さ）に依存する**：1,024 以下の組でも最大 1.17e−3 動いた．G-F16 が |差| 0.0 で通ったのは batch の組み方が同じだったためで，batch の組み方・大きさを変えるレバー（大きい batch・長さで並べ替える等）では，fp16 の |差| のゲートを 1e−3 で置くと短い組でも不通過になりうる．選択の一致と正誤の変化で判定する形（H-F1・H-L1）を引き継ぐ．
- **R3′（候補ごとの ce の最大）は V2 より得点の変化に敏感**：切ったことで R3′ は 1 問変わり，V2 は変わらなかった．採点の得点を変えるレバーで主構成（V2）の影響を見るなら，R3′ の食い違いは上限の目安として読める．

## Iteration 38: cross-encoder の採点を半精度にしたときの速さと選ぶ候補の一致

**位置づけ**：レバー `d0009.B2_scoring_cost` の値 `fp16`（backlog B124 (3)．Iteration 37 の評価で levers の末尾に足した）．設計の判断は backlog B125．d0009 B2 に着手を書き，§E の表を直した（運用ルール 9）．この節が事前登録である．**rc-executor は，実機の実行（G-ENV0 以降）より前に，実装とこの節を同じ commit に入れて push する**．wafl500・501・509 は使わない（B120・B122・B123）．

### 調査で分かったこと

**(1) 今の採点の経路（コードの確認．事実）**
- `CrossEncoderReranker`（`src/atrium/requester.py`）は sentence-transformers 3.4.1 の `CrossEncoder(MODEL, device, revision)` を引数なしで作る．dtype の指定が無いので重みも計算も fp32，`max_length` は None で tokenizer の上限（bge-reranker-v2-m3 は 8,192）まで切らない，`predict(..., batch_size=4)`．torch 2.14.1・transformers 4.57.6（uv.lock）．
- sentence-transformers 3.4.1 の `predict` は，モデルの出力の logits に活性化（num_labels 1 なので Sigmoid）を**モデルの dtype のまま**かけ，最後に `.float()` で fp32 にする（`.venv` の `cross_encoder/CrossEncoder.py` の 440〜454 行）．dtype は `automodel_args={"torch_dtype": ...}` で `from_pretrained` に渡る．→ fp16 のモデルをそのまま使うと Sigmoid の出力が fp16 に丸められ，[0.5, 1) では刻みが 2^−11 ≈ 4.9e−4 になる（IEEE binary16 の仕様から．事実）．R3′ は候補ごとの最大（ce_max）で選ぶので，0.9 を超える得点の多い問では丸めによる人工的な同点が増える（推測）．
- 主構成の選択 V2（`results/d0009_b3_verify/answer_verifier_selector.json`）の特徴量には `ce_max`・`ce_top1` が入っている（係数 0.449・0.128．他は `probe_fused`・`bm25_max`・`rrf_max`・`avg_logprob`・`v` など）．H の 288 問の `v` は `results/d0009_b3v_h/verify_features.jsonl` にあり，候補の正誤（qwen3:8b）は `results/d0009_a3_p1/candidate_judgements.jsonl` にある．→ cross-encoder の得点を差し替えれば，R3′ と V2 の選択と正誤の変化をオフラインで出せる（新しい判定の呼び出しは要らない）．
- Iteration 37 の G-S のダンプ（`results/d0009_b2_split_scoring_gs/scores.jsonl`．qid・candidate・doc_id・score）と同じ形で fp16 の得点を書き出せる．

**(2) 外部の情報（tavily．出典付き．事実と推測を分ける）**
- sentence-transformers の公式文書 "Speeding up Inference"（Cross Encoder．https://sbert.net/docs/cross_encoder/usage/efficiency.html ．2026 年 7 月に RTX 3090・torch 2.12 で測り直した値）：GPU では fp16（`model_kwargs={"torch_dtype": "float16"}` か `model.half()`）を既定の推奨とし，「大きい reranker では半精度は 2〜3 倍の効果がある」．比べた 4 モデルに `BAAI/bge-reranker-v2-m3`（568M．batch 2〜32）を含む．品質は NanoBEIR の MS MARCO・NQ の NDCG@10 を fp32 と比べている（図の値は本文に無く，bge-reranker-v2-m3 だけの値は読めていない）．Flash Attention 2 は分類の頭では入力の詰めが効かず，fp16 と同じか遅いので推奨しない，CPU の半精度は約 0.17 倍．→ 今回は SDPA などの attention の実装は変えない（dtype だけ）．
- bge-reranker-v2-m3 の作者（BAAI）は Hugging Face の議論 #10 "bf16 vs fp16"（https://huggingface.co/BAAI/bge-reranker-v2-m3/discussions/10 ）で「fp16 で fine-tune したので fp16 が望ましい．時間を大きく節約でき，精度への影響は最小」と答えている．BGE documentation "BGE Reranker"（https://bge-model.com/tutorial/5_Reranking/5.2.html ）も fp16 は速いが性能がわずかに下がるとする（Iteration 37 の出典と同じ）．どちらも定量の値は無い．
- 第三者の報告では，fp16 の速さの効果は tensor core の有無に依存し，無い GPU では約 20% にとどまる例がある（Stack Overflow "FP16 not even two times faster than using FP32 in TensorRT"．https://stackoverflow.com/questions/56554004 ）．RoBERTa-Base の分類で fp16 の推論が大きく速く，F0.5 の差が有意でなかった報告もある（GumGum Tech Blog, I. Shrivastava "Improving Inference Speeds of Transformer Models"．https://medium.com/gumgum-tech/improving-inference-speeds-of-transformer-models-e03944a018aa ）．→ RTX 3060（Ampere）は fp16 の tensor core を持つので，効果は 2 倍前後と見込む（推測．本基盤は batch 4・長いメールで，公式の測定と条件が違う）．
- PyTorch はビット単位の一致を保証しない（Iteration 37 の出典）ので，fp32 の同じ日の 1 周（G-F32）を対照に置き，GPU の違い（9.5e−6）と dtype の違いを分ける．

### 仮説

bge-reranker-v2-m3 の採点を fp16 にすると，RTX 3060 1 枚の採点の処理量は fp32 の 1.5 倍以上になり（公式の 2〜3 倍の見込みより控えめに置く），得点の差は選択を変えるほど大きくない（R3′ と V2 で選ぶ候補が同点を除いて 288 問のうち 2 問以下しか変わらず，正誤の純の変化は −1 問以上）．

### 単一レバー

**cross-encoder の採点のモデルの dtype** を **fp32（今．`CrossEncoder` の既定）から fp16 へ**替える．
- fp16 の値の定義（事前に固定）：重みと計算を `automodel_args={"torch_dtype": torch.float16}` で fp16 にし，`predict` には `activation_fct=torch.nn.Identity()` を渡して logits を受け取り，**Sigmoid は fp32 に直してから**質問者の側で計算する（上の (1) の丸めによる人工的な同点を避けるため．BAAI の FlagEmbedding の `FlagReranker` も logits を float にしてから正規化すると理解しているが，確かめていない）．fp32 の経路は今の呼び出しをそのまま残し，ビット単位で今と同じにする．
- 変えないもの：モデル・revision・`batch_size` 4・最大長（切らない）・attention の実装（transformers の既定のまま．両 dtype で実際の `config._attn_implementation` を記録する）・文の作り（題 + 改行 + 本文）・候補ごとに 5 通ずつ 1 回の呼び出し・lock（1 GPU の上で直列）．

### 固定する構成

- 採点の入力・負荷の形は Iteration 37 のまま：H の 288 問（`holdout`・`question_limit: 2`）の 3 候補 × 上位 5 通（`results/d0009_a3_p1/results.jsonl` の `context_doc_ids`．計 4,320 組），閉じた系・同時の問 C = 30，`atrium score-bench`（制御点 wafl-ctrl5 の CPU）→ `atrium score-server`．
- GPU は **wafl502 の 1 枚**（G = 1）．他の GPU の格子は流さない．生成・取得・probe は流さず，30 台の専門家は deploy しない．wafl502 の自分たちの Ollama の llama3.1:8b は各実行の前に `keep_alive: 0` で降ろす（Iteration 37 と同じ．取り消せる操作）．他の研究者のプロセスに触れない．gpu4 の GPU は使わない（運用ルール 14）．
- config.yaml の実験の経路（`atrium run`）は変えない（Iteration 37 と同じく CLI の引数で dtype を渡す．B122 (7) と同じ扱い）．

### 実行の手順と順序（事前に固定）

1. **G-ENV0**：wafl502 で他の研究者の GPU のプロセスが 0（あれば最大 2 時間待つ），SW Thermal Slowdown・HW Slowdown が Not Active，温度 ≤ 60 °C．SW Thermal Slowdown の累計を記録する．
2. **G-F32（新しいコードの fp32 の経路の退行の確かめ．同じ日の対照）**：fp32 の server で 288 問を 1 周（`--one-pass --dump-scores`）．全 4,320 組で表 `artifacts/enronqa/ce_table/holdout_owner.jsonl` との |差| ≤ 1e−3，R3′ の選択が同点（表の上位 2 候補の差 < 2e−3）を除いて 288 問で一致，ダンプから作り直した `ce_max`・`ce_top1` が `results/d0009_a3_p1/ce_features.jsonl` と |差| ≤ 1e−3 で一致（V2 の特徴量の作り直しの確かめ）．不通過なら本番を流さない．
3. **fp16 の 1 周（H-F1 の材料）**：fp16 の server で 288 問を 1 周してダンプする．server の `/healthz` で dtype と attention の実装を記録し，**G-AT**：両 dtype で attention の実装と tokenizer の最大長が同じ．
4. **smoke**：fp16・慣らし 10 秒・区間 30 秒で失敗の要求 0 件．
5. **本番（H-F2 の材料）**：3 ラウンド．各ラウンドで fp32 と fp16 を 1 回ずつ，順は種 38 の無作為で決める．dtype を替えるたびに server を起動し直す．各実行は**慣らし 60 秒 + 測る区間 600 秒**（Iteration 37 の学び：G = 1 の完了は 30 問の塊に同期し，fp32 の周期は約 43.5 秒．600 秒は fp32 で約 14 周期）．各実行の前に温度 ≤ 60 °C・SW Thermal Slowdown が Not Active まで待つ（最大 15 分．冷ます時間を記録）．

### 測るもの

- **主（速さ）**：X_req＝測る区間に終わった採点の要求の数 ÷ 3 ÷ 600（問/秒に当たる．1 問は 3 要求）．同じラウンドの比 S_r = X_req(fp16) / X_req(fp32)．
- 記述（速さ）：区間に終わった問の数で数えた X（Iteration 37 の数え方），塊の周期から求めた X_period，server の返す要求ごとの `duration_s`（GPU の上の 5 組の時間）の p50・p95，問の待ち時間 p50・p95，GPU の使用率，GPU メモリの最大（nvidia-smi．生成の llama3.1:8b 約 6.7 GB と 12 GB の GPU に共存できるかの見込みの材料．共存は測らない），温度の最大，SW Thermal Slowdown の累計の差，制御点の CPU．Iteration 37 と並べる見積もり（記述）：X_req(fp16) と Iteration 37 の E を使った分け合いの上限 min(1.32 × (10 − G)/10, G·E·X_req(fp16))．
- **主（一致）**：fp16 の 1 周の 4,320 組について，(a) 表との |差| の中央値・p99・最大と，同じ日の fp32（G-F32）との |差| の同じ統計，(b) 非有限（NaN・inf）の組の数，(c) R3′ の選んだ候補の食い違い n_R3（表の上位 2 候補の差 < 2e−3 の問は同点として数えず，別に数を記録），(d) V2 の選んだ候補の食い違い n_V2（`ce_max`・`ce_top1` だけを fp16 の値に差し替え，他の特徴量と重みは `answer_verifier_selector.json` のまま．V2 の得点の上位 2 候補の差 < 1e−6 は同点として別に数える），(e) 選択が変わった問の正誤の純の変化 Δc_R3・Δc_V2（問の数．`candidate_judgements.jsonl` の印．新しい判定は行わない）．
- 記述（一致）：問ごとの 15 組の順位の一致（Spearman の中央値），候補ごとの上位 1 通の一致の割合．

### ゲートと有効な実行

- **有効な実行**：失敗の要求 0 件，区間の SW Thermal Slowdown の累計の差 0 秒・温度の最大 < 83 °C・他の研究者の GPU のプロセス 0．**安全の打ち切り**：実行中に 83 °C 以上か SW Thermal Slowdown が Active になったら止めて無効にし，60 °C 以下に戻るまで次を流さない（B120・B122・B123 の熱の運用）．
- **有効なラウンド**：同じラウンドの fp32 と fp16 の両方が有効．無効の実行は同じラウンドの最後に 1 回だけ流し直してよい．
- **機を替える規則（事前に固定）**：wafl502 で 2 回無効になったら（600 秒の区間は Iteration 37 の 120 秒より長く熱が溜まりやすい），残りの本番の**全てのラウンドを wafl503**（Iteration 37 で温度の最大 69 °C）で最初から流し直し（G-ENV0 も wafl503 で取り直す．G-F32・fp16 の 1 周は wafl502 のものを使う），backlog に記録する．wafl503 でも 2 回無効なら判定不能．wafl500・501・509 では補わない．

### 判定の規則

- **H-F1（一致．主）**：
  - 「一致する」：非有限 0，n_R3 ≤ 2 かつ n_V2 ≤ 2，かつ Δc_R3 ≥ −1 かつ Δc_V2 ≥ −1．
  - 「一致しない」：非有限が 1 以上，または n_R3 ≥ 6，または n_V2 ≥ 6，または Δc_R3 ≤ −3，または Δc_V2 ≤ −3．
  - それ以外は「決まらない」．
- **H-F2（速さ．主）**：有効なラウンドの全てで S_r ≥ 1.5 なら「速くなる」，全てで S_r < 1.15 なら「速くならない」，それ以外は「決まらない」．

**閾値の根拠とノイズの目安**：1 問の選択の変化は H の正答率で 1/288 ≈ 0.0035 で，Iteration 23 の同等の幅 ±0.005 に収まるのは純 1 問まで（Δc ≥ −1）．−3 問（≈ −0.010）は δ の根拠にした記録時点の流し直しの幅の最大 0.006（d0009 A3）を超える．fp32 の GPU の違いでは食い違い 0（Iteration 37 の G-S）なので，2 問以下を「GPU の違い程度」とみなした．速さは Iteration 37 の同じ G のラウンドの揺れが X で最大 4.3% で，比の揺れは約 ±6% の見込み（推測）．1.15 はその 2 倍以上の差として置いた．1.5 は，1 枚の fp16 が約 1.0〜1.1 問/秒になり，Iteration 37 の分け合いの見積もりの最大（G = 2 の約 1.06 問/秒）を 1 枚で得られる大きさとして置いた．

### 成功条件（事前登録）

(1) G-ENV0・G-F32・G-AT・smoke を通過し，(2) 有効なラウンドが 2 以上あり，(3) H-F1・H-F2 を判定し，`results/d0009_b2_scoring_cost_fp16/{verdict.json,fp16_summary.json,analysis_report.md}` に書く．
- **採用**：(1)〜(3) を満たし，H-F2 が「速くなる」かつ H-F1 が「一致する」．値 `fp16` を閉じる（後の反復で採点に fp16 を使ってよい根拠とする．既定の挙動は変えない）．
- **棄却**：(1)〜(3) を満たし，H-F2 が「速くならない」か H-F1 が「一致しない」．値を閉じる．
- それ以外の組み合わせは「決まらない」で，採用でも棄却でもない記述として値を閉じる（ラウンドを足さない）．
- (1) か (2) を満たさなければ判定不能で，値を閉じずに原因を backlog に残す．G-F32 が不通過なら本番を流さない．

### 期待効果（見込み．検証対象ではない）

S ≈ 1.8〜2.5（X_req(fp32) ≈ 0.69〜0.75，X_req(fp16) ≈ 1.3〜1.8 問/秒）．1 枚の fp16 で Iteration 29 の P2P の処理量 1.32 問/秒に届く見込み．GPU メモリの最大は fp32 の 7.0〜8.4 GB から 4〜5 GB 前後へ下がり，llama3.1:8b（約 6.7 GB）との共存が 12 GB に収まる見込みが出る（推測．共存は測らない）．得点の差は中央値 1e−4〜1e−3 程度，n_R3・n_V2 は 0〜2（推測）．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動は変えない）

- `src/atrium/requester.py`：`CrossEncoderReranker.__init__` に省略可能な引数 `dtype: Literal["float32", "float16"] = "float32"`．float16 のときだけ `automodel_args={"torch_dtype": torch.float16}` を渡し，`scores` は `activation_fct=torch.nn.Identity()` で logits を受け取って fp32（numpy の float64 でも可）で Sigmoid をかける．float32 のときは今の `predict` の呼び出しをそのまま使う（ビット単位で今と同じ）．Sigmoid の関数は単体の試験を付ける．
- `src/atrium/score_server.py`・`src/atrium/cli.py`：`atrium score-server --dtype {float32,float16}`（既定 float32）．`/healthz` に `dtype`・`attn_implementation`（`model.config._attn_implementation`）・tokenizer の最大長を足す．`scripts/remote/score_server.sh` に dtype を渡す引数か環境変数（既定 float32）を足す．image の atrium-full を publish し直す必要がある（運用ルール 7）．
- 負荷の生成は今の `atrium score-bench`（`--warmup-s 60 --measure-s 600`）．X_req は `requests.jsonl` の終わった時刻から集計で出す（score-bench の変更は要らない見込み）．
- chain：`scripts/d0009/b2c_chain.sh`（G-ENV0 → Ollama を降ろす → fp32 の server → G-F32 → fp16 の server → fp16 の 1 周・G-AT → smoke → 本番 3 ラウンド → server の停止 → 後の nvidia-smi）．実行名は `results/d0009_b2_fp16_{f32pass,f16pass,smoke,r<round>_<dtype>}/`．Iteration 37 の `b2_chain.sh`・`b2_gpu_snapshot.sh` の熱の待ち・打ち切り・記録をそのまま使う．
- 集計：`scripts/d0009/b2c_verdict.py` → `results/d0009_b2_scoring_cost_fp16/`．V2 の当てはめは `atrium.answer_select_eval` の既存の関数を使い，`ce_max`・`ce_top1` の読み込みだけを差し替える．判定の規則（H-F1・H-F2）は単体の試験で境界（2・3・5・6 問，1.15・1.5）を確かめる．
- B118・提案 X1〜X4 は混ぜない．

### 主張できない範囲（事前に書く）

- 最大長 1,024・大きい batch・TEI・Flash Attention・bf16 の値（別の値かレバー．次の値は `max_length_1024`）．
- 複数の GPU での fp16 の効率（Iteration 37 の E を借りた見積もりだけ），生成と同じ GPU に共存させた場合の速さと可否（メモリの最大は記述するが共存は測らない）．
- H の 288 問以外の質問集合での選択の一致，正答率の変化の検定（288 問の候補の上の記述で，McNemar の判定は行わない）．
- RTX 3060（wafl502 か 503）以外の GPU の値，熱の減速の起きる状態の値．

### 実行の記録（rc-executor．評価は rc-evaluator が行う）

実装と事前登録は commit 43a0152（実機より前に push）．結果は `results/d0009_b2_scoring_cost_fp16/`，実行は `results/d0009_b2_fp16_*/`．wafl502 のまま 3 ラウンドで，無効な実行・熱の打ち切り・失敗の要求は 0．
- G-ENV0・G-F32（表との最大 |差| 9.51e-6，選択の食い違い 0）・G-AT（sdpa・最大長 8192）・smoke は通過．
- H-F1 の材料：fp16 の 4,320 組は非有限 0，表との |差| の最大 2.44e-3，R3′・V2 の食い違い 0，Δc 0．機械判定は agree．
- H-F2 の材料：X_req（問/秒）fp32 0.6806 → fp16 2.278（S = 3.347・3.348・3.353）．機械判定は faster．GPU メモリの最大 7.5 → 4.3 GB，温度の最大 78〜79 °C．
- 注意：`fp16_summary.json` の `x_period_qps` は塊の前提が fp16 で崩れるので参考にならない（判定は X_req）．

### Iteration 38 実行済み：分析・考察（2026-11-10．research-cycle の phase 3．判定：**採用**〔H-F2 速くなる かつ H-F1 一致する．値 `fp16` を閉じる．既定の挙動は変えない〕．次は同じレバーの値 `max_length_1024`（B126））

**変更**：cross-encoder（bge-reranker-v2-m3）の重みと計算の dtype を fp32 から fp16 へ（Sigmoid は logits を fp32 に直してから）．`atrium score-server --dtype float16` の追加だけの引数（commit 43a0152）．attention は両 dtype とも sdpa，tokenizer の最大長は 8,192（G-AT）．

**結果**（wafl502 の 1 枚．無効な実行 0・熱の打ち切り 0・失敗の要求 0・冷ます待ち 0 秒・SW Thermal Slowdown の累計の差 0）

| ラウンド | X_req fp32（問/秒） | X_req fp16 | S | server の 5 組の時間 p50 fp32 → fp16（秒） | 問の待ち時間 p50 fp32 → fp16（秒） | GPU メモリの最大 fp32 → fp16 | 温度の最大 |
|---|---|---|---|---|---|---|---|
| 1 | 0.681 | 2.278 | 3.347 | 13.93 → 4.12 | 41.5 → 12.5 | 7,542 → 4,276 MiB | 78 °C |
| 2 | 0.681 | 2.278 | 3.348 | 13.92 → 4.12 | 41.5 → 12.5 | 7,498 → 4,260 MiB | 78 °C |
| 3 | 0.681 | 2.282 | 3.353 | 13.92 → 4.12 | 41.5 → 12.5 | 7,540 → 4,260 MiB | 79 °C |

- 一致（fp16 の 1 周の 4,320 組）：非有限 0．表との |差| の中央値 1.6e−5・p99 8.4e−4・最大 2.44e−3（同じ日の fp32 との差もほぼ同じ．fp32 の GPU の違い 9.5e−6 の約 250 倍だが，選択には届かない）．R3′・V2 とも，表に対しても同じ日の fp32 に対しても食い違い 0（同点 0），Δc_R3 = Δc_V2 = 0．問ごとの 15 組の順位の Spearman は中央値 1.0・最小 0.996，候補ごとの上位 1 通の一致は 863/864．
- 機械判定：H-F1 agree，H-F2 faster（3 ラウンド全てで S ≥ 1.5）．`verdict.json` に `adoption` を足した．

**ノイズか信号か**
- S のラウンドの間の揺れは 3.347〜3.353（0.2%）で，閾値 1.5 との差（約 2.2 倍）は事前に見込んだ比の揺れ ±6% と比べて桁違いに大きい．server の側の 5 組の時間の比（p50 で 3.38 倍）も S と合うので，速くなったのは GPU の上の計算で，負荷の生成や数え方の作りものではない．**有意な変化（信号）**．
- fp32 の X_req は 3 ラウンドとも 0.6806（区間 600 秒に 1,225 要求）で同じ値だった．同じ問の順・同じ同期の閉じた系で，600 秒は fp32 の塊の周期（約 43.5 秒）の約 14 倍なので，量子化の偏りは 1 塊分（30 問）÷ 14 周期 ≈ 1/14 未満（約 7% 未満）で，揺れ 0 自体は精度の証拠ではない（Iteration 37 の学び）．Iteration 37 の塊の間隔からの X_period(1) 0.690 とは −1.4% で合う．fp16 の側は塊が崩れ（待ち時間の p50 12.5 秒で区間に約 48 周期．`x_count_qps` 2.273 と X_req 2.278 が 0.2% で合う），数え方の偏りは小さい．よって S の過大は最大でも数 % で，判定は変わらない．
- 一致の側は食い違い 0 問で，閾値（2 問）と比べてノイズの議論の余地が無い．

**仮説との一致・不一致**
- 「処理量は 1.5 倍以上」は合う．ただし大きさは見込み（S ≈ 1.8〜2.5）を超えて約 3.35 倍だった（想定外．公式の「2〜3 倍」の上端も超える）．原因の候補（推測．確かめていない）：PyTorch は既定で fp32 の行列積に TF32 を使わない（`torch.backends.cuda.matmul.allow_tf32` の既定 False）ので，fp32 は Ampere の tensor core を使わず，fp16 だけが tensor core に乗る．加えて，切らない長いメールでは attention とメモリの転送量の半減が効く．
- 「得点の差は選択を変えない」は合う（食い違い 0・Δc 0）．得点の差の中央値 1.6e−5 は見込み（1e−4〜1e−3）より小さく，最大 2.44e−3 は見込みの範囲．
- GPU メモリの最大は見込みどおり 7.5 → 4.3 GB．GPU の使用率は 98% → 95% に下がった（tokenize などの CPU の側の割合が相対的に増えた可能性．推測）．温度の最大は fp32・fp16 とも 78〜79 °C で，600 秒の連続の負荷でも wafl502 は 83 °C に届かなかった（B125 要レビュー (c)）．
- 想定外の挙動（言語崩れ・発散・OOM・非有限）は無い．

**判定**：**採用**．事前登録の成功条件 (1)（G-ENV0・G-F32・G-AT・smoke の通過）・(2)（有効なラウンド 3）・(3)（H-F1・H-F2 の判定と 3 つの出力）を満たし，H-F2 が「速くなる」かつ H-F1 が「一致する」．値 `fp16` を閉じる．後の反復で採点に fp16 を使ってよい根拠とする（`CrossEncoderReranker` の既定は fp32 のまま変えない）．

**主張できる範囲**：wafl502 の RTX 3060 1 枚で，H の 288 問の採点（15 組/問・最大長は切らない・batch 4）を fp16（Sigmoid は fp32）にすると，閉じた系 C = 30 の処理量は 0.681 → 2.278〜2.282 問/秒（3.35 倍），GPU メモリの最大は 7.5 → 4.3 GB になり，R3′・V2 の選ぶ候補は 288 問の全てで変わらない．1 枚の fp16 の処理量は Iteration 29 の P2P の処理量 1.32 問/秒を超え，Iteration 37 の G = 4（fp32）の 2.49〜2.60 問/秒に近い．
**主張できない範囲**：生成と同じ GPU に載せた場合の可否と速さ（4.3 + 約 6.7 GB ≈ 11 GB で 12 GB に収まる見込みは出たが測っていない），複数の GPU での fp16，wafl502 以外の機，公式の `CrossEncoder` の fp16 のまま（Sigmoid も fp16）の値，H 以外の質問集合での選択の一致．分け合いの見積もり（記述．測定ではない）：fp16 なら採点に 1 枚を回すだけで min(1.32 × 9/10, 2.278) = 1.188 問/秒で，fp32 の最大（G = 2 の 1.056）を上回る．

**学び**
- **fp32 と fp16 の速さの比は，見込みの「2 倍前後」より大きく 3.35 倍だった**．RTX 3060 で PyTorch の既定（TF32 を使わない fp32）と比べる場合，公式の文書の倍率をそのまま見込みに使うと過小になりうる（原因は推測で確かめていない）．次に速さを見込むときは server の側の `duration_s` を smoke で先に測って事前登録の見込みに使う．
- **閉じた系の塊の同期は，速くなった側で崩れる**：fp32 は 30 問の塊（周期約 43.5 秒）のまま，fp16 は塊が崩れたので，`x_period_qps`（塊の間隔からの値）は fp16 で 0.94〜1.04 と意味の無い値になった．dtype のように速さの変わるレバーの比は，区間に終わった要求の数（X_req）で数えるのが両側で頑健で，Iteration 37 の学び (ii) を事前登録に入れたことが効いた．
- **fp16 の得点の差（最大 2.4e−3）は fp32 の GPU の違い（9.5e−6）より 2 桁大きいが，選択（R3′ の候補ごとの最大・V2 の回帰）には効かない**：選択の境目（候補の間の差）がこの差より十分に大きい問ばかりだったため（H の同点 0）．得点の |差| のゲート（G-F32 の 1e−3）を fp16 にそのまま当てはめると不通過になるので，得点を変えるレバーでは |差| ではなく選択の一致と正誤の変化で判定する形（今回の H-F1）が適切である．
- 600 秒の連続の負荷でも wafl502 は最大 79 °C で，Iteration 37（120 秒）の wafl502 と同じ水準だった．長い区間の測定でも wafl502 は熱の余裕がある．

## Iteration 37: cross-encoder の採点を複数の GPU に分けたときの処理の速さ

**位置づけ**：レバー `d0009.B2_split_reranker` の値 `multi_gpu_scoring`（backlog B121 (3)）．B1 は wafl500 の冷却の人間の判断（B120 [needs-human]）まで保留し，**wafl500 に持続の負荷をかけない設計に限って** B2 に着手する．設計の判断は backlog B122．d0009 B2 に着手を書き，§E の表を直した（運用ルール 9）．この節が事前登録である．**rc-executor は，smoke と本番の実機の実行より前に，実装とこの節を同じ commit に入れて push する**．

### 調査で分かったこと

**(1) 今の採点の経路と費用（コードと既存の results の確認．事実）**
- 主構成（`owner_answer`・`answer.aggregate: cross_encoder`）では，質問者が 3 候補の文脈の上位 5 通（計 15 組）を `CrossEncoderReranker.scores`（`BAAI/bge-reranker-v2-m3`・固定の revision・`batch_size` 4．`src/atrium/requester.py`）で候補ごとに 1 回ずつ採点し，候補ごとの最大で選ぶ（R3′）．`threading.Lock` のため 1 つの GPU の上では直列である．`Requester._candidate_ce_scores` は `CandidateScorer` の Protocol（`scores(query, texts)`）を通して呼ぶ．
- 制御点 wafl-ctrl5 は CPU 専用（運用ルール 8）なので，Iteration 29〜36 の実機は `retrieval.ce_scores: table`（gpu4 で事前に計算した表 `ce_table/holdout_owner.jsonl` を引く）で採点の計算を除いていた．
- 1 問の採点の費用：gpu4（RTX 5090）で H の 288 問・15 組/問の平均 0.218 秒（中央値 0.202．`results/d0009_a6_load/table/cost.json`）．RTX 3060（制御点の旧 GPU）では p0007 F-6 で parallel 1 の p50 1.31 秒，空いた GPU の処理量 0.60 問/秒（journal_archive の F-6．`results/p0007_f6_verdict/sim_vs_live.json`）．Iteration 29 の見積もりで，採点を RTX 3060 1 枚に置くと P2P は 1.32 → 0.53 問/秒（採点が律速）．
- **GPU メモリ**：F-6 の実測で採点のプロセスは 7.0〜7.8 GB（長いメールで PyTorch の確保が膨らむ）．生成の llama3.1:8b（約 6.7 GB）と合わせると約 13.7 GB で，wafl500〜509 の RTX 3060（12 GB）に同時には載らない（d0009 B2 の注記）．
- 採点の入力は保存済み：Iteration 29 と同じ H の 288 問（`question_split: holdout`・`question_limit: 2`）の全てで，`results/d0009_a3_p1/results.jsonl` の `owner_answer.candidates[].context_doc_ids` が 3 候補 × 5 通＝15 組そろう（計 4,320 組．cost.json の `n_unique_pairs` と同じ数）．

**(2) 外部の情報（tavily．出典付き．事実と推測を分ける）**
- bge-reranker-v2-m3 は XLM-RoBERTa-Large 系の 568M パラメータの cross-encoder で（BGE documentation "BGE Reranker"．https://bge-model.com/tutorial/5_Reranking/5.2.html ），最大長は 8,192 トークン，学習は最大長 1,024 で行ったので `max_length=1024` を推奨する，と作者が答えている（Hugging Face のモデルの議論 #9．https://huggingface.co/BAAI/bge-reranker-v2-m3/discussions/9 ）．fp16 は速いが性能がわずかに下がる（同じ BGE documentation）．→ 最大長・fp16・batch の大きさは得点を変えるので，今回は変えない（単一レバー）．F-6 の 7〜8 GB は長いメールを切らずに入れていることと合う（推測）．
- 第三者の測定（TEI・fp16・Flash Attention・batch 64・短い文の条件）では RTX 3060 で毎秒 1 万組以上の値も載っているが（GigaGPU "Self-Hosted BGE Reranker Deployment Guide"．https://gigagpu.com/self-hosted-bge-reranker-deployment ．Spheron "Self-Host Embeddings and Rerankers: TEI on GPU Cloud"（2026）．https://www.spheron.network/blog/self-host-embedding-reranker-tei-gpu-cloud ），条件が違い（本基盤は fp32 相当・batch 4・長いメール），ベンダーのブログで測り方も分からないので参考にとどめる．本基盤の RTX 3060 の値は F-6 の約 11 組/秒．
- 複数の複製への振り分け：待っている要求の最も少ない先へ送る方式（least connections・join the shortest queue）は，振り分けが 1 か所に集まる場合に最も偏りが小さい．無作為の 2 つから選ぶ方式は，振り分ける側が分散して状態が古い場合の近似である（M. Mitzenmacher, "The Power of Two Choices in Randomized Load Balancing", 博士論文, 1996．https://www.eecs.harvard.edu/~michaelm/postscripts/mythesis.pdf ．HAProxy "Test driving power of two random choices load balancing"．https://www.haproxy.com/blog/power-of-two-load-balancing ）．→ 今回の振り分ける側は質問者 1 つなので，待ちの最も少ない GPU へ送る形にする．
- 浮動小数の一致：PyTorch は，同じ入力・同じ dtype でも計算の backend が違えば累積の順が違い，ビット単位の一致を保証しない（PyTorch "Reproducibility"．https://docs.pytorch.org/docs/stable/notes/randomness.html ）．→ 表（gpu4 の RTX 5090）と RTX 3060 の得点は完全には一致しない見込みで，許容の幅と選択の一致をゲートにする．
- 熱：多くの GPU は約 85 °C で driver がクロックを下げ，能動冷却の GPU で起きるならファンの故障か吸排気の障害を疑う（NVIDIA TensorRT "Hardware/Software Environment for Performance Measurements"．https://docs.nvidia.com/deeplearning/tensorrt/10.x.x/performance/hw-sw-environment.html ）．`clocks_event_reasons.sw_thermal_slowdown` で問い合わせられる（nvidia-smi `--help-query-gpu` の写し．https://gist.github.com/sansmoraxz/8a98d987f12d7edc983d611b8326fc67 ）．→ Iteration 36 の学びのとおり，流している間の SW Thermal Slowdown と温度を記録し，減速した実行を除く．

### 仮説

cross-encoder の採点は GPU ごとに独立で，問どうしに依存が無いので，質問者が採点を G 枚の GPU（wafl502〜509 の RTX 3060）へ待ちの最も少ない先に振り分ければ，採点の処理量 X(G) は G にほぼ比例して伸びる（G = 4 までの効率 E(G) = X(G) / (G·X(1)) ≥ 0.85）．X(1) は F-6 と同じ程度（約 0.5〜0.75 問/秒）で，G = 4 で Iteration 29 の P2P の処理量 1.32 問/秒（採点を表で除いた値）を超え，採点は律速でなくなる．

### 単一レバー

**候補の文脈の cross-encoder の採点を置く GPU の数**を，「1 つの GPU で直列（今の `CrossEncoderReranker`．F-6 の質問者の GPU に当たる）」から，**「G 枚の GPU に 1 つずつ採点の server を置き，質問者が候補ごとの採点の要求を，送っていて未完了の要求の最も少ない GPU へ送る」**へ替える．G ∈ {1, 2, 4, 8}．
- 採点の server の GPU は **wafl502〜509**（G = 1 は wafl502，G = 2 は 502・503，G = 4 は 502〜505，G = 8 は 502〜509 の入れ子）．**wafl500 は使わない**（B120）．**wafl501 も使わない**（SW Thermal Slowdown の起動からの累計が 5,829 秒で 10 台の最大．Iteration 36 の今回分の差は 0 だが，共有の機材に熱の負荷を寄せない予防．B122）．
- 計算の中身（モデル・revision・`batch_size` 4・dtype・最大長・文の作り「題 + 改行 + 本文」・候補ごとに 5 通ずつ 1 回の呼び出し）は今の `CrossEncoderReranker.scores` のまま変えない．

### 固定する構成

- 採点の入力：H の 288 問（Iteration 29・30・36 と同じ．`holdout`・`question_limit: 2`）の 3 候補 × 上位 5 通（`results/d0009_a3_p1/results.jsonl` の `context_doc_ids`．本文は制御点のデータの corpus から引く）．問は `itertools.cycle` で同じ順に回す．
- 負荷：閉じた系．同時の問の数 C = 30（Iteration 29 の parallel 30 と同じ）．1 問は 3 候補の採点の要求（各 5 通）を順に送り，3 つ目が返ったら完了．負荷の生成は制御点 wafl-ctrl5 の CPU（運用ルール 8 の範囲．GPU は使わない）．
- 実行の窓：慣らし 20 秒（数えない）＋測る区間 120 秒．
- **生成・取得・probe は流さない**（採点だけの測定．B121 の「wafl500 に持続の負荷をかけない設計」）．30 台の専門家は deploy しない（今の配置・config.yaml の `cluster.experts` は変えない）．
- GPU：使う機の自分たちの Ollama（`atrium-ollama-1`）の llama3.1:8b を，各実行の前に `keep_alive: 0` で VRAM から降ろす（13.7 GB の共存はできないため．取り消せる操作で，モデルのファイル・container・image は消さない．終わったら降ろしたままでよく，次の deploy・生成の要求で載る）．他の研究者のプロセスには触れない．gpu4 の GPU は使わない（運用ルール 14）．モデルは各機の `~/.cache/huggingface/` に `hf` CLI で取得したものを読み取り専用で mount する（運用ルール 15．無ければ `hf download BAAI/bge-reranker-v2-m3 --revision <固定の revision>`）．

### 実行の手順と順序（事前に固定）

1. **G-ENV0（各機の空きと熱．最初に 1 回）**：wafl502〜509 で nvidia-smi により他の研究者の GPU のプロセスが 0（あれば最大 2 時間待ち，空かない機があれば下の「台数が足りないとき」），SW Thermal Slowdown・HW Slowdown が Not Active，温度 ≤ 60 °C．SW Thermal Slowdown の累計を記録する．
2. **G-S（得点の一致．本番の前）**：G = 8 で H の 288 問を 1 周だけ採点し（負荷は C = 30），全 4,320 組の得点を表 `ce_table/holdout_owner.jsonl`（sha256 を記録）と比べる．**全組で |差| ≤ 1e−3**，かつ R3′ の選んだ候補の番号が **288 問の全てで表の選択と一致**（ただし表の上位 2 候補の得点の差が 2e−3 未満の問の食い違いは同点として許し，数を記録する）．満たさなければ本番を流さない（GPU の違いを超える食い違いは実装の誤りとみなす）．GPU ごとの最大の差も記録する．
3. **校正（GPU ごとの速さ．記述と G-CAL）**：各機を 1 枚ずつ C = 30・慣らし 10 秒・区間 60 秒で流し，x_h（問/秒）を得る．**G-CAL**：8 台の x_h が中央値の ±15% に入る．外れる機は記録し，その機を入れ子の最後（G = 8 だけに入る位置）へ回す（順の入れ替えは本番の前に 1 回だけ）．
4. **smoke**：G = 2・区間 30 秒．失敗の要求 0 件，両方の GPU に要求が届くこと．
5. **本番**：G ∈ {1, 2, 4, 8} を 3 ラウンド．ラウンドごとに G の順を種 37 の無作為な並べ替えで決める（Iteration 29 と同じ交互の形）．**各実行の前**に使う全ての機で温度 ≤ 60 °C・SW Thermal Slowdown が Not Active になるまで待つ（最大 15 分．冷ます時間を記録）．

### 測るもの

- 主：X(G)＝測る区間に完了した問の数 ÷ 区間の秒数（問/秒）．E(G) = X(G) / (G·X(1))（同じラウンドの X(1)）．
- 記述：問の採点の待ち時間（完了までの p50・p95），GPU ごとの受けた要求の数と GPU の使用率（nvidia-smi 1 秒ごと），各機の最大の GPU メモリ，温度の最大，SW Thermal Slowdown の累計の前後の差，制御点の CPU（/proc/stat），失敗の要求の数，校正の x_h の和 Σx_h に対する X(G) の比．
- 記述（見積もり．測定ではない）：同じ 10 枚の GPU を生成と採点で分け合う場合（同じ GPU に共存できないので，G 枚を採点に回すと生成は 10 − G 枚）の P2P の処理量の上限 min(1.32 × (10 − G) / 10, X(G)) を G ごとに計算する（Iteration 29 の「比は GPU の枚数 ÷ 1 問あたりの生成の数でおおむね説明できる」による線形の仮定）．

### ゲートと有効な実行

- **有効な実行**：失敗の要求 0 件，使った全ての機で区間の SW Thermal Slowdown の累計の差 0 秒・温度の最大 < 83 °C，他の研究者の GPU のプロセスが 0．**安全の打ち切り**：実行中にどの機かが 83 °C 以上か SW Thermal Slowdown が Active になったら，その実行を止めて無効にし，その機の温度が 60 °C 以下に戻るまで次を流さない（共有の機材に高温の負荷をかけ続けない．Iteration 36 の学び）．
- 無効になった実行は，同じラウンドの最後に 1 回だけ流し直してよい．同じ機で 2 回無効になったら，その機を含む G の残りの実行を流さず，B122 の手順（下の「台数が足りないとき」）に従い，backlog に記録する．
- **台数が足りないとき（事前に固定）**：G-ENV0 か熱の打ち切りで使える機が 8 台に足りなければ，G の格子を {1, 2, 4, 使える台数} に置き換える（4 台未満なら {1, 2, 使える台数}）．wafl500・wafl501 で補わない．

### 判定の規則

- **H-B2a（主．比例して伸びるか）**：G = 2・4 の両方で，有効なラウンドの全てで E(G) ≥ 0.85 なら「伸びる」．G = 4 で有効なラウンドの全てで E(4) < 0.70 なら「伸びない」．それ以外は「決まらない」．
- **H-B2b（採点が律速でなくなる台数）**：有効なラウンドの全てで X(G) ≥ 1.32 問/秒（Iteration 29 の P2P の処理量の中央値 1.3205）となる最小の G を G* とする（無ければ「8 枚でも律速」）．
- **H-B2c（記述）**：E(8) と，G = 8 で頭打ちのときに律速の候補（制御点の CPU の張り付き・GPU の使用率の低下・要求の偏り）のどれと合うか．

### 成功条件（事前登録）

(1) G-ENV0・G-S・G-CAL（入れ替えを含む）・smoke を通過し，(2) G ごとに有効なラウンドが 2 以上あり，(3) H-B2a・H-B2b を判定し，記述を `results/d0009_b2_split_scoring/{verdict.json,b2_summary.json,analysis_report.md}` に書く．
- **採用**：(1)〜(3) を満たし，H-B2a が「伸びる」．値 `multi_gpu_scoring` を閉じる．
- **棄却**：(1)〜(3) を満たし，H-B2a が「伸びない」．律速の候補を記録して値を閉じる．
- 「決まらない」は採用でも棄却でもない記述として値を閉じる（ラウンドを足さない）．
- (1) か (2) を満たさなければ判定不能で，値を閉じずに原因を backlog に残す．G-S が不通過なら本番を流さない．

**ノイズの目安**：Iteration 29 の同じ条件のラウンドの揺れは P2P 0.19%・中央 0.8%（生成の律速の値）．F-6 では GPU の共有の状態で採点の処理量が実行ごとに大きく動いた（0.60 と 0.241）．今回は他の研究者のプロセスが 0 で熱の減速の無い実行だけを使うので，揺れは数 % の見込み（推測）．閾値 0.85 と 0.70 はこの揺れより十分に大きい差として置いた．

### 期待効果（見込み．検証対象ではない）

X(1) ≈ 0.55〜0.75 問/秒，E(2)・E(4) ≈ 0.95，E(8) ≈ 0.9（8 × 約 0.6 ≈ 4.5〜5 問/秒．制御点の CPU は 1 問 15 本の文の JSON で余裕がある見込み）．G* = 3 の候補は格子に無いので G* = 4 の見込み．分け合いの見積もりでは G = 2 前後で min(1.32 × (10 − G)/10, X(G)) が最大（約 1.0〜1.1 問/秒．今の 1 枚の 0.53 の約 2 倍）．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動は変えない）

- `src/atrium/requester.py`：`CandidateScorer` を満たす新しいクラス（例 `RemoteCandidateScorer`．採点の server の URL の列を受け取り，候補ごとの要求を未完了の要求の最も少ない先へ送る．同数なら列の順．送り先ごとの数を記録できる）．`_candidate_ce_scores` は変えない．
- 採点の server：新しい CLI（例 `atrium score-server`．FastAPI の `POST /v1/score`（`{query, texts}` → `{scores, duration_s}`）と `GET /healthz`）．中身は既存の `CrossEncoderReranker.scores` を呼ぶだけ（lock も同じ）．wafl502〜509 で既存の torch を持つ image の container として動かす（`scripts/remote/` に起動と停止の script．作業ディレクトリは `~/workspace/ktakahashi/atrium` の下だけ．運用ルール 15）．
- 負荷の生成：新しい CLI（例 `atrium score-bench`．`atrium node-bench` と同じ閉じた系・慣らしと区間の形）．入力は H の 288 問の `context_doc_ids` と corpus の本文．G-S の 1 周の得点の書き出し（`--dump-scores`）．
- 設定：今回は config.yaml の実験の経路（`atrium run`）に載せない．`retrieval.ce_scores` に値 `remote` と `cluster.scorers`（既定は空）を足すのは，生成と合わせた実機に載せる後の反復で行う（今回は CLI の引数で送り先を渡す．既存の設定ファイルの形を変えない）．
- chain：`scripts/d0009/b2_chain.sh`（G-ENV0 → Ollama のモデルを降ろす → server の起動 → G-S → 校正 → smoke → 本番 → server の停止 → 後の nvidia-smi の記録）．実行名は `results/d0009_b2_split_scoring_{gs,cal_<host>,smoke,r<round>_g<G>}/`．各実行の前後で nvidia-smi（他のプロセス・温度・clocks event reasons・SW Thermal Slowdown の累計）を残す．ssh と curl に再試行を入れる（Iteration 36 の学び）．
- 集計：`scripts/d0009/b2_verdict.py` → `results/d0009_b2_split_scoring/`．
- 試験：振り分け（未完了の最も少ない先・同数のときの順・失敗の扱い）と server の要求と応答の形を単体の試験で確かめる（モデルは偽物で可．採点の一致は G-S で実機の GPU で確かめる）．
- B118（`tests/test_failure_run.py`）と提案 X1〜X3 は混ぜない．

### 主張できない範囲（事前に書く）

- 生成・取得・probe と同時に流した全構成の処理量（測らない．生成と採点を同じ GPU に置けない制約の下での上限は見積もりだけ）．
- 10 枚の GPU の値（wafl500・501 を使わないので 8 枚まで）．wafl500・501 の採点の速さ．
- 採点の要求で文脈の文書が採点の PC へ渡ることによる露出の増加（E_pair は増える．E_any は質問者へ渡る文書と同じ集合なので増えない見込みだが測らない）．採点を候補の生成をした GPU の PC で行えば文書を新たに送らずに済む形もあるが，生成との共存ができないので今回は測らない．
- fp16・最大長 1,024・大きい batch・TEI などの速い実装での値（得点を変えるので別のレバー）．
- V2（Gemma 4 12B の検証）の費用の分散（今回の対象は R3′ の cross-encoder の採点だけ）．
- RTX 3060 以外の GPU の値，熱の減速が起きる状態での値（その実行は除く）．

### Iteration 37 実行済み：分析・考察（2026-11-10．research-cycle の phase 3．判定：**決まらない**〔採用でも棄却でもない記述として値 `multi_gpu_scoring` を閉じる．事前登録の規則どおりラウンドは足さない〕．B2 は完了．次のレバーは新しく足した `d0009.B2_scoring_cost` の値 `fp16`（B124））

**実行の記録（phase 2．rc-executor の報告と `results/d0009_b2_split_scoring/chain.log` から）**
- 実装は commit 155da73（事前登録と同梱）・c10ff6c（採点の server のモデル取得で xet のキャッシュを /tmp へ）・b0c29a0（GPU の記録を始める ssh が戻らない問題）．全て push 済み．
- G-ENV0：8 台とも他の研究者のプロセス 0・待ち 0 秒で通過．G-S（G = 8・288 問・4,320 組）：表との最大 |差| 9.5e−6（≤ 1e−3），R3′ の選択の食い違い 0 で通過．G-CAL：x_h 0.517〜0.667（中央値 0.600）で全て ±15% に入り，入れ子の順は wafl502〜509 のまま．smoke 通過．
- 本番：G ∈ {1, 2, 4, 8} × 3 ラウンド．G = 8 の r3 は wafl509 の SW Thermal Slowdown が Active（72 °C．wafl505 も 1 標本）で安全の打ち切り，同じラウンドの最後の流し直しも wafl509 が 83 °C で打ち切り（事前登録の規則で 2 回目の無効．G = 8 の残りは流していない）．他の 11 実行は有効（失敗の要求 0・SW Thermal Slowdown の累計の差 0・温度の最大 < 83 °C・他のプロセス 0）．

**結果**（X は測る区間 120 秒に終わった問の数 ÷ 120．E = X(G)/(G·X(1))．同じラウンドの X(1)）

| G | 有効なラウンド | X(G) 問/秒 | E(G) | 待ち時間 p50（秒） | 制御点の CPU | GPU の使用率 |
|---|---|---|---|---|---|---|
| 1（wafl502） | 3 | 0.750・0.750・0.750 | 1 | 40.8〜40.9 | 1.0% | 98〜99% |
| 2 | 3 | 1.308・1.292・1.292 | 0.872・0.861・0.861 | 21.1〜21.4 | 1.1% | 98〜99% |
| 4 | 3 | 2.492・2.600・2.525 | **0.831**・0.867・**0.842** | 10.6〜11.0 | 1.2% | 98〜99% |
| 8 | 2（r1・r2） | 5.267・5.200 | 0.878・0.867 | 5.4〜5.5 | 1.5% | 98〜99% |

- H-B2a（機械的な判定）：G = 2 は全ラウンドで ≥ 0.85，G = 4 は r1・r3 が 0.85 未満で，0.70 未満のラウンドは無い →「決まらない」．
- H-B2b：G = 2 の X は 1.292〜1.308 で 1.32 に 1〜2% 届かず，G = 4 は全ラウンドで ≥ 1.32 → **G* = 4**．
- H-B2c（記述）：E(8) 0.867〜0.878．制御点の CPU は 1.5% 以下，GPU の使用率は全ての機で 98〜99%，Little の比（X・平均の待ち時間 ÷ 30）は 0.92〜1.01 で，振り分け・負荷の生成の律速の兆候は無い．G = 8 の GPU ごとの要求の数は 174〜268（wafl508 が 174・186 で最少）で偏りはあるが，wafl508 の使用率も 99% で，要求の長さの違いによると読める（確かめていない）．GPU メモリの最大 8.4 GB，温度の最大は wafl509 82 °C・wafl505 81 °C・wafl504 80 °C・wafl503 69 °C．
- 分け合いの見積もり（記述．測定ではない）：min(1.32 × (10 − G)/10, X(G)) は G = 1 0.75・**G = 2 1.056**・G = 4 0.792・G = 8 0.264 で，G = 2 が最大（事前の見込みの「G = 2 前後で約 1.0〜1.1」と合う）．

**ノイズか信号か**
- 同じ G のラウンドの間の揺れは X で 0%（G = 1）・1.3%（G = 2）・4.3%（G = 4）・1.3%（G = 8）．E(4) の 0.831〜0.867 と閾値 0.85 の差（−0.019〜+0.017）はこの揺れの中にあり，G = 4 が 0.85 の上か下かはこの測り方では分けられない．
- **X(1) は区間の数え方で偏っている（事後の確かめ．`scripts/d0009/b2_window_bias.py` → `results/d0009_b2_split_scoring/window_bias.json`）**：G = 1 は lock で直列なので，同時の問 30 が同じ順に進み，**30 問がほぼ同時に終わる塊**になる．3 ラウンドとも塊は区間の始まりから +13.8・57.1・97.6・144.2 秒にあり（10 秒ごとの区間の 50% は完了 0），区間 120 秒にちょうど 3 つ入るので X(1) は 3 ラウンドとも 90/120 = 0.750 になった（揺れ 0% は精度ではなく同期の結果）．塊の間隔（43.5 秒）からの長い目の値は X_period(1) = 0.690 で，数えた値は約 8.7% 高い．X_period(1) を使うと E(2) 0.936〜0.947・E(4) 0.902〜0.942・E(8) 0.942〜0.953 で全て ≥ 0.85，区間に終わった採点の要求の数 ÷ 3 で数えると E(2) 1.01〜1.03・E(4) 0.94〜0.96・E(8) 0.96 になる．G ≥ 4 では塊は崩れている．校正の x_h（60 秒）も同じ偏りを受け，wafl502 の x_h 0.517 と本番の X(1) 0.750 は同じ機で 45% 違う（Σx_h に対する X(G) の比が 1.08〜1.12 と 1 を超えるのもこのため）．

**仮説との一致・不一致**
- 「X(G) は G にほぼ比例して伸びる」の向きには合う（8 枚で 1 枚の約 7 倍．X(8) 5.23 問/秒）．事前登録の数え方の E(4) が 0.85 にわずかに届かないラウンドがあったが，その差は X(1) の数え方の偏り（約 9%）より小さい．
- 「X(1) は F-6 と同じ程度（約 0.5〜0.75）」は合う（0.69〜0.75）．「G = 4 で 1.32 を超え，採点は律速でなくなる」も合う（G* = 4．G = 2 は境目）．
- 想定外：wafl509 は空いた状態（50 °C）から約 60〜90 秒の負荷で 80 °C に達し，有効な 2 回も最大 82 °C で打ち切りの 83 °C の 1 °C 下だった（提案 X4．backlog B123）．SW Thermal Slowdown の累計（33 秒）は Active の標本があった実行でも増えていない（1 秒より短い減速か，累計の更新の粒度による．確かめていない）．

**判定**：**決まらない**（採用でも棄却でもない）．事前登録の成功条件 (1)（G-ENV0・G-S・G-CAL・smoke の通過）・(2)（G ごとに有効なラウンド 2 以上．G = 8 は r1・r2）・(3)（H-B2a・H-B2b の判定と 3 つの出力）を満たし，H-B2a が「決まらない」なので，規則「決まらない は採用でも棄却でもない記述として値を閉じる（ラウンドを足さない）」に当たる．値 `multi_gpu_scoring` を閉じ，d0009 B2 を完了にする．`verdict.json` の H_B2a は変えず，`adoption` に判定を，`verdict_revised` に X(1) の塊の偏りを直した場合の「伸びる」を**事後の記述（採否に使わない）**として足した．規則（数え方・閾値）は事後に変えていない．

**主張できる範囲**：wafl502〜509 の RTX 3060 で，H の 288 問の採点（15 組/問．計算の中身は今の `CrossEncoderReranker.scores` のまま，得点は表と 9.5e−6 以内で一致）は，G 枚に未完了の最も少ない先へ振り分けると，G = 2・4・8 で 1.29〜1.31・2.49〜2.60・5.20〜5.27 問/秒になり，G = 4 で Iteration 29 の P2P の処理量 1.32 問/秒を全ラウンドで超える．制御点の CPU（1.5% 以下）は G = 8 まで律速にならない．
**主張できない範囲**：E(4) が 0.85 以上か（数え方の偏りと揺れの中），生成と同時の全構成の処理量（測っていない），wafl500・501 と 9 枚以上の値，fp16・最大長 1,024 などの速い計算での値，wafl509 の熱の原因．その他は事前登録のとおり．

**学び**
- **閉じた系で 1 つの直列の server に同時の C 問を流すと，完了が C 問の塊に同期し，短い区間の完了の数は塊の数で量子化される**：今回の G = 1 は 120 秒に 3 塊で，3 ラウンドが同じ値（揺れ 0）になったうえ，長い目の値より約 9% 高かった．同じ形の測定で効率や比を閾値で判定するときは，(i) 区間を塊の周期の十分な倍数（例：10 周期以上）にする，(ii) 区間に終わった要求（組）の数や塊の間隔で数える，(iii) 慣らしの後の最初の塊からの時刻で区間を切る，のどれかを事前登録に入れる．ラウンドの間の揺れ 0 は精度の証拠にならない．
- **校正の短い区間（60 秒）も同じ偏りを受ける**：G-CAL の ±15% の幅は偏り（同じ機で x_h 0.517 対 X(1) 0.750）より狭く，外れる機を見分ける力は弱かった．
- **G = 8 で 1 台だけ 82〜83 °C に達する機（wafl509）があると，その機で G の格子の最大の点が欠ける**：今回は事前登録の「同じ機で 2 回無効なら残りを流さない」で止まり，有効 2 ラウンドで条件 (2) をちょうど満たした．熱の打ち切りの閾値（83 °C）と通常の最大（82 °C）の間が 1 °C しか無い機は，事前に入れ子の最後へ回すか，各実行の前の冷ます時間を長くする．
- 振り分けの律速（制御点の CPU・偏り）は G = 8 まで現れなかったので，採点の分散の上限を決めるのは GPU の数と共存の制約（生成と同じ GPU に載らない）である．分け合いの見積もりでは G = 2 が最大（約 1.06 問/秒）で，採点 1 回を軽くする方が分け合いの制約の下では効く見込み（推測．次のレバーの根拠．B124）．

## Iteration 36: 停止した PC を外す仕組みで増えた打ち切りの原因の切り分けと再測定

**位置づけ**：レバー `d0009.B1_drop_failed_peers` の値 `health_check_exclusion` の追加の反復（backlog B117 (2)・申し送り (a)〜(d)）．Iteration 35 は平常の区間のゲート（G-FP (i)・G-B）が 3 ラウンドとも不通過で判定不能だった．phase 1 で既存の記録を照合して打ち切りの原因の候補を絞り，外す仕組みの値・設定は Iteration 35 のまま，実行の環境を確かめるゲートを足して同じ規則で 3 ラウンドを流し直す．設計の判断は backlog B119．d0009 B1 に着手を書き，§E の表を直した（運用ルール 9）．この節が事前登録である（Iteration 35 の事前登録のうち，ここで書き換えない項目はそのまま引き継ぐ）．**rc-executor は，D0 と本番の実機の実行より前に，実装とこの節を同じ commit に入れて push する**．

### 調査で分かったこと

**(1) 打ち切りは決まった問に起き，Iteration 30 ではその問は数秒で答えていた（`results/d0009_b1_exclusion_r{1,2,3}/failure.json` と `results/d0009_a6_failure_r{1,2,3}/failure.json` の照合．phase 1 の診断で判定には使わない）**
- failure-run は各条件で `itertools.cycle` により同じ順に問を流すので，聞いた時刻の順に並べた行の番号は問の番号に当たる．Iteration 35 の `failure_kind=deadline` の行の番号は条件・ラウンドをまたいでほぼ同じ集合だった（例：availability k=1・3 は r2・r3 とも 6, 7, 25, 29, 34, 37, 42, 51, 55, 67, 69, 70, 71, 83, 86）．Iteration 30 の同じ番号の問の所要時間は 0.1〜21 秒で，締め切り 30 秒に届いていない．つまり打ち切りは問ごとに決まった経路で起きる．
- **始まりは r1 の 2 条件目の途中**だった．r1 の 1 条件目（availability k=1）は打ち切り 0 件，2 条件目（availability k=3）は t = 39.7 秒（番号 69）から始まり，その後の全ての条件と r2・r3（それぞれ別の質問者のプロセス）の最初の条件から起きている．質問者のプロセスをまたいで続くので，原因は質問者の中ではなくクラスタの側の状態にある．

**(2) 原因の候補は GPU の PC wafl500（192.168.15.100）の生成の減速と待ち行列の溜まり（requester.log・wafl500 の Ollama の container の log・nvidia-smi の記録．事実）**
- 回答の要求（`/v1/answer`）が 200 で返った数をノードごとに数えると，Iteration 30 r2 に対して Iteration 35 r1・r2 は 13.100 が 24 → 6・4，13.101 が 36 → 9・5，15.100 が 88 → 22・15 で，他の 27 台は同じ程度だった．13.100・13.101 の生成の委託先は 15.100（`placement.json` の `delegate_of`）で，3 台とも wafl500 の GPU で生成する．
- wafl500 の Ollama 0.35.1（`OLLAMA_NUM_PARALLEL=1`・`OLLAMA_MAX_QUEUE=512`）の log の生成の速さ（`eval time` の 1 分ごとの平均）は，12:48〜12:56 UTC（21:48〜21:56 JST．smoke と r1 の 1 条件目）は 55〜57 トークン/秒，12:57 UTC に 32，12:58 UTC 以降は chain の終わり（13:53 UTC）まで 10〜14 トークン/秒だった（約 5.5 分の 1）．prompt の評価も約 2,000 → 400〜550 トークン/秒に落ちた．
- chain の記録 `gpu_apps_{pre,post}.txt` では，wafl500 の GPU は r1 の前 0%・18 W，r1 の後 99%・60 W，r2・r3 の前（質問を流していない間）も 100%・49 W で，他の 9 台は全ての時点で 0% だった．Iteration 30 の記録では全ての時点で 0%．chain の終わりに Ollama を止めた時刻（13:53:52 UTC）に，wafl500 では待っていた `/api/chat` が所要 1 分〜11 分で 500 を返している．つまり減速の後，wafl500 の待ち行列が溜まったまま次のラウンドへ持ち越された．
- 質問者が締め切りで問を打ち切っても，ノードの委託（`node.py` の `delegate`．打ち切り `local_answer.timeout_s` 1,800 秒）と Ollama の生成は止まらない（コードの確認．Ollama が接続の切れで生成を止めるかは確かめていない）．Iteration 30 と同じ作りで，速さが落ちたときに待ち行列が戻らない理由になる．
- 減速の原因は分からない．wafl500 の nvidia-smi（23:13 JST．今は止まっていて 48 °C）の Clocks Event Reasons の累計は SW Thermal Slowdown 3,500 秒（約 58 分）で，wafl501 は 5,829 秒，wafl509 は 33 秒，他の 7 台は 0 である．NVIDIA の説明では SW Thermal Slowdown は「GPU の温度が Max Operating Temp を超えたため SW の温度の制御がクロックを要求より下げた時間」（NVIDIA "nvidia-smi Manual"．https://docs.nvidia.com/deploy/nvidia-smi/index.html ）．累計は起動（7 日前）からの値で，今回の時間帯に積まれたかは分からない（推測：99% の使用率で 49〜60 W という低い電力は，クロックが下がった状態と合う）．
- 生存確認・48ed798 の `visible` の経路が原因である証拠は見つかっていない．ただし (iii) の照合（同じ問で `visible`＝全データ源と None の選択が一致するか）はまだ行っていないので，下の G-V で確かめる．

**(3) 外部の情報**：NVIDIA の nvidia-smi の手引き（上の URL）で，clocks event reasons（SW Thermal Slowdown・HW Slowdown など）と，その累計の時間（Clocks Event Reasons Counters）を読めることを確かめた．同じ質問で gist の早見表（zhum "nvidia-smi cheatsheet"．https://gist.github.com/zhum/0cc1c3447bcf61fe5c36416056ac7c4a ）も同じ定義を示す．このほかに Ollama の切断時の挙動と，性能の測定で熱による減速を除く慣行を tavily で調べようとしたが，2 回目以降の `tvly search` の実行は権限の判定で拒否された（未調査．推測で補わない）．

### 仮説

Iteration 35 の打ち切りは外す仕組みの費用ではなく，wafl500 の生成の減速と，それによる待ち行列の溜まり（ラウンドをまたいで持ち越し）による．全ての GPU の PC が通常の速さで待ち行列が空のときに流せば，外す仕組みを on にしても止める前の区間は Iteration 30 と同じ程度（答えられた割合 0.90 以上・回答を返した割合 0.99 以上）になり，G-FP (i)・G-B を通る．そのうえで Iteration 35 の事前登録の H-B1a（container で上がった）・H-B1b（availability は変わらない）を判定できる．

### 単一レバー

Iteration 35 と同じ：**質問者の問い合わせ先の決め方**を，「全ノードを常に問い合わせ先とする（今の挙動．`experiment.peer_health: null`）」から，**「質問者が全ノードの生存を定期に確かめ，止まったと判定したノードを 1 段目の候補・probe・回答の要求の送り先から外し，生存が戻れば戻す」**（`experiment.peer_health: {interval_s: 1.0, timeout_s: 2.0, fail_threshold: 1, recover_threshold: 1}`．送り先 `GET /v1/alive`）へ替える．値・設定・実装（commit 2685095・48ed798）は変えない．今回足すのは実行の環境の確かめと記録だけ（下の「実装の要点」．全て追加だけで，質問者・ノードの経路は変えない）．B117 (a)(ii) の「生存確認だけ別の httpx の client にする」は，照合で原因の候補にならなかったので行わない（行うと Iteration 35 と違う仕組みを測ることになる）．

### 固定する構成

Iteration 35 の「固定する構成」と同じ（EnronQA・H の 288 問・`bm25_probe` D = 24・`owner_answer`・`owner_m: 3`・`answer.aggregate: cross_encoder`・`ce_scores: table`（`ce_table/holdout_owner.jsonl` の sha256 を確かめる）・`fusion: rrf`・`fill_in`・llama3.1:8b（wafl500〜509．`OLLAMA_NUM_PARALLEL=1`）・温度 0・種 12・質問者 1 台・30 台・`node_admin: true`．failure-run の引数 `--baseline-s 15 --down-s 45 --post-s 30 --bin-s 5 --poll-interval-s 0.2 --stream-parallel 8 --answer-deadline-s 30 --central-questions 200`．止める集合と各ラウンドの条件の順は Iteration 30・35 と同じ）．**比べる相手**も Iteration 30 の 3 ラウンド（判定）．

### 実行の環境の確かめ（新しいゲート．本番の前に固定）

- **G-GPU-pre（各ラウンドと D0 の前）**：wafl500〜509 の全てで，(a) 自分たちの llama-server の GPU の使用率が 5 秒おきの 3 回とも 0%（待ち行列が空），(b) nvidia-smi の Clocks Event Reasons で SW Thermal Slowdown・HW Slowdown が Not Active，(c) 各機の Ollama（`localhost:11434`）へ直接 `/api/generate`（llama3.1:8b・固定の短い英文のプロンプト・`num_predict` 128・温度 0・`num_ctx` は主構成と同じ）を 1 回送り，`eval_count / eval_duration` ≥ **40 トークン/秒**（通常 55〜57，Iteration 35 の減速時 10〜14 の間）．満たさない台があれば既存の GPU の待ち（最大 2 時間）と同じ枠で 5 分ごとに確かめ直し，2 時間で満たさなければ**流さずに止めて記録する**（既存の「他者の使用は流して記録」と違い，速さと空きは判定の前提なので流さない）．(a) が満たせないときに限り，自分たちの Ollama の container（`atrium-ollama-1`）を `docker compose restart ollama` で 1 回だけ再起動して待ち行列を空にしてよい（データ・モデル・image は消さない．他の研究者のプロセスには触れない）．
- **G-GPU-post（各ラウンドの後．有効なラウンドの条件に足す）**：ラウンドの時間帯の各機の Ollama の log（`docker logs -t atrium-ollama-1 --since/--until`）から `eval time` の 1 分ごとの平均の生成の速さを出し，**全ての機・全ての分で ≥ 40 トークン/秒**（その分に生成が 1 件以上ある分だけ），かつラウンドの後の (a) が 0%．満たさないラウンドは無効（判定に使わない）で，速さの列を記録する．SW Thermal Slowdown の累計の前後の差も各機について記録する（記述）．
- **D0（同じ日の外す仕組み無しの診断．B117 (a)(i)．判定には使わない）**：G-GPU-pre の後，r1 の前に，`experiment.peer_health: null` で r1 と同じ 8 条件・同じ順の 1 ラウンドを流す（`results/d0009_b1_exclusion_d0_null/`．約 20 分）．**G-ENV**：D0 が G-GPU-post を満たし，止める前の答えられた割合 ≥ 0.86・回答を返した割合 ≥ 0.95（G-FP (i)・G-B と同じ基準）で，availability の 4 条件の `deadline` の合計 ≤ 4．満たさなければ，GPU が通常でも外す仕組み無しで打ち切りが起きる（仮説の外の原因）ので，本番を流さずに止めて記録する．D0 の値は記述（同じ日の外す仕組み無しの値．Iteration 30 との日の違いの目安）にだけ使う．
- **G-V（visible の経路の照合．B117 (a)(iii)．CPU だけ．本番の前）**：H の 288 問で `SummaryProbeRouter.candidates_with_scores` を `visible=None` と `visible`＝全データ源の集合で呼び，候補（上位 D 台の受信箱）と 1 段目の得点が全問で一致する．不一致が 1 問でもあれば本番を流さずに止める．
- **smoke**：Iteration 35 と同じ形（`--ks 1 --modes availability,container --down-s 15 --baseline-s 10 --post-s 10`）．確かめは `failure_kind=other` 0 に加え，止める前の `deadline` 0 件（Iteration 35 の学び）．

### 主の指標・判定の規則・記述

Iteration 35 の事前登録と同じ（主の指標は止めた間 [0, 45) の答えられた割合の終わった時刻の版．H-B1a：container の各 k で有効なラウンドの全てで F_on ≥ F30_max ＋ 0.15 なら「上がった」，仮説の成立は 4 つの k のうち 3 つ以上．H-B1b：availability の各 k で |F_on − F30_mean| ≤ 0.10（両方の版）なら「変わらない」．記述 (D1)〜(D5)）．追加の記述：(D6) D0 と各ラウンドの条件ごとの失敗の形（deadline・http）の内訳を Iteration 30 と並べる，(D7) G-GPU の速さの列と SW Thermal Slowdown の累計の差，(D8) 問の行の `qid` で，打ち切った問の選んだ受信箱の委託先（打ち切った問は `selected_sources` が無いので，同じ `qid` の他の条件の行から引く）．集計は `scripts/d0009/b1_verdict.py` を流用し，出力先は `results/d0009_b1_exclusion_i36/`（Iteration 35 の `results/d0009_b1_exclusion/` は変えない）．

### ゲートと有効なラウンド

- G-T・G-TB・G-R・G-FP (i)（≥ 0.86）・G-FP (ii)（記録）・G-B（≥ 0.95）は Iteration 35 と同じ値．加えて上の G-V・G-ENV（本番の前に 1 回），G-GPU-pre・G-GPU-post（各ラウンド）．
- **有効なラウンド**：G-FP (i)・G-B・G-GPU-post を満たし，失敗せずに 8 条件を流し終えたもの．
- **ラウンドの追加（事前に固定）**：r1〜r3 のうち G-GPU-post だけで無効になったラウンドがあれば，その数だけ（最大 2 回．r4・r5）同じ条件の順（r4 は r2 の順，r5 は r1 の順）で追加してよい．G-FP (i)・G-B で無効になったラウンドは追加の理由にしない．

### 成功条件（事前登録）

(1) G-T・G-TB・G-R・G-V・G-ENV を通過し，(2) 有効なラウンドが 2 以上あり，(3) H-B1a・H-B1b を Iteration 35 の規則で判定し，記述 (D1)〜(D8) を `results/d0009_b1_exclusion_i36/{verdict.json,b1_summary.json,analysis_report.md}` に書く．**採用**は (1)〜(3) に加えて H-B1a の仮説が成立し（container の 3 つ以上の k で上がった），H-B1b で「下がった」向きの「変わった」が無いとき．(1)〜(3) を満たして H-B1a が成立しなければ**棄却**．どちらでも値 `health_check_exclusion` を閉じる．
- G-ENV が不通過（GPU は通常なのに外す仕組み無しでも打ち切りが出る）なら本番を流さず，値を閉じずに原因を記録する．
- G-GPU-post のゲートを通る有効なラウンドが 2 以上あるのに G-FP (i)・G-B が不通過なら，打ち切りは外す仕組み（生存確認の負荷など）の費用と読み，B117 (c) のとおり「平常の割合を下げる」を結果として記録して値を閉じる（棄却に当たる）．
- 追加のラウンドを含めて G-GPU-post で有効なラウンドが 2 に届かなければ判定不能で，値を閉じずに GPU の PC の状態を backlog に [needs-human] で残す（共有の機材の冷却の確かめは人間の判断）．

**ノイズの目安**：止める前の答えられた割合は Iteration 30 で 0.913〜0.918（ラウンドの間 0.005），止めた間の availability は 0〜0.009．止める前の問は条件あたり約 22 問で，1 件で約 4.5 pt 動く．

### 期待効果（見込み．検証対象ではない）

G-GPU を通るラウンドでは止める前の答えられた割合 0.90〜0.92・回答を返した割合 ≥ 0.99，availability の `deadline` は 0〜1 件/条件．止めた間の F は Iteration 35 の参考値（container k=1・3・6・10 が 0.38〜0.50・0.39〜0.41・0.27〜0.33・0.29〜0.45）と同じか少し高く，H-B1a は 4 つの k で「上がった」，H-B1b は「変わらない」の見込み．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動・質問者とノードの経路は変えない）

- `src/atrium/failure_run.py`：新しい CLI の引数 `--record-qid`（既定 off．off なら出力は今と同じ）．on なら全ての問の行（打ち切りの行を含む）に `qid` を足し，答えた行には `selected_sources` も足す．peer_health の on・off のどちらでも使える．試験を 1 つ足す．
- `scripts/d0009/b1_chain.sh`（または新しい `scripts/d0009/b1r_chain.sh`）：G-GPU-pre（使用率 3 回・clocks event reasons・`/api/generate` の速さ．結果を `gpu_gate_pre.json` に残す），G-GPU-post（Ollama の log の 1 分ごとの速さ・使用率・SW Thermal Slowdown の累計．`gpu_gate_post.json`），smoke → D0 → r1〜r3（必要なら r4・r5），各回に `--record-qid`．実行名は `results/d0009_b1_exclusion_i36_smoke/`・`_d0_null/`・`_r{1..5}/` の接頭辞 `d0009_b1_exclusion_i36_`．`config.yaml` は deploy の前に書き，後で `git checkout -- config.yaml` で戻す（D0 は peer_health を null にした config で，同じ image）．
- `scripts/d0009/b1_gv_check.py`（G-V．CPU だけ．wafl-ctrl5 か gpu4 の CPU で H の 288 問）→ `results/d0009_b1_exclusion_i36/g_v.json`．
- 集計：`scripts/d0009/b1_verdict.py` に入力と出力先を変える引数を足す（既定は Iteration 35 と同じ）か，薄い呼び出しを足す．`results/d0009_b1_exclusion/` と Iteration 30・34 の results は変えない．
- deploy は failure-run の変更のために 1 回（運用ルール 7）．GPU は wafl500〜509 だけ（運用ルール 8・14．他の研究者のプロセスに触れない．gpu4 の GPU は使わない）．
- backlog B118（`tests/test_failure_run.py` の全体実行での失敗）は今回の変更に混ぜない．

### 主張できない範囲（事前に書く）

Iteration 35 の「主張できない範囲」に加えて，wafl500 の減速の原因（温度・冷却・クロックのどれか），GPU の PC が減速した状況での外す仕組みの挙動（G-GPU でそのラウンドを除くので測らない），Ollama が接続の切れで生成を止めるか．

### Iteration 36 実行済み：分析・考察（2026-11-10．research-cycle の phase 3．判定：**判定不能**〔採用でも棄却でもない〕．G-ENV が不通過で，事前登録の規則どおり本番 r1〜r3 を流していない．値 `health_check_exclusion` は閉じず，B1 は wafl500 の冷却の人間の判断（backlog B120 [needs-human]）まで保留する．次のレバーは `d0009.B2_split_reranker`（wafl500 に持続の負荷をかけない設計に限る．B121））

**実行の記録（phase 2．rc-executor の報告と `results/d0009_b1_exclusion_i36/chain.log` から）**
- 実装は commit 8800f24（G-GPU・D0・G-V・`--record-qid`）と，chain の不具合の修正 9063ff3・59cdb4e・fd8bb5e（GPU のゲートのスクリプトの送り先・生成の無い分の扱い・ssh の再試行．質問者とノードの経路は変えていない）．全て push 済み．最初の chain は GPU のゲートの ssh の失敗（exit 255・curl の exit 7）で smoke の前に止まった（`chain_aborted_start1.log`．実機の測定は流れていない）．
- 実行の順：G-V → deploy（on・`fail_threshold` 1）→ smoke → smoke で誤検出 3 回 → 事前登録の G-FP の規則で `fail_threshold` を 2 へ 1 回だけ上げて再 deploy → smoke_ft2 → deploy（null）→ D0 → G-ENV 不通過で停止．各回の前に他の研究者の GPU のプロセスは 0 MiB（`confound=none`）．`config.yaml` は作業ツリーで差分なし（chain の後に戻っている）．

**結果**

| 実行 | 外す仕組み | G-GPU-pre | G-GPU-post | 止める前に答えられた割合（≥ 0.86） | 止める前に回答を返した割合（≥ 0.95） | `deadline`（全体） | 止めていないノードが外された回数 |
|---|---|---|---|---|---|---|---|
| smoke（2 条件） | on・閾値 1 | 通過 | 通過 | 0.938・0.897 | − | 0 | **3** |
| smoke_ft2（2 条件） | on・閾値 2 | 通過 | 通過 | 0.938・0.897 | − | 0 | 0 |
| D0（8 条件．r1 の順） | 無し（null） | 通過（wafl500 64.4 トークン/秒） | **不通過**（wafl500 の最小 10.1） | **0.656** | **0.718** | **120**（availability 55．上限 4） | − |
| 参考：Iteration 30（外す仕組み無し） | 無し | − | − | 0.913〜0.918 | 0.995〜1.000 | availability 0 | − |
| 参考：Iteration 35（無効なラウンド） | on・閾値 1 | − | − | 0.818〜0.845 | 0.909〜0.934 | availability 9〜17／条件 | 5〜10 |

- G-V（`results/d0009_b1_exclusion_i36/g_v.json`）：H の 288 問で `visible=None` と全データ源の候補・得点の不一致 0 問．**通過**．48ed798 の `visible` の経路は選ぶ候補を変えていない．
- G-ENV（`g_env.json`）：G-GPU-post・G-FP (i)・G-B・availability の `deadline` ≤ 4 の全てが**不通過**．
- D0 の条件ごとの `deadline`（実行の順）：availability k=1・3・10・6 が 0・14・20・21，container k=1・3・10・6 が 22・16・14・13．止める前の `deadline` も 1 条件目だけ 0 で，2 条件目から 6〜8 件．
- wafl500 の生成の速さ（D0 の時間帯の Ollama の log の 1 分ごとの平均．UTC）：15:14・15:15 が 58・56 トークン/秒，15:16 が 42，**15:17〜15:27 が 10.1〜14.7**，15:28〜15:30 が 49・40・52．他の 9 台は全ての分で 56.6〜60.6．SW Thermal Slowdown の累計の差は wafl500 が smoke +7 秒・smoke_ft2 +42 秒・**D0 +934 秒**，他の 9 台は全て 0．D0 の後の wafl500 は使用率 0%・19 W で 82 °C（rc-executor の報告．ファイルには残っていない）．

**ノイズか信号か**
- D0 の止める前の割合 0.656 は Iteration 30（0.913〜0.918．ラウンドの間の揺れ 0.005）より 0.26 低く，1 問の重み（約 4.5 pt）を考えてもノイズではない．availability の `deadline` 55 件も Iteration 30 の 0 件と比べて明らかに違う．
- smoke の誤検出 3 回（Iteration 35 の smoke は 0 回）は 2 条件だけの値で，回数そのものの揺れの幅は分からない．閾値 2 で 0 回になったことは「1 回の打ち切りでの誤検出が起きうる」ことだけを示す．

**仮説との一致・不一致（記述．判定ではない）**
- 仮説「Iteration 35 の打ち切りは外す仕組みの費用ではなく，wafl500 の減速による」について，**外す仕組み無しの D0 でも，wafl500 が減速した時間帯に Iteration 35 と同じ形（1 条件目は 0 件，2 条件目から打ち切り，条件の最初から続く）の打ち切りが Iteration 35 と同じかそれ以上の数で起きた**．外す仕組みの on・off にかかわらず起きる現象であることは，この 1 ラウンドで示せた（仮説の向きと合う）．
- 一方で事前登録の「G-GPU-pre を通れば平常の速さで流せる」という前提は外れた．wafl500 は空いた状態では 64 トークン/秒で G-GPU-pre を通り，負荷をかけて約 3 分で約 10 トークン/秒へ落ちた（Iteration 35 では約 9 分）．smoke（約 4 分）でも SW Thermal Slowdown が積まれ始めていた．G-GPU-pre は「流している間に減速しない」ことを保証しない．
- (D8) の記述：D0 の打ち切り 120 件のうち 61 件（51%）は wafl500 で生成する受信箱（15.100 とそこへ委託する 13.100・13.101）を選ぶ問だった（選んだ受信箱は同じ `qid` の答えた行から引いた）．答えた問 534 件では 69 件（13%）．wafl500 を通る問に打ち切りが偏るが，残る 59 件の経路は分からない（打ち切った問の生成が他の GPU の待ち行列に残る等の候補は確かめていない）．wafl500 の速さが戻った 15:28 UTC 以降の container k=10・6 でも打ち切りが 14・13 件あり，待ち行列の持ち越しと合う（確かめていない）．

**判定**：**判定不能**（採用でも棄却でもない）．事前登録の成功条件 (1) のうち G-V は通過したが G-ENV が不通過で，規則「G-ENV が不通過なら本番を流さず，値を閉じずに原因を記録する」に当たる．本番 r1〜r3 は流しておらず，(2)(3) と H-B1a・H-B1b は判定していない．ゲートの値は変えない．G-ENV は「GPU は通常なのに外す仕組み無しでも打ち切りが出る（仮説の外の原因）」を検出する目的で置いたが，今回の不通過は D0 そのものが G-GPU-post を満たさなかったことによるので，仮説の外の原因の証拠ではない．値 `health_check_exclusion` は閉じない．

**wafl500 の扱い**：共有の機材の冷却の確かめは事前登録（成功条件の注記・B119 要レビュー (a)）で人間の判断に残している．加えて，空いた状態でも 82 °C の GPU に同じ負荷を繰り返しかけることは，共有の機材への影響を伴い，取り消せない可能性がある．wafl500 を外して流す案は，wafl500 が 15.100 の専門家（受信箱 5 つ）と 13.100・13.101 の生成の委託先を兼ねるので，配置（`cluster.experts`・委託先）を替えることになり，Iteration 30 との比較の前提が崩れる（運用ルール 3 の作り直しが要る可能性もある）．よって B1 は自動では続けず，backlog B120 に [needs-human] で選択肢を残して保留する．サイクルは止めず，次は wafl500 に持続の負荷をかけない設計に限ってレバー `d0009.B2_split_reranker` へ進む（B121）．

**主張できる範囲**：2026-11-10 の同じ構成で外す仕組み無し（D0）でも，wafl500 の生成の減速（約 58 → 10 トークン/秒．SW Thermal Slowdown +934 秒）と同じ時間帯に，Iteration 35 と同じ形の締め切りの打ち切り（availability で 0・14・20・21 件）が起きた．したがって Iteration 35 の打ち切りを外す仕組みの費用と読む根拠は無くなった．48ed798 の `visible` の経路は H の 288 問で選ぶ候補を変えない．
**主張できない範囲**：外す仕組みの効果の有無・大きさ（本番は流していない），wafl500 の減速の原因（温度は 1 時点の報告だけ），打ち切りのうち wafl500 を通らない 59 件の経路，閾値 2 での誤検出の頻度（smoke の 2 条件だけ），その他は事前登録のとおり．

**学び**
- **「流す前に GPU が通常」のゲートは，負荷をかけて減速する機材を除けない**：wafl500 は空いた状態で 64 トークン/秒（他の 9 台の 62.7〜65.5 と同じ程度）を出し，負荷を約 3 分かけると 10 トークン/秒に落ちた．減速の検出には流している間か後の速さ（G-GPU-post）と SW Thermal Slowdown の累計の差が要る．短い smoke（約 4 分）でも累計の差が 0 でなければ，本番の前に疑ってよい（今回は smoke +7 秒・smoke_ft2 +42 秒で兆候があった）．
- **同じ日の対照（D0）を本番の前に置いたことで，1 ラウンドで「仕組みの費用ではない」と言えた**：日を替えた過去の実行との比較だけでは，Iteration 35 の打ち切りを仕組みの費用と読みかねなかった．新しい仕組みを実機で測るときは，同じ日・同じ image の対照を先に流す．
- **質問者の打ち切りがノードの委託と生成へ伝わらない作りは，1 台の減速をクラスタ全体の打ち切りに広げる**（B119 の提案 X3 の根拠が増えた．D0 で wafl500 の速さが戻った後の条件でも打ち切りが続いた）．
- **chain の外部の確かめ（ssh・curl）は一時的な失敗を前提に再試行を入れておく**：今回は ssh の exit 255・curl の exit 7 で最初の chain が止まり，修正の commit が 3 つ要った．

## Iteration 35: 停止した PC を問い合わせ先から外す仕組みの障害時の効果

**位置づけ**：レバー `d0009.B1_drop_failed_peers` の値 `health_check_exclusion`（backlog B115 (2)・申し送り (a)〜(e)）．Iteration 30（`results/d0009_a6_failure_r{1,2,3}/`．外す仕組み無し．事前登録は `journal_archive.md` の Iteration 30）と同じ止め方・k・質問・締め切りで，質問者が生存確認で止まったと判定したノードを問い合わせ先から外す仕組みを on にして実機で流す．設計の判断は backlog B116．d0009 B1 に着手を書き，§E の表を直した（運用ルール 9）．この節が事前登録である．**rc-executor は，smoke を除く本番の実機の実行より前に，実装とこの節を同じ commit に入れて push する**．

### 調査で分かったこと

- **今の質問者が止まったノードに当たる経路（コードの確認．`src/atrium/requester.py`・`failure_run.py`・`node.py`）**：
  - failure-run の質問者は `tolerate_node_failures=True` で，probe の失敗（HTTP の失敗・接続の失敗）は問の失敗にせず，返事のあった受信箱から選ぶ（`_gather_requests`）．ただし `asyncio.gather` で**全ての probe の返事（か失敗）を待つ**．availability で止めた台は 503 をすぐ返すので待ちは生じず，その台の受信箱は選ばれない．container で止めた台は応答せず，probe は `RETRIEVE_TIMEOUT_S` 120 秒まで待つので，止めた台が 1 段目の D = 24 台に入った問は締め切り 30 秒で落ちる（Iteration 30 の container の時間切れ 3〜8 件と，8 本の流れが待ちで埋まって新しい問がほとんど聞かれない区間の原因）．
  - 選んだ 3 つの受信箱への `/v1/answer` は `gather_or_cancel` で 1 つの失敗が問全体の失敗になる．CPU の専門家は質問者が渡す `delegate_url`（`placement.delegate_of`）の GPU の PC に生成を委託する．止める集合に入る GPU の PC は 15.106（k = 1・3・6・10）と 15.105（k = 6・10）で，それぞれ 14.102・14.103 と 14.100・14.101 の委託先である（`results/d0009_a6_failure_r1/placement.json`）．委託先が止まっていると，availability ではノードが 502 を返し（Iteration 30 の止めた間の失敗は全てこれ），container では委託の要求が応答せず `local_answer.timeout_s` 1,800 秒まで待つ（締め切り 30 秒で落ちる）．
  - **既にある仕組み**：`Requester.visible_urls`（EQ7b のメンバー表．None なら全ノードが見える）を設定すると，`_routable_sources`（1 段目の候補）と `_probe`（probe の送り先）の両方から見えないノードの受信箱が除かれる．外す仕組みは，生存確認の結果でこの表を更新するだけで作れ，`requester.py` の経路は変えずに済む（`churn_live.py` の `_refresh_member_table` と同じ使い方）．
  - **生存確認の送り先**：Iteration 30 の検出（`node_alive`）は `/v1/profile` を引く．`/v1/profile` は受信箱ごとの重心（1,024 次元）と公開情報（advert）を返すので重く，30 台を 1 秒ごとに引くと検出そのものがノードと質問者の負荷になりうる（推測．大きさは測っていない）．離脱中は 503・コンテナが止まれば接続の失敗という同じ意味で，本文の小さい `/v1/alive`（`up_only`）を追加だけで足す．`/healthz` は離脱中も 200 を返すので使えない．
- **見込み（Iteration 30 の記録からの推測．判定に使わない）**：外すのが止めた台だけなら，(i) availability は止めた台が既に 503 で選ばれていないので変わらない（止めた間の失敗の全てが委託先の 502 で，外す仕組みはそれを防がない），(ii) container は probe の 120 秒の待ちが無くなり，止めた台の受信箱を避けて選ぶ，という availability と同じ形に近づく．ただし委託先が止まった CPU の台を選んだ問は，container では 502 ではなく締め切りまで待って落ち，流れを 30 秒ふさぐ．
- **先行の仕組みの慣行（出典．間隔・打ち切り・戻す条件を決める参照点．判定には使わない）**：
  - Envoy の能動の health check は，間隔（`interval`）・打ち切り（`timeout`）・外すまでの連続の失敗の数（`unhealthy_threshold`）・戻すまでの連続の成功の数（`healthy_threshold`）を cluster ごとに設定し，負荷分散は健全なホストだけを対象にする（Envoy Docs "Health checking"．https://www.envoyproxy.io/docs/envoy/v1.22.2/intro/arch_overview/upstream/health_checking ）．設定例は間隔 5〜10 秒・打ち切り 1 秒・閾値 2（envoy-guide "Outlier detection"．https://envoy-guide.vercel.app/learn/going-deeper/outlier-detection ・OneUptime 2026-02-09．https://oneuptime.com/blog/post/2026-02-09-envoy-outlier-detection/view ）．受け身の outlier detection は連続の 5xx でホストを一定時間外し，能動の health check の成功で戻す（Envoy Docs "Outlier detection"．https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/outlier ）．
  - Envoy は健全なホストの割合が panic threshold（既定 50%）を下回ると健全さを無視して全ホストへ振り分ける（Envoy Docs "Panic threshold"．https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/panic_threshold ）．今回の最大 k = 10 は 30 台の 33% で，同じ規則でも panic には入らない．panic の規則は入れない．
  - Elasticsearch の follower check は 1 秒ごと・打ち切り 10 秒・連続 3 回の失敗で外す（Iteration 34 の出典）．固定の打ち切りによる検出は，打ち切りを短くすると誤検出が増え，長くすると検出が遅れる（Hayashibara ら "The φ Accrual Failure Detector"，SRDS 2004．https://dspace.jaist.ac.jp/dspace/bitstream/10119/4784/1/IS-RR-2004-010.pdf ・Das, Gupta, Motivala "SWIM"，DSN 2002．https://www.cs.cornell.edu/projects/Quicksilver/public_pdfs/SWIM.pdf ）．今回は 30 台を質問者 1 台が直接確かめる小さな系なので，SWIM の間接の確認や φ の適応は入れず，固定の間隔・打ち切りにして，誤検出をゲート（G-FP）で測る．
  - 一部の葉の応答で返す設計（Dean & Barroso "The Tail at Scale"，CACM 56(2)，2013．https://cacm.acm.org/research/the-tail-at-scale ）は，主構成の `gather_or_cancel`（3 候補の全てを要する）とは逆の設計で，委託先の失敗を防ぐ手段の候補になる（今回は変えない）．

### 仮説

外す仕組みを on にすると，container の止めた間に答えられた割合（終わった時刻の版）は，Iteration 30 の 0〜0.125 から，availability の値（再開の前に答えた割合 0.27〜0.58）に近い値へ上がる．残る失敗の主は「委託先が止まった CPU の台を選んだ問」で，container では締め切りまで待つので availability より少し低い（k = 1・3 で 0.35〜0.55，k = 6・10 で 0.15〜0.35 の見込み）．availability は止めた台が既に選ばれていないので変わらない（|差| ≤ 0.10）．生存確認は平常の割合を下げない．

### 単一レバー

**質問者の問い合わせ先の決め方**を，「全ノードを常に問い合わせ先とする（外す仕組み無し．今の挙動）」から，**「質問者が全ノードの生存を定期に確かめ，止まったと判定したノードを 1 段目の候補・probe・回答の要求の送り先から外し，生存が戻れば戻す」**へ替える．外すのは止まったと判定したノードそのもの（そのノードが持つ受信箱）だけで，委託先が止まった CPU の台の受信箱は外さず，委託先も替えない（申し送り (b) の前者．後者は下の記述 (D2) で数え，別の値の候補として申し送る）．

- **生存確認（固定）**：送り先は新しい `GET /v1/alive`（`up_only`．本文は node_id だけ）．各ノードを独立に，間隔 1.0 秒・1 回の打ち切り 2.0 秒（Iteration 30 の `LIVENESS_TIMEOUT_S` と同じ．httpx と asyncio の両方で打ち切る）で確かめる．200 以外・接続の失敗・打ち切りを失敗とする．
- **外す・戻す条件（固定）**：連続 1 回の失敗で外し，連続 1 回の成功で戻す（`fail_threshold` 1・`recover_threshold` 1．B1 の「2.01 秒で検出」に合わせ，誤検出は G-FP で測る）．確かめは failure-run の質問の流れより前に始め，最初の確認で全 30 台が生存のときだけ流し始める．
- **設定**：追加だけのキー `experiment.peer_health`（既定 null ＝今の挙動）．値は `{interval_s: 1.0, timeout_s: 2.0, fail_threshold: 1, recover_threshold: 1}`．

### 固定する構成

Iteration 30 と同じ：EnronQA・`question_split: holdout`・`question_limit: 2`（H の 288 問．運用ルール 10．Iteration 30 と同じ集合）・`routing: bm25_probe`（D = 24・`bm25_weight` 2・`owner_score: fused_max`）・`owner_answer`・`owner_m: 3`・`answer.aggregate: cross_encoder`・`retrieval.ce_scores: table`（Iteration 30 で作り足した全 150 受信箱の表 `ce_table/holdout_owner.jsonl`．作り直さない．sha256 の一致を chain で確かめる）・`answer.save_candidates: true`・`retrieval.fusion: rrf`・`llm.answer_prompt_format: fill_in`・llama3.1:8b（wafl500〜509）・温度 0・種 12・質問者 1 台（wafl-ctrl5）・30 台の専門家・`cluster.node_admin: true`．config は `scripts/d0009/a6f_config.py` の出力に `experiment.peer_health` を足しただけにする．failure-run の引数は Iteration 30 と同じ `--baseline-s 15 --down-s 45 --post-s 30 --bin-s 5 --poll-interval-s 0.2 --stream-parallel 8 --answer-deadline-s 30 --central-questions 200`．止める集合（種 12）と各ラウンドの条件の順は Iteration 30 と同じ（r1：availability,container・1,3,10,6，r2：container,availability・6,3,1,10，r3：r1 と同じ）．live の選択は R3′（V2 は経路に無い．運用ルール 11）．

**比べる相手**：Iteration 30 の 3 ラウンド（外す仕組み無し）．同じ時間帯の交互の対照は流さない（申し送り (a)．availability の割合は Iteration 30 の 3 ラウンドで 0〜0.009 しか揺れない決定的な系で，availability の条件そのものが日の違いの対照になる．下の H-B1b）．

**実機・GPU の使用**：実機の全構成（質問者 1・専門家 30・生成は wafl500〜509 の GPU）．各ラウンドの前に `nvidia-smi` で空きを確かめ（Iteration 30 の chain と同じく自分たちの Ollama の blob を開いていないプロセスだけを他者の使用と数える．最大 2 時間待ち，空かなければ流して記録），他の研究者のプロセスには触れない（運用ルール 8・14）．止めるのは node のサービスだけ（データ・image・Ollama は止めない・消さない）．所要の見込みは smoke・deploy を含めて約 2〜2.5 時間（Iteration 30 と同じ）．

### 主の指標

止めた間（[0, 45)）に聞いた問のうち，締め切り 30 秒以内に失敗なく回答を返し，R3′ の選んだ候補の文脈に正解のメールがある問の割合．**終わった時刻の版**（終わった時刻 `t_s ＋ e2e_s` が止めた台の再開の確認 `start.acked_at_s` より前の問だけを「答えられた」とする．Iteration 30 の `posthoc_completion.json` と同じ分け方）を主にし，Iteration 30 の登録の**聞いた時刻の版**（`fault_hit_rate`）を併記する．

### 判定の規則（`results/d0009_b1_exclusion/verdict.json`．`verdict_original` は書き換えない．集計は `scripts/d0009/b1_verdict.py`）

記号：条件 (m, k) のラウンド r の主の指標 F_on(m, k, r)．Iteration 30 の同じ条件の値の 3 ラウンドの最大・最小・平均を F30_max・F30_min・F30_mean．

- **H-B1a（主．container）**：container の各 k について，有効なラウンドの全てで F_on ≥ F30_max ＋ 0.15 なら「上がった」，全てで F_on ≤ F30_min − 0.15 なら「下がった」，それ以外は「決まらない」．幅 0.15 は止めた間の問 約 45 件の二項の標準誤差（p = 0.4 で約 0.07）の約 2 倍．Iteration 30 の F30_max は k = 1 が 0.125，k = 3・6・10 が 0（`posthoc_completion.json`）．**仮説の成立**は「container の 4 つの k のうち 3 つ以上で上がった」．
- **H-B1b（主．availability．負の対照）**：availability の各 k について，有効なラウンドの全てで |F_on − F30_mean| ≤ 0.10（聞いた時刻の版と終わった時刻の版の両方）なら「変わらない」，それ以外は「変わった」（向きを書く）．
- **記述（判定に使わない）**：
  - (D1) 聞いた時刻の版の F と，Iteration 30 との差．(r) 回答を返した割合・(o) 持ち主の候補が入った割合・失敗の形（deadline・http・table_miss・other）の内訳．
  - (D2) **委託先の止まり**：問の行に「選んだ受信箱のいずれかの委託先が，選んだ時点で外されていた」（`delegate_down`）を残し，止めた間の失敗のうち `delegate_down` の問の割合を出す．委託先も外す（または替える）値を足したときに上がりうる上限の目安として，止めた間の `delegate_down` でない問の答えられた割合も出す．
  - (D3) 検出と戻し：止めた台ごとの外された時刻（止めた時刻 0 から）・戻された時刻（再開の確認から）の p50・最大．止めた間に聞いた問の数（Iteration 30 の container は 8〜17 件）．
  - (D4) 窓の積分：Iteration 30 と同じ窓での I_P と，H-A6F1・H-A6F2 と同じ 3 値の規則の結果，Iteration 34 と同じ規則の境目 S*（`atrium.dynamics.first_time_integral_exceeds`．I_C は Iteration 30 の 28.33，R はこの実行の中央の再起動の実測）と，Iteration 34 の S* との差．
  - (D5) 問の標本の幅：止めた間の問を復元抽出（2,000 回．種 12）した F の 2.5〜97.5 パーセンタイル（Iteration 34 の学び：決定的な系の境目は問の標本の幅で引用する）．

### ゲート（本番の前に固定．満たさなければ判定の前に止まり，原因を記録する）

- **G-T（互換）**：`mise run check`（pytest・ruff・mypy）が通る．`experiment.peer_health` が null のとき failure-run・start の挙動と出力が変わらない（既存の試験が変更なしで通る）．新しい試験：外す・戻す条件（連続の失敗・成功の数），打ち切りを失敗に数えること，`visible_urls` の更新で外したノードの受信箱が 1 段目の候補と probe の送り先から消えること，`delegate_down` の判定，`/v1/alive` が離脱中に 503 を返すこと．
- **G-TB（表）**：本番の `table_miss` が 0（Iteration 30 の表がそのまま使えること）．1 件でもあれば止める．
- **G-FP（誤検出．申し送り (e)）**：各ラウンドで，(i) 止める前（[−15, 0)）の問（全 8 条件の合計）の「答えられた」割合 ≥ 0.86（Iteration 30 の平常の最小 0.889 − 0.03），(ii) 止めていないノードが外された回数を数えて記録する．smoke で (ii) が 1 回以上あれば，本番の前に `fail_threshold` を 2 へ 1 回だけ上げて記録する（それ以上は変えずに止める）．本番で (ii) が 1 回以上あっても (i) を満たせば有効とし，回数を記述に書く．
- **G-B（平常）・G-R（再開）**：Iteration 30 と同じ（止める前の問の D 以内に回答を返した割合 ≥ 0.95，各ラウンドの後に 30 台の node が全て動いている）．
- **有効なラウンド**：G-FP (i)・G-B を満たし，失敗せずに 8 条件を流し終えたもの．

### 成功条件（事前登録）

(1) G-T・G-TB・G-R を通過し，(2) 有効なラウンドが 2 以上あり，(3) H-B1a・H-B1b を上の規則で判定し，記述 (D1)〜(D5) を `verdict.json`・`b1_summary.json`・`analysis_report.md` に書く．**採用**（仕組みに効果あり）は (1)〜(3) に加えて H-B1a の仮説が成立し（container の 3 つ以上の k で上がった），H-B1b で「下がった」向きの「変わった」が無いとき．(1)〜(3) を満たして H-B1a が成立しなければ**棄却**（効果は主の指標で示せない）．どちらでも値 `health_check_exclusion` は閉じる．既定は null のままにする（主構成の既定を替えるかは evaluator が backlog に書く）．

**ノイズの目安**：availability の止めた間の割合はラウンドの間で 0〜0.009（Iteration 30）．container は止めた間の問が少なく（8〜17 件），Iteration 30 で 0.33〜0.64（聞いた時刻の版）揺れた．外す仕組みで問の数が 45 件前後に増えれば，二項の標準誤差は約 0.07 になる．

### 期待効果（見込み．検証対象ではない）

container の終わった時刻の版の F は，k = 1・3 で 0.35〜0.55，k = 6・10 で 0.15〜0.35（Iteration 30 は 0〜0.125）．止めた間の問の数は約 45 件に増える．availability は Iteration 30 と同じ（0.70・0.66・0.43・0.47．聞いた時刻の版）．(D2) では止めた間の失敗の大半が `delegate_down` の問になる．(D4) では container の H-A6F2（検出と同時の再起動）は k = 1・3 で「P2P が上」に変わりうる（境 0.648 に近いので「決まらない」もありうる）．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動は変えない）

- `src/atrium/config.py`：`PeerHealthConfig`（`interval_s: float = 1.0`・`timeout_s: float = 2.0`・`fail_threshold: int = 1`・`recover_threshold: int = 1`）と `ExperimentConfig.peer_health: PeerHealthConfig | None = None`．churn（同じ `visible_urls` を使う）・`extra_requesters` との併用は拒否する．`docs/d0002_configuration.md` に 1 項を足す．
- `src/atrium/node.py`：`GET /v1/alive`（`up_only`．`{"node_id": ...}` を返す）を追加だけで足す．deploy で image を作り直す（運用ルール 7）．
- 新しいモジュール（例 `src/atrium/peer_health.py`）：ノードごとに間隔・打ち切りで `/v1/alive` を確かめ，連続の失敗・成功の数で外す・戻すを決めて `Requester.visible_urls` を更新する非同期の監視．外す・戻すの事象（ホスト・時刻）を記録する．`requester.py` の経路は変えない．
- `src/atrium/failure_run.py`：`cfg.experiment.peer_health` があれば，質問の流れの前に監視を始め（最初の確認で全台が生存を待つ），各条件の結果に事象の列（止めた時刻 0 からの秒）と誤検出の回数（止めていないノードが外された回数．止める前に外された止める台を含む）を足す．問の行に `n_visible` と `delegate_down`（`record["selected_sources"]` の受信箱を持つノードの `placement.delegate_of` の委託先が，その時点の `visible_urls` に無い）を足す．peer_health が null なら出力は今と同じ．`start` など failure-run 以外のコマンドで peer_health が設定されていれば，黙って無視せずにエラーで止める．
- 実行：`scripts/d0009/b1_config.py`（`a6f_config.py` の出力 ＋ `experiment.peer_health`）・`scripts/d0009/b1_chain.sh`（`a6f_chain.sh` と同じ手順．smoke → r1〜r3．各ラウンドの前後の GPU の記録・表の sha256・`table_miss` = 0・G-R）．実行名は `results/d0009_b1_exclusion_smoke/`・`results/d0009_b1_exclusion_r{1,2,3}/`．smoke は Iteration 30 と同じ `--ks 1 --modes availability,container --down-s 15 --baseline-s 10 --post-s 10`．
- 集計：`scripts/d0009/b1_verdict.py` → `results/d0009_b1_exclusion/{verdict.json,b1_summary.json,analysis_report.md}`．入力は今回の 3 ラウンドと `results/d0009_a6_failure/{verdict.json,posthoc_completion.json}`・`results/d0009_a6_failure_r{1,2,3}/failure.json`（読むだけ）．
- `docs/d0003_experiment_workflow.md` §7.2（障害）に外す仕組みの実行と集計のコマンドを足す．既存の results（運用ルール 12 の記録・Iteration 30・34）は変えない．`config.yaml` は deploy の前に書き，後で `git checkout -- config.yaml` で戻す．

### 主張できない範囲（事前に書く）

委託先が止まった CPU の台を外す・委託先を替える仕組みの効果（(D2) の目安だけ），生存確認の間隔・打ち切り・閾値を変えた場合，質問者が複数の場合（A1），止める集合が GPU の PC を含まない場合，正答率（採点しない），V2 の選ぶ候補での割合，中央側の検出・切り替えの仕組みとの対称の比較，日を替えたときの Iteration 30 との差（同じ時間帯の交互の対照を流さない．H-B1b で確かめる範囲だけ）．

### フェーズ 2 実行記録（rc-executor．2026-11-09）

- 事前登録 commit：`2685095`（実装・試験・journal）．実機の実行の前に，`48ed798` を追加で push した．
- **事前登録からのずれ**：「`visible_urls` の更新だけで足りる」は bm25_probe では成り立たなかった．最初の smoke で，外した後の全問が `ValueError: the sources differ from those the summary was built for` で落ちた（`SummaryProbeRouter` が配置の全データ源に対する要約を前提とする）．`SummaryProbeRouter.candidates_with_scores` に省略可能な引数 `visible` を足し（`48ed798`），質問者は全データ源を渡して，上位 D 台を選ぶ前に見えないデバイスを外す．`visible` が None なら従来と同じ．外した分だけ候補が減るのではなく，見えているデバイスの中の上位 D 台になる．
- G-T：`mise run check`（pytest 1058 件・ruff・mypy）通過．`tests/test_failure_run.py::test_fault_lowers_the_answered_rate…` が負荷のかかる全体実行で 2 回落ちた（単体・ファイル単位では通る．peer_health が None の経路は通らず，止める直前の質問の競合に依る．原因は未確認）．G-TB：`table_miss` = 0．G-R：3 ラウンドとも 30 台が動いていた．smoke：誤検出 0，`failure_kind=other` 0．
- **G-FP (i)（止める前に答えられた割合 ≥ 0.86）不通過**：r1 0.845・r2 0.834・r3 0.818．**G-B（止める前に回答を返した割合 ≥ 0.95）不通過**：r1 0.934・r2 0.920・r3 0.909．G-FP (ii)（止めていないノードが外された回数）：r1 10・r2 5・r3 7．**有効なラウンド 0**．`verdict.json` の `conditions` は空，`adopted` は false．事前登録の規則では H-B1a・H-B1b の判定に進めない．
- 不通過の原因（未特定）：止める前の失敗の大半は，条件の開始直後 1 秒の最初の 8 本の問が deadline か http（25 秒台の 502）で落ちたもの（ラウンドあたり 12〜16 件．条件 2 以降）．該当の問の `n_visible` は 30 で，何も外れていない状態で起きている．Iteration 30 の同じ位置は miss（回答は返った）8 件だけだった．前の条件の後始末・生存確認の負荷・8 本の同時の開始のどれかは切り分けていない．止める前の問は条件あたり約 22 問で，1 件落ちると約 4.5 pt 下がる．
- 参考の数値（無効なラウンドの記述．判定ではない）：止めた間の F（終わった時刻の版）は container k=1・3・6・10 が 0.38〜0.50・0.39〜0.41・0.27〜0.33・0.29〜0.45（Iteration 30 は 0.12〜0.13・0・0・0）．availability は k=1・3 が 0.45〜0.57・0.47〜0.55（Iteration 30 は 0.57・0.52），k=6・10 が 0.24・0.24（0.27〜0.28・0.32）．止めた間の失敗のうち `delegate_down` が占める割合は availability で多く（11/11，11/14，14/23，23/33），container で少ない（0/9〜2/10）．止めた台が外されるまでは container k=1 で 2.0〜2.1 秒．
- 出力：`results/d0009_b1_exclusion_smoke/`・`results/d0009_b1_exclusion_r{1,2,3}/`・`results/d0009_b1_exclusion/{verdict.json,b1_summary.json,analysis_report.md}`．無効な smoke は `results/d0009_b1_exclusion_smoke_invalid_valueerror/`・`_stale_resync/` に別名で残した．GPU は 4 回とも nvidia-smi で他者のプロセスが 0 MiB と確認してから流した．`config.yaml` は chain 終了時の trap で戻した（差分なし）．

### Iteration 35 実行済み：分析・考察（2026-11-09．research-cycle の phase 3．判定：**判定不能**〔採用でも棄却でもない〕．有効なラウンド 0 で事前登録の成功条件 (2) を満たさない．ゲートの値は変えない．値 `health_check_exclusion` は閉じず，Iteration 36 で原因を切り分けてから同じ規則で流し直す）

**変更**：事前登録（commit 2685095）と本番の前の修正（commit 48ed798）のとおり，追加だけのキー `experiment.peer_health`（`GET /v1/alive` を 1 秒ごと・打ち切り 2 秒，1 回の失敗で外し 1 回の成功で戻す）で質問者の `visible_urls` を更新し，Iteration 30 と同じ 8 条件 × 3 ラウンドを実機で流した．phase 3 では `results/d0009_b1_exclusion/verdict.json` に `verdict_revised`（判定と注記）を足しただけで，既存のキー・スクリプト・`b1_summary.json`・`analysis_report.md` は変えていない．

**結果**（`results/d0009_b1_exclusion/verdict.json`．基準は事前登録のまま）

| ラウンド | G-FP (i) 止める前に答えられた割合（≥ 0.86） | G-B 止める前に回答を返した割合（≥ 0.95） | G-FP (ii) 止めていないノードが外された回数 | 止める前の未返答 | うち最初の 8 本の 7・8 本目 |
|---|---|---|---|---|---|
| r1 | 0.845 | 0.934 | 10 | 12 | 12 |
| r2 | 0.834 | 0.920 | 5 | 14 | 14 |
| r3 | 0.818 | 0.909 | 7 | 16 | 16 |
| Iteration 30（r1〜r3．外す仕組み無し） | 0.913〜0.918 | 0.995〜1.000 | − | 0〜1 | 0 |

- G-T（pytest 1,058 件・ruff・mypy）・G-TB（`table_miss` 0）・G-R（3 ラウンドとも 30 台）は通過．G-FP (i)・G-B は 3 ラウンドとも不通過で，有効なラウンドは 0．H-B1a・H-B1b は判定していない．

**ノイズか信号か（ゲートの不通過の形）**
- 止める前の割合の差（Iteration 30 の 0.913〜0.918 に対し 0.818〜0.845）は，ラウンドの間の揺れ（Iteration 30 で 0.005）の 10 倍以上で，ノイズではない．
- 不通過は 1 つの決まった形で全て説明できる：**各条件の開始直後に同時に出す最初の 8 本のうち，7・8 本目の 2 本が応答の無いまま待ち，締め切り 30 秒で落ちる**．24 条件のうち 21 条件でちょうど 2 本ずつ起き（例外は r1 の 1・2 条件目と r2 の 4 条件目），smoke の 2 条件と Iteration 30 の 24 条件では 0 本．止める前の未返答の件数（12・14・16）はこの 2 本ずつの数と一致する．container k=6・10 では 1 本が止める操作の時刻（約 −0.3 秒）に RemoteProtocolError で落ちるが，それまで約 25 秒返事が無かったので同じ現象である．
- 参考（判定に使わない）：この 2 本を除くと止める前の答えられた割合は 0.900〜0.907，回答を返した割合は 1.0 で，両ゲートを超える．つまり止める前の区間では，問の全体が劣化したのではなく，開始直後の 2 本だけが落ちた（止めた間・再開の後は次の項）．
- 切り分けられたこと：r1 の 3 条件目では，最初の 8 本の probe 192 件が開始から 1 秒以内に全て 200 で返っている．待ちは probe の後（持ち主の回答の要求か生成）にある．`n_visible` は 30 で，外す処理そのものは働いていない．HTTP の池はノードごとに 64 接続（`http_pool: per_node`）で，接続の数の上限ではない．
- **締め切りの打ち切りは開始直後に限らない**：availability の条件の打ち切り（`failure_kind=deadline`）は 1 条件あたり 9〜17 件で，Iteration 30 の availability の 12 条件では全て 0 件だった．止める前・止めた間・再開の後（t > 45 秒）のいずれにもある．r1 の 1 条件目（availability k=1）だけ 0 件で，2 条件目は t = 39.7 秒から始まる．r1 の 3 条件目と r2 の 8 条件目（どちらも availability k=10．ラウンドの中の位置は違う）では打ち切りの時刻の列が 0.1 秒の単位まで一致し，問ごとに決まった挙動に見える．したがって止めた間の参考値（下）も，availability・container ともにこの打ち切りを含む．
- 切り分けていないこと：(a) 生存確認の監視（`src/atrium/peer_health.py`）が質問者と同じ httpx の client を使い，`asyncio.wait_for` で打ち切った確認が池か接続の状態を残す，(b) 打ち切った問の生成がノード・GPU に残り，後の問を待たせる（r1 の 3 条件目の前の条件にも打ち切りが 9 件ある），(c) 生存確認の負荷，(d) 48ed798 の `visible` の経路で，全ノードが見えていても選ぶ受信箱が Iteration 30 と違う問があり，その問の生成が長い，(e) 各条件は `itertools.cycle` で同じ順に問を流すので，同じ問に固有の経路．どれも確かめていない．

**仮説との一致・不一致（参考．無効なラウンドの値で判定ではない）**
- container の止めた間の F（終わった時刻の版）は k=1・3・6・10 で 0.38〜0.50・0.39〜0.41・0.27〜0.33・0.29〜0.45 で，Iteration 30（0.12〜0.13・0・0・0）からの上がり幅は H-B1a の基準（F30_max ＋ 0.15）を 4 つの k の全ラウンドで上回る向きだった．見込み（k=1・3 で 0.35〜0.55，k=6・10 で 0.15〜0.35）とも合う．
- availability は k=1・3 が 0.45〜0.57・0.47〜0.55（Iteration 30 は 0.57・0.52），k=6・10 が 0.24・0.24（0.27〜0.28・0.32）で，同程度かやや下がる向き．k=10 の差 約 −0.08 は H-B1b の幅 0.10 に近い．
- (D2) の見込み「止めた間の失敗の大半が `delegate_down`」は availability では合い（11/11〜23/33），container では外れた（0/9〜2/10）．container の残りの失敗の内訳は次の実行で見る．
- これらは Iteration 30 に無かった締め切りの打ち切り（availability で 1 条件 9〜17 件）を含む実行の値なので，効果の大きさとしては引用しない．availability の「やや下がる向き」は，外す仕組みの効果ではなくこの打ち切りによる可能性がある．

**判定**：**判定不能**（採用でも棄却でもない）．事前登録の成功条件 (1) G-T・G-TB・G-R は満たすが，(2) 有効なラウンド 2 以上を満たさず（0），(3) の H-B1a・H-B1b に進めない．ゲートの値（G-FP (i) 0.86・G-B 0.95）は後から変えない．`verdict.json` の既存のキー（`adopted: false` など）は書き換えず，`verdict_revised` に「判定不能で，棄却ではない」と書いた．事前登録の「どちらでも値は閉じる」は (1)〜(3) を満たした場合の規則なので，今回は値 `health_check_exclusion` を閉じない．

**事前登録からの偏差**：journal の「`visible_urls` の更新だけで足りる（`requester.py` の経路は変えない）」は `bm25_probe` では成り立たず，`SummaryProbeRouter.candidates_with_scores` に省略可能な引数 `visible` を足した（commit 48ed798．本番の前に push．`visible` が None なら従来と同じ）．外したデバイスを除いた中の上位 D 台を選ぶ形で，単一レバー（止まったと判定したノードを 1 段目の候補・probe・回答の送り先から外す）の意味は変わらない．偏差として記録し，Iteration 36 の事前登録はこの経路を前提に書く．

**主張できる範囲**：外す仕組みを on にした実行では，何も外れていない区間を含めて，Iteration 30 に無かった締め切りの打ち切りが起き（availability で 1 条件 9〜17 件），止める前には各条件の開始直後の 2 本として現れた（3 ラウンド・21/24 条件で再現．外す仕組み無しの Iteration 30 では 0）．それが外す仕組みの本質の費用か，実験の道具（同じ client の共有など）の副作用かは分からない．
**主張できない範囲**：外す仕組みの効果の有無・大きさ（有効なラウンド 0），その他は事前登録の「主張できない範囲」のとおり．

**学び**
- **実機のゲートの不通過は，まず失敗した問の位置（条件の中の順・時刻）で並べる**：今回は「各条件の最初の 8 本の 7・8 本目」という決まった位置に全てが集まり，平常の全体の劣化ではないと数分で分かった．ゲートの集計（割合）だけでは誤検出か負荷かの区別が付かない．
- **新しい常駐の監視を足すときは，質問者と HTTP の client・池を共有させない設計を先に検討する**：今回の監視は質問者と同じ client を使い，`asyncio.wait_for` で確認を打ち切る．打ち切りが池の状態に残るかは確かめておらず，原因の第一の候補になった（未確認）．
- **smoke の条件数（2 条件）と確かめの項目では，今回の現象を捕まえられなかった**：今回の打ち切りは r1 の最初の条件では出ず，smoke（2 条件．止める時間も短い）でも出なかった．smoke の確かめは `failure_kind=other` の数だけで，`deadline` の数を Iteration 30 と比べていなかった．本番の前の smoke では，平常の区間の `deadline` の件数を外す仕組み無しの値と比べる．
- **新しい仕組みの比べる相手が日を替えた過去の実行なら，失敗の形の内訳（deadline・http）を条件ごとに並べてから効果を読む**：割合の差だけを見ると，availability の「やや下がる向き」を外す仕組みの効果と読んでしまう．
- `tests/test_failure_run.py::test_fault_lowers_the_answered_rate…` が負荷のかかる全体実行で 2 回落ちた件（peer_health が None の経路）は今回の現象とは別に扱う（backlog B118）．

## Iteration 34: 中央集約の停止時間を変えたときの障害の比較の確かめ

**位置づけ**：レバー `d0009.A5_extend_measurements` の値 `central_outage_sweep`（backlog B112 (2)・申し送り (a)〜(c)）．Iteration 30（`results/d0009_a6_failure/`．事前登録は `journal_archive.md` の Iteration 30）の H-A6F1 は「中央は 45 秒止まってから再起動する」仮定で全 8 条件「P2P が上」，H-A6F2（検出と同時の再起動）は availability k = 1・3 だけ「P2P が上」だった．その間の停止時間 S で大小がどこで入れ替わるかを，既存の 3 ラウンドの時系列の再集計で求める（運用ルール 13）．設計の判断は backlog B114．d0009 A5 に着手を書き，§E の表を直した（運用ルール 9）．この節が事前登録である．**rc-executor は，集計を流す前に，実装とこの節を同じ commit に入れて push する**．

### 調査で分かったこと

- **Iteration 30 の積分の作り（`journal_archive.md` の Iteration 30・`src/atrium/failure_run.py`・`src/atrium/dynamics.py`・`scripts/d0009/a6f_verdict.py` の確認）**：時刻 0 は P2P の k 台を止める操作の終わり（t0）．P2P の割合 p(t) は質問を**聞いた時刻**で 5 秒の区間に分けた平均（`binned_rates`．区間は −15 秒から）で，質問の無い区間は直前の値で埋める（`fill_forward`．先頭は平常の割合）．I_P は階段関数の [0, W] の積分（`integrate_rates`）で，W_r = 45 ＋ R_r ＋ 30（R_r は中央の索引の子プロセスの再起動の実測 13.71・13.73・13.51 秒）．中央は [0, 45 ＋ R] で 0，その後 c = 0.9444（Iteration 29 の C1-RRF-CE の上位 5 通．4 回とも同じ）なので，I_C = c × 30 = 28.33 で**窓の長さに依らない定数**である．H-A6F2 の窓 W0 = R ＋ 30 は，下の定義の S = 0 に当たる．
- **時系列の範囲**：failure-run は質問を `end_at = max(t0 ＋ W, 再開の後 post_s)` まで流し続け，`rates` は [−15, W) を覆う（W ≈ 88.5〜88.7 秒）．各 `failure.json` の `p2p[].questions` に問ごとの `t_s`・`e2e_s`・`hit` があり，`start.acked_at_s`（再開の確認．約 45.0〜45.8 秒）もあるので，S ≤ 45 の任意の窓 [0, S ＋ R ＋ 30] の I_P は実測の範囲の中で計算し直せる．新しい実行は要らない．
- **S > 45 の扱い（申し送り (b)）**：p(t) ≥ 0 なので I_P(S) は S について単調に増える．S = 45 で全 8 条件・全ラウンドで I_P > I_C（51.4〜75.5 対 28.33）なので，**S > 45 では，測っていない時刻の P2P の割合を 0 と置いた下限でも「P2P が上」**になる．したがって S > 45 は外挿なしで決まり，P2P の割合が平常に戻るかを仮定する必要が無い．P2P の停止時間（45 秒）を S と一緒に動かす形は実機が要り，単一レバーと混ざるので行わない（下の「主張できない範囲」）．
- **境目は R に依らない形でも書ける（計算）**：I_P は窓の終わり S ＋ R ＋ 30 だけで決まるので，中央の止まっている時間の全体 T = S ＋ R で境目 T* を出せば，再起動の時間の仮定（BM25 を作り直す 13.7 秒か，p0007 E1 の `fusion: none` の 1.44 秒か）を後から当てはめられる（S* = max(0, T* − R)）．
- **現実の停止時間の目安（出典．比べる参照点として使う．判定には使わない）**：
  - Kubernetes の liveness probe は既定で `periodSeconds` 10 秒・`failureThreshold` 3 回で，連続 3 回の失敗でコンテナを再起動する（Kubernetes Docs "Liveness, Readiness, and Startup Probes"．https://kubernetes.io/docs/concepts/workloads/pods/probes ）．既定のままなら検出だけで約 20〜30 秒かかる（`initialDelaySeconds`・応答の打ち切りの設定で変わる．推測を含む）．例として `periodSeconds` 10・`failureThreshold` 3 の設定で約 60 秒の失敗の後に再起動しうると書く記事もある（MeteorOps "Liveness vs Readiness Probe"．https://meteorops.com/blog/how-to-configure-kubernetes-liveness-probes-without-causing-restart-loops ．`initialDelaySeconds` 30 を含む例）．
  - Elasticsearch 7 以降は master からの follower check を既定で 1 秒ごと・打ち切り 10 秒で行い，連続 3 回の失敗でノードを外す（Elastic Docs "Cluster fault detection"．https://www.elastic.co/docs/deploy-manage/distributed-architecture/discovery-cluster-formation/cluster-fault-detection ・OpenSearch Docs "Discovery and cluster formation settings"．https://docs.opensearch.org/latest/tuning-your-cluster/discovery-cluster-formation/settings ・Netdata "Elasticsearch node left the cluster"．https://www.netdata.cloud/guides/elasticsearch/elasticsearch-node-left-cluster ）．接続が即座に拒否されれば約 3 秒，応答しなければ約 30 秒で検出される（設定値からの計算）．
  - したがって自動の検出と再起動を持つ中央なら S は数秒〜数十秒，人の対応を要するなら数分以上になりうる．p0007 E1 の 45 秒はこの間の 1 点である．
- **積分で障害を比べる考え方**：性能の時間変化の欠けた面積で強さを測る「resilience triangle」（Bruneau ら，"A Framework to Quantitatively Assess and Enhance the Seismic Resilience of Communities"，Earthquake Spectra 19(4)，2003．https://www.eng.buffalo.edu/~bruneau/8NCEE-Bruneau%20Reinhorn%20Resilience.pdf ・TR News 250 の解説 https://onlinepubs.trb.org/onlinepubs/trnews/trnews250_p14-17.pdf ）と同じ形で，面積は回復までの時間に強く依る．p0007 E1 の窓の積分も，中央の回復の時間（S ＋ R）が窓の長さを決めるので，S の選び方が結論を左右する（Iteration 30 の学び「45 秒の仮定の下では止めた後の P2P だけで I_C を超える」）．
- **Iteration 30 の学びから引き継ぐ注意**：(i) container の止めた間の割合は聞いた時刻で数えるので，再開まで待って締め切り内に終わった問が入る（k ≥ 3 では再開の前に答えた問は 0）．(ii) 同じ問を同じ順で流す決定的な系なので，3 ラウンドの揺れは問の標本の揺れを表さない．境目の近くでは問の標本の幅を併記する．

### 仮説

S の格子の上で，I_P(S) は単調に増え，I_C は一定なので，各条件に境目 S* が 1 つだけある．availability k = 1・3 は S = 0 で既に「P2P が上」（H-A6F2）なので S* = 0．availability k = 6・10 は S = 0 の不足（28.33 − 約 22 ≈ 6）を止めた間の割合 約 0.43〜0.47 で埋めるので S* ≈ 10〜20 秒．container は S = 0 の不足が 約 11〜18 で，止めた間の（聞いた時刻の）割合 0.33〜0.64 で埋めるので S* ≈ 20〜40 秒．全条件・全ラウンドの最大 S_robust は 45 秒未満（S = 45 で全て「P2P が上」なので必ず ≤ 45）で，25〜40 秒の見込み．したがって「P2P が上」の結論は，自動の検出と再起動が数秒で済む中央（S ≲ 10 秒）では availability の k ≤ 3 にしか残らず，Kubernetes の既定程度（S ≈ 30 秒）では container の一部が「決まらない」か「中央が上」になる（推測）．

### 単一レバー

**障害の比較の中央の停止時間**を，Iteration 30 の「S = 45 秒（主．H-A6F1）と S = 0（併記．H-A6F2）の 2 点」から，**S の格子 {0, 2.5, 5, 10, 15, 20, 25, 30, 35, 40, 45} 秒と，大小が入れ替わる境目 S* の厳密な値**へ替える．他は全て Iteration 30 と同じにする．

- **定義**：中央は障害の時刻 0 から S 秒止まり，S に再起動を始め，S ＋ R_r に答えられるようになり，その後 30 秒を測る．窓 W(S) = S ＋ R_r ＋ 30．I_P(S, r) = `integrate_rates(rates_r, bin_start_s, bin_s, 0, W(S))`（`failure.json` の `rates` をそのまま使う．`fill_forward` 済み）．I_C = c × 30 = 28.33（S に依らない）．P2P の k 台の停止は実測の 45 秒のまま（S < 45 では中央が P2P より先に戻る比較になる）．
- **境目 S***：I_P(S) > I_C となる最小の S ≥ 0（階段関数の積分は区分的に線形なので，区間ごとに厳密に解く）．I_P(0) > I_C なら S* = 0．T* = S* ＋ R_r（I_P(0) > I_C のときは T* を [0, R_r] の中で同じ規則で解いた値）も出す．
- **S > 45**：判定は単調性による下限で行う（I_P(S) ≥ I_P(45)）．格子の値 {60, 90, 120, 300} は「下限で P2P が上」と書くだけで，測っていない時刻の割合は使わない．

### 固定する構成

Iteration 30 の 3 ラウンド（`results/d0009_a6_failure_r{1,2,3}/failure.json`．全て有効．G-T・G-TB・G-B・G-R 通過）の P2P の主構成（`bm25_probe` D = 24・`owner_answer`・m 3・`fusion: rrf`・R3′ の選択の経路）・H の 288 問（`question_limit: 2`．運用ルール 10．Iteration 30 と同じ集合）・止め方（availability・container）・k（1・3・6・10．種 12）・P2P の停止 45 秒・締め切り 30 秒・区間の幅 5 秒・`fill_forward`・答えられたの定義（R3′ の選んだ候補の文脈に正解）・中央の c = 0.9444・再起動の実測 R_r・復旧の後 30 秒．

**実機・GPU の使用**：無い．既存の `failure.json` と `results/d0009_a6_failure/verdict.json` の再集計（運用ルール 13）で，gpu4 の CPU で数秒〜数分．wafl500〜509・gpu4 の GPU とも使わない（運用ルール 14 の処理は発生しない）．

### 判定の規則（`results/d0009_a5_outage_sweep/verdict.json`．`verdict_original` は書き換えない．集計は `scripts/d0009/a5s_verdict.py`）

- **H-A5S1（主．境目）**：各条件 (m, k) について，3 ラウンドの S*_r の範囲 [min, max] を出す．全ラウンドで S*_r = 0 なら「S によらず P2P が上」，全ラウンドで 0 < S*_r ≤ 45 なら「境目あり（範囲）」と書く．全体の S_robust = max_{m,k,r} S*_r を「この S 以上なら全 8 条件で P2P が上」として出す．同じ値を T*（= S* ＋ R）でも出す．
- **H-A5S2（主．格子の各点の向き）**：格子の各 S で，Iteration 30 と同じ 3 値の規則（有効なラウンドの全てで I_P > I_C なら「P2P が上」，全てで < なら「中央が上」，それ以外は「決まらない」）を 8 条件に当てる．参照点として S = 30（Kubernetes の既定の liveness の検出の目安）と S = 10 の 8 条件の結果を本文に引く．
- **記述（判定に使わない）**：(i) 問の標本の幅：各ラウンドの `questions` を 5 秒の区間ごとに復元抽出して（2,000 回．種 12）`binned_rates` → `fill_forward` → S* を計算し直した 2.5〜97.5 パーセンタイル（Iteration 30 の学び (ii)）．(ii) 終わった時刻の版：止めた間（[0, 45)）に聞いた問のうち，終わった時刻（`t_s ＋ e2e_s`）が再開の確認（`start.acked_at_s`）より後のものを「答えられない」にして作り直した S*（Iteration 30 の `posthoc_completion.json` と同じ分け方．container の数え方の作り物を除いた版）．(iii) R = 1.44 秒（p0007 E1．BM25 を作り直さない中央）を当てはめた S* = max(0, T* − 1.44)．(iv) 対称の比較（P2P の停止も S とする）は実測が無いので出さない．ただし「中央の再起動 R の分だけ中央が長く止まるので，P2P の再開の後の割合が平常に戻る限り S によらず P2P が上になる」ことを 1 行の注として書く．

### ゲート（集計の前に固定）

- **G-T（互換）**：`mise run check`（pytest・ruff・mypy）が通る．境目を解く関数を `atrium.dynamics` に追加だけで足す場合は，単体の試験（階段関数で解が区間の中にある・区間の境にある・S = 0 で既に超える・範囲内で超えない〔None を返す〕）を `tests/test_dynamics.py` に足す．既存の試験は変えない．
- **G-R0（再現）**：S = 45 の I_P(45, r) が `verdict.json` の `I_P`（= `failure.json` の `integral`）と，S = 0 の I_P(0, r) が `I_P_w0` と，24 個（8 条件 × 3 ラウンド）の全てで |差| ≤ 1e−9．H-A6F1・H-A6F2 の 8 条件の結果が Iteration 30 と一致する．満たさなければ止めて原因を記録する．
- **G-M（単調）**：格子の上で I_P(S, r) が全ての条件・ラウンドで減らない．I_P(S*) − I_C が解いた点で |差| ≤ 1e−6（S* > 0 のとき）．
- **有効なラウンド**：Iteration 30 の有効なラウンド（3）をそのまま使う．

### 成功条件（事前登録）

(1) G-T・G-R0・G-M を通過し，(2) 有効なラウンドが 2 以上あり，(3) H-A5S1・H-A5S2 を上の規則で出し，記述 (i)〜(iii) を `verdict.json`・`outage_sweep.json`・`analysis_report.md` に書く．仮説の成否（S* の値）は採用の条件にしない（測定の再集計のイテレーション）．採用なら値 `central_outage_sweep` を閉じて A5 を完了にし，次は levers の順で `d0009.B1_drop_failed_peers`．

**ノイズの目安**：availability の止めた間の割合はラウンドの間で 0〜0.009 しか揺れない（決定的な系）ので，availability の S* のラウンドの間の揺れは 1 秒前後の見込み．container は 0.33〜0.64 と揺れ，S* の範囲は 10 秒以上になりうる．問の標本の幅（記述 (i)）は止めた間の問 8〜47 件の二項の揺れ（約 ±0.07〜0.17）に当たる．

### 期待効果（見込み．検証対象ではない）

availability k = 1・3 は S* = 0，k = 6・10 は S* ≈ 10〜20 秒，container は S* ≈ 20〜40 秒，S_robust ≈ 25〜40 秒．S = 30 で container の一部が「決まらない」か「中央が上」．終わった時刻の版（記述 (ii)）では container の S* が延び，S_robust が 45 秒に近づく見込み．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけ）

- `src/atrium/dynamics.py` に，階段関数の [0, t] の積分が目標の値を超える最小の t を返す関数（例 `first_time_integral_exceeds(rates, start, bin_s, target, t_min, t_max) -> float | None`）を追加だけで足し，`tests/test_dynamics.py` に上の 4 件の試験を足す（既存の関数は変えない）．
- `scripts/d0009/a5s_verdict.py`：入力は `results/d0009_a6_failure_r{1,2,3}/failure.json` と `results/d0009_a6_failure/verdict.json`（c・I_P・I_P_w0・有効なラウンド）．出力は `results/d0009_a5_outage_sweep/{verdict.json,outage_sweep.json,analysis_report.md}`．既存の `results/d0009_a6_failure/` は読むだけで書き換えない．
- `docs/d0003_experiment_workflow.md` の §7.2（障害）に集計のコマンドを 1 行足す．

### 主張できない範囲（事前に書く）

P2P の停止時間を 45 秒以外にした場合（実測が無い），S > 45 での P2P の割合の実際の値（下限だけを使う），中央の再起動の時間を実測の R 以外にした場合（記述 (iii) の計算だけ），中央の cross-encoder・生成の再起動，GPU の PC を含まない止める集合，正答率（採点していない），V2 の選ぶ候補での割合，問の集合を替えたときの向き（記述 (i) は同じ 288 問の中の復元抽出）．

### フェーズ 2 実行記録（rc-executor）

- 事前登録 commit：`e0ca123`（実装・試験・journal・docs を同じ commit で push してから集計を実行）．実装：`atrium.dynamics.first_time_integral_exceeds`（追加のみ），`tests/test_dynamics.py` に 4 件，`scripts/d0009/a5s_verdict.py`，`docs/d0003_experiment_workflow.md` §7.2 に 1 行．
- G-T：`mise run check`（pytest 1047 件・ruff・mypy）通過．G-R0：S = 45・S = 0 の I_P が `verdict.json` の `I_P`・`I_P_w0` と 24 個全てで最大 |差| 0.0，H-A6F1・H-A6F2 の 8 条件の結果も Iteration 30 と一致．G-M：格子の単調性の違反 0，解いた点の |I_P(S*) − I_C| 最大 3.6e−15．有効なラウンド 3．`rates` と問ごとの結果の区間平均も一致．
- 出力：`results/d0009_a5_outage_sweep/{verdict.json,outage_sweep.json,analysis_report.md}`（実行は約 1 秒．実機・GPU なし）．
- 数値（判定の解釈は phase 3）：S*_r の範囲（秒）は availability k=1・3 が 0（T* 3.98〜9.69・11.05〜11.68），k=6 が 6.20〜7.81，k=10 が 5.97〜7.62，container k=1 が 8.58〜17.97，k=3 が 10.83〜15.61，k=6 が 9.83〜18.79，k=10 が 11.27〜12.33．S_robust = 18.79 秒（T_robust = 32.50 秒）．S > 45 は全 24 で I_P(45) > I_C（下限で P2P が上）．
- H-A5S2：S = 0〜5 は availability k ≤ 3 だけ「P2P が上」，S = 10 は availability の 4 条件（k=1・3・6・10）が「P2P が上」，container k=1・6 が「決まらない」，k=3・10 が「中央が上」．S = 15 は container k=10 が「P2P が上」，k=1・3・6 が「決まらない」．S ≥ 20 は 8 条件とも「P2P が上」．S = 30 は 8 条件とも「P2P が上」．
- 記述：復元抽出の 2.5〜97.5 パーセンタイルの幅は availability k=6・10 で約 12〜14 秒，container で 0〜14 秒（r3 の container k=6 は 9.8〜9.8）．終わった時刻の版の S* は availability k=1 が 0〜2.1，k=3 が 5.9〜6.3，k=6 が 17.9〜18.9，k=10 が 14.2〜15.6，container が 28.2〜33.7．R = 1.44 秒の当てはめの S* は最大 31.1 秒（container k=6 r1）．
- 注意：`verdict.json` の `H_A5S1.*.T_star.label` は S* と同じ関数で付けた文字列で，T* は 0 に張り付かないので availability k=1・3 でも「境目あり」と出る（T* の範囲の数値だけを使う）．

### Iteration 34 実行済み：分析・考察（2026-11-09．research-cycle の phase 3．判定：採用．値 `central_outage_sweep` を閉じ，d0009 A5 を完了にする．主の数え方では中央の停止 S ≥ 18.8 秒で全 8 条件 P2P が上，記述の全ての版を含めると S ≥ 約 34 秒．`verdict_revised` で読み方を足した．次はレバー `d0009.B1_drop_failed_peers`）

**変更**：事前登録（commit e0ca123．`atrium.dynamics.first_time_integral_exceeds` の追加・試験 4 件・`scripts/d0009/a5s_verdict.py`・docs を集計の前に push）のとおり，Iteration 30 の 3 ラウンド（`results/d0009_a6_failure_r{1,2,3}/failure.json`）の P2P の時系列を再集計し，中央の停止 S を格子 {0, 2.5, …, 45} 秒で振って，I_P(S) = ∫_0^{S＋R＋30} p(t) dt と I_C = 28.33 の大小が入れ替わる境目 S* を条件・ラウンドごとに解いた．実機・GPU は使っていない．phase 3 では `verdict.json` に `verdict_revised`（読み方の追加）を足しただけで，`verdict_original`・スクリプト・`outage_sweep.json`・`analysis_report.md` は変えていない（`a5s_verdict.py` を流し直すと `verdict_revised` は消える）．

**結果**（`results/d0009_a5_outage_sweep/{verdict.json,outage_sweep.json,analysis_report.md}`．有効なラウンド 3．S* の単位は秒）

| 条件 | S*（r1・r2・r3） | I_P(0)（r1〜r3） | 復元抽出 2.5〜97.5 % の最大の上端 | 終わった時刻の版の S* | R = 1.44 秒の S* |
|---|---|---|---|---|---|
| availability k=1 | 0・0・0 | 31.6〜34.0 | 2.0 | 0〜2.1 | 2.5〜8.3 |
| availability k=3 | 0・0・0 | 30.2〜31.0 | 3.7 | 5.9〜6.3 | 9.6〜10.2 |
| availability k=6 | 7.3・6.2・7.8 | 21.5〜22.8 | 13.4 | 17.9〜18.9 | 18.5〜19.9 |
| availability k=10 | 7.6・6.0・6.7 | 21.6〜23.0 | 14.9 | 14.2〜15.6 | 18.3〜19.9 |
| container k=1 | 13.4・18.0・8.6 | 13.3〜19.8 | 23.4 | 28.2〜31.7 | 20.6〜30.3 |
| container k=3 | 12.5・15.6・10.8 | 13.2〜17.5 | 25.6 | 31.8〜32.8 | 22.9〜27.9 |
| container k=6 | 18.8・16.3・9.8 | 10.2〜18.5 | 30.7 | 32.1〜33.7 | 21.9〜31.1 |
| container k=10 | 12.1・11.3・12.3 | 16.0〜17.1 | 14.8 | 32.4〜32.8 | 23.6〜24.4 |

- ゲート：G-T（pytest 1,047 件・ruff・mypy）・G-R0（S = 45・0 の I_P が Iteration 30 の `I_P`・`I_P_w0` と 24 個全てで差 0.0．H-A6F1・H-A6F2 の 8 条件も一致）・G-M（格子の単調性の違反 0．解いた点の誤差 最大 3.6e−15）を通過．
- H-A5S1：S_robust = 18.79 秒（container k=6 r1），T_robust = 32.50 秒．availability k=1・3 は「S によらず P2P が上」，残りの 6 条件は「境目あり」．
- H-A5S2：S = 0〜5 は availability k ≤ 3 だけ「P2P が上」，残り 6 条件は「中央が上」．S = 10 は availability の 4 条件が「P2P が上」，container は k=1・6 が「決まらない」，k=3・10 が「中央が上」．S = 15 は container k=1・3・6 が「決まらない」．S ≥ 20 は 8 条件とも「P2P が上」（参照点の S = 30 も全て「P2P が上」）．S > 45 は単調性の下限で全て「P2P が上」．

**ノイズか信号か**
- availability の S* のラウンドの間の幅は 1.6 秒以内（k=6：6.2〜7.8，k=10：6.0〜7.6）で，事前登録の見込み（1 秒前後）と同じ程度．container の幅は 1.1〜9.4 秒（k=1 が最大）で，見込み（10 秒以上になりうる）の範囲に収まる．ラウンドの揺れは決定的な系の再実行の揺れで，問の標本の揺れ（記述 (i)）はそれより大きい：availability k=6・10 の復元抽出の幅は約 12〜15 秒，container は最大で 9.6〜30.7 秒（k=6 r1）．
- したがって **S* の点の値（6〜19 秒）は問の標本で ±数秒〜十数秒動く値**で，条件どうしの S* の細かい順（例えば container の k ごとの大小）はノイズの範囲にある．頑健に言えるのは (a) availability k ≤ 3 は S によらず P2P が上（復元抽出の上端も 3.7 秒以下．R = 13.7 秒の再起動の間に P2P の積分が I_C を超える），(b) S ≥ 20 秒は主の数え方の 24 個全てで P2P が上，(c) 記述の全ての版（復元抽出の 97.5 % の上端 最大 30.7・終わった時刻の版 最大 33.7・R = 1.44 秒 最大 31.1）を含めても S ≥ 約 34 秒なら全 8 条件で P2P が上（`verdict_revised.S_robust_all_descriptives`），(d) S ≤ 5 秒では availability k ≥ 6 と container の全てで中央が上（3 ラウンドとも），である．
- Kubernetes の既定の liveness の目安（S ≈ 30 秒）は，主の数え方では全条件 P2P が上だが，container の終わった時刻の版（28.2〜33.7 秒）の境目の上に当たる．「Kubernetes 程度の中央にも P2P が上」とは container では言い切れない．

**仮説との一致・不一致**
- 一致：I_P(S) は単調に増え，各条件・ラウンドに境目が 1 つだけある．availability k=1・3 は S* = 0．S_robust < 45．終わった時刻の版で container の S* が延びた（28〜34 秒）．
- 不一致：S* は見込みより小さい．availability k=6・10 は見込み 10〜20 秒に対し 6〜8 秒，container は見込み 20〜40 秒に対し 8.6〜18.8 秒，S_robust は見込み 25〜40 秒に対し 18.8 秒．S = 30 で container の一部が「決まらない」の見込みも外れた（全て P2P が上）．
- **外れの原因（計算で確かめた）**：見込みは，S を伸ばしたときに足される面積を「止めた間の割合」（0.33〜0.64）で埋めると置いた．しかし窓は終わりの側が伸びる（W(S) = S ＋ R ＋ 30 ≈ 43.7 ＋ S）ので，S ≳ 1.3 秒で足される区間は P2P が再開した後（t ≥ 45 秒）になり，そこでの割合は平常（約 0.85〜1.0）である．実際，I_P の S = 0〜10 の傾きは availability で 0.85〜0.93，container で 0.75〜1.00 だった．したがって S* ≈ (I_C − I_P(0)) / 平常の割合で，S* は止めた間の割合ではなく S = 0 の不足（availability k ≥ 6 で 約 6，container で 約 9〜18）でほぼ決まる．
- 想定外の挙動：無い（再集計で，言語崩れ・発散・OOM は該当しない）．`T_star.label` の付け方の不具合（phase 2 の注意）は `verdict_revised.T_star_label` で読み方を書いた．

**判定**：**採用**．事前登録の成功条件 (1) G-T・G-R0・G-M の通過，(2) 有効なラウンド 3（2 以上），(3) H-A5S1・H-A5S2 と記述 (i)〜(iii) の出力，を全て満たす（S* の値は採否に使わない）．`verdict_revised` に，(a) `T_star.label` を使わない，(b) S < 45 は「P2P の k 台が 45 秒止まる障害に対して中央が先に戻る」比較として読む（B114 (a)），(c) 記述の全ての版を含めた頑健な境目 約 34 秒，を足した．値 `central_outage_sweep` を閉じ，A5 の 2 つの値は全て閉じた（A5 完了）．

**主張できる範囲**：主構成（`bm25_probe`・`owner_answer`・R3′）の P2P で k 台（1・3・6・10）を 45 秒止める障害に対し，中央 C1-RRF-CE（再起動 13.5〜13.7 秒・再起動後の割合 0.944）の停止 S が約 19 秒以上（主の数え方．問の標本と数え方の揺れを含めると約 34 秒以上）なら，窓の積分は全 8 条件で P2P が上．S が 5 秒以下なら，P2P が上なのは availability の k ≤ 3 だけ．Iteration 30 の「45 秒の仮定で全 8 条件 P2P が上」は，45 秒より短い約 19〜34 秒の停止まで保つ．
**主張できない範囲**：P2P の停止時間を 45 秒以外にした場合（実測無し．対称の比較は `note_symmetric` の注だけ），S > 45 の P2P の割合の実際の値，中央の再起動を実測の R 以外にした場合の実測，問の集合を替えた場合，正答率，V2 の選択の経路，p0007 E1 の構成（`fusion: none`）での境目（計算していない）．

**事前登録からの偏差**：無い（phase 2 の報告どおり．`verdict_revised` は phase 3 で足した解釈）．

**学び**
- **窓の積分の比較では，停止時間を伸ばして足されるのは窓の「終わり」の面積で，そこは障害の後の平常の割合になる**：中央の停止 S を伸ばすと窓 S ＋ R ＋ 30 の終わりが伸び，P2P の再開の後の区間が足される．したがって境目は止めた間の P2P の割合ではなく「S = 0 での不足 ÷ 平常の割合」で決まる．Iteration 30 の学び（45 秒の仮定は止めた後の P2P だけで決まる）と同じ構造が S < 45 にも及んでいた．この形の比較で「P2P の障害への強さ」を言うには，止めた間の割合そのもの（または両側の停止を揃えた比較）を見る必要がある．
- **見込みは「どの区間の割合が足されるか」を窓の定義から先に確かめて作る**：今回の外れ（S* が見込みの約半分）は全てこの点から来た．
- **決定的な系の境目は，ラウンドの範囲ではなく問の標本の幅で引用する**：availability k=6・10 のラウンドの幅は 1.6 秒だが，復元抽出の幅は 12〜15 秒あった．
- **container の結果は「止まったノードを外す仕組みが無い」ことの影響を受ける**：終わった時刻の版で container の S* が 28〜34 秒へ延び，availability（0〜19 秒）との差が開く．次のレバー B1（`health_check_exclusion`）で外す仕組みを入れれば，container の止めた間の割合が availability に近づく見込みで，この差の原因を切り分けられる．

## Iteration 33: 新しいメールを BM25 の索引へ加える費用の測定

**位置づけ**：レバー `d0009.A5_extend_measurements` の値 `bm25_index_add`（backlog B110 (4)・申し送り (a)〜(c)）．p0007 C（`results/p0007_c_freshness`・`p0007_c_freshness_quiet`）は `hybrid_probe`・`fusion: none`・`retrieval_only`・test の質問で，新しいメールが答えに使えるまでの時間を測った．BM25 を含む主構成の取得の部分（`bm25_probe` D = 24・`fusion: rrf`）では，P2P のノードも中央も索引に BM25 が加わるので，その追加の費用と，答えられるまでの時間への影響を実機で測る（運用ルール 13）．設計の判断は backlog B111．d0009 A5 に着手を書いた（運用ルール 9）．この節が事前登録である．**rc-executor は，本番の実機の実行（smoke を除く）より前に，実装とこの事前登録の節を同じ commit に入れて push する**（Iteration 32 の偏差 (iii) の再発防止）．

### 調査で分かったこと

- **p0007 C の結果（`results/p0007_c_freshness*/freshness.json`）**：届けたメールは test の正解のメールの 10%（種 12）の 289 通，届く間隔 0.5 秒．quiet（`--poll-timeout-s 2`．`verdict_revised` の根拠）で P2P（direct）の答えられるまでの p50 は 0.44 秒（比べた 213 通では 0.39 秒），ノードの CPU の埋め込みは p50 0.39 秒，索引への追加は p50 0.05 ms，`node_bm25_s` は `fusion: none` なので 0．中央は T0 の p50 0.04 秒（289 回の転送の追加の合計 0.03 秒．埋め込みの合計 6.3 秒で，当時の制御点に GPU があった見込み．Iteration 31 の学び），T60 47.2 秒，T600 557.7 秒，T∞ は全て打ち切り．つまり p0007 C の中央の T0 が速いのは，BM25 が無く追加が行列への書き込みだけだったからである．
- **今のコードの追加の挙動（コードの確認）**：
  - P2P：`node.py` の `/v1/admin/docs/add` は CPU で本文を埋め込み，`store.FaissShardStore.add` で faiss に足した後，`fusion: rrf` か `body_bm25_probe` なら `_build_bm25` で**その受信箱の BM25 を全文書から作り直す**（RRF 用の `content` の索引と，`bm25_probe` 用の本文だけの `keep_counts` の索引の 2 つ．所要は応答の `bm25_s`）．受信箱は平均約 490 通（73,772 / 150）．
  - 中央：`routing/central.py` の `CentralIndex.append` は `fusion: rrf` なら**全 73,772 通の BM25 を作り直す**（Iteration 30 で 12.2 秒，Iteration 31 で 11.2〜12.1 秒／回．制御点の CPU）．`freshness_run.measure_central` は転送ごとに `append` を呼び，T0 は 1 通ごとに 1 回の転送なので，間隔 0.5 秒で 289 通が届くと作り直し（約 12 秒）が積み上がり，最後のメールは約 289 × 12 ≈ 3,500 秒待つ（計算）．これは「1 通ごとに作り直す」測定の道具の作りが測る量を決めてしまう形（p0007 C の quiet の見直しと同じ種類の問題）なので，T0 では**転送の始まりの時点で届いていて未転送のメールをまとめて足す**（coalesce）形を主にする（下の単一レバー）．T60・T600 では作り直し（約 12 秒）が間隔より短いので，まとめ方を変えても結果は同じになる見込み．
  - P2P の公開情報：`bm25_probe` の IDF は各デバイスが公開した文書頻度（上位 64,000 語）・`n_docs`・`bm25_len_total` から質問者が組み立てる（`routing/summary.py` の `Bm25Stats`，Iteration 31 の `assemble_bm25_stats`）．新しいメールでこれらは変わるが，`freshness-run` は公開情報を作り直さない（routed は「参考」．オフラインの要約は届く前のメールも含めて作られている）．差分は届いたメールの語の集合だけで決まり，計算は語の分割だけで埋め込みを要らない．
- **`freshness-run` で足りないもの（コードの確認）**：(i) 質問は `load_test_questions` で test に固定（運用ルール 10 で A5 の判定は新しい質問で行う）．`live_common.load_split_questions` と join-run の `queries/<split>/` の読み方（Iteration 31）が既にあるので流用できる．(ii) 中央の転送ごとの BM25 の作り直しの秒数（`central.bm25_s`）を `flushes` に残していない（`add_s` に含まれるだけ）．(iii) T0 のまとめ足しが無い．
- **既存の文献（Iteration 31 で引いたもの．再確認はしていない）**：Elasticsearch は書き込んだ文書を既定で約 1 秒ごとの refresh で検索に見えるようにする（near real-time search．Elastic Docs "Near real-time search"．https://www.elastic.co/docs/manage-data/data-store/near-real-time-search ）．Lucene の索引は変えない segment の集まりで，新しい文書は新しい segment として足し，後で併合する（Apache Solr Reference Guide "Index Segments and Merging"．https://solr.apache.org/guide/solr/latest/configuration-guide/index-segments-merging.html ）．したがって今回の中央の値は「全体を作り直す」実装の値で，segment 方式の中央なら追加の費用は小さくなりうる（推測．今回は測らない）．
- **Web 検索**：tavily-search（`tvly search`）は今回の環境で実行の許可が得られず（auto mode の分類器が拒否），新しい文献は調べていない．上の文献は Iteration 31 の journal の再掲である．

### 仮説

BM25 を含む主構成でも，P2P の追加は 1 受信箱（平均約 490 通）の BM25 の作り直しで済むので，ノードの `node_bm25_s` の p50 は 0.05〜0.5 秒，P2P（direct）の答えられるまでの p50 は 0.5〜1.0 秒で，p0007 C の「1 秒未満」を保つ．中央は 1 回の追加ごとに全 73,772 通の BM25 を作り直す（約 12 秒）ので，T0（まとめ足し）の答えられるまでの p50 は 12〜25 秒（作り直しの 1〜2 回分）になり，p0007 C の 0.04 秒から 2 桁以上延びる．T60・T600 の p50 は p0007 C より約 12 秒長い（約 55〜60 秒・約 565〜575 秒）．したがって BM25 を含む構成では，P2P は中央の T0 より有意に速く，「新しさ」の軸の P2P の利点は p0007 C より大きくなる（推測）．

### 単一レバー

**新しいメールへの追従の測定（`atrium freshness-run`）の構成**を，p0007 C の「`routing: hybrid_probe`・`retrieval.fusion: none`・test の質問」から，**BM25 を含む主構成の取得の部分「`routing: bm25_probe`（D = 24・`bm25_weight` 2・`owner_score: fused_max`）・`retrieval.fusion: rrf`（ノードは RRF 用と probe 用の 2 つの BM25．中央は C1-RRF の全体の BM25）・H の質問（`question_split: holdout`）」**へ替える．ほかの測定の手順（10% の種 12・届く間隔 0.5 秒・`ask_delay_s` 1 秒・`--poll-timeout-s 2`・T ∈ {0, 60, 600, ∞}・`retrieval_only`）は p0007 C の quiet と同じにする．

- **届けるメール**：H の質問の正解のメール（重複なし）から `plan_arrivals` と同じ規則（10%・種 12・各メールの質問は ID の最小）で選ぶ．数は約 280 通の見込み（H は 2,862 問）．
- **T0 のまとめ足し（追加だけの引数 `--central-coalesce`．既定は off ＝今の挙動）**：転送を始める時点（予定の時刻を過ぎて前の転送が終わった時点）で，届いていて未転送のメールを全て 1 回の転送・埋め込み・`append` でまとめて足す．足すものが無い転送の予定は飛ばす．本番は全ての T で on にする（T ≥ 60 では作り直しが間隔より短いので，off と同じ結果になる見込み）．1 通ごとに作り直す場合（off）の T0 は実測せず，測った作り直しの秒数からの計算（i 番目のメールの待ち ≈ Σ 作り直し − 届いた時刻）を記述として出す．
- **`answer_mode: retrieval_only` の理由**：索引への追加の費用と「答えられる（正解のメールが上位 k 通に入る）」状態は回答の生成に依らない．Iteration 31 で索引に載った後に答えるまでは両側とも 15 秒以内で，時間の差は全て索引の側にあった．生成を含めると GPU の PC（wafl500〜509）を使い，測る量に関係の無い揺れが入る．正答率は判定しない（運用ルール 11 の対象外）．`bm25_probe` と `retrieval_only` の組み合わせは `results/p0007_a4_sel300` に前例がある．

### 固定する構成

EnronQA・`question_split: holdout`・`routing: bm25_probe`（D = 24・`bm25_weight` 2・`owner_score: fused_max`）・`retrieval.fusion: rrf`（`fusion_depth` 50）・`k_context` 5・`answer_mode: retrieval_only`・`query_embedding.enronqa: cached`・`http_pool: per_node`（主構成の実行と同じ値．`scripts/d0009/a6_config.py p` の P から `answer_mode` と `node_admin` だけを変える．違いは run_meta に残す）・質問者 1 台（wafl-ctrl5）・30 台の専門家（placement は `artifacts/enronqa/placement.json`）・`cluster.node_admin: true`（deploy の前に書き，後で `git checkout -- config.yaml` で戻す）．ノードの追加の埋め込みは `EMBED_DEVICE = cpu`（GPU の PC のノードも CPU）．中央の埋め込みは制御点の CPU（`ArcticEncoder`．制御点に GPU は無い．運用ルール 8）．BM25 の作り直しは両側とも CPU の処理で，GPU の有無に依らない．

**GPU の使用**：無い．ノードの追加の埋め込み・中央の埋め込み・BM25 は全て CPU で，`retrieval_only` なので Ollama も使わない（運用ルール 14 の GPU の処理は発生しない．gpu4 の GPU も使わない）．

### 手順（3 ラウンド）

deploy 1 回 → smoke（判定に使わない．`d0009_a5b_smoke`：`--intervals 0,5,inf --n-arrivals 20 --poll-timeout-s 2 --central-coalesce`．経路・G-C・G-B を確かめる）→ 本番 `results/d0009_a5b_r{1,2,3}/`（各ラウンドは `freshness-run --intervals 0,60,600,inf --arrival-gap-s 0.5 --poll-timeout-s 2 --central-coalesce` を 1 回．中の順は freshness-run の固定の順：P2P → 中央 T0 → T60 → T600 → T∞）→ `mise run stop`・`config.yaml` を戻す．ラウンドの間に deploy し直さない（`store.hide` が同じ ID の全ての行を外すので再実行できる．ノードのメモリに足した行が 1 ラウンドあたり約 280 通〔全体の 0.4%〕増え，BM25 の作り直しの対象に含まれることを併記する）．所要の見込み（推測）：1 ラウンド 約 20〜25 分（中央の索引の読み込みと BM25 の作成 約 15 秒・P2P 約 3 分・T0 約 4 分・T60 約 4 分・T600 約 11 分），smoke・deploy を含めて 約 1.5〜2 時間．

### ゲート（本番の前に固定）

- **G-T（互換）**：`mise run check`（pytest・ruff・mypy）が通る．`freshness-run` の既定（test・まとめ足しなし）の挙動を変えない（既存の freshness の試験が変更なしで通る）．新しい試験：(i) `question_split: holdout` の質問とクエリ埋め込みを読む，(ii) `--central-coalesce` で届いていて未転送のメールがまとめて 1 回で足され，足すもののない予定が飛ばされる，(iii) `flushes[]` に `bm25_s` が入る．
- **G-C（構成）**：各ラウンドの `run_meta.json` で `routing: bm25_probe`・`retrieval_fusion: rrf`・`question_split: holdout`，ノードの起動のログで全 30 台が `fusion=rrf, body_bm25_probe=True`．
- **G-P（外し方）**：`preparation.pre_arrival_hit_rate` = 0（届く前のメールに答えられない）．
- **G-B（BM25 の作り直しが起きた）**：P2P の全ての行で `node_bm25_s` > 0，中央の有限の T の全ての転送で `bm25_s` > 0，各 T の後に中央の `n_docs` が元の数に戻る（`truncate`）．
- **G-N（比べる数）**：`eligibility.n_compared` ≥ 100．
- **有効なラウンド**：G-C・G-P・G-B・G-N を全て満たすラウンド．有効なラウンドが 2 未満なら測定は成立しない．

### 判定の規則（`results/d0009_a5_bm25_add/verdict.json`．`verdict_original` は書き換えない．集計は `scripts/d0009/a5b_verdict.py`）

- **H-A5B1（主．P2P の追加の費用）**：全ての有効なラウンドで，P2P の `node_bm25_s` の p50 < 1.0 秒，かつ P2P（direct）の答えられるまでの p50 < 1.0 秒（p0007 C の閾値．比べたメールで）なら「BM25 を含めても P2P は 1 秒未満で追従する」．どちらかが 1 つの有効なラウンドでも満たさなければ「満たさない」．
- **H-A5B2（主．中央の追加の費用）**：全ての有効なラウンドで，中央の転送ごとの `bm25_s` の p50 ≥ 5 秒，かつ中央 T0 の答えられるまでの p50 ≥ 5 秒なら「BM25 の作り直しで中央の即時の追従（T0）が失われる」．全ての有効なラウンドで T0 の p50 < 1 秒なら「失われない」．それ以外は「決まらない」．
- **H-A5B3（主．比較）**：比べたメールで，P2P（direct）と中央 T0 の時間の対にした片側の符号検定（`dynamics.sign_test_less`）．全ての有効なラウンドで P2P が短い側に p < 0.05 なら「P2P が中央 T0 より速い」，全ての有効なラウンドで中央 T0 が短い側に p < 0.05 なら「中央 T0 が速い」，それ以外は「決まらない」．
- **記述（判定に使わない）**：(i) freshness-run が書く `judge_freshness`（T ≥ 60 との比較．p0007 C と同じ規則）．(ii) 時間の内訳（P2P：埋め込み・faiss への追加・BM25 の作り直し・HTTP の往復．中央：取り出し・CPU の埋め込み・`append` のうち BM25）を受信箱の文書の数・ホスト（機種）ごとに．(iii) T0 のまとめ足しの回数と 1 回あたりの通数．(iv) 1 通ごとに作り直す場合の T0 の待ちの計算（測った `bm25_s` から）と，中央が T0 を保てる届く速さの上限（≈ 1 / 作り直しの秒数）．(v) p0007 C の quiet の値との並び（質問集合と制御点の機器が違うので比べない）．(vi) routed の時間（公開情報を作り直さないので参考）．(vii) P2P の公開情報の差分の大きさ：届いたメールごとの本文の異なり語のうち公開の語彙に入る数と `n_docs`・`bm25_len_total` の増分（オフラインの数え上げ．時間は測らない）．
- **ノイズの目安**：p0007 C は 1 回ずつ．Iteration 31 の同じ系の 3 ラウンドの揺れは P2P 3.5%・中央 0.2%，中央の BM25 の作り直しは 11.2〜12.1 秒（範囲 8%）．閾値（1 秒・5 秒）は見込みの値（0.05〜0.5 秒・約 12 秒）から 2 倍以上離した．

### 成功条件（事前登録）

測定のイテレーションで，仮説の成否を採否に使わない．(1) G-T を通過し，(2) 有効なラウンドが 3 のうち 2 以上，(3) H-A5B1〜H-A5B3 の判定と記述 (i)〜(vii)（(vii) は数えられた範囲）が `results/d0009_a5_bm25_add/{verdict.json,bm25_add.json,analysis_report.md}` に出れば採用とし，値 `bm25_index_add` を閉じる．有効なラウンドが 2 未満なら「測定は成立しない」として棄却（原因を記録）．

### 主張できる範囲・できない範囲（予定）

- できる：主構成の取得（`bm25_probe`・RRF）で，ノードが 1 受信箱の BM25 を作り直す費用と，中央が全体の BM25 を作り直す費用（制御点の CPU），それぞれの答えられるまでの時間（H の正解のメールの 10%・間隔 0.5 秒）．
- できない：segment 方式・差分の追加の BM25 の中央，中央の埋め込みを GPU で行う場合（BM25 の部分は GPU に依らないが，T0 の総時間は変わる），生成・選択（V2）を含む答え，公開情報の配り直しの時間と，それをしないことの routed への影響，届く速さを変えた場合．

### 実装の要点（rc-executor へ）

- `src/atrium/freshness_run.py`（追加だけ．既定の挙動は変えない）：
  - 質問とクエリ埋め込みを `cfg.experiment.question_split` で読む（`load_split_questions(paths, split, None)`．クエリ埋め込みは join-run の `queries/<split>/` の読み方に合わせる．test なら今と同じ）．`run_meta.json` に `question_split` を足す．
  - `FreshnessParams.central_coalesce: bool = False` と CLI の `--central-coalesce`（`cli.py`）．`measure_central` で on のとき，転送の事象の処理の時点で「予定の転送の時刻 ≤ 今」かつ未転送のメールを全て 1 回で `flush_to_central` に渡し，空なら飛ばす．答えられた時刻は今と同じく転送の後の `central_hit` で取る．
  - `flush_to_central` の戻り値に `bm25_s`（`central.bm25_s`．`fusion: none` なら 0）を足す．
- 新しい集計 `scripts/d0009/a5b_verdict.py`（3 ラウンドの `freshness.json` を読み，ゲート・H-A5B1〜B3・記述を `results/d0009_a5_bm25_add/` に書く）と，記述 (vii) の数え上げ（制御点の data の受信箱から CPU で．`atrium.hybrid.tokenize` と公開の語彙）．閾値（1.0 秒・5 秒・0.05・n_compared 100）はスクリプトの定数にし，本番の前の commit に入れる．
- 試験：`tests/test_freshness_run.py` に G-T の (i)〜(iii) を足す（既存の試験は変えない）．
- 手順の記録：`docs/d0003_experiment_workflow.md` §7.1 に本番のコマンドを 1 行足す．
- 実機のコマンドの例：`bash scripts/tasks/live_run.sh freshness_run d0009_a5b_r1 --intervals 0,60,600,inf --arrival-gap-s 0.5 --poll-timeout-s 2 --central-coalesce`．

### フェーズ 2 実行記録（2026-11-09）

- **commit の順序**：実装と事前登録の節を c060d9f（`src/atrium/freshness_run.py`・`cli.py`・`tests/test_freshness_run.py`・`scripts/d0009/a5b_verdict.py`・docs・journal・backlog）に入れて push した後に，実機を流した（本番・smoke とも）．`mise run check`（pytest 1,043 件・ruff・mypy）は通過．
- **実装**（追加だけ．既定の挙動は変えない）：質問を `question_split` で読む（`load_freshness_questions`．クエリ埋め込みは `build_requester` が既に同じ分割で読むので変更なし），`FreshnessParams.central_coalesce`・`--central-coalesce`，`flushes[].bm25_s`，条件ごとに `n_docs_base`・`n_docs_after_truncate`（G-B の「元の数に戻る」の記録．事前登録に無い追加），`run_meta.json` に `question_split`・`central_coalesce`．試験 3 件（G-T (i)〜(iii)）．
- **config.yaml**：`scripts/d0009/a6_config.py p` の P から `answer_mode: retrieval_only` と `cluster.node_admin: true` に変えた．**`retrieval.ce_scores: table` は `retrieval_only` と両立しない**（config の検証が止める）ので，`ce_scores` を既定の `live` に戻した（事前登録に無い 1 キーの追加の変更．選択を通さないので結果に影響しない）．実験の後に `git checkout -- config.yaml` で戻した．
- **実機**：`sg docker -c "mise run deploy"`（19:16〜19:19．直接の `mise run deploy` は docker の権限で失敗）→ smoke `d0009_a5b_smoke`（20 通）→ 本番 `d0009_a5b_r1`（19:28〜19:53）・`r2`（〜20:17）・`r3`（〜20:41．各約 24 分）→ `mise run stop`．state の `experiment_deadline` は開始時刻 + 4 時間（config の `timeout_min` 1,200 は今回の見込み 約 2 時間より極端に長いので短くした）．GPU は使っていない（gpu4 も wafl500〜509 も）．
- **ゲート**（`results/d0009_a5_bm25_add/verdict.json`）：G-C（run_meta: `bm25_probe`・`rrf`・`holdout`，ノード 30 台とも 5 シャードが `fusion=rrf, body_bm25_probe=True`．`node_check.json`）・G-P（`pre_arrival_hit_rate` 0）・G-B（P2P 282 行全て `node_bm25_s` > 0，中央の有限の T の全転送で `bm25_s` > 0，各 T の後に `n_docs` 73,490 へ戻る）・G-N（比べた 232 通）を 3 ラウンドとも通過．有効なラウンド 3．smoke も構成・G-P・G-B を満たした（判定に使わない）．
- **主な数値**（3 ラウンド r1・r2・r3．届けたメール 282 通．`results/d0009_a5_bm25_add/{verdict.json,bm25_add.json,analysis_report.md}`）：ノード `node_bm25_s` の p50 0.090・0.089・0.093 秒（p95 0.66・0.62・0.63，最大 5.8），P2P（direct．比べた 232 通）の p50 0.467・0.474・0.470 秒，中央の転送ごとの `bm25_s` の p50 11.74・11.82・11.92 秒，中央 T0 の p50 31.31・31.42・31.30 秒（比べた 232 通．T0 の転送は 9 回で 1〜45 通ずつ），中央 T60 の p50 74.6・74.5・74.7 秒（全 282 通で），T600 は 615.3・615.2・615.2 秒．符号検定は P2P が T0 より短い側に 232/232 で p = 1.45e-70（3 ラウンドとも），T0 が短い側は p = 1．
- **判定**（`verdict_original`）：H-A5B1 は「BM25 を含めても P2P は 1 秒未満で追従する」，H-A5B2 は「BM25 の作り直しで中央の即時の追従（T0）が失われる」，H-A5B3 は「P2P が中央 T0 より速い」（全て 3 ラウンドで同じ側）．
- **記述**：(i) `judge_freshness` の holds は 3 ラウンドとも True（P2P p50 < 1 秒かつ T ∈ {60, 600, ∞} より有意に短い）．(ii) P2P の `node_bm25_s` の p50 は受信箱の文書の数の四分位で 0.037・0.074・0.131・0.393 秒（r1．範囲 41〜5,485 通），中央の内訳（p50．T0）は転送 0.071・埋め込み 8.4・BM25 11.7 秒．(iii) T0 のまとめ足しは 9 回（先頭 1 通，次が 23〜24 通，以降 35〜45 通）．(iv) 1 通ごとに作り直す場合の T0 の待ち（作り直し 11.7 秒だけの下限の計算）は先頭 11.7 秒・p50 約 1,591 秒・最後 約 3,170 秒，T0 を保てる届く速さの上限は約 0.085 通/秒（今回の 2 通/秒の約 1/24）．(v) p0007 C quiet の値（質問集合・fusion・機器が違うので並べるだけ）は P2P 0.439 秒・中央 T0 0.040 秒．(vi) routed の p50 は 0.65〜0.67 秒（56 通が打ち切り）．(vii) 届けるメール 282 通の `n_docs` の増分は要約の全体（73,772 通）の 0.38%，語数の増分は 0.40%，1 通あたりの異なる語は p50 96（最大 628）で，全て公開の語彙に入る（要約はこのメールを含んで作ってあるので自明）．時間は測っていない．
- **異常・偏差**：(a) 本番の 3 ラウンドで，ノード 192.168.13.107 の `/v1/retrieve` が 500（`store._search_rrf` の `IndexError: index 1919 is out of bounds for axis 0 with size 1919`．密ベクトルの行数と BM25 の行数の食い違い．add と並行する検索の競合の見込み〔推測〕）を r1・r2 の routed の質問で各 1 件起こした（質問者の `question ... failed`．r3 は 0）．routed は参考で判定に使わず，direct・p2p の results.jsonl は error 0．(b) 上の `ce_scores` の変更．(c) `n_docs_after_truncate` の追加．(d) 記述 (vii) は制御点で実行し，制御点の `.venv` を `uv sync --frozen` で作り，`scikit-learn` を `uv pip install` した（REMOTE_DIR の `.venv`．同期の除外対象）．(e) smoke で T = 5 の p50 は約 24 秒（T0 と同様にまとめ足しの上積み）．
- **未確認**：ノードの 500 の原因の確定（コードの確認のみで再現していない），segment 方式の中央，採否の判定は rc-evaluator．最終 commit・push は未実施．

### Iteration 33 実行済み：分析・考察（2026-11-09．research-cycle の phase 3．判定：採用．値 `bm25_index_add` を閉じる．H-A5B1「P2P は 1 秒未満で追従する」・H-A5B2「中央の T0 の即時の追従は失われる」・H-A5B3「P2P が中央 T0 より速い」は 3 ラウンドとも同じ側．`verdict_revised` は足さない．次はレバー `d0009.A5_extend_measurements` の値 `central_outage_sweep`）

**変更**：事前登録（commit c060d9f．実装・集計のスクリプト・閾値・journal の事前登録の節を実機の前に同じ commit で push）のとおり，`atrium freshness-run` を主構成の取得（`bm25_probe` D = 24・`fusion: rrf`）・H の質問・`retrieval_only`・中央は `--central-coalesce` にして，実機で 3 ラウンド流した．GPU は使っていない．phase 3 では結果の解釈と文書の更新だけを行い，`verdict.json`（`verdict_original`）・スクリプト・results は変えていない．

**結果**（`results/d0009_a5_bm25_add/{verdict.json,bm25_add.json,analysis_report.md,public_diff.json,node_check.json}`．各ラウンド 届けたメール 282 通，比べた 232 通）

| ラウンド | ノード `node_bm25_s` p50（p95） | P2P direct p50（p95） | 中央の転送ごとの `bm25_s` p50 | 中央 T0 p50（p95） | 中央 T60 p50（比べた 232 通．全 282 通では 74.5〜74.7） | 中央 T600 p50（比べた 232 通．全 282 通では 615.2〜615.3） | 符号検定（P2P が短い側） |
|---|---|---|---|---|---|---|---|
| r1 | 0.090（0.66） | 0.467（1.23） | 11.74 | 31.31（41.8） | 69.7 | 602.0 | 232/232，p = 1.45e-70 |
| r2 | 0.089（0.62） | 0.474（1.26） | 11.82 | 31.42（41.6） | 69.4 | 601.9 | 232/232，p = 1.45e-70 |
| r3 | 0.093（0.63） | 0.470（1.23） | 11.92 | 31.30（41.7） | 69.8 | 601.9 | 232/232，p = 1.45e-70 |

- ゲート：G-C・G-P・G-B・G-N を 3 ラウンドとも通過（有効なラウンド 3）．G-T（`mise run check`．pytest 1,043 件・ruff・mypy）も通過．
- 中央の 1 回の転送の内訳（r1 の p50）：T0（9 回．1 回あたり 1〜45 通，p50 40 通）は転送 0.07 秒・埋め込み 8.4 秒・BM25 11.7 秒．T60（4 回．p50 120 通）は埋め込み 25.5 秒・BM25 11.9 秒．T600（2 回．281 通）は埋め込み 58.6 秒．
- P2P の `node_bm25_s` は受信箱の文書の数で増える（r1 の四分位：41〜152 通で p50 0.037 秒，152〜294 通で 0.074 秒，294〜506 通で 0.131 秒，506〜5,485 通で 0.393 秒・最大 5.77 秒）．最大の 5.77 秒（direct 6.21 秒）は 192.168.13.100 の 1 通．
- routed（参考）：p50 0.65〜0.67 秒，56 通が打ち切り．ノード 192.168.13.107 の 500 が r1・r2 で各 1 件（下の X1）．

**ノイズか信号か**
- 3 ラウンドの揺れは，P2P direct の p50 で 0.467〜0.474 秒（幅 1.5%），中央の `bm25_s` で 11.74〜11.92 秒（幅 1.5%），中央 T0 で 31.30〜31.42 秒（幅 0.4%）．Iteration 31 の同じ系の揺れ（P2P 3.5%・中央 0.2%，BM25 の作り直しの幅 8%）と同じ程度か小さい．
- 判定の閾値からの距離は揺れより 2 桁大きい：P2P の 0.47 秒は 1 秒の閾値の半分未満，中央の `bm25_s` 11.7 秒と T0 31.3 秒は 5 秒の閾値の 2 倍以上．符号検定は 232 通の全てで P2P が短い．したがって 3 つの判定はノイズの範囲で入れ替わる距離に無い．
- ただし 3 ラウンドは同じ deploy・同じ届けるメール（種 12）なので，揺れは「同じ条件の再実行」の揺れで，届けるメールの選び方や届く速さの揺れは含まない．

**仮説との一致・不一致**
- 一致：ノードの `node_bm25_s` の p50 0.09 秒（見込み 0.05〜0.5 秒），P2P direct の p50 0.47 秒（見込み 0.5〜1.0 秒のやや下）．中央の作り直し 11.7〜11.9 秒（見込み約 12 秒）．P2P が T0 より速い．
- 不一致：中央 T0 の p50 31.3 秒は見込み 12〜25 秒を超え，T60 の p50（全 282 通 74.6 秒）も見込み 55〜60 秒を超えた．原因は，見込みが中央の埋め込みの時間を p0007 C（制御点に GPU があった見込みの 0.02 秒／通）で置いたことで，今回の制御点の CPU の埋め込みは約 4.7〜4.8 通/秒（T0 で 40 通に 8.4 秒，T60 で 120 通に 25.5 秒．Iteration 31 の 4.7 通/秒と一致）だった．T0 の 1 回の転送は約 20 秒（埋め込み 8.4 ＋ BM25 11.7）で，届いたメールは「進行中の転送の残り（平均で約半回）＋自分を含む次の転送 1 回」を待つので，p50 は約 30 秒になる（計算．実測 31.3 秒と整合）．
- H-A5B2 の判定は埋め込みの機器に依らない：BM25 の作り直しだけで 11.7 秒で閾値 5 秒を超える．中央の埋め込みを GPU にした場合の T0 は，1 回の転送が約 12 秒になり p50 は約 18 秒と見込む（計算．未測定）が，それでも 5 秒以上で「失われる」の側に残る．
- 想定外の挙動：ノード 192.168.13.107 の `/v1/retrieve` の 500（`store._search_rrf` の `IndexError`．密ベクトルと BM25 の行数の食い違い）．add と並行する検索の競合の見込み（推測．未再現）．routed の質問だけで起き，判定に使う direct・中央の行は error 0．言語崩れ・発散・OOM は該当しない（`retrieval_only`）．
- 集計の小さな欠け：`bm25_add.json` の `breakdown_ii_iii_vi.p2p_all.direct_s` が NaN（ホストごとの値と判定に使う `p2p_direct_compared` は出ている）．届いたメールのうち direct の時間の無い行を含めて集計した結果とみられる（未確認）．判定に使わない記述の欄で，採否に影響しない．

**判定**：**採用**．事前登録の成功条件 (1) G-T の通過，(2) 有効なラウンド 3（2 以上），(3) H-A5B1〜H-A5B3 の判定と記述 (i)〜(vii) の `results/d0009_a5_bm25_add/` への出力，を全て満たす（仮説の成否は使っていない）．事前登録の判定の規則の範囲で解釈を足す必要は無いので `verdict_revised` は null のままにした．値 `bm25_index_add` を閉じる．A5 の残りの値は `central_outage_sweep`．

**主張できる範囲**：主構成の取得（`bm25_probe` D = 24・RRF）で，H の正解のメールの 10%（282 通）を 2 通/秒で届けたとき，(1) P2P のノードは受信箱の BM25（2 つ）を作り直しても 1 通あたり p50 0.09 秒で，答えられるまでの p50 は 0.47 秒（p95 1.2 秒．最大の受信箱〔5,485 通〕では 6 秒）．(2) 全体の BM25 を作り直す中央は 1 回 11.7〜11.9 秒（制御点の CPU）で，まとめ足しでも T0 の p50 は 31 秒（埋め込みも制御点の CPU）．1 通ごとに作り直すなら中央が T0 を保てる届く速さは約 0.085 通/秒が上限（計算）．(3) 232 通の全てで P2P が中央 T0 より早く答えられる．
**主張できない範囲**：segment 方式・差分の追加の BM25 の中央（Lucene・Elasticsearch の慣行の形．全体の作り直しより小さくなりうる），中央の埋め込みを GPU で行う場合の T0 の実測，届く速さを変えた場合，公開情報の配り直しの時間と routed への影響，生成・選択を含む答え，add と検索が並行するときのノードの正しさ（X1）．

**事前登録からの偏差**：(a) `retrieval.ce_scores` を `table` から既定の `live` に戻した（`retrieval_only` と両立しないため．選択を通さないので結果に影響しない）．(b) `n_docs_base`・`n_docs_after_truncate` を足した（G-B の記録．追加だけ）．(c) 記述 (vii) のために制御点の `.venv` を作った．(d) docker の権限で `sg docker -c` を経由した．いずれも判定の規則・閾値を変えていない．事前登録の commit の順序（Iteration 32 の偏差 (iii)）は今回は守られた．

**学び**
- **全体を作り直す BM25 は，中央の「即時の追従」を構造的に失わせる**：作り直しの 11.7 秒は 73,772 通の全体に比例する固定の費用で，届く速さが 1 / 11.7 ≈ 0.085 通/秒を超えると，まとめ足ししか手が無い．P2P は受信箱（平均約 490 通）だけを作り直すので，同じ実装の作りでも 2 桁小さい．この差は「P2P の利点」ではなく「全体を作り直す中央の実装」との差なので，引用するときは segment 方式の中央（未測定）を併記する．
- **見込みの時間は，中央の埋め込みの機器を毎回の事前登録で明記した値から作る**：T0・T60 の見込みの外れは全て，p0007 C の頃の（GPU の）埋め込みの速さを置いたことによる．Iteration 31 の学び（制御点に GPU が無い）を見込みの計算に反映しきれていなかった．以後，中央の時間を見込むときは「埋め込み 約 4.7 通/秒（制御点の CPU）」を使う．
- **P2P の追加の費用は受信箱の大きさの裾で決まる**：p50 は 0.09 秒でも，最大の受信箱（5,485 通）では 5.8 秒かかる．受信箱の大きさの分布が偏る組織では，p50 だけでなく最大の受信箱の値を併記する．
- **add と検索を並行させると，ノードの索引の行の数が一時的に食い違いうる**（X1．推測）．今の `freshness-run` は routed の参考の行でしか検索を並行させないので判定に影響しなかったが，実際の運用（メールが届きながら質問を受ける）では起きうる．

## Iteration 32: 主構成で生成の委託に送る文書を含めた露出の全体の算出

**位置づけ**：レバー `d0009.A4_exposure_total` の値 `with_generation_delegation`（backlog B109 (3)・申し送り (a)〜(c)）．主構成（R3′ の経路．V2 はオフラインで経路に無い）で，デバイス間を渡る文書を「cross-encoder の採点のために質問者へ渡る文書」と「CPU の専門家が生成を委託する GPU の PC へ送る文書（placement の `delegate_of`）」の 2 つの受け手に分けて数え，全体の露出を出す．既存の実行の再集計だけで行うオフラインの評価（運用ルール 13）で，実機・GPU は使わない（ルール 14 の GPU の処理も無い）．構成を選ばない記述の測定なので，運用ルール 10 の新しい質問集合は判定の主に H を使い，test は 37.6% との照合だけに使う．d0009 A4 に着手を書いた（運用ルール 9）．この節が事前登録である．**rc-executor は，集計の結果を見る前に，集計のスクリプトとこの事前登録を commit する**．

### 調査で分かったこと

- **37.6% の数え方（コードと結果から確定）**：27,704 通 = 73,772 通の 37.6% は，`results/p0007_a6_test`（test．`error` の無い 2,939 問）の各問の 3 候補の `owner_answer.candidates[].context_doc_ids`（各 5 通）の和集合の重複なしの数である．`src/atrium/multi_requester_eval.py` の `candidate_doc_ids`・`exposure`（N = 1．質問者 wafl-ctrl5 は受信箱を持たない）で再計算した値が `results/d0009_a1_multi_requester/multi_requester.json` の `"wafl-ctrl5": 27704` に残っており，`docs/d0007_p2p_vs_central_report.md` の 27,704 通と一致する．分母は `run_meta.json` の `sources` の文書数の合計（73,772）．委託で GPU の PC へ送る文書は含まない（`docs/d0008_report_outline.md` の表 2 の注「委託による分を含めた全体は算出していない」）．
- **p0007 B の数え方（`src/atrium/exposure_eval.py`）**：「外に出た文書」＝持ち主のデバイスが本文をそのデバイス以外へ渡した文書で，受け手（`requester`・`delegate_gpu`）ごとの集合の和集合の重複なしの数（`distinct_docs`）を全メールで割る．受け手ごとの内訳（`distinct_docs_by_receiver`）も出す．p0007 B の P4-3（`delegate_gpu`）は 17.9%，P4-1（`snippet_return`）は 27.3%．今回も同じ「受け手ごとの集合 → 和集合」で数える．
- **委託で送る文書は，質問者へ渡る文書と同じ集合（コードの確認）**：`src/atrium/node.py` の `/v1/answer` は，検索した上位 5 通 `context` を `delegate(req, context)` で委託先の `/v1/generate` へ本文ごと送り（`docs_sent = len(context)`），同じ `context` の ID を `features.context_doc_ids` として返す．したがって委託した候補（`node_answers[].delegated_to` が null でない）の送った文書は，その候補の `context_doc_ids` と一致する．質問者へ渡る文書は全候補の `context_doc_ids` なので，**委託先へ送る文書の集合は質問者へ渡る文書の集合の部分集合**になり，重複なしの数（和集合）は増えない見込み（推論．集計で確かめる）．増えるのは（受け手のデバイス, 文書）の組の数と，非所有のデバイスが 2 台以上見る文書の数である．
- **placement（`results/d0009_a3_p1/placement.json`）**：30 台が各 5 受信箱．CPU の 20 台（192.168.13.100〜109・14.100〜109）が `delegate_of` で GPU の 10 台（192.168.15.100〜109）へ 2 台ずつ委託する．GPU の PC は自分の受信箱の候補を自分で生成する（`delegated_to` が null）．GPU の PC が受け取る文書は委託元の 2 台の 10 受信箱の文書だけで，自分の受信箱の文書は含まない．
- **既存の実行で足りるか（申し送り (b)．運用ルール 13）**：H の主構成の実行 `d0009_a3_p1`・`p2`・`p3`（各 2,862 問・`error` 0・全問に 3 候補の `context_doc_ids`），H2 の `d0009_m1_h2_base`（2,807 問・`error` 0），test の `p0007_a6_test`（4,596 行のうち `error` 1,657 行．`error` の無い 2,939 問），`d0009_a6_p_r1`〜`r4`（288 問）は全て `node_answers[].delegated_to` と `docs_exposed_by_source` を持つ．委託した候補の数は H で 5,725（1 問あたり 2.00），test で 5,878 で，新しい実機の実行は要らない．GPU の処理も無い（申し送り (c) は該当なし）．
- **`error` の行の扱い**：`error` の行は候補を保存しないので，委託の後に失敗した問の送った文書は数えられない（`p0007_a6_test` の 1,657 行．再試行の行）．H・H2 は `error` 0 なので影響しない．test の値はこの分の下限として記す．
- **外部の文献**：分散 RAG の秘匿の議論は，取り出した文書が「集める側（orchestrator）」と「生成の LLM の側」の 2 か所で外に出ることを区別している．C-FedRAG（Addison ほか，2024．arXiv:2412.13163．https://www.alphaxiv.org/abs/2412.13163 ）は，データ源の中間結果を集める orchestrator と LLM の推論の両方を機密計算の TEE に置いて守る．Federated RAG の体系的なレビュー（EMNLP 2025 Findings．https://aclanthology.org/2025.findings-emnlp.388.pdf ）も，問い合わせと取り出した文書の両方を漏えいの経路に挙げる．実務の解説（Limina "RAG Security and Privacy"．https://www.getlimina.ai/en/blog/rag-privacy-guide ）は，生成の段で取り出した断片が全て LLM の提供側へ送られることを「構造上の性質」としている．これらは数え方を示さないので，数え方は p0007 B と A1 の E_any・E_pair（Iteration 23）に従う（文献の主張の検証はしていない）．

### 仮説

主構成で生成の委託に送る文書は全て質問者へ渡る文書に含まれるので，非所有のデバイスのどれかに渡った文書の重複なしの割合（E_any_total）は質問者の分（H 0.3698・test 0.376）と**同じ値**になり，37.6% は「下限」ではなく重複なしの全体の露出に等しい．委託先が加わることで増えるのは（デバイス, 文書）の組の数（E_pair_total）で，1 問の 3 候補のうち平均 2 候補が委託されるので，GPU の PC 10 台へ渡る文書の和集合（E_deleg）は 0.22〜0.30，E_pair_total は 0.60〜0.70，1 台の GPU の PC が受け取る文書（E_max_gpu）は全メールの 0.02〜0.04（委託元の 10 受信箱の文書の 3〜6 割）と見込む（推測）．

### 単一レバー

**露出の数え方の受け手**を，「cross-encoder の採点のために質問者へ渡る文書だけ（37.6% の数え方）」から，**「質問者へ渡る文書 ＋ CPU の専門家が生成を委託する GPU の PC へ送る文書（`node_answers[].delegated_to` の候補の `context_doc_ids`）」**へ広げる．構成・実行・質問・分母（73,772 通）は変えない．

- **受け手の集合**：質問者 wafl-ctrl5 は D_req = 全候補の `context_doc_ids`（`candidate_doc_ids`）．GPU の PC g は D_g = `delegated_to == g` の候補の `context_doc_ids`．受け手が持つ受信箱の文書は数えない（`exposure` と同じ規則．委託では起こらない見込み）．
- **指標（分母 73,772）**：E_req = |D_req|，E_deleg = |∪_g D_g|，**E_any_total = |D_req ∪ ⋃_g D_g|（主）**，E_pair_total = |D_req| + Σ_g |D_g|，E_max_gpu = max_g |D_g|，受け手が 2 台以上の文書の数，受信箱ごとの露出の割合（その受信箱の文書のうち外に出た割合．分布の最小・中央値・最大と，持ち主の種類 CPU・GPU 別）．
- **集合**：主は H（`d0009_a3_p1`）．再実行の揺れとして `p2`・`p3` を同じに出す．Q = H ∪ H2（`d0009_a3_p1` ＋ `d0009_m1_h2_base` の和集合．Iteration 28 の B3ve と同じ）と test（`p0007_a6_test`．37.6% との照合）は記述．
- **記述として足す受け手**（判定に使わない）：(i) V2 の検証の LLM を 1 台の GPU の PC に委託する配備（各候補の上位 5 通がその PC へ．Iteration 28 の B3ve で E_any は不変・その PC が 40,557 通）を，Q の E_pair に足した値．(ii) 質問者が採点をしない構成（選択を `max_score` にするなど）では露出は委託の分だけになるので，E_deleg をその場合の全体として併記する．

### 固定する構成

既存の実行の構成のまま（EnronQA・`question_split: holdout`・`routing: bm25_probe` D = 24・`owner_answer`・`owner_m: 3`・`answer.aggregate: cross_encoder`・`answer.save_candidates: true`・`retrieval.fusion: rrf`・`llm.answer_prompt_format: fill_in`・llama3.1:8b・質問者 1 台・30 台の専門家・placement の `delegate_of`）．`config.yaml`・`src/` の既存の挙動・既存の results は変えない（新しい集計のスクリプトと新しい出力のディレクトリだけを足す）．

### ゲート（集計の前に固定）

- **G-37（37.6% の再現）**：`p0007_a6_test` の E_req の重複なしの数が 27,704 通に一致する．一致しなければ数え方が違うので，原因を記録して止める．
- **G-H（A1 との一致）**：`d0009_a3_p1` の E_req（H）を，Iteration 23 の H の値 0.3698 と並べる（実行が違うので一致は求めない．±0.005 を超える差は原因を記録する）．
- **G-D（委託の記録の整合）**：委託した全候補で (i) `delegated_to == delegate_of[node_id]`，(ii) `delegated_to` が null でないのは `node_id` が CPU の 20 台のときだけ，(iii) `docs_exposed_by_source` の値の合計 = 委託した候補の `context_doc_ids` の数の合計（1 問ごと）．不一致の割合が 0.001 を超えたら，その実行は記述だけにする．
- **G-S（部分集合の確かめ）**：1 問ごとに D_g ⊆ D_req を数える．成り立たない問があれば，その数と原因を記録する（判定には使わず，E_any_total はそのまま和集合で出す）．

### 判定の規則（`results/d0009_a4_exposure/verdict.json`．`verdict_original` は書き換えない）

- **H-A4a（主）**：H（`d0009_a3_p1`）で E_any_total − E_req ≤ 0.001（74 通以下）なら「委託は重複なしの露出を増やさない（37.6% の数え方は全体に等しい）」，> 0.001 なら「増やす（37.6% は下限）」と書く．p2・p3 で同じ側に出ることを併記する（違えば「決まらない」）．
- **H-A4b（記述）**：E_pair_total・E_deleg・E_max_gpu・受け手が 2 台以上の文書の数を H・p2・p3・Q・test で出し，見込み（E_deleg 0.22〜0.30・E_pair_total 0.60〜0.70・E_max_gpu 0.02〜0.04）と照合する（外れても採否に使わない）．
- **H-A4c（記述）**：p0007 B の H-B の閾値（全メールの 50%）に対し，E_any_total が 50% 未満を保つかを書く．E_pair_total は H-B の対象ではない（p0007 B の数え方は和集合）ことを併記する．

### 成功条件（事前登録）

測定のイテレーションで，仮説の成否を採否に使わない．(1) G-37・G-D を通過し，(2) H・p2・p3・Q・test の E_req・E_deleg・E_any_total・E_pair_total・E_max_gpu と受信箱ごとの分布が `results/d0009_a4_exposure/exposure_total.json` に出て，(3) H-A4a の判定と H-A4b・H-A4c の記述が `verdict.json` に出れば採用とし，値 `with_generation_delegation` を閉じる．G-37 不通過は「数え方を確定できない」として棄却（原因を記録）．

### 実装の要点（rc-executor へ）

- 新しいスクリプト `scripts/d0009/a4_exposure_total.py`（引数：実行のディレクトリの名前の一覧・出力先）．`results/<run>/results.jsonl` と `placement.json`・`run_meta.json`（分母の `sources`）を読み，`atrium.multi_requester_eval` の `candidate_doc_ids`・`inbox_of_doc_id`・`inboxes_by_host` と分母を求める既存の関数を使う（同じ規則を二重に書かない）．受け手ごとの集合は `owner_answer.candidates[i].source` と `node_answers[i].source`・`delegated_to` を source で対応させて作る（index の順序に頼らない）．
- 小さな単体テスト（`tests/test_a4_exposure_total.py`）：固定の 2 問の行で，委託した候補の文書だけが D_g に入る，D_req と D_g の和集合・組の数，受け手が持つ受信箱の文書を数えない，`error` の行を飛ばす．
- 出力 `results/d0009_a4_exposure/{exposure_total.json, verdict.json, analysis_report.md}`．文書 ID の一覧・本文は出力しない（数と割合だけ）．
- 所要：集計は gpu4 の CPU で数分（推測）．実機・GPU・`config.yaml` の変更は無い．

### フェーズ 2 実行記録（2026-11-09）

- 事前 commit d544da4（`scripts/d0009/a4_exposure_total.py`・`tests/test_a4_exposure_total.py`）の後に，既存の results の再集計だけで実行した（実機・GPU・config.yaml の変更なし）．`mise run check` は pytest 1040 件・ruff・mypy が通った．
- 生成物: `results/d0009_a4_exposure/{exposure_total.json,verdict.json,analysis_report.md}`．
- ゲート: G-37（test の E_req = 27,704 通）・G-H（差 0）・G-D（不一致率 0．H の委託した候補 5,725 件）・G-S（D_g ⊆ D_req を満たさない問 0）を全て通過．
- H-A4a: H・p2・p3 とも E_any_total − E_req = 0．委託先に渡る文書のうち質問者に渡らない文書は 0 通．判定は「委託は重複なしの露出を増やさない」．
- 数値（分母 73,772 通．H）: E_req = E_any_total 0.3698，E_deleg 0.2462，E_pair_total 0.6160，E_max_gpu 0.0309．test は E_any_total 0.3755・E_pair_total 0.6263（error 行 1 行の候補が無く下限）．H2 は 0.3694・0.6181．
- Q（H ∪ H2）は E_any_total 0.5498 で 50% 以上，E_deleg・E_pair_total・E_max_gpu は見込みの範囲外（H-A4c・H-A4b）．p2・p3 は p1 と全ての数値が同一（検索が決定的）．
- 未確認: 採否の判定は rc-evaluator が行う．最終 commit・push は未実施．

### Iteration 32 実行済み：分析・考察（2026-11-09．research-cycle の phase 3．判定：採用．値 `with_generation_delegation` を閉じ，d0009 A4 を完了にする．H-A4a は「委託は重複なしの露出を増やさない」．H-A4c は単一の質問集合なら 50% 未満，合算の Q は 50% 超（`verdict_revised` で解釈を足した）．次はレバー `d0009.A5_extend_measurements` の値 `bm25_index_add`）

**変更**：事前登録（commit d544da4．スクリプトとテストを集計の前に固定）のとおり，既存の主構成の実行の保存した文書 ID を，受け手（質問者 wafl-ctrl5・委託先の GPU の PC 10 台）ごとの集合に分けて再集計した．実機・GPU・`config.yaml` の変更は無い．phase 3 では `verdict.json` の `verdict_revised`（H-A4c の対象の解釈）だけを足し，スクリプトと `verdict_original` は変えていない．

**結果**（`results/d0009_a4_exposure/{exposure_total.json,verdict.json,analysis_report.md}`．分母 73,772 通）

| 集合 | 問 | E_req（通） | E_deleg（通） | E_any_total | E_pair_total（組） | E_max_gpu（通） |
|---|---|---|---|---|---|---|
| H（`d0009_a3_p1`．p2・p3 も同値） | 2,862 | 0.3698（27,282） | 0.2462（18,163） | 0.3698 | 0.6160（45,445） | 0.0309（2,277） |
| H2（`d0009_m1_h2_base`） | 2,807 | 0.3694（27,253） | 0.2486（18,343） | 0.3694 | 0.6181（45,596） | 0.0295（2,176） |
| test（`p0007_a6_test`．error 1 行で下限） | 2,939 | 0.3755（27,704） | 0.2508（18,500） | 0.3755 | 0.6263（46,204） | 0.0309（2,281） |
| Q（H ∪ H2．記述） | 5,669 | 0.5498（40,557） | 0.3714（27,397） | 0.5498 | 0.9211（67,954） | 0.0486（3,585） |

- ゲート：G-37（test の E_req = 27,704 通）・G-H（差 0）・G-D（全集合で不一致率 0．H の委託した候補 5,725 件）・G-S（D_g ⊆ D_req を満たさない問 0．全集合）を通過．
- H-A4a：H・p2・p3 とも E_any_total − E_req = 0 通（委託先へ送った文書のうち質問者へ渡らない文書は 0 通）．
- GPU の PC ごとの受け取り（H）：1,439〜2,277 通（全メールの 2.0〜3.1%）．受け手が 2 台以上の文書は E_deleg と同数（委託した文書は全て質問者にも渡るため）．
- 受信箱ごとの露出（H．その受信箱の文書のうち外に出た割合）：150 受信箱の中央値 0.494，CPU の持ち主 100 受信箱は中央値 0.536（0〜1.0），GPU の持ち主 50 受信箱は中央値 0.466（0.306〜0.649）．
- 記述 (i)：V2 の検証の LLM を 1 台の GPU の PC に委託する配備を足すと，その PC へ 26,271〜26,484 通（H）が渡り，E_pair_total は 0.972〜0.975（H）・1.451〜1.455（Q）．E_any_total は変わらない．記述 (ii)：質問者が採点しない構成の全体は E_deleg（H 0.2462）．

**ノイズか信号か**
- H の p2・p3 は p1 と全ての数値が同一で，検索と候補の文書が決定的なので再実行の揺れの情報を持たない（Iteration 22 の候補の文書の一致と整合）．揺れの目安は質問集合の違いで，同じ規模の H・H2・test の E_any_total は 0.3694〜0.3755（幅 0.006）．
- H-A4a の差 0 は統計の判定ではなく構造の帰結である：`node.py` は委託先へ送る `context` と同じ ID を `context_doc_ids` として返すので，D_g ⊆ D_req が全問で成り立つ（G-S で全集合 0 問）．したがって主構成のこのコードである限り，どの質問集合でも差は 0 になる．
- E_deleg / E_req は H 0.666・H2 0.673・test 0.668 で，3 候補のうち CPU の持ち主の受信箱（150 のうち 100 = 2/3）の候補が委託される割合とほぼ一致する．E_pair_total / E_req ≈ 1.67 も同じ理由．

**仮説との一致・不一致**
- 一致：(i) E_any_total = E_req（37.6% の数え方は委託を含めた重複なしの全体に等しい）．(ii) H の E_deleg 0.246（見込み 0.22〜0.30），E_pair_total 0.616（0.60〜0.70），E_max_gpu 0.031（0.02〜0.04）は全て見込みの範囲内．H2・test も範囲内．
- 不一致：Q は E_deleg 0.371・E_pair_total 0.921・E_max_gpu 0.049 で見込みの範囲外．見込みは単一の質問集合の規模を前提にしており，問の数が約 2 倍の Q を同じ範囲と照合したことが原因で，数え方の誤りではない．「委託元の 10 受信箱の文書の 3〜6 割」の見込みは，委託元ごとの分母を出していないので未照合．
- 想定外の挙動：CPU の持ち主の受信箱に露出 0（質問が 1 問も届かない受信箱の見込み）と 1.0（小さい受信箱の全文書）がある．言語崩れ・発散・OOM は無し（オフラインの集計）．

**H-A4c の対象の解釈（`verdict_revised`．`verdict_original` の per_group の判定は残した）**：事前登録は対象の集合を書いていない．p0007 B の H-B は test の 1 つの質問集合（2,940 問）の重複なしの数で判定したので，H-A4c は同じ規模の単一の質問集合（H・H2・test）に当てはめるのが H-B と同じ物差しである．この解釈では 3 集合とも 50% 未満（0.369〜0.376）．Q は別の問の合算で問の数が約 2 倍（H 27,282 通 ＋ H2 27,253 通，重なり 13,978 通，和集合 40,557 通）なので H-B の判定には使わず，「重複なしの露出は問の数とともに増え，約 5,700 問では 55% になる」という記述にする．したがって「50% 未満」は問の数（約 2,900 問）と組で引用する必要がある．この解釈は採否に影響しない（H-A4c は記述）．

**判定**：**採用**．事前登録の成功条件 (1) G-37・G-D の通過，(2) 全集合の指標と受信箱ごとの分布の出力，(3) H-A4a の判定と H-A4b・H-A4c の記述の出力，を全て満たす（仮説の成否は使っていない）．実装の `adopt` は全集合の G-D の通過を要件にしており事前登録より厳しいが，全集合が通過したので結果は同じ．値 `with_generation_delegation` を閉じ，d0009 A4 を完了にする（A4 の値はこれだけ）．

**主張できる範囲**：主構成（`bm25_probe` D = 24・`owner_answer` m 3・R3′ の経路・placement の `delegate_of`）で約 2,900 問の質問集合を流したとき，(1) 持ち主の外に出る文書の重複なしの割合は 37〜38%（H 36.98%・test 37.55%）で，生成の委託先へ送る文書を含めても増えない（委託先へ送る文書は全て質問者にも渡る）．(2) 受け手を区別した（PC, 文書）の組は全メールの 0.62 倍で，そのうち委託の分が 0.25．GPU の PC 1 台が受け取るのは全メールの 2.0〜3.1%．(3) 質問者が採点しない構成なら全体は委託の分（約 25%）になる．
**主張できない範囲**：問の数が違う場合の露出（Q で 55%．問の数との関係の形は測っていない），質問者が複数のときの委託の分（A1 の 0.370 → 0.473 は質問者の分だけ），F-7（m = 4）・V2 を実機の経路に載せた構成，`error` の行で失われた候補の分（test の 1 行），質問の語の露出（文書の露出に数えていない）．

**事前登録からの偏差・追加**：(i) H-A4c の対象の解釈を `verdict_revised` として足した．(ii) 実装の `adopt` が事前登録より厳しい（上記．影響なし）．(iii) 事前登録は「スクリプトとこの事前登録を集計の前に commit する」としたが，d544da4（18:55:19）に入ったのはスクリプトとテストだけで，journal の事前登録の節は未 commit のまま集計（出力 18:55〜18:57）を行った．ゲートの値（27,704 通・±0.005・0.001）と H-A4a の閾値（0.001）・見込みの範囲はスクリプトに書かれて d544da4 で固定されているので，判定の規則は集計の前に固定されていたとみなす．事前登録の文章は今回の最終 commit で入る．

**学び**
- **露出の受け手を足す前に，送る文書の集合どうしの包含をコードで確かめると，和集合の指標は計算の前に決まる**：主構成では委託の `context` と質問者へ返す `context_doc_ids` が同じ変数なので，委託は重複なしの露出を増やさず，（PC, 文書）の組だけを増やす．以後，「下限」と書いた露出の値は，残りの受け手の集合が既に数えた集合の部分集合かを先に確かめる．
- **重複なしの露出は質問の数の関数で，構成だけの性質ではない**：同じ構成でも約 2,900 問で 37%，約 5,700 問で 55%．p0007 B の H-B「50% 未満」（2,940 問）と d0009 の露出の値は，問の数と組で引用する．問の数を変えた曲線（飽和の形）は未測定．
- **A1（Iteration 23）の組織全体の（PC, 文書）の組 0.370 → 0.473 は質問者の分だけで，委託の分（約 0.25）を含まない**：委託の分は問ごとに決まり質問者の数に依らないので，含めると質問者 1 台で 0.616，3 台では約 0.72 になる見込み（推測．未集計）．
- **決定的な検索の再実行は露出の揺れの情報を持たない**：p2・p3 は p1 と同値．露出の揺れを見るなら質問集合を変える（H・H2・test で幅 0.006）．

## Iteration 31: 主構成で PC を途中で加えたときの P2P と中央集約の答えられるまでの時間と転送量の測り直し

**位置づけ**：レバー `d0009.A6_remeasure_main` の値 `join`（d0009 A6 の最後の値．backlog B106 (3)・申し送り (a)〜(e)）．p0007 E2（`results/p0007_e2_join`）は `hybrid_probe`・`retrieval_only`・`fusion: none`・test の質問で，「正解のメールが上位 5 通に入った最初の質問が終わった時刻」を答えられるまでの時間とした．これを P2P の主構成（`bm25_probe` D = 24・`owner_answer`・m 3・`fusion: rrf`・R3′ の選択の経路あり）と中央 C1-RRF-CE（RRF の索引・cross-encoder の再ランク・生成あり）と H の質問で測り直す．設計の判断は backlog B107．d0009 A6 に着手を書いた（運用ルール 9）．この節が事前登録である．**rc-executor が，本番の実機の実行（smoke を除く）より前に，実装とこの事前登録を commit・push する**．

### 調査で分かったこと

- **`atrium join-run` は今のままでは主構成を扱えない（コードの確認．`src/atrium/join_run.py`）**：(i) ルーターは `SummaryProbeRouter("hybrid", ...)` に固定で，`bm25_probe` の `Bm25ProbeRouter` は要約の成果物に `Bm25Stats`（公開した文書頻度の合計・文書の数・長さの平均）を要する（`routing/summary.py`）が，`assemble_artifact`（`device_summary.py`）はそれを作らない．(ii) 公開した文書頻度の合計（`published_df`）と文書の数はデバイスの公開情報（`DeviceSummary.dfs`・`n_docs`）から組み立てられるが，長さの平均に要る「本文の `tokenize` の語数（フィルタ前．最小 1）の合計」は公開情報に無い（`total_terms` は CORI 用のフィルタ後の語数）．`build-summary` は `frontier_methods.bm25_index` でこれを全メールから求めている．(iii) 質問は `load_test_questions`（test 固定），クエリ埋め込みは test の `queries/` 固定で，H（`queries/holdout/`）を読めない．(iv) 「答えられた」は `is_hit`（`top_doc_ids`）で，`owner_answer` の行には無い（Iteration 30 と同じ問題．`live_common.is_owner_answered` は既にある）．(v) Requester を直接組み立てており，`TableCandidateScorer`（R3′ の表）を渡していない．(vi) 中央は索引の検索（上位 5 通）だけで，C1-RRF-CE の上位 50 通の cross-encoder の再ランクと生成を含まない．(vii) 中央の `central.append` はイベントループの上で同期に呼ばれ，`fusion: rrf` では BM25 の作り直し（Iteration 30 で 73,772 通に 12.2 秒）の間，他のデバイスの取り出しと質問が止まる．(viii) 通知の遅れの感度（`delays`）は約 600 問の流れを 3 回順に流すので，生成を含む主構成では 1 回あたり数時間かかる．以上から，追加だけの実装が要る（下の「実装の要点」）．
- **P2P の公開情報は主構成でもほぼ同じ**：`bm25_probe` の 1 段目は `hybrid_probe` と同じ要約で，追加の公開は文書の数と語数の合計の 2 個の整数だけ（`published_df` は既存の公開語の文書頻度の合計）．p0007 E2 の P2P の時間の 99.6% はデバイスの CPU での本文の埋め込みで，主構成でも変わらない見込み（推測）．ノードの BM25 の索引（RRF 用と本文の probe 用）はノードの起動時に作られ，p0007 E2 と同じく「ノードは起動したまま availability で外す」ので測定の窓に入らない．その時間は記述としてノードのログ（`store.py` の `bm25 build %.2f s`）から加わるホストの分を拾う．
- **中央の cross-encoder の表（申し送り (c)）**：`ce_table/holdout.jsonl` は H の全 2,862 問 × 全 150 受信箱の索引の上位 50 通（143,100 組）を持つ（gpu4 の `artifacts/enronqa/ce_table/` で数えた）．加わった後の中央の索引は同じ 150 受信箱になるが，加わる受信箱のメールは制御点の CPU で埋め込み直す（fp32．コーパスの埋め込みと丸めが違う）ので，上位 50 通の境の近くで表に無い文書が入りうる．そこで，gpu4 で同じ手順（最初の 135 受信箱の索引に CPU で埋め込んだ 15 受信箱を足す）を再現し，上位 100 通を表に作り足す（下の「表の作り足し」）．
- **R3′ の表（`ce_table/holdout_owner.jsonl`）**：Iteration 30 で 288 問 × 全 150 受信箱の上位 5 通（216,000 組）にした．加わる 15 受信箱の H の問は各 20 問あり，288 問に入っているのは各先頭 2 問（30 問）だけ．
- **生成の委託**：加わる 3 台のうち `192.168.15.106` は GPU の PC で，CPU の `192.168.14.102`・`14.103` の生成の委託先（placement の `delegate_of`）．参加の前（離脱中）は 15.106 の `/v1/generate` も 503 になるので，参加の前の確かめでは 14.102・14.103 の 10 受信箱を選んだ問も失敗する．t0 で 15.106 を有効にした後は影響しない．
- **p0007 E2 の値（構成・質問が違うので比べない）**：P2P の答えられるまでの時間 p50 1,282.7 秒（ホスト別に 13.103 が 1,500 秒，13.105 が 1,283 秒，15.106 が 314 秒．`device` は 3 台とも cpu），中央 p50 80.9 秒（同じく 131.8・80.9・36.0 秒．CPU の埋め込み 35.8〜50.9 秒，`add_s` 0.0〜0.03 秒），転送量 P2P 8,256,336 B 対 中央 15,629,811 B，`tries` は 1〜2，候補の一致 0.977．E2 は不成立（P2P が 15.9 倍遅い．転送量は P2P が小さい）．
- **索引への追加が検索に見えるまでの時間の慣行**：Elasticsearch は書き込んだ文書を既定で約 1 秒ごとの refresh で検索に見えるようにし，これを near real-time search と呼ぶ（Elastic Docs "Near real-time search"．https://www.elastic.co/docs/manage-data/data-store/near-real-time-search ）．Lucene の索引は書き込み後に変えない segment の集まりで，新しい文書は新しい segment として足され，後で併合される（Apache Solr Reference Guide "Index Segments and Merging"．https://solr.apache.org/guide/solr/latest/configuration-guide/index-segments-merging.html ）．今回の中央の BM25 は追加のたびに全体を作り直す実装で，segment 方式の実装なら追加の費用はこれより小さくなりうる（推測．測らない）．中央の時間を引用するときは「全体の作り直し」の実装の値であることを併記する（Iteration 30 の学びと同じ）．
- **時刻の基準（申し送り (b)．Iteration 30 の学び）**：答えられるまでの時間は，参加の時刻 t0 から「答えられた最初の質問が**終わった**時刻」で数える（p0007 E2 の `first_answer_p2p` と同じ．問を聞いた時刻ではない）．締め切りは置かない（打ち切りは下の試行の数だけ）．

### 仮説

主構成でも P2P の答えられるまでの時間はデバイスの CPU での公開情報の作成（本文の埋め込み）で決まり，p50 は約 1,300 秒（p0007 E2 と同じ程度）．中央は CPU の埋め込みに加えて BM25 の作り直し（約 12 秒 × 追加の回数．直列）と cross-encoder・生成の時間が足され，p50 は p0007 E2 の 80.9 秒より長い 100〜150 秒になる（推測）．したがって E2（P2P が速いか，1.25 倍以内で転送量が小さい）は主構成でも不成立．転送量は P2P が小さい（約 8.3 MB 対 約 15.6 MB）．

### 単一レバー

**参加の測定の構成**を，p0007 E2 の「`hybrid_probe`・`retrieval_only`・`fusion: none`・test の質問・答えられた＝正解が上位 5 通・中央は索引の上位 5 通」から，**P2P は主構成（`bm25_probe`・`owner_answer`・R3′ の選択の経路），中央は C1-RRF-CE（RRF の上位 50 通 → cross-encoder の表 → 上位 5 通 → 生成），質問は H** へ替える．加わるホスト（種 12 の 3 台：192.168.13.103・13.105・15.106．15 受信箱），「ノードは起動したまま availability で外し t0 で有効にする」，参加の通知の遅れ L_join = 0，判定の式（p0007 E2 の `judge_join`）は同じにする．

- **質問（試行の列）**：加わる各受信箱の H の問を，ファイルの順（`question_limit` と同じ読み方）で先頭から最大 5 問（`--max-tries-per-inbox 5`）．先頭 2 問は Iteration 29・30 の 288 問と同じ．15 受信箱 × 5 = 75 問．P2P と中央で同じ列を使う．
- **「答えられた」（P2P．主）**：試行の 1 問が `error` なしで終わり，`owner_answer.candidates[chosen_index].context_doc_ids` に正解のメールがある（`is_owner_answered`．Iteration 30 と同じ．正誤の採点はしない）．
- **「答えられた」（中央．主）**：試行の 1 問が，加わった後の中央の索引（RRF）の上位 50 通を cross-encoder の表で並べ替えた上位 5 通に正解のメールを含み，生成が `error` なしで返る（`is_hit`）．生成は P2P の deploy のまま GPU の PC の `/v1/generate` へ送る（`experiment.central_generation: gpu_nodes` の経路．Iteration 29 の S と同じ．中央の測定は P2P の測定の後に流すので，P2P の生成と時間が重ならない）．C1-RRF-CE の本来の生成（wafl509 の 1 枚）と同じ機種（RTX 3060）・同じモデルで，1 問ずつの待ち時間は同じとみなす（仮定として明記）．
- **答えられるまでの時間**：受信箱ごとに，t0 から「答えられた」最初の試行が終わった時刻まで．5 問の全てで答えられなければ打ち切り（∞．`durations_or_censored`）．
- **cross-encoder の計算**：両側とも表を引く（制御点に GPU が無い．運用ルール 8）．計算の費用は Iteration 29 の gpu4 の測定（`results/d0009_a6_load/table/cost.json`：1 問あたり P 0.20 秒・C 0.67 秒の中央値）を記述として足した見積もりも併記する．
- **中央の埋め込み（申し送り (d)）**：p0007 E2 と同じく制御点の CPU（`ArcticEncoder`．運用ルール 8 は CPU の処理を禁じない）．GPU の PC で埋め込む場合は測らず，主張できない範囲に書く．
- **機種（申し送り (e)）**：結果はホスト（13.103・13.105 は CPU の PC，15.106 は GPU の PC だが公開情報の作成は CPU）ごとに分けて出す．
- **V2 は経路に無い**（運用ルール 11）．live の選択は R3′．

### 固定する構成

EnronQA・`question_split: holdout`・`routing: bm25_probe`（D = 24・`bm25_weight` 2・`owner_score: fused_max`）・`owner_answer`・`owner_m: 3`・`answer.aggregate: cross_encoder`・`retrieval.ce_scores: table`・`answer.save_candidates: true`・`retrieval.fusion: rrf`・`llm.answer_prompt_format: fill_in`・llama3.1:8b（wafl500〜509）・温度 0・種 12・質問者 1 台（wafl-ctrl5）・30 台の専門家・`cluster.node_admin: true`（join-run に必要．deploy の前に書き，後で `git checkout -- config.yaml` で戻す）．config は `scripts/d0009/a6_config.py p` の P と同じにし，違いは `node_admin` だけにする（`question_limit` は join-run が使わないので P のままでよい）．join-run の引数は `--n-devices 3 --delays "" --max-tries-per-inbox 5 --central-mode c1_rrf_ce`（新しい引数の名前は実装で決めてよいが，意味は変えない）．

### 実行の順序（事前に固定）

- deploy 1 回 → smoke（判定に使わない．`d0009_a6_join_smoke`：`--n-devices 1 --summary-max-docs 200 --max-tries-per-inbox 2`．経路・表・`table_miss` = 0・30 台の再開を確かめる．`--summary-max-docs` を付けると要約がオフラインと等価でないので，smoke では G-A を判定しない）→ 本番 3 ラウンド `results/d0009_a6_join_r{1,2,3}/`（各ラウンドは join-run を 1 回．中の順序は join-run の固定の順：最初のメンバーの公開情報の収集 → 参加の前の確かめ → P2P の参加 → 中央の参加）．
- 各ラウンドの前後に `nvidia-smi`・`ollama ps` と他の研究者のプロセスを記録し（B67 と同じ），各ラウンドの後に 30 台の `/v1/profile` が 200 で availability が up であることを確かめる（G-R）．GPU の空きは各ラウンドの前に最大 2 時間待ち，空かなければ流して記録する．
- 所要の見込み（推測）：1 ラウンド 約 55〜60 分（最初の 27 台の公開情報 約 25 分・P2P 約 25 分・中央 約 3 分・参加の前の確かめ 数分），3 ラウンドと smoke・deploy で 約 3.5 時間．表の作り足し（gpu4）は 約 15〜20 分．

### 表の作り足し（gpu4．運用ルール 14．実機の前に．既存の表は書き換えない）

- **R3′ の表**：75 問のうち 288 問に無い 45 問（各受信箱の 3〜5 問目）について，全 150 受信箱の上位 5 通（ノードの `/v1/answer` と同じ取り方．`fusion: rrf`・`k_context` 5）を `CrossEncoderReranker.scores` で採点し（最大 45 × 750 = 33,750 組），`holdout_owner.jsonl` の全組と合わせた上位集合を新しいファイル `ce_table/holdout_owner_join.jsonl` に書く（`scripts/d0009/a6f_owner_table_all.py` の関数を質問の一覧で呼べるようにして使う）．
- **中央の表**：最初の 135 受信箱の `CentralIndex.from_corpus` に，加わる 15 受信箱のメールを CPU の `ArcticEncoder` で埋め込んで `append` した索引を gpu4 の CPU で作り，75 問の上位 100 通のうち `holdout.jsonl` に無い組を採点して，`holdout.jsonl` の全組と合わせた上位集合を `ce_table/holdout_join.jsonl` に書く．
- 両方を gpu4 と制御点の data ディレクトリに置き，sha256 の一致を記録する．join-run は新しい引数でこの 2 つのファイルを読む（既定は従来の表）．

### 判定の規則（`results/d0009_a6_join/verdict.json`．`verdict_original` は書き換えない）

- **H-A6J1（主．E2 の判定）**：各ラウンドで p0007 E2 と同じ `judge_join`（P2P の受信箱ごとの答えられるまでの時間の中央値が中央より短い，または中央の 1.25 倍以内で P2P の転送量が小さい）を出す．有効なラウンドの全てで成り立てば「E2 成立」，全てで成り立たなければ「E2 不成立」，それ以外は「決まらない」．
- **H-A6J2（併記．時間の比）**：ラウンドごとの p50 の比 R = P2P / 中央と，その範囲．
- **H-A6J3（記述）**：時間の内訳（P2P：有効化・公開情報の作成〔語・埋め込み・k-means〕・メンバー表への掲載・最初の答えまで．中央：取り出し・CPU の埋め込み・索引への追加〔うち BM25 の作り直し〕・検索と表の再ランク・生成），ホストごと（機種ごと）の値，転送量（P2P の公開情報の応答の大きさと公開する大きさ，中央の取り出しの大きさと露出したメールの数），試行の数の分布と 1 問目で答えられた割合，打ち切りの受信箱の数，cross-encoder の計算の見積もりを足した時間，ノードの BM25 の索引の作成の時間（ログから）．p0007 E2 の値は並べるが比べない．
- 受信箱は 15 だが，時間はほぼデバイス（3 台）の単位で決まるので，独立な単位は 3 であることを併記する．

### ゲート（満たさなければ判定の前に止まり，原因を記録する）

- **G-T（互換）**：`mise run check` が通る．join-run の既定（`hybrid_probe`・test・`retrieval_only`・`delays` あり）の挙動を変えない（既存の `tests/test_join_run.py`・`tests/test_device_summary.py` が変更なしで通る）．新しく，公開情報から組み立てた `Bm25Stats` が `build-summary` と同じ式になること（同じ入力の小さな例で `published_df`・`n_docs`・`avg_doc_len` が一致），`bm25_probe` のときのルーターの組み立て，主構成の「答えられた」の判定，`--delays ""` の試験を足す．
- **G-TB（表）**：オフラインで，R3′ の表について Iteration 30 と同じ確かめ（既存の組が全て新しい表にあり |差| ≤ 1e−6，P の 864 候補の `context_doc_ids` がオフラインの検索と一致），中央の表について再現した索引の 75 問の上位 50 通が全て新しい表にあること．本番で「表に無い組」による失敗が P2P・中央とも 0（1 件でもあれば止めて表を直す）．
- **G-A（公開情報の組み立て）**：各ラウンドの最後（全 30 台が載った後）に，質問者が組み立てた `Bm25Stats` の `n_docs` が `summary/bm25_stats.npz` と一致し，`avg_doc_len` の相対差 ≤ 1e−6，`published_df` が語ごとに一致する（語の並びの違いは語で対応づける）．加えて，最終のルーターの候補と `summary/` のオフラインの `Bm25ProbeRouter` の候補（288 問）の一致の割合 ≥ 0.90（p0007 E2 は 0.977．CPU と GPU の埋め込みの丸めの分は許す）．
- **G-J（計画）**：加わるホストが 192.168.13.103・13.105・15.106，受信箱が p0007 E2 と同じ 15 個．
- **G-R（再開）**：各ラウンドの後に 30 台の node が全て有効．
- 有効なラウンドは，G-A・G-J・G-R を満たし，表に無い組が 0 で，join-run が失敗せずに終わったもの．

### 成功条件（このイテレーションの採用）

(1) G-T・G-TB を通過し，(2) 有効なラウンドが 2 以上あり，(3) H-A6J1 を上の規則で判定し，H-A6J2・H-A6J3 の値を `verdict.json` と `join_summary.json` に書く．仮説の成否は採用の条件にしない（測定のイテレーション）．採用なら値 `join` を閉じ，d0009 A6 を完了にする．

### 期待効果（見込み．検証対象ではない）

P2P p50 約 1,300 秒（13.103 約 1,500 秒・13.105 約 1,290 秒・15.106 約 320 秒）．中央 p50 100〜150 秒（3 台の追加が直列で，それぞれに CPU の埋め込み 36〜51 秒と BM25 の作り直し 約 12 秒が掛かる）．H-A6J1 は 3 ラウンドとも「不成立」，R は 8〜13 倍．転送量は P2P 約 8.3 MB 対 中央 約 15.6 MB．1 問目で答えられる割合は約 0.9（Iteration 30 の平常 0.89〜0.92 から）．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動は変えない）

- `src/atrium/protocol.py`・`device_summary.py`・`node.py`：`SummaryResponse` と `DeviceSummary` に任意の `bm25_len_total`（本文が空でないメールの `max(MIN_DOC_LENGTH, len(tokenize(body)))` の合計．`frontier_methods.bm25_index` と同じ数え方）を足し，ノードが埋める．`device_summary` に，公開情報から `Bm25Stats`（語ごとの文書頻度の合計・文書の数の合計・長さの平均）を組み立てる関数を足す．
- `src/atrium/join_run.py`：`cfg.experiment.routing == "bm25_probe"` のとき `Bm25ProbeRouter`（m は `answer.owner_m`）を組み立てる．質問とクエリ埋め込みを `question_split` で読む（`load_split_questions`・`queries/<split>/`）．split が test 以外なら試行の列はファイルの順．`owner_answer` なら `is_owner_answered` で判定し，`TableCandidateScorer`（`--owner-table`）を渡す．試行ごとに e2e・失敗の形（HTTP・表に無い組）を行に残す．中央は `--central-mode c1_rrf_ce` のとき，`central_local`・`merge: cross_encoder`・`ce_scores: table`（`--central-table`）・`central_generation: gpu_nodes` の 2 つ目の Requester を，参加で育つ `CentralIndex` で組み立て，`_central_answer` の全経路（生成まで）で判定する．このモードでは `central.append` を `asyncio.to_thread` で呼ぶ（BM25 の作り直しの間に他のデバイスを止めないため）．`--delays ""` で通知の遅れの感度を飛ばす．最後に G-A の値（組み立てた `Bm25Stats` とオフラインとの差・候補の一致）を `sim_vs_live.json` に書く．
- 表：`scripts/d0009/a6j_tables.py`（gpu4．G-TB の確かめを含む）．
- 実行：`scripts/d0009/a6j_config.py`（`a6_config.py p` ＋ `cluster.node_admin: true`）と `scripts/d0009/a6j_chain.sh`（smoke → 3 ラウンド．各ラウンドの前後の記録・G-R・表の sha256 の一致）．
- 集計：`scripts/d0009/a6j_verdict.py` → `results/d0009_a6_join/verdict.json`・`join_summary.json`．質問文を含むログは commit しない（`.gitignore`）．既存の results（運用ルール 12 の記録・`p0007_e2_join`）は変えない．`docs/d0003_experiment_workflow.md` §7.3 に主構成の使い方を足す．

### 主張できない範囲（事前に書く）

正答率（採点しない），V2 の選ぶ候補での値，中央の埋め込みを GPU で行う場合の時間，segment 方式など BM25 を作り直さない中央の実装での時間，ノードを新しく起動する場合（索引の読み込みと BM25 の作成を含む）の P2P の時間，通知の遅れ L_join > 0，加わるデバイスの数を変えた場合，負荷のある中での参加，中央の生成を wafl509 の 1 枚に置いた場合の実測（GPU の PC の `/v1/generate` で代えた）．

### 実装・実験の記録（phase 2．rc-executor．数値のみ．解釈は phase 3．2026-11-09）

- **実装（commit bf45cfb．本番より前に push 済み）**：事前登録の「実装の要点」のとおり追加だけで，`protocol.py`・`device_summary.py`（`bm25_len_total`・`assemble_bm25_stats`）・`node.py`・`join_run.py`（`--central-mode`・`--owner-table`・`--central-table`・`--delays=`・試行ごとの記録 `answers[].rows[]`・G-A の `bm25_stats_vs_offline`）・`cli.py`・`routing/summary.py`（`artifact` の読み取り）・`routing/central.py` を変えた．事前登録に無かった 1 点：`CentralIndex.append` を別のスレッドで呼ぶと，検索が（行列の行数，BM25）の食い違う状態を読みうるので，BM25 を作ってから行列の行数と一緒に公開する形にした（検索は作り直しの間，追加前の索引で答える．既定の挙動の出力は変えない）．`scripts/d0009/a6j_{tables,config,verdict,ga_ties}.py`・`a6j_chain.sh`，docs/d0003 §7.3 を追加．
- **G-T**：`mise run check`（pytest 1,034 件・ruff・mypy）が通過．`tests/test_join_run.py` は変更なし．新しい試験：`Bm25Stats` が `build-summary` の式（`frontier_methods.bm25_index`・`cori_weights`）と一致，bm25_probe・owner_answer・C1-RRF-CE・`--delays ""`，表に無い組の判別，追加中の検索の一貫性．
- **G-TB（表．gpu4．`results/d0009_a6_join/table/`）**：R3′ の表は 45 問 × 150 受信箱で 33,750 組を採点（`holdout_owner_join.jsonl` 249,750 組．P の 864 候補の文脈はオフラインの検索と全て一致，75 問 × 150 受信箱の上位 5 通で表に無い組 0）．中央の表は 135 受信箱の索引に 15 受信箱（7,618 通）を CPU で埋め込んで足した索引（73,772 通）の 75 問の上位 100 通のうち 3,103 組を採点（`holdout_join.jsonl` 146,203 組．上位 100 通の全てが表にあり，既存の表の 50 通は 75 問の全てで上位 100 通に含まれる）．sha256 は gpu4 と制御点で一致．**gpu4 の GPU の使用**：採点は gpu4 の GPU（RTX 5090）で行った（約 25 分．人間の新しい指示「GPU を要る実験外の処理は wafl500〜509 を使い gpu4 の GPU は使わない」より前．以後は gpu4 の GPU を使っていない）．
- **公開情報の定義の事前確認**：全 73,772 通から `bm25_len_total` と同じ数え方で求めた n_docs・avg_doc_len は `summary/bm25_stats.npz` と一致（335.86778181423847）．
- **実行**（deploy 1 回．`results/d0009_a6_join_{smoke,r1}/`．連続実行のログ `results/d0009_a6_join/chain.log`）：smoke（`--n-devices 1 --summary-max-docs 200 --max-tries-per-inbox 2`．加わるホスト 192.168.15.106）は成功．表に無い組 0・30 台が有効（G-R）．中央の CPU の埋め込みが 2,094 通で 441 秒．r1 を流し，G-A で止まった（下）．**r2・r3 は流していない**．他の研究者の GPU メモリは各回の前に 0 MiB（`gpu_wait_result.txt` = none）．
- **r1 の数値（記述．`results/d0009_a6_join_r1/join.json`）**：最初のメンバー 27 台の公開情報の作成 p50 938 秒．加わる 3 台（15 受信箱．G-J は p0007 E2 と同じ）．P2P の答えられるまでの時間 p50 1,178.6・p95 1,311.4・最大 1,311.4 秒（13.103：公開情報の作成 1,302.5 秒・答え 1,307〜1,311 秒，13.105：1,173.5 秒・1,177〜1,183 秒，15.106：291.1 秒・293〜298 秒．`device` は 3 台とも cpu．メンバー表への掲載 `assemble_s` 0.8 秒）．中央 p50 1,036.0・p95 1,683.6 秒（13.103：CPU の埋め込み 629.7 秒・BM25 の作り直し 12.1 秒・索引に載った 1,669.8 秒，13.105：557.5 秒・11.3 秒・569.0 秒，15.106：447.5 秒・11.5 秒・1,028.1 秒．索引への追加は 3 台が直列）．転送量 P2P 8,256,409 B（公開する大きさ 1,981,456 B）対 中央 15,629,809 B（露出したメール 7,618 通）．答えられた最初の試行：P2P は 15 受信箱中 14 が 1 問目（semperger-c が 2 問目），中央は 13 が 1 問目（perlingiere-d・semperger-c が 2 問目）．打ち切り 0，表に無い組による失敗 0，失敗した試行 0．参加の前の確かめの hit 率 0.0（75 問）．`judge_join`：faster = false・equivalent = true・less_transfer = true・branch = equivalent_less_transfer（`verdict.json` は join-run が書いたもの．H-A6J1 としての判定はしていない）．
- **G-A が通らなかった（判定の前に止めた）**：r1 は n_docs 73,772 = 73,772，avg_doc_len の相対差 0.0，候補の一致 0.9965（基準 0.90 は満たす）だが，`published_df` が語ごとに一致せず，共通の 193,067 語のうち 9,341 語で差（最大 1.0），オフラインにだけある語が 4,195 語（df > 0）．**原因（`results/d0009_a6_join/ga_tie_diagnosis.json`，`scripts/d0009/a6j_ga_ties.py` で再現して同じ 9,341 語）**：公開する語は 1 台あたり文書頻度の上位 64,000 語で，30 台のうち 1 台だけ語彙が 72,895 語で打ち切りの df が 1（df = 1 の語の同点）．デバイスの公開情報（`summarize_device`）は同点を語の辞書順で選び，オフライン（`frontier_methods.cori_weights`）は語彙の初出の順（文書ごとの `set` の反復の順．実行ごとに変わりうる）の安定な降順で選ぶので，同点の df = 1 の語の選び方が違う．実装の誤りではなく，事前登録の G-A の「語ごとに一致」がこの 1 台の同点では満たされない形．同じ原因で r2・r3 も同じ結果になる見込みなので流していない．**要人間判断（rc-researcher）**：G-A の `published_df` の条件を「打ち切りの df の語の差だけを許す」などに改めてよいか（事前登録の変更になる）．r1 のデータ（上の数値）は G-A 以外のゲート（G-J・G-R・表に無い組 0）を満たしている．
- **異常・注意**：(a) **中央の CPU の埋め込みは p0007 E2（36〜51 秒）の約 12 倍**（447〜630 秒．制御点は GPU が無く 12 コアの CPU．p0007 E2 の時点では GPU を使っていた可能性があるが，未確認）．そのため中央の答えられるまでの時間は，3 台の埋め込みが直列なので 569〜1,670 秒になり，仮説（100〜150 秒）と大きく違う．事前登録は「制御点の CPU」と書いたので，そのまま測った．(b) 連続実行の終了後も，30 台のノードは起動したまま（`remote.sh stop` は流していない．config.yaml は `git checkout -- config.yaml` で戻っている）．(c) smoke の G-A は `--summary-max-docs 200` のため判定しない（n_docs 24,193 対 73,772）．(d) `results/d0009_a6_join_r1/` の試行の記録は質問 ID のみで質問文を含まない．

- **続き（orchestrator の自動判断．backlog B108．2026-11-09 の後半）**：G-A を G-A′（published_df の差は公開する語の打ち切りの境目の同点だけ．`a6j_ga_ties.tie_diagnosis` で再計算して確かめ，実行が書いた差の数とも一致を要する）に改訂し，`verdict_original` は不通過のまま，`verdict_revised` を別に出した（r2・r3 を流す前に commit 9a933b7 で固定）．連続実行は G-A（原文）で止めず G-J で止める．
- **r2 の表に無い組（1 件）と表の作り直し**：最初の r2（`results/d0009_a6_join_r2_table_miss/`．残してある）で中央の 1 試行（15.106 の williams-j）が表に無い組の失敗．原因は，実機では加わる 3 台が別々の時刻に索引へ載り，質問はその時点の索引（台の部分集合）で答えるのに，表を全 150 受信箱の索引の上位 100 通だけで作っていたこと（G-TB の確かめが部分集合を覆っていなかった．r1 は載る順が 13.105 → 15.106 → 13.103 で偶然 0）．加わる 3 台の全ての非空の部分集合（7 通）の索引で 75 問の上位 100 通の和集合を求め（`a6j_tables.py --part central-embed`），3,598 組を採点して `holdout_join.jsonl` に足した（既存の組は変えない超集合なので r1 の結果は新しい表でも同じ）．採点は gpu4 の GPU（人間の「ローカル環境の GPU を使ってもよい」の指示による）．G-TB の再確認：上位 100 通の全てが表にある．sha256 は gpu4 と制御点で一致．r2 は流し直した（制御点に前の r2 の `.exit` が残って前の結果を回収したので，前の r2 を制御点で `d0009_a6_join_r2_table_miss` に改名し，回収された写しは `d0009_a6_join_r2_stale_resync/`（未追跡・不使用）にして，もう一度流した）．
- **本番 r1・r2・r3 の結果（`results/d0009_a6_join/{verdict,join_summary}.json`．G-J・G-R・表に無い組 0・G-A′ の `n_mismatch_not_at_cutoff` = 0，候補の一致 0.9965 を 3 ラウンドとも満たす）**：
  - `verdict_original`：G-A が不通過のため有効なラウンド 0，H-A6J1 = 決まらない，adopted = false．
  - `verdict_revised`（採否の根拠）：有効なラウンド 3（1・2・3）．H-A6J1 = **E2 成立**（3 ラウンドとも `judge_join` の branch = equivalent_less_transfer：P2P は中央より速くはないが，中央の 1.25 倍以内で転送量が小さい）．adopted = true．H-A6J2 の p50 の比 R = P2P / 中央：1.138・1.136・1.179（範囲 1.136〜1.179，中央値 1.138）．
  - P2P の答えられるまでの時間 p50（p95）：r1 1,178.6（1,311.4）・r2 1,177.9（1,367.3）・r3 1,219.7（1,419.1）秒．ホスト別の p50：13.103 は 1,309.5・1,365.6・1,416.6，13.105 は 1,178.6・1,177.9・1,219.7，15.106 は 295.0・309.6・298.5 秒．
  - 中央 p50（p95）：1,036.0（1,683.6）・1,036.9（1,690.2）・1,034.4（1,678.2）秒．ホスト別：13.103 は 1,675.1・1,681.7・1,677.2，13.105 は 574.1・1,036.9・1,034.4，15.106 は 1,036.0・464.2・461.7 秒（索引に載る順で変わる．3 台の追加は直列．CPU の埋め込み 445〜633 秒，BM25 の作り直し 11.2〜12.1 秒）．
  - cross-encoder の計算の見積もり（1 問 P 0.20 秒・C 0.67 秒を試行の数だけ足す）を足しても，判定は 3 ラウンドとも同じ（P2P p50 1,178.8・1,178.2・1,219.9 秒，中央 1,037.3・1,037.6・1,035.1 秒）．
  - 転送量：P2P 8,256,408〜8,256,409 B 対 中央 15,629,803〜15,629,809 B．最初のメンバー 27 台の公開情報の作成 p50 927〜938 秒．
  - 1 問目で答えられた受信箱：P2P 14/15，中央 13/15（3 ラウンドとも）．打ち切り 0．失敗した試行 0．
- **注意（要レビュー）**：中央の時間は制御点の CPU の埋め込み（p0007 E2 の約 12 倍．制御点に GPU が無い）が支配し，E2 の結論（成立）はこの前提に直結する．G-A は原文では不通過で，採否は事前登録の事後の変更（G-A′）による．独立な単位は実質 3 台．

### Iteration 31 実行済み：分析・考察（2026-11-09．research-cycle の phase 3．判定：条件付きの採用（`verdict_revised` による．`verdict_original` は G-A 不通過で有効なラウンド 0・不採用のまま）．測定として値 `join` を閉じ，d0009 A6 を完了にする．H-A6J1「E2 成立」は中央の埋め込みが CPU であることに依る結論で，研究の主張としての扱いは人間の判断に残す．次はレバー `d0009.A4_exposure_total`）

**変更**：事前登録（commit bf45cfb）のとおり，p0007 E2 と同じ 3 台（種 12．192.168.13.103・13.105・15.106．15 受信箱）を途中で加え，P2P は主構成（`bm25_probe` D = 24・`owner_answer`・m 3・`fusion: rrf`・R3′ の選択の経路），中央は C1-RRF-CE（RRF の上位 50 通 → cross-encoder の表 → 上位 5 通 → GPU の PC の `/v1/generate`）で，加わる受信箱ごとの H の先頭 5 問のうち「答えられた」最初の問が終わるまでの時間と転送量を 3 ラウンド実機で測った．事前登録の後の変更は 2 つ：(i) G-A を G-A′（公開する語の打ち切りの境目の同点だけを許す）に改訂（r1 を見た後，r2・r3 を流す前．commit 9a933b7．B108），(ii) 最初の r2 の表に無い組 1 件を受け，中央の表を加わる台の全ての部分集合の索引で作り足した（commit d35cd65．既存の組を変えない超集合）．

**結果**（`results/d0009_a6_join/{verdict,join_summary}.json`．実行は `results/d0009_a6_join_r{1,2,3}/`．無効にした最初の r2 は `results/d0009_a6_join_r2_table_miss/`）

| ラウンド | P2P p50（p95）秒 | 中央 p50（p95）秒 | R = P2P / 中央 | 中央に載った順 | `judge_join` |
|---|---|---|---|---|---|
| r1 | 1,178.6（1,311.4） | 1,036.0（1,683.6） | 1.138 | 13.105 → 15.106 → 13.103 | equivalent_less_transfer |
| r2 | 1,177.9（1,367.3） | 1,036.9（1,690.2） | 1.136 | 15.106 → 13.105 → 13.103 | equivalent_less_transfer |
| r3 | 1,219.7（1,419.1） | 1,034.4（1,678.2） | 1.179 | 15.106 → 13.105 → 13.103 | equivalent_less_transfer |

- ホスト別（P2P の公開情報の作成．デバイスの CPU）：13.103 は 1,302〜1,410 秒（2,913 通．約 2.1〜2.2 通/秒），13.105 は 1,167〜1,216 秒（2,611 通．約 2.2 通/秒），15.106 は 291〜309 秒（2,094 通．約 7 通/秒）．掲載の後に答えるまで 3〜8 秒．
- 中央（制御点の CPU の埋め込み）：13.103 は 630〜633 秒，13.105 は 557〜563 秒，15.106 は 445〜448 秒（3 台とも約 4.6〜4.7 通/秒），BM25 の作り直し 11.2〜12.1 秒／台．埋め込みは台ごとに直列に進み，索引に載る時刻は 456〜1,676 秒．載った後に答えるまで 0.5〜15 秒．
- 転送量：P2P 8,256,408〜8,256,409 B（公開する大きさ 1,981,456 B）対 中央 15,629,803〜15,629,809 B（露出したメール 7,618 通）．
- 1 問目で答えられた受信箱：P2P 14/15，中央 13/15（3 ラウンドとも）．打ち切り 0，失敗した試行 0，表に無い組 0（有効な 3 ラウンド）．cross-encoder の計算の見積もりを足しても判定は同じ．
- ゲート：G-T・G-TB（作り足しの後）・G-J・G-R を通過．G-A は 3 ラウンドとも原文で不通過，G-A′（境目の外の差 0・候補の一致 0.9965）で通過．

**ノイズか信号か**
- **ラウンドの揺れ**：P2P の p50 は 1,177.9〜1,219.7 秒（範囲 3.5%．13.103 の公開情報の作成が 1,302 → 1,359 → 1,410 秒と単調に延びた．原因は未確認），中央の p50 は 1,034.4〜1,036.9 秒（範囲 0.2%）．R は 1.136〜1.179 で，境の 1.25 との差は 6〜10%．境を越えるには P2P が約 6% 延びるか中央が約 6% 縮む必要があり，3 ラウンドの揺れ（3.5%）の約 2 倍の余裕しか無い．この系の中では「E2 成立」は再現したが，余裕は大きくない．
- **中央の p50 は「載った順で 2 番目の台の埋め込みの終わり」でほぼ決まる**：15 受信箱の中央値は 3 台の中央の台の値で，埋め込みが直列なので p50 ≈ 1 台目と 2 台目の埋め込みの合計 ＋ BM25 2 回（r1 は 557 ＋ 448 ＋ 23，r2・r3 は 445 ＋ 563 ＋ 23）．載る順が r1 と r2・r3 で違っても合計がほぼ同じになったのは偶然に近い（13.103 が 2 番目になる順なら p50 は約 1,100〜1,200 秒になる．計算）．
- **中央の埋め込みが p0007 E2 の約 12 倍遅い理由はほぼ特定できた（推測．p0007 E2 のログに機器の記録は無い）**：p0007 E2（2026-10-21）の中央の埋め込みは 2,094 通で 35.8 秒（約 58 通/秒）で，今回の同じ台は 445 秒（約 4.7 通/秒）．gpu4 の CPU で同じ手順を再現した表の作り足し（`table/central_embed_states.log`．2,913 通に約 622 秒，約 4.7 通/秒）も今回と同じ速さで，CPU の速さとしては今回の値が正常．一方，journal_archive の記録では「運用ルール 8（2026-11-06）で制御点 wafl-ctrl5 の GPU は廃止された．C1-RRF-CE の再ランク…は制御点の GPU の cross-encoder で動いていた」とあり，p0007 E2 の時点では制御点に GPU があった．p0007 E2 の中央の埋め込みは GPU で行われた見込みが高い（コードの経路は同じ `embedder.encode_texts` で，機器は環境で決まる）．
- **反実仮想の計算（未測定）**：中央の埋め込みが p0007 E2 の値（36〜51 秒／台）なら，直列に BM25 12 秒を足して索引に載る時刻は約 48・105・168 秒，中央 p50 は約 110 秒で，R ≈ 1,180 / 110 ≈ 11 となり E2 は不成立（p0007 E2 の 15.9 倍と同じ側）．したがって今回の「E2 成立」は，P2P が速くなったからではなく，中央の埋め込みが GPU を失って約 12 倍遅くなったことで生じた．

**仮説との一致・不一致**
- 一致：(i) P2P の時間はデバイスの CPU の公開情報の作成（埋め込み）で決まり，p50 は約 1,200 秒（予想 約 1,300 秒．p0007 E2 の 1,283 秒と同じ程度）．ホスト別も予想（13.103 約 1,500・13.105 約 1,290・15.106 約 320 秒）と同じ並び．`bm25_probe` の追加の公開情報（整数 2 個）は時間にも転送量にも効かない（転送量 8,256,409 B は p0007 E2 の 8,256,336 B とほぼ同じ）．(ii) 転送量は P2P が小さい（約 8.3 MB 対 約 15.6 MB）．(iii) 1 問目で答えられた割合は P2P 0.93・中央 0.87（予想 約 0.9）．(iv) 中央の BM25 の作り直しは 11〜12 秒／台で予想どおり．
- 不一致：(i) 中央の p50 は予想 100〜150 秒に対し約 1,035 秒．原因は上の CPU の埋め込み（予想は p0007 E2 の 36〜51 秒を前提にしていた．事前登録の段階で制御点の GPU の廃止を勘定に入れていなかった）．(ii) そのため H-A6J1 は予想の「不成立」ではなく「E2 成立（1.25 倍以内で転送量が小さい）」．
- 想定外の挙動：(i) G-A の published_df の同点（B108）．(ii) 加わる台が別々の時刻に載ることで，表を全体の索引だけで作ると部分集合の索引の上位に穴が出た（最初の r2 の表に無い組 1 件）．(iii) 13.103 の公開情報の作成がラウンドごとに延びた（1,302 → 1,410 秒）．言語崩れ・発散・OOM は無し．

**判定**：**条件付きの採用**．
- 事前登録の成功条件は (1) G-T・G-TB の通過，(2) 有効なラウンド ≥ 2，(3) H-A6J1〜J3 の記録で，仮説の成否は条件にしていない．(1)・(3) は満たす．(2) は原文の G-A では 0 で満たさず（`verdict_original`：H-A6J1 = 決まらない，adopted = false．書き換えていない），r1 を見た後に固定した G-A′ でだけ 3 になる（`verdict_revised`：H-A6J1 = E2 成立，adopted = true）．
- G-A′ の改訂は，差が同点の並び（非決定的な部分）に限られることをコードで確かめた上での緩和で，ルーターの候補の一致（0.9965）にもほぼ影響しない．また G-A は参加の時間の測定ではなく公開情報の組み立ての正しさの確かめで，H-A6J1 の値そのものは改訂の前後で同じである．このため測定は有効とみなし，値 `join` を閉じて d0009 A6 を完了にする（測定のイテレーションとしての採用）．
- ただし「主構成で E2 成立」を研究の結論として書くことは採用に含めない．理由は (a) 採否の根拠が事後に改めたゲートであること，(b) 結論が中央の埋め込みを CPU で行う前提（GPU を失った制御点）に依り，同じ中央が GPU を持てば反対の結論になる見込みが高いこと（上の計算）．この書き方は人間の判断に残す（backlog B109 の要人間判断）．

**主張できる範囲**：H の先頭 5 問・p0007 E2 と同じ 3 台・主構成（R3′ の経路）で，(1) P2P の答えられるまでの時間は p50 1,178〜1,220 秒で，ほぼ全てがデバイスの CPU の本文の埋め込み（13.103・13.105 は約 2.2 通/秒，15.106 は約 7 通/秒）である．`bm25_probe` への切り替えは時間にも転送量にも効かない．(2) 中央 C1-RRF-CE の索引への追加を GPU の無い制御点の CPU（約 4.7 通/秒）で直列に行い，BM25 を全体の作り直しで足す実装では，中央の p50 は 1,034〜1,037 秒で，P2P は中央の 1.14〜1.18 倍（1.25 倍以内）・転送量は約 53%．(3) 掲載・索引に載った後に答えるまでは両側とも 15 秒以内で，時間の差は全て索引の作成の側にある．
**主張できない範囲**：中央の埋め込みを GPU で行う場合（p0007 E2 の時点の制御点はこれに当たる見込み）の時間と E2 の向き，正答率，V2 の選択，L_join > 0，加わる台の数を変えた場合，segment 方式などの BM25 を作り直さない中央，ノードを新しく起動する場合．p0007 E2 の 15.9 倍と今回の 1.14〜1.18 倍を「主構成で差が縮んだ」と読むこと（差の主因は中央の機器の違い）．

**事前登録からの偏差・追加**：(i) G-A′（B108．`verdict_revised`）．(ii) 中央の表の部分集合の作り足し（d35cd65）と最初の r2 の無効化．(iii) phase 3 ではスクリプト・`verdict.json` を変えていない（上の反実仮想は journal の計算だけ）．

**gpu4 の GPU の使用の事実関係（運用ルール 14）**：
- 人間の指示「実験外の処理のうち GPU を用いるものは wafl500〜509 の全てを用い，ローカル環境の GPU は用いない」は 2026-11-09 11:30:13 JST（オーケストレータのセッションの記録）．同 11:30 に config.yml の規則 14 を改訂し（commit 9a933b7．11:57），実行中の rc-executor へ伝えた．
- 1 回目の表の作り足し（R3′ の 33,750 組・中央の 3,103 組）は gpu4 の GPU で 09:01〜09:32 JST（`table/nvidia_smi_{pre,post}.txt`）．**指示より前で，違反ではない**．
- 2 回目の作り足し（部分集合の索引の 3,598 組）は，13:38〜14:07 に部分集合の索引の埋め込みを gpu4 の CPU で行い，14:08 から採点も `CUDA_VISIBLE_DEVICES=`（CPU）で始めた．14:49:43 JST に人間が実行中の rc-executor のセッションへ直接「ローカル環境の GPU を使ってもよい」と送り（セッションの記録で origin = human），rc-executor は CPU の採点を止めて gpu4 の GPU で 14:49:47〜14:51:08（約 80 秒）に採り直した（`table/nvidia_smi_post_states.txt`）．**11:30 の指示より後だが，より新しい人間の許可に従ったもので，記録の範囲では違反ではない**．ただし 14:49 の許可が一度だけのものか恒常の改訂かは記録から決まらず，規則 14 は改訂されていない．確認までは規則 14（wafl500〜509 のみ）に従う（backlog B109 の要人間判断 (c)）．
- その他の phase 2 の処理（G-A′ の再計算・集計）は `CUDA_VISIBLE_DEVICES=` で CPU（rc-executor の記録の範囲）．

**運用ルール 12**：`p0007_e2_join` は読んだだけで書き換えていない．

**学び**
- **比較の相手の機器が過去の測定と同じかを，事前登録の前に確かめる**：p0007 E2 の中央の 80.9 秒は制御点に GPU があった時期の値で，運用ルール 8（2026-11-06）で GPU が廃止された後の「同じ手順」は約 12 倍遅い．過去の結果を再測定するときは，ログの `device`（P2P 側は記録されているが中央の埋め込みの機器は記録されていない）と環境の変化の記録（運用ルール・journal_archive）を照合し，機器が違うなら事前登録で両方の場合を分けて書く．join-run の中央の側にも埋め込みの機器を記録するのが望ましい（未実装）．
- **「1.25 倍以内」の境の判定は，律速の 1 要素の速さで結論が反転する**：今回は中央の埋め込み（CPU 対 GPU で約 12 倍）．境の近くの結論を引用するときは，律速の要素とその機器を併記する．
- **途中で加わる系の表（事前に計算した得点）は，最終の状態だけでなく途中の全ての状態を覆う必要がある**：加わる台が別々の時刻に載るので，質問はその時点の部分集合の索引で答える．事前計算の表は状態の和集合で作る（加わる台が k 台なら 2^k − 1 通り）．
- **語の上位 N 個で打ち切る公開情報は，同点の並べ方を両側で揃えないと語ごとの一致を確かめられない**：語彙が N を超える台が 1 台でもあると df = 1 の同点で差が出る．公開とオフラインの両方を「df の降順・語の辞書順」にそろえれば G-A の原文で確かめられる（`frontier_methods.cori_weights` の打ち切りの順の変更は既存の結果に影響するので，追加だけの形で行う必要がある．未実装）．

## Iteration 30: 主構成で PC を止めたときの P2P と中央集約の回答できる割合の測り直し

**位置づけ**：レバー `d0009.A6_remeasure_main` の値 `failure`（d0009 A6．backlog B104 (2)・申し送り (a)〜(e)）．p0007 E1（`results/p0007_e1_failure`）は `hybrid_probe`・`retrieval_only`・`fusion: none`・test の質問で，「5 秒までに正解のメールが上位 5 通に入る」を答えられたとした．これを主構成（`bm25_probe` D = 24・`owner_answer`・m 3・`fusion: rrf`・R3′ の選択の経路あり）と H の質問で測り直す．設計の判断は backlog B105．d0009 A6 に着手を書いた（運用ルール 9）．この節が事前登録である．rc-executor が，本番の実機の実行（smoke を除く）より前に commit・push する．

### 調査で分かったこと

- **`atrium failure-run` は今のままでは主構成を扱えない（コードの確認．`src/atrium/failure_run.py`・`live_common.py`・`requester.py`）**：(i) 質問は `load_test_questions` で test の全問に固定され，`question_split`・`question_limit` を見ない．(ii) 「答えられた」は `is_hit`（`top_doc_ids` に正解のメール）で，`owner_answer` の結果の行には `top_doc_ids` が無い（`_owner_answers` は書かない）ので，全ての問が「答えられない」になる．(iii) 中央の側は索引の子プロセス（`CentralIndex`．RRF なら BM25 を含む）の検索だけで，C1-RRF-CE の cross-encoder の再ランクと生成を含まない．したがって追加だけの実装が要る（下の「実装の要点」）．
- **主構成には p0007 E1 に無い依存がある（コードと placement の確認）**：`owner_answer` は選んだ 3 つの受信箱への `/v1/answer` を `gather_or_cancel` で待つので，1 つでも失敗すると問全体が失敗する（`tolerate_node_failures` が効くのは probe と断片の取得だけ）．CPU の専門家（192.168.13.x・14.x の 20 台）は生成を対応づけた GPU の PC（15.x）へ委託し（`placement.delegate_of`．GPU の PC 1 台に CPU の 2 台），`/v1/generate` も離脱中は 503 になる（`node.py` の `up_only`）．p0007 E1 の種 12 の止める集合は k = 1 が `192.168.15.106`（GPU の PC），k = 3・6・10 も 15.106 を含み，k = 6・10 は 15.105 も含む．つまり主構成では，止めた台の受信箱に加えて，止めた GPU の PC に生成を委託する CPU の 2 台の受信箱も答えられなくなる．
- **オフラインの見込み（Iteration 29 の `d0009_a6_p_r1` の 288 問の選択と placement から．再選択を考えない粗い計算．判定に使わない）**：平常の「答えられた」（選んだ候補の文脈に正解のメール）は 0.875，候補のどれかの文脈に正解は 0.917，持ち主が候補に入る割合は 0.944．中央 C1-RRF-CE（`d0009_a6_c_r1`）の上位 5 通に正解は 0.944．止めた間の割合の見込みは，(a) p0007 と同じ「正解の受信箱が止まった問だけ落ちる」で k = 1・3・6・10 の順に 0.847・0.781・0.698・0.580，(b)「選んだ 3 つのいずれかの生成が止まった台（止めた台と，止めた GPU の PC に委託する台）なら落ちる」で 0.622・0.490・0.243・0.170．選んだ受信箱が止めた台にある問は 9.7%・27.4%・47.6%・71.9% で，availability ではこれらは probe に答えないので別の受信箱が選ばれる（Iteration 29 の表 `ce_table/holdout_owner.jsonl` に無い組になる）．
- **p0007 E1 の値（`results/p0007_e1_failure/failure.json`．構成と質問が違うので比べない）**：窓 76.44 秒（停止 45 ＋ 中央の再起動 1.44 ＋ 30），中央の再起動後の割合 0.76・積分 22.8．P2P の止めた間の割合は availability 0.707〜0.491，container 0.328〜0.028（container では止めた間の問がほぼ全て時間切れ．4 本 × 45 秒 ÷ 5 秒 = 36 件の時間切れが全ての k で出た）．一方 Iteration 23（`docker compose stop`）は「止まった PC への要求は 0.06〜0.39 秒ですぐ失敗した」と記録しており，container の停止での失敗の形（応答しない／すぐ拒否）が 2 つの記録で食い違う．原因は確かめていない．今回は問ごとに失敗の形を記録して分ける．
- **可用性の定義の慣行**：Google SRE は，要求ごとの可用性の SLI を「有効な要求のうち成功した割合」，待ち時間の SLI を「閾値より速い要求の割合」とする（Google SRE Workbook "Implementing SLOs"．https://sre.google/workbook/implementing-slos ・"The Art of SLOs" handbook．https://sre.google/static/pdf/art-of-slos-handbook-a4.pdf ）．p0007 E1 の「締め切りまでに正解の根拠が届いた割合」はこの 2 つを掛けた形に当たり，締め切りは利用者の待てる時間の仮定である（締め切りの値で積分の絶対値が変わることは d0007 §4.5 の 6 にも書かれている）．
- **一部の応答で返す設計**：Dean & Barroso（"The Tail at Scale"．Communications of the ACM 56(2)，2013．https://cacm.acm.org/research/the-tail-at-scale ）は，大規模な検索では十分な割合の葉が応答した時点で「good enough」の結果を返し，遅い・止まった葉を待たない設計を挙げている．主構成の `gather_or_cancel`（3 候補の全てを要する）はこの逆で，止まった台の影響を増やす見込みがある．ただし今回は仕組みを変えない（B1 の領分．あるがままの値を測る）．
- **環境の注意**：wafl500〜509 の GPU は共有で，止めるのは node のサービスだけ（Ollama・データ・image は止めない・消さない．`docs/d0003_experiment_workflow.md` §7.2）．交互の手順は Abedi & Brecht（ICPE 2017．Iteration 29 の節）に従い，ラウンドの中の条件の順序を無作為にする．

### 仮説

主構成の P2P は，止めた間の「答えられた」割合が p0007 E1 より大きく下がる．availability では，止めた GPU の PC に生成を委託する CPU の台を選んだ問が全体として失敗するので，割合は見込み (a) より (b) に近い．container では p0007 E1 と同じく時間切れか即時の失敗でほぼ 0 になる．中央の再起動後の割合（0.944）が P2P の平常（0.875）より高いので，中央の停止 45 秒の仮定でも，container の k ≥ 3 では中央の積分が P2P 以上になりうる（P2P の止めた間が 0 なら P2P は約 0.875 × 31 ≈ 27.5，中央は 0.944 × 30 ≈ 28.3．推測）．中央が検出と同時に再起動する場合は，全 8 条件で中央が上になる（構造上ほぼ決まっている）．

### 単一レバー

**障害の測定の構成**を，p0007 E1 の「`hybrid_probe`・`retrieval_only`・`fusion: none`・test の質問・答えられた＝5 秒までに正解が上位 5 通」から，**主構成（P2P の `owner_answer`・R3′ の選択の経路あり）・H の 288 問・答えられた＝締め切り D までに失敗なく回答を返し，選んだ候補の文脈（上位 5 通）に正解のメールがある**へ替える．止め方（availability・container），k（1・3・6・10．種 12．p0007 と同じホストの集合），止める時間 45 秒，基準 15 秒，復旧後 30 秒，区間の幅 5 秒は p0007 E1 と同じにする．

- **「答えられた」の定義（主）**：問が D 秒以内に `error` なしで終わり，`owner_answer.candidates[chosen_index].context_doc_ids` に正解のメール（gold の `path`）がある．p0007 E1 の「正解が上位 5 通に入る」を，回答の生成まで通した形に延ばしたもの（回答の根拠が届いたか）．正誤の採点はしない．
- **併記の定義（記述）**：(r) 回答を返した（D 以内・`error` なし），(o) 持ち主の候補が入った（正解の受信箱が候補にあり，その候補の文脈に正解のメール．選択の規則に依らない），(h) D/2 以内に「答えられた」（締め切りの感度．`e2e_s` から事後に計算）．
- **締め切り D = 30 秒**（主）．根拠：Iteration 29 の P は parallel 30 で e2e の p50 17 秒・p95 40 秒．今回は `--stream-parallel 8` で GPU の PC 1 枚あたりの同時の生成は約 2.4（Iteration 29 は約 9）になり，e2e はそれより短い見込み（推測）．smoke の平常で「D 以内に回答を返した割合」が 0.98 未満なら，本番の前に D を 45 秒へ 1 回だけ上げて記録する（それ以上は変えずに止める）．
- **中央の側**：止めて再起動するのは failure-run の索引の子プロセス（RRF なので BM25 の作り直しを含む．p0007 は `fusion: none` で含まなかった）で，再起動の時間 restart_to_answer_s を実測する．再起動後の「答えられた」割合 c は，同じ 288 問の C1-RRF-CE の上位 5 通に正解のメールがある割合を Iteration 29 の `d0009_a6_c_r1`〜`r4` から取る（4 回とも上位 5 通は同じ．G-C）．中央の生成（wafl509 の 1 枚）が D 以内に終わることは仮定する（中央に有利な仮定として明記）．failure-run の索引だけの割合（cross-encoder なし）も併記する．
- **V2 は経路に無い**（運用ルール 11）．live の選択は R3′（表の得点の最大）で，「答えられた」は R3′ の選んだ候補で数える．V2 の選ぶ候補での値は，保存した候補の特徴量が failure-run の行に無いので出さない（主張できない範囲に書く）．

### 固定する構成

EnronQA・`question_split: holdout`・`question_limit: 2`（288 問）・`routing: bm25_probe`（D = 24・`bm25_weight` 2・`owner_score: fused_max`）・`owner_answer`・`owner_m: 3`・`answer.aggregate: cross_encoder`・`retrieval.ce_scores: table`・`answer.save_candidates: true`・`retrieval.fusion: rrf`・`llm.answer_prompt_format: fill_in`・llama3.1:8b（wafl500〜509．Ollama の設定は今のまま）・温度 0・種 12・質問者 1 台（wafl-ctrl5）・30 台の専門家・`cluster.node_admin: true`（failure-run に必要．deploy の前に config.yaml に書き，後で `git checkout -- config.yaml` で戻す）．config は `scripts/d0009/a6_config.py p` の P と同じにし，違いは `node_admin` だけにする．failure-run の引数は `--baseline-s 15 --down-s 45 --post-s 30 --bin-s 5 --poll-interval-s 0.2 --stream-parallel 8 --answer-deadline-s 30 --central-questions 200`．

### 実行の順序（事前に固定．Abedi & Brecht の無作為な交互の試行）

3 ラウンド．各ラウンドは failure-run を 1 回流し（8 条件．中央の再起動の測定を含む），条件の順序は `--modes` と `--ks` の並びで与える．順序は `random.Random(12)` で，ラウンドごとに modes・ks の順に shuffle した結果で，結果を見る前に固定する．

| ラウンド | `--modes` | `--ks` |
|---|---|---|
| r1 | availability,container | 1,3,10,6 |
| r2 | container,availability | 6,3,1,10 |
| r3 | availability,container | 1,3,10,6 |

- 実行名は `results/d0009_a6_failure_r{1,2,3}/`（`bash scripts/tasks/live_run.sh failure_run <run_id> ...`）．deploy は最初に 1 回（config は 3 ラウンドで同じ）．各ラウンドの前後に `nvidia-smi`・`ollama ps` と他の研究者のプロセスを記録し，各ラウンドの後に 30 台の `/v1/profile` が 200 で node のサービスが動いていることを確かめる（G-R）．GPU の空きは各ラウンドの前に最大 2 時間待ち，空かなければ流して記録する．
- smoke（判定に使わない）：`d0009_a6_failure_smoke`（`--ks 1 --modes availability,container --down-s 15 --baseline-s 10 --post-s 10`．D の確かめ・表の網羅・止めたノードの再開を確かめる）．
- 所要の見込み（推測）：1 条件 約 2〜3 分（基準 15・停止 45・再開・復旧後 30 秒と締め切りの待ち），1 ラウンド 約 25 分，3 ラウンドと smoke・deploy で 約 2〜2.5 時間．表の作り足し（gpu4）は 約 1 時間．

### 表の作り足し（gpu4．運用ルール 14．実機の前に）

止めた台の受信箱を避けて別の受信箱が選ばれると，Iteration 29 の表（選ばれた 3 つの受信箱の文脈だけ）に無い組が出る．288 問の全 150 受信箱について，受信箱の中の上位 5 通（ノードの `/v1/answer` と同じ取り方．`fusion: rrf`・`k_context` 5）をオフラインで求め，`CrossEncoderReranker.scores`（同じ revision・4 組ずつ・候補ごとに別の呼び出し）で採点して，既存の組を全て含む上位集合の表を作る（最大 288 × 150 × 5 = 216,000 組．1 組 約 0.0135 秒で 約 50 分）．元の `holdout_owner.jsonl` は `holdout_owner.iter29.jsonl` として残し（消さない），上位集合を同じパスに置く．gpu4 と制御点の両方に置く．

### 判定の規則（`results/d0009_a6_failure/verdict.json`．`verdict_original` は書き換えない）

記号：条件 (m, k) のラウンド r の P2P の積分 I_P(m, k, r)（p0007 と同じ `integrate_rates`．時刻 0 から窓 W_r = 45 ＋ 中央の再起動の実測 ＋ 30 秒），中央の積分 I_C(r) = c × 30（45 秒の仮定．c は上の 0.944 の値）．

- **H-A6F1（主．45 秒の仮定）**：各 (m, k) について，有効なラウンドの全てで I_P > I_C なら「P2P が上」，全てで I_P < I_C なら「中央が上」，それ以外は「決まらない」．`verdict_original` は 8 条件の結果の一覧と，p0007 E1 と同じ全体の判定「全 8 条件で P2P が上（E1 成立）」の真偽．
- **H-A6F2（併記．検出と同時の再起動）**：窓 W0_r = 中央の再起動の実測 ＋ 30 秒で，I_P を [0, W0_r] で積分し，中央は c × 30 と比べる（p0007 の 31.44 秒の窓と同じ考え方）．同じ 3 値の規則で出すが採否に使わない．
- **H-A6F3（記述．見込みとの照合）**：止めた間の割合（`fault_hit_rate`）を，上の見込み (a)・(b) と並べる．availability で実機の値が (a) と (b) のどちらに近いかを条件ごとに書く．
- **併記**：条件ごとの平常の割合・止めた間の割合（主と (r)・(o)・(h)）・失敗の形の内訳（時間切れ・HTTP の失敗・表に無い組）・検出の時間・再開の時間・中央の再起動の内訳（索引の読み込み・BM25）・空の区間の数，ラウンドの間の範囲．p0007 E1 の値は並べるが比べない（構成・質問・定義が違う）．

### ゲート（満たさなければ判定の前に止まり，原因を記録する）

- **G-T（互換）**：`mise run check` が通る．`failure-run` の既定（test・`retrieval_only` の `is_hit`）の挙動が変わらない（既存の試験）．新しい「答えられた」の判定と質問集合の読み込みの試験を足す．
- **G-TB（表）**：オフラインで求めた受信箱の中の上位 5 通が，`d0009_a3_p1` の 864 候補の `context_doc_ids` と全て一致し，既存の 4,320 組の得点が新しい表と |差| ≤ 1e−6．本番で「表に無い組」による失敗が 0（1 件でもあれば止めて表を直す）．
- **G-B（平常）**：各ラウンドで，止める前の問（全 8 条件の合計）のうち D 以内に回答を返した割合 ≥ 0.95．
- **G-R（再開）**：各ラウンドの後に 30 台の node が全て動いている（止めたまま終わらない）．満たさなければ次のラウンドに進まず再開してから記録する．
- 有効なラウンドは G-B を満たし，失敗せずに 8 条件を流し終えたもの．

### 成功条件（このイテレーションの採用）

(1) G-T・G-TB・G-R を通過し，(2) 有効なラウンドが 2 以上あり，(3) H-A6F1・H-A6F2 を上の規則で判定し，H-A6F3 と併記の値を `verdict.json` に書く．仮説の成否は採用の条件にしない（測定のイテレーション）．採用なら値 `failure` を閉じ，次は `d0009.A6_remeasure_main` の値 `join`．

### 期待効果（見込み．検証対象ではない）

平常の「答えられた」は 0.85〜0.88．availability の止めた間は k = 1 で 0.6 前後，k = 10 で 0.2 前後（見込み (b) に近い）．container は全ての k で 0.1 未満．H-A6F1 は availability の 4 条件が「P2P が上」，container は k が大きいほど「中央が上」か「決まらない」．H-A6F2 は全 8 条件で「中央が上」．中央の再起動は BM25 を含めて p0007 の 1.44 秒より長い（数秒〜十数秒．推測）．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動は変えない）

- `src/atrium/failure_run.py`：質問を `cfg.experiment.question_split`・`question_limit` で読む（test・null なら今と同じ）．`answer_mode: owner_answer` のときの「答えられた」を上の主の定義にし，(r)・(o) を `questions` の行に足す（本文は書かない）．`retrieval_only` の `is_hit` はそのまま．失敗の形（時間切れ・HTTP・表に無い組）を行に残す．
- 中央の c は failure-run の外で計算する（`scripts/d0009/a6f_verdict.py` が `d0009_a6_c_r*` の `top_doc_ids` から求める）．
- 表：`scripts/d0009/a6f_owner_table_all.py`（gpu4．G-TB の確かめを含む）．
- 実行：`scripts/d0009/a6f_config.py`（`a6_config.py p` ＋ `cluster.node_admin: true`）と `scripts/d0009/a6f_chain.sh`（smoke → 3 ラウンド．各ラウンドの前後の記録と G-R）．
- 集計：`scripts/d0009/a6f_verdict.py` → `results/d0009_a6_failure/verdict.json`・`failure_summary.json`．results は `sanitize_results.py` を通してから commit する．既存の results（運用ルール 12 の記録・`p0007_e1_failure`）は変えない．

### 主張できない範囲（事前に書く）

正答率（採点しない），V2 の選ぶ候補での割合，GPU の PC を含まない止める集合での値（種 12 の集合は全て 15.106 を含む），中央の cross-encoder・生成の再起動の時間（索引だけを測る），停止時間 45 秒以外の値（A5 の `central_outage_sweep` の領分）．

### 実装・実験の記録（phase 2．rc-executor．数値のみ．解釈は phase 3）

- **実装（追加だけ．commit ed27f77・7d0e6a4・4012d16）**：`src/atrium/live_common.py` に `load_split_questions`・`is_owner_answered`・`has_owner_candidate_with_gold`，`src/atrium/failure_run.py` に `classify_failure`・`owner_row_fields`・`summarize_owner_rows` と `FailureContext.owner_answer` を足した（`owner_answer` のときだけ行に returned・owner_hit・failure_kind を残し，`p2p[].owner` に平常・止めた間の集計を書く．test・retrieval_only の既定の出力は変えない）．試験 `tests/test_failure_owner_answer.py`（14 件）を追加．`scripts/d0009/a6f_{owner_table_all.py,config.py,chain.sh,verdict.py}` を追加．`docs/d0003_experiment_workflow.md` §7.2 に主構成の説明を足した．
- **G-T**：`mise run check`（pytest 1025 件・ruff・mypy）が通過．既存の failure-run の試験（`test_failure_run.py`・`test_failure_control.py`）は変更なしで通過．
- **表の作り足し（gpu4．`results/d0009_a6_failure/table/`）**：288 問 × 150 受信箱の上位 5 通を `FaissShardStore`（fusion=rrf）で求め，`CrossEncoderReranker.scores` で採点．一意な組 216,000．**G-TB 通過**：P の 864 候補の `context_doc_ids` はオフラインの検索と全て一致（不一致 0），既存の 4,320 組は全て新しい表にあり |差| の最大 0.0（許容 1e−6）．元の表は `holdout_owner.iter29.jsonl` として gpu4・制御点の両方に残した．所要は約 62 分，gpu4 の GPU は自分たちの Ollama（9.9 GB）以外に使用なし．
- **実行中に直した 2 点（本番の前．どちらも commit 済み）**：(1) 空き判定が deploy 後の自分たちの Ollama（各台 約 6.9 GB）を他者の使用と数えて 2 時間待つところだったので，そのモデルの blob を開いていないプロセスのメモリだけを数えるようにした（中断した記録は `chain_aborted_gpu_wait.log`）．(2) 最初の smoke で `table_miss` が 4 件出た．原因は制御点の `ce_table/holdout_owner.jsonl` が古い表（4,320 組）のままだったこと（新しい表を制御点へ置き，元の表を `holdout_owner.iter29.jsonl` に残した．sha256 が gpu4 と一致）．その smoke は `d0009_a6_failure_smoke_stale_table` として残し，表を直した後の smoke を流し直した．chain に表の sha256 の一致と各回の `table_miss` = 0 の確かめを足した．
- **実行（deploy 1 回．`results/d0009_a6_failure_{smoke,r1,r2,r3}/`．連続実行のログ `results/d0009_a6_failure/chain.log`）**：smoke（D = 30 秒のまま．平常の回答を返した割合 1.0 で D を上げる規則は発動せず）・r1・r2・r3 を事前登録の順で流した．各回の後に 30 台の node が全て動いている（G-R．`g_r_not_serving_after.txt` = none）．各回の前の他者の GPU メモリ 0 MiB（`gpu_wait_result.txt` = none）．表に無い組による失敗（G-TB の本番）は smoke・r1〜r3 とも 0．
- **G-B**：各ラウンドの平常の「D 以内に回答を返した割合」は r1 0.9949・r2 1.0・r3 1.0（基準 0.95）．有効なラウンドは 3．
- **中央**：c = 0.9444（`d0009_a6_c_r1`〜`r4` の上位 5 通に正解の割合．4 回とも同じ）．中央の再起動 restart_to_answer_s は 13.71・13.73・13.51 秒（索引の読み込み total 約 12.8 秒のうち BM25 の作り直し 約 12.1〜12.3 秒）．窓 W は 88.71・88.73・88.51 秒．failure-run の索引だけの再起動後の割合 0.92（200 問）．I_C = c × 30 = 28.33．
- **判定（`results/d0009_a6_failure/verdict.json`．`verdict_original`）**：H-A6F1（45 秒の仮定）は全 8 条件で「P2P が上」（I_P は availability 61.95〜75.52，container 51.44〜61.61．全て I_C 28.33 より大）．全体の「全 8 条件で P2P が上（E1 成立）」は真．H-A6F2（検出と同時の再起動．窓 [0, 再起動 + 30 秒]）は availability k = 1・3 が「P2P が上」，availability k = 6・10 と container の全 k が「中央が上」（真偽「全 8 条件で P2P が上」は偽）．
- **止めた間の割合（主．3 ラウンド）**：availability k = 1 は 0.711・0.702・0.702，k = 3 は 0.659 ×3，k = 6 は 0.435・0.432・0.435，k = 10 は 0.468 ×3．container k = 1 は 0.471・0.471・0.500，k = 3 は 0.500・0.545・0.636，k = 6 は 0.500・0.625・0.444，k = 10 は 0.400・0.556・0.333（止めた間の問は 8〜17 件）．見込み (a)・(b) との近さ（availability）は k = 1・6 が (b)，k = 3・10 が (a)（H-A6F3．3 ラウンドで同じ）．平常の主の割合 0.889〜0.923（(o) と同じ値）．
- **失敗の形**：availability の止めた間の失敗は全て HTTP（状態 502．k = 1 で 10〜11 件，k = 3 で 10 件，k = 6 で 21〜22 件，k = 10 で 20 件）で deadline は 0．container の止めた間は deadline が 3〜8 件で，HTTP 502 は 0〜1 件．検出（p50）は availability 0.00〜0.02 秒，container 約 2.0 秒（生存の確認の打ち切り）．再開の返事は availability 0.0〜0.4 秒，container 1.9〜3.4 秒．
- **`atrium metrics --json`**：failure-run は `metrics.json` を作らないので，最新の分析対象は p0007_f7_test のまま（今回の指標は `verdict.json`・`failure_summary.json`）．
- **異常**：なし（止めたまま終わったノード 0．データ・image・Ollama は触っていない）．`results/` は未 commit（commit の前に `sanitize_results.py`・requester.log の確認を要する）．

### Iteration 30 実行済み：分析・考察（2026-11-09．research-cycle の phase 3．判定：採用（H-A6F1 は全 8 条件で「P2P が上」＝E1 成立，H-A6F2 は availability k = 1・3 だけ「P2P が上」．有効なラウンドは 3）．値 `failure` を閉じ，次は値 `join`）

**変更**：事前登録（commit ed27f77）のとおり，P2P の主構成（`bm25_probe` D = 24・`owner_answer`・m 3・`fusion: rrf`・R3′ の選択の経路あり．V2 は経路に無い）を H の 288 問・`--stream-parallel 8`・締め切り 30 秒で，p0007 E1 と同じ止め方（availability・container）・k（1・3・6・10．種 12 の同じホスト）・停止 45 秒で 3 ラウンド実機で流した（実装 ed27f77・7d0e6a4・4012d16）．中央は failure-run の索引の子プロセスの再起動を実測し，再起動後の割合 c は Iteration 29 の C1-RRF-CE の上位 5 通から取った．

**結果**（`results/d0009_a6_failure/{verdict,failure_summary}.json`．事後の記述 `posthoc_completion.json`）
- **ゲート**：G-T（pytest 1,025 件・ruff・mypy）・G-TB（P の 864 候補の文脈が全て一致，既存の 4,320 組の |差| 0.0，本番の表に無い組 0）・G-B（平常の回答を返した割合 0.995・1.0・1.0）・G-R（3 回とも 30 台が動いている）を通過．有効なラウンド 3．他の研究者の GPU メモリは各回の前に 0 MiB．
- **中央**：c = 0.9444（4 回とも同じ）．再起動 13.71・13.73・13.51 秒（うち BM25 の作り直し 12.2〜12.3 秒．p0007 の `fusion: none` では 1.44 秒）．I_C = c × 30 = 28.33．

| 止め方 | k | 止めた間の割合（登録の主．r1・r2・r3） | 止めた間の問の数 | 再開の前に答えた割合（事後） | I_P（45 秒の仮定） | H-A6F1 | I_P（検出と同時の再起動の窓） | H-A6F2 |
|---|---|---|---|---|---|---|---|---|
| availability | 1 | 0.711・0.702・0.702 | 45〜47 | 0.574〜0.578 | 72.3〜75.5 | P2P が上 | 31.6〜34.0 | P2P が上 |
| availability | 3 | 0.659 ×3 | 44 | 0.523 | 71.4〜72.3 | P2P が上 | 30.2〜31.0 | P2P が上 |
| availability | 6 | 0.432〜0.435 | 44〜46 | 0.273〜0.283 | 62.0〜63.7 | P2P が上 | 21.5〜22.8 | 中央が上 |
| availability | 10 | 0.468 ×3 | 47 | 0.319 | 62.3〜63.9 | P2P が上 | 21.6〜23.0 | 中央が上 |
| container | 1 | 0.471・0.471・0.500 | 16〜17 | 0.118〜0.125 | 53.9〜61.6 | P2P が上 | 13.3〜19.8 | 中央が上 |
| container | 3 | 0.500・0.545・0.636 | 11〜12 | 0 | 55.0〜59.0 | P2P が上 | 13.2〜17.5 | 中央が上 |
| container | 6 | 0.500・0.625・0.444 | 8〜10 | 0 | 51.4〜60.5 | P2P が上 | 10.2〜18.5 | 中央が上 |
| container | 10 | 0.400・0.556・0.333 | 9〜10 | 0 | 57.7〜58.4 | P2P が上 | 16.0〜17.1 | 中央が上 |

（中央 I_C は両方の窓で 28.33．平常の主の割合は 0.889〜0.923 で，持ち主の候補が入った割合 (o) と同じ値）

**ノイズか信号か**
- **H-A6F1 は信号だが，止めた間の割合にほとんど依らない構造の結果である**：I_P の最小 51.4 は I_C 28.33 の 1.8 倍．しかも I_P のうち止める時間の後（[45 秒, W]．約 43.7 秒）の部分だけで 38.9〜41.0（`posthoc_completion.json` の `integral_post_stop_only`）あり，それだけで I_C を超える．つまり止めた間の P2P の割合が 0 でも，中央が 45 ＋ 13.7 秒止まる仮定の下では「P2P が上」になる．p0007 E1 の限界 1（45 秒の仮定に依る）がそのまま当てはまり，主構成でも E1 の成立は P2P の障害への強さを示さない．
- **H-A6F2 の availability k = 1・3 の「P2P が上」は僅差で，中央の BM25 の作り直しの時間に依る**：窓 W0 ≈ 43.7 秒はほぼ全て止めた間なので，I_P_w0 ≈ 止めた間の割合 × 43.7 で，I_C を超える境は割合 ≈ 0.648．k = 3 の 0.659 は 44 問のうち約 0.5 問分しか上回らない．3 ラウンドが同じ値（0.659 ×3）なのは，同じ問を同じ順で流す決定的な系で，availability では選択も同じになるためで，問の標本の揺れ（44 問の二項の標準誤差 約 0.07）を含まない．したがって k = 3 の向きは問の集合を替えれば入れ替わりうる（k = 1 は約 2.5 問分の差）．さらに，中央の再起動が p0007 と同じ 1.4 秒（BM25 を保存しておく実装）なら W0 ≈ 31.4 秒で境は割合 ≈ 0.90 になり，8 条件の全てで「中央が上」になる（計算．未測定）．
- **availability の止めた間の割合は 3 ラウンドでほぼ同じ（範囲 0〜0.009）で再現性は高い**が，上のとおりこれは問の標本の不確かさを表さない．k = 10（0.468）が k = 6（0.433）より高い逆転は約 1.6 問分で，標本の揺れの中にある（信号とみなさない）．
- **container の止めた間の割合（0.33〜0.64）は登録の数え方の作り物が大きい（事後の分析で判明）**：問を聞いた時刻で数えるので，止めたノードへの要求が応答しないまま（`unreachable_request_timeout_s` 120 秒）待ち，再開（45.6〜45.8 秒）の後に締め切り 30 秒以内で終わった問も「止めた間に答えられた」に入る．終わった時刻で分けると，k ≥ 3 では止めた間に聞いた問で再開の前に答えた問は 0（3 ラウンドとも），k = 1 でも 0.12 だった．再開の後に答えた問の e2e の中央値は k ≥ 3 で 21.7〜24.9 秒（k = 1 は 13.5〜20.8 秒．平常 6.6〜7.7 秒）で，終わった時刻は再開の確認の約 4〜10 秒後に集まる．止めた間の始めに聞いた問は締め切りで落ち，8 本の流れが待ちで埋まるので，k ≥ 3 では約 6〜23 秒の間に新しい問がほとんど聞かれない（空の区間 1〜7 個．`fill_forward` で直前の値が入る）．したがって container の値は「止めた間に答えられる」ではなく「45 秒の停止と 30 秒の締め切りの組み合わせで，再開まで待てた問の割合」であり，締め切りか停止の時間を変えると大きく変わる．止めたノードを外す仕組みが無い限り，container の止めた間は実質 0 で，p0007 E1（0.03〜0.33．締め切り 5 秒）と同じ姿である．availability にも同じ数え方の偏りは少しある（終わりが再開の後の答えた問 6〜7 件）が，停止の終わり際に聞いた問が普通に終わる分が主で，割合の大小は変わらない．

**仮説との一致・不一致**
- 一致：(i) 止めた間の割合の平常に対する比は availability で 0.79・0.72・0.47・0.51（k = 1・3・6・10）と，p0007 E1（0.94・0.90・0.79・0.66）より大きく下がった．失敗は全て HTTP 502 で，止めた GPU の PC に生成を委託する台を選んだ問が全体として失敗する経路（`gather_or_cancel`）が実際に効いている．(ii) container は実質 0（上の事後の分析．k ≥ 3 で再開の前に答えた問 0）．(iii) H-A6F2 は container の全 k と availability の k = 6・10 で「中央が上」．(iv) 中央の再起動は BM25 を含めて 13.7 秒で，「数秒〜十数秒」の見込みどおり．
- 不一致：(i) availability の値は見込み (a) と (b) のどちらかに近いのではなく，全ての k で両者の間（ほぼ中点）にある．k = 1・3 の 0.70・0.66 は (b) 0.62・0.49 より高く，k = 6・10 の 0.43・0.47 は (a) 0.70・0.58 より低い．`closer_to` は中点のどちら側かを言うだけで，(a) か (b) の機構を支持する意味は無い．(b) は選択が止めた台を避けて選び直すこと（availability では止めた台は probe に答えない）を入れておらず低すぎ，(a) は委託の失敗を入れておらず高すぎる，と読める（推測）．(ii) H-A6F1 で container の k が大きいと「中央が上」になりうるとしたが，全条件で「P2P が上」．上のとおり 45 秒の仮定では構造上ほぼ決まっていた（事前の推測 27.5 は止めた後の P2P の時間を 31 秒と置いたが，実際の窓は 45 ＋ 13.7 ＋ 30 秒で止めた後が約 43.7 秒ある）．(iii) H-A6F2 を全 8 条件で「中央が上」としたが，availability の k = 1・3 は「P2P が上」．中央の再起動が BM25 の作り直しで 13.7 秒に延び，窓が長くなったため．
- 想定外の挙動：言語崩れ・発散・OOM は無し．止めたままのノード 0．`table_miss` は本番 0（smoke の 4 件は制御点の表が古かったため．直した後の smoke から 0）．

**判定（事前登録の規則．`verdict_original` は H-A6F1 の 8 条件が全て「P2P が上」・全体の E1 成立が真，H-A6F2 は availability k = 1・3 が「P2P が上」で残り 6 条件が「中央が上」（全 8 条件で P2P が上は偽）．書き換えていない）**：**採用**．成功条件 (1) G-T・G-TB・G-R を通過，(2) 有効なラウンド 3（≥ 2），(3) H-A6F1・H-A6F2 を規則で判定し H-A6F3 と併記の値を `verdict.json` に書いた，の全てを満たす（仮説の成否は条件にしていない）．値 `failure` を閉じ，次はレバー `d0009.A6_remeasure_main` の値 `join`．

**事前登録からの偏差・追加**
- (i) 止めた間の問を終わった時刻で分ける事後の記述（`scripts/d0009/a6f_posthoc_completion.py` → `results/d0009_a6_failure/posthoc_completion.json`）を phase 3 で足した．判定には使わず，`verdict.json` は変えていない．
- (ii) `sanitize_results.py` は `results.jsonl` を対象とするが，failure-run の出力に `results.jsonl` は無く（`failure.json` の `questions` は時刻・真偽・失敗の形だけで回答の本文を持たない），通す対象が無かった．質問文を含む `requester.log`・`start.log`（stale smoke を含む）は `.gitignore` で除かれており commit しない．
- (iii) 表の中間ファイル `results/d0009_a6_failure/table/partial.jsonl`（52 MB．216,000 組の質問文・doc_id・得点．sha256 da0a7a55…6fa2）と進捗の行だけの `table/run.log`（5.6 MB．43,000 行）は commit しない．理由：表の本体は data ディレクトリ（gpu4・制御点の `ce_table/holdout_owner.jsonl`．元は `holdout_owner.iter29.jsonl`）にあり，`scripts/d0009/a6f_owner_table_all.py` で作り直せる．GitHub の 50 MB の警告を超え，履歴から消せない．照合の結果は `table/table_check.json` に残す．

**主張できる範囲**：H の 288 問・主構成（R3′ の選択の経路）・p0007 E1 と同じ止め方と k で，(1) availability の止め方では，止めた間に答えられた割合は 0.70（k = 1）〜0.43（k = 6）で，平常（約 0.9）に対する下がりは p0007 E1 より大きい．失敗は全て止めた台か，止めた GPU の PC に生成を委託する台を選んだ問の HTTP 502 である．(2) container の止め方では，止めたノードを外す仕組みが無いので，止めた間に聞いた問は k ≥ 3 で再開の前に 1 つも答えられない．(3) 中央が 45 秒止まる仮定では全 8 条件で窓の積分は P2P が上（E1 成立）だが，これは止めた後の P2P の時間だけで決まる．中央が検出と同時に再起動する場合，availability の k ≤ 3 以外は中央が上で，その k ≤ 3 の向きも中央の再起動の 13.7 秒（BM25 の作り直し 12.2 秒）に依る．
**主張できない範囲**：正答率（採点していない），V2 の選ぶ候補での割合，GPU の PC を含まない止める集合，中央の cross-encoder・生成の再起動の時間，45 秒以外の停止時間（A5 の `central_outage_sweep`），問の集合を替えたときの k = 3 の H-A6F2 の向き．

**運用ルール 12**：C3 の記録（`p0007_*` の verdict・`p0007_e1_failure` 等）は読んだだけで書き換えていない．

**学び**
- **障害の割合を「聞いた時刻」で数えると，応答しない停止では締め切りの長さが再開まで待てた問を「止めた間に答えた」に入れてしまう**．締め切り 5 秒の p0007 E1 では表に出なかったが，生成を含む主構成で締め切りを 30 秒にすると container の値が 0.03〜0.33 → 0.33〜0.64 に見かけ上上がった．障害の測定では，問ごとに終わった時刻と止めた台の再開の時刻を比べる（`posthoc_completion.json` の形）か，締め切りを停止の時間より十分短くする．次の `join` の「答えられるまで」でも，時刻の基準（聞いた時刻か終わった時刻か）を事前登録で決める．
- **45 秒の仮定の下の窓の積分の比較は，P2P の止めた間の割合にほとんど感度が無い**（止めた後の 43.7 秒だけで I_C を超える）．E 軸で意味のある比較は，検出と同時の再起動の窓（H-A6F2）と止めた間の割合そのものである．中央の停止時間の閾値は A5 の `central_outage_sweep` で出すのが筋．
- **同じ問を同じ順で流す決定的な系では，ラウンドを重ねても問の標本の揺れは測れない**：availability の 3 ラウンドはほぼ同じ値で，Iteration 29 の処理量と同じく「系の再現性」は分かるが，閾値に近い条件（k = 3 の H-A6F2）の向きの確かさは別の問の集合でしか確かめられない．閾値の近くでは，二項の幅を併記する．
- **中央の再起動の費用は索引の構成で 10 倍変わる**：`fusion: rrf` の BM25 を読み込みのたびに作り直すと 1.4 → 13.7 秒．中央に有利・不利のどちらの仮定も実装の選択に依るので，中央の再起動を比較に使うときは何を作り直したかを併記する．

## Iteration 29: 主構成で負荷を同じ時間帯に交互に測り直したときの P2P と中央集約の処理量

**位置づけ**：レバー `d0009.A6_remeasure_main` の値 `load`（d0009 A6．backlog B102 (2)・要レビュー (a)）．p0007 D の負荷は cross-encoder による選択を加える前の構成で測り，再実行で大小が逆転した（P2P 0.581〜0.626 → 0.481〜0.497，中央 0.531〜0.537 → 0.522〜0.535 問/秒）．これを主構成（P2P は R3′ の選択の経路あり，中央は C1-RRF-CE）で，同じ時間帯に交互に流して測り直す．設計の判断は backlog B103．d0009 A6 に着手を書いた（運用ルール 9）．この節が事前登録である．rc-executor が，本番の実機の実行（smoke を除く）より前に commit・push する．

### 調査で分かったこと

- **手元の数値（同じ時間帯の交互の実行は既にある）**：Iteration 22（2026-11-07〜08）で P（P2P．`aggregate: max_score`・候補を保存）と C（C1-RRF-CE．再ランクは表を引く・生成は wafl509 の 1 枚）を H の全 2,862 問・parallel 30 で交互に 3 回ずつ流した．run_meta の始まりと終わりから求めた処理量は P 0.949・0.957・0.958，C 0.349・0.349・0.349 問/秒（C は 3 回とも壁時計 8,211 秒で同じ値なので，phase 2 で結果の行の時刻から確かめ直す）．Iteration 23 の P（N1）は 0.932・0.958 問/秒．同じ時間帯の同じ構成の揺れは 1〜3% で，p0007 D の時間帯をまたいだ揺れ（約 2 割）よりずっと小さい．ただしこれらは cross-encoder の計算を経路に含まない（P はオフラインで当てはめ，C は表を引く）．
- **cross-encoder を経路に入れた費用（p0007 F-6．廃止前の制御点の RTX 3060）**：質問者が 1 問 15 組（3 候補 × 5 通）を直列に採点すると，GPU が空いている時の処理量は 1.014 → 0.601 問/秒（比 0.593）．1 組 約 0.126 秒．中央の C1-RRF-CE は 1 問 50 組（`ce_table` の上位 50 通）を採点するので，同じ GPU なら採点だけで 1 問 約 6 秒（推測．未測定）になり，P2P より重い．p0007 D の中央はこの再ランクを持たない構成だった．
- **V2（主構成の選択．Iteration 28）の費用**：候補 1 件の検証 中央値 1.58 秒（p95 3.08．gpu4 の RTX 5090・並列 2），1 問 3 候補で逐次 約 4.7 秒．委託するなら委託先へ 1 問最大 15 通（E_any は質問者へ渡る集合と同じ 0.5498．Q）．質問者（wafl-ctrl5）に GPU が無く（運用ルール 8），wafl の 12 GB には生成の 8B と同時に載らない見積もり（B102 (b)）．
- **変動の大きい環境での比較の手順**：Abedi & Brecht（2017．"Conducting Repeatable Experiments in Highly Variable Cloud Computing Environments"．ICPE 2017．https://research.spec.org/icpe_proceedings/2017/proceedings/p287.pdf）は，1 回だけの試行や同じ条件を続けて流す試行は誤った結論を導きうるとし，各ラウンドの中で全ての条件を 1 回ずつ流し，ラウンドごとに順序を無作為に並べ替える「randomized multiple interleaved trials」（時間の区間をブロックとする乱塊法）を勧めている．p0007 D の逆転（他の研究者の GPU の使用）はまさにこの交絡で，A6 の「同じ時間帯に交互に」はこの手順に当たる．
- **再ランクの費用の公開値**：bge-reranker-v2-m3 は 100 組 約 90 ms・約 1,100 組/秒といった値が技術ブログ（localaimaster.com "Reranking & Cross-Encoders for RAG"．2026．superlinked.com の用語集も 50 組で 80〜120 ms）に出ているが，GPU・文の長さ・まとめ方の条件が書かれておらず，手元の 1 組 0.126 秒（長いメール本文・4 組ずつ・RTX 3060）と 2 桁違う．公開値は使わず，手元で測る（事実として扱わない）．RAGO（Jiang et al. ISCA 2025．arXiv:2503.14649）は RAG の提供で再ランク・書き換えの段が処理量を左右し，段ごとの資源の割り当てで処理量/チップが最大 1.5 倍変わると報告している（要旨の記述．本文は未確認）．

### 仮説

主構成の生成と取得の経路（cross-encoder の計算を表で除いた live の処理量）では，P2P（生成 3 回を 10 枚の GPU に分ける）は中央（生成 1 回を wafl509 の 1 枚）より高く，比は Iteration 22 と同じ 2.5〜2.8 倍になる．生成を 10 枚に分けた準集権（S）は P2P より高い（p0007 の L2 と同じ向き）．cross-encoder の計算を 1 枚の GPU の質問者に入れる見積もりでは，中央の方が 1 問の組が多い（50 対 15）ので，P2P との差はさらに開き，S の利点も採点で頭打ちになる（推測）．

### 単一レバー

**負荷の測定の構成**を，p0007 D の「選択を加える前の構成（test の 300 問）」から，**主構成（P2P は R3′ の選択の経路あり，中央は C1-RRF-CE，準集権は C1-RRF-CE の生成を 10 枚に分けたもの）**へ替え，同じ時間帯に無作為な順序で交互に流す．正答率は判定しない．

| 記号 | 構成 | 生成 | cross-encoder |
|---|---|---|---|
| **P** | P2P の主構成（`scripts/d0009/a3_config.py p` の条件）＋ `answer.aggregate: cross_encoder`・`retrieval.ce_scores: table`（ノードが候補ごとに文脈の上位 5 通を質問者へ返し，質問者は表の得点の最大で R3′ を選ぶ） | 受信箱ごと 3 回．wafl500〜509（CPU の専門家は委託） | 1 問 15 組を表で引く |
| **C** | C1-RRF-CE（`a3_config.py c` の条件．`retrieval.ce_scores: table`・`requester_llm` は wafl509） | 1 回．wafl509 | 1 問 50 組を表で引く（既存の `ce_table/holdout.jsonl`） |
| **S** | C に `experiment.central_generation: gpu_nodes`（p0007 D の `semi` と同じ形．生成を wafl500〜509 の 10 枚に分ける．`requester_llm` は置かない） | 1 回．10 枚に分ける | C と同じ表 |

- **cross-encoder を表で引く理由**：制御点の GPU は廃止され（運用ルール 8），制御点の CPU で cross-encoder を動かすことは名指しで禁じられている．質問者を GPU の PC に移すのは 1 台 1 役割（運用ルール 2）とぶつかる．表の得点は F-6 で実機の得点との差 0（300 問）で，選択・再ランクは質問と文書だけで決まる．したがって **live の処理量は「cross-encoder の計算を除いた，取得・文脈の受け渡し・選択・生成の経路」の値**で，採点の計算の費用は gpu4 の測定から別に見積もる（下の H-A6L3）．両側とも表を引くので条件はそろう．
- **V2 は経路に載せない**（B102 (a)．載せる GPU が無い）．P の live の選択は R3′ で，V2 の費用と委託の露出は記述として足す（H-A6V）．
- **追加だけの変更**：`retrieval.ce_scores: table` を `answer_mode: owner_answer`・`answer.aggregate: cross_encoder` でも使えるようにし（今は central_local と merge=cross_encoder だけ），候補の文脈の得点を (質問文, doc_id) の表 `ce_table/<split>_owner.jsonl`（新しいファイル．既存の `holdout.jsonl` は変えない）から引く．既定（`live`）の挙動は変えない．

### 固定する構成

EnronQA・`question_split: holdout`（H）・`experiment.question_limit: 2`（受信箱ごとの先頭 2 問．144 受信箱で **288 問**）・`parallel: 30`・`http_pool: per_node`・`retrieval.fusion: rrf`・質問者 1 台（wafl-ctrl5．`cluster.extra_requesters` は空）・30 台の専門家（C は wafl509 を外した 29 台）・llama3.1:8b（wafl500〜509．Ollama の設定は今のまま）・温度 0・種 12．P は `routing: bm25_probe`（D = 24・`bm25_weight` 2・`owner_score: fused_max`）・`owner_answer`・`owner_m: 3`・`llm.answer_prompt_format: fill_in`（UNKNOWN の除外なし）・`save_candidates: true`．各実行の前に全ノードを止め，config.yaml を条件に書き換えて `mise run deploy` からやり直す（運用ルール 7．Iteration 22 の `a3_chain.sh` の形）．実行の後は `git checkout -- config.yaml` で戻す．

### 実行の順序（事前に固定．Abedi & Brecht の無作為な交互の試行）

4 ラウンド × 3 条件 = **12 実行**．各ラウンドの中の順序は Python の `random.Random(12)` で `['P', 'C', 'S']` を 4 回 shuffle した結果で，結果を見る前に固定する：

| ラウンド | 順序 |
|---|---|
| r1 | P → S → C |
| r2 | P → C → S |
| r3 | S → C → P |
| r4 | S → C → P |

- 実行名は `results/d0009_a6_{p,c,s}_r{1..4}/`．各ラウンドの前に wafl500〜509 の GPU の空きを最大 2 時間待つ（`a3_chain.sh` と同じ）．待っても空かなければ流し，その旨を記録する（落とさない）．
- 失敗率 > 1% の実行は，そのラウンドの最後に 1 回だけ流し直す．流し直しても > 1% なら，そのラウンドを判定から除き記録する．それ以外の理由で流し直さず，ラウンドを足さない．
- 所要の見込み（推測）：P 約 5 分（0.95 問/秒），C 約 14 分（0.35），S 約 5〜10 分，deploy と待ちが各 10〜15 分で，合計 4〜6 時間．

### 採点の費用の測定（gpu4．運用ルール 14．実機の実行と並行してよい）

- **P の表と費用**：288 問の P の候補の文脈（`results/d0009_a3_p1` に保存した `context_doc_ids`．取得は決定的なので live の実行と同じ文書になる見込みで，G-CT で確かめる）を，`CrossEncoderReranker.scores`（同じ revision・4 組ずつ・候補ごとに別の呼び出し．live と同じ）で採点し，表 `<data_dir>/enronqa/ce_table/holdout_owner.jsonl`（gpu4 と制御点の両方に置く）を作る．このとき 1 問（3 回の呼び出し）の採点の時間 t_P を測る．
- **C の費用**：同じ 288 問の C の上位 50 通（`ce_table/holdout.jsonl` と同じ組）を同じ関数で採点し直して 1 問の時間 t_C を測る（既存の表は書き換えない．得点が表と |差| ≤ 1e−4 で一致することを確かめる）．
- 各 3 回測って中央値を使う．始める前と終えた後に `nvidia-smi` を記録する（他の研究者のプロセスには触れない）．
- **V2 の費用**は Iteration 28 の測定値（候補 1 件 1.58 秒・並列 2）を使い，新しく測らない．

### 判定の規則（`results/d0009_a6_load/verdict.json`．`verdict_original` は書き換えない）

記号：実行の処理量 **X = 成功した問の数 ÷（最後の問の終わり − 最初の問の始まり）**（結果の行の時刻から計算する．run_meta の時刻と食い違えば両方を書く）．ラウンド r の比 **q_r = X_A(r) / X_B(r)**．閾値 1.10 の根拠は，同じ時間帯の同じ構成の揺れ（Iteration 22・23 の P で 1〜3%）の 3 倍以上で，p0007 D の時間帯をまたいだ揺れ（約 2 割）よりは小さいこと．

- **H-A6L1（主．P 対 C）**：有効なラウンドの全てで q_r = X_P/X_C > 1.10 なら「P が高い」，全てで < 1/1.10 なら「C が高い」，全てで [1/1.10, 1.10] なら「同じ程度」，それ以外は「決まらない」．有効なラウンドが 3 未満なら「決まらない」．
- **H-A6L2（副．S 対 P）**：q_r = X_S/X_P で同じ規則（「S が高い」「P が高い」「同じ程度」「決まらない」）．
- **H-A6L3（採点を経路に入れた見積もり．記述．採否に使わない）**：採点を 1 枚の GPU で直列に行う質問者・中央の容量 X_ce = 1 / t（P は t_P，C・S は t_C）を gpu4 の値で出し，F-6 の RTX 3060 の 1 組 0.126 秒と gpu4 の P の 1 組の時間の比で RTX 3060 の値に換算した見込みも併記する（推測）．採点と生成が重なって進むと仮定して，X_est = min(X_live の中央値, X_ce) を P・C・S で出す．
- **H-A6V（V2 の費用と委託の露出．記述）**：V2 を経路に載せた場合の検証の容量（gpu4 の RTX 5090 1 枚・並列 2 で 1 問 3 件 × 1.58 秒から）と，委託先へ渡る文書（1 問最大 15 通．E_any 0.3698（H）・0.5498（Q））を，P の X_live・X_est と並べる．
- **併記**：各実行の e2e の p50・p95，`generate_s`・`ce_s`・`rerank_s` の中央値，1 問の要求の数，質問者へ渡った文書の数（P の `ce_docs_received`），質問者の CPU 使用率，GPU の PC ごとの生成の decode の ms/トークン，前後の `nvidia-smi`・`ollama ps`（8B が GPU に 100% 載っていたか）と他の研究者のプロセスの有無．他の研究者のプロセスがあったラウンドを除いた比は感度の記述だけにする．p0007 D の値（test・選択の前の構成）とは並べるが比べない（構成と質問が違う）．

### ゲート（満たさなければ判定の前に止まり，原因を記録する）

- **G-T（互換）**：`mise run check` が通る（既知の不安定な試験は B78 (c) のとおり記録）．`retrieval.ce_scores: live`（既定）の挙動と，C の表の再ランクの挙動が変わらない（既存の試験）．新しい組み合わせ（owner_answer・cross_encoder・table）の試験を足す：表に無い組は黙って補わずに例外（その問は失敗）．
- **G-CT（表の網羅）**：P の smoke（`question_limit` 1．144 問．1 回．判定に使わない）で，表に無い組による失敗が 0．
- **G-S（選択の一致）**：P の 4 回の実行の全てで，live の R3′ の選んだ候補の番号が `results/d0009_a3_p1_R3p` の同じ問と全問一致（`ce_max` の差 ≤ 1e−6 の同点は一致とみなす）．一致しなければ，候補の受信箱か文脈が違う問の数を記録して止める（表の作り方か取得の非決定性を疑う）．
- **G-C（中央の索引）**：C・S の上位 5 通の文書 ID が `results/d0009_a3_c1` の同じ問と一致する割合 ≥ 0.999（同点を許す．p0007 D9 と同じ）．
- **G-F（失敗）**：上の「失敗率 > 1%」の規則．

### 成功条件（このイテレーションの採用）

(1) G-T・G-CT・G-S・G-C を通過し，(2) 有効なラウンドが P・C・S のそれぞれで 3 以上あり，(3) H-A6L1・H-A6L2 を上の規則で判定し，H-A6L3・H-A6V と併記の値を `verdict.json` に書く．仮説の成否は採用の条件にしない（測定のイテレーション）．採用なら値 `load` を閉じ，次は `d0009.A6_remeasure_main` の値 `failure`．

### 期待効果（見込み．検証対象ではない）

X_live は P 0.9〜1.0，C 0.33〜0.37，S 0.8〜1.5 問/秒で，H-A6L1 は「P が高い」（q 約 2.5〜2.8），H-A6L2 は「決まらない」か「S が高い」．P の文脈の受け渡し（1 問 15 通の本文）による P の処理量の低下は Iteration 22 の P（0.95）の 5% 未満．H-A6L3 で，RTX 3060 相当の 1 枚の GPU の採点を入れると P は約 0.6 問/秒，C・S は約 0.15〜0.2 問/秒に下がり，S の利点は採点で消える（推測）．V2 を 1 枚の RTX 5090 で載せると約 0.4 問/秒が上限になる（推測）．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけ）

- `src/atrium/config.py` の `_check_ce_table`：`ce_scores: table` を，(central_local かつ merge=cross_encoder) に加えて (owner_answer かつ answer.aggregate=cross_encoder) でも許す．
- `src/atrium/paths.py`：`ce_table_owner(split)` → `ce_table/<split>_owner.jsonl`．
- `src/atrium/requester.py`：表の候補の採点（(質問文, doc_id) → 得点．表に無ければ例外）．`_candidate_ce_scores` は今 `CandidateScorer.scores(query, texts)` で文しか渡さないので，doc_id で引ける形を足す（例：表のときだけ `context_docs` の `doc_id` を渡す）．得点の最大の取り方・同点の扱いは live と同じ．
- `src/atrium/experiment.py` の `build_requester`：`ce_scores: table` のとき，P の `candidate_scorer` を表にし，`CrossEncoderReranker` を読み込まない（制御点に GPU が無いので CPU で読み込ませない）．
- 表の作成と費用の測定：`scripts/d0009/a6_owner_table.py`（gpu4．288 問．t_P・t_C の 3 回の測定と C の表との一致の確かめ）．
- 実行：`scripts/d0009/a6_config.py`（p・c・s．`a3_config.py` を元に `question_limit` 2 と P の `aggregate: cross_encoder`・`ce_scores: table`，S の `central_generation: gpu_nodes` を書く）と `scripts/d0009/a6_chain.sh`（上の順序の 12 実行．`a3_chain.sh` と同じ GPU の待ち・記録）．S の設定が `config.py` の検査で拒否されるなど組めない場合は，S を落とし（H-A6L2 は「未測定」），P・C だけで続けて記録する．
- 集計：`scripts/d0009/a6_verdict.py` → `results/d0009_a6_load/verdict.json`・`load.json`．results は `sanitize_results.py` を通してから commit する．既存の results（運用ルール 12 の記録を含む）は変えない．

### 実機の実行の要約（phase 2．rc-executor．解釈は phase 3）

- 事前登録は `bf9bc5b` で commit・push した後に本番を流した．実装は `2683b6a`，結果は `6231b8e`．12 実行（P・C・S × 4 ラウンド，288 問，順序は事前登録どおり）は全て失敗 0・exit 0．ゲート G-T（既知の不安定な試験 1 件は単体で 3 回通過）・G-CT・G-S（288/288）・G-C（288/288）・G-F は通過．
- 処理量 X（問/秒．run_meta の壁時計）の 4 ラウンド：P 1.3207・1.3193・1.3218・1.3202，C 0.4270・0.4271・0.4291・0.4303，S 3.0361・3.1355・3.0161・3.0324．比 X_P/X_C は 3.068〜3.093，X_S/X_P は 2.282〜2.377（規則の機械的な出力は「P が高い」「S が高い」）．
- 採点の費用（gpu4．RTX 5090）：t_P 中央値 0.2024 秒/問（15 組），t_C 0.6695 秒/問（50 組）．V2 の容量 0.4219 問/秒．詳細は `results/d0009_a6_load/{verdict,load}.json`・`table/cost.json`．
- 留意：実機の P の処理量に cross-encoder の計算は入らない（表を引く）．C の X 0.428 は Iteration 22 の 0.349（2,862 問）より高く，288 問との違いの可能性．

### Iteration 29 実行済み：分析・考察（2026-11-09．research-cycle の phase 3．判定：採用（H-A6L1「P が高い」・H-A6L2「S が高い」．有効なラウンドは P・C・S とも 4）．値 `load` を閉じ，次は値 `failure`）

**変更**：事前登録（commit bf9bc5b）のとおり，P（P2P の主構成．R3′ の選択の経路あり．`answer.aggregate: cross_encoder`・`retrieval.ce_scores: table`）・C（C1-RRF-CE）・S（C の生成を wafl500〜509 の 10 枚に分ける）を，H の 288 問（`question_limit: 2`）・parallel 30 で 4 ラウンド，`random.Random(12)` で固定した順序で交互に実機で流した（実装 2683b6a・結果 6231b8e）．cross-encoder の得点は両側とも表を引いた（P は追加だけの `ce_table/holdout_owner.jsonl`）．採点の計算の費用は gpu4 で別に測った．正答率は判定していない．

**結果**（`results/d0009_a6_load/{verdict,load}.json`・`table/cost.json`）
- **ゲート**：G-T（既知の不安定な試験 1 件は単体で 3 回通過）・G-CT（表に無い組による失敗 0）・G-S（4 回とも 288/288 が `d0009_a3_p1_R3p` と一致）・G-C（C・S の 8 回とも上位 5 通が 288/288 一致）・G-F（12 実行とも失敗 0）を全て通過．GPU の待ちは全ラウンドで不要（`gpu_wait_result: none`），前後の `nvidia-smi` に他の研究者のプロセスは 0，`ollama ps` で 8B が GPU に載り切らない例も 0．したがって「他のプロセスを除いた感度」の比は本体と同じ値．

| 条件 | X（問/秒．r1〜r4） | 中央値 | e2e p50 / p95（秒） | 生成 p50（秒） | 1 問の要求の数 |
|---|---|---|---|---|---|
| P | 1.3207・1.3193・1.3218・1.3202 | **1.3205** | 17.1〜17.8 / 40.0〜40.3 | 16.9〜17.4 | 27 |
| C | 0.4270・0.4271・0.4291・0.4303 | **0.4281** | 68.7〜69.4 / 80.5〜81.0 | 68.7〜69.3 | 1 |
| S | 3.0361・3.1355・3.0161・3.0324 | **3.0342** | 6.2〜6.9 / 24.7〜28.3 | 6.2〜6.8 | 1 |

- **主 H-A6L1（P 対 C）**：q_r = X_P/X_C は 3.093・3.089・3.081・3.068 で，全ラウンド > 1.10 で **「P が高い」**．
- **副 H-A6L2（S 対 P）**：q_r = X_S/X_P は 2.299・2.377・2.282・2.297 で，全ラウンド > 1.10 で **「S が高い」**．
- **併記**：質問者の CPU 使用率（run_meta の `requester_cpu_util`）は P 0.12，C 0.40，S 2.55〜2.66．decode の速さは GPU の PC ごとに 16.3〜17.4 ms/トークンで，P と S でほぼ同じ．P の質問者へ渡った文書は 1 問 15 通（`ce_docs_received`），表を引く時間（`ce_s`）は中央値 0.6 ms．
- **H-A6L3（採点を経路に入れた見積もり．記述）**：gpu4（RTX 5090）の t_P 0.2024 秒/問（15 組）・t_C 0.6695 秒/問（50 組．既存の表との差 0.0）から X_ce は P 4.94・C/S 1.49 問/秒で，X_est = min(X_live, X_ce) は **P 1.32・C 0.43・S 1.49**（S だけが採点で頭打ちになり，S/P は 2.30 → 1.13）．RTX 3060 の 1 組 0.126 秒（F-6）へ換算すると X_ce は P 0.53・C/S 0.16 で，X_est は **P 0.53・C 0.16・S 0.16**（P が C・S の約 3.3 倍．推測）．
- **H-A6V（V2 を経路に載せた場合．記述）**：1 枚の RTX 5090・並列 2 で 1 問 3 件 × 1.58 秒から，検証の容量は 0.422 問/秒．採点を gpu4 相当とした P の X_est 1.32 に V2 を足すと上限は **0.42 問/秒で，C の 0.43 と同じ程度**になる．委託するなら委託先へ 1 問最大 15 通（E_any は H 0.3698・Q 0.5498）．

**ノイズか信号か**：同じ条件の 4 ラウンドの揺れは，P で範囲 0.19%（1.3193〜1.3218），C で 0.8%（0.4270〜0.4303．ラウンドの順に単調にわずかに増える），S で 4.0%（r2 の 3.1355 だけが高い）だった．Iteration 22・23 の同じ時間帯の揺れ（1〜3%）と同じか小さく，閾値 1.10 の根拠（揺れの 3 倍以上）は今回の揺れに対しても保守的である．比の最小値は P/C 3.07・S/P 2.28 で閾値の 2〜3 倍離れ，4 ラウンドの比の範囲（P/C 0.025・S/P 0.095）も比そのものに比べて十分小さい．他の研究者のプロセスは全ラウンドで 0 で，p0007 D の逆転の原因（GPU の共有）はこの測定では効いていない．したがって両方の大小は信号と判断する．事前登録は「結果の行の時刻」を X の定義にしたが，`verdict.json` の本体は run_meta の壁時計で計算していた（偏差．下記）．行の時刻（`x_log`）で計算しても P 1.312〜1.314・C 0.427〜0.430・S 3.017〜3.137 で差は 0.6% 以内，判定は同じ（`using_x_log_instead`）．

**仮説との一致・不一致**
- 一致：H-A6L1 の向き（P が高い）と H-A6L2 の向き（S が高い）．S/P 2.3 は p0007 D の L2（生成を 10 台に分けた中央は P2P の約 2.4 倍）とほぼ同じ値を，選択の経路を加えた主構成で再現した．採点を RTX 3060 相当の 1 枚に置く見積もりで S の利点が消え，P が最も高くなる見込み（P 約 0.6・C/S 約 0.15〜0.2 の見込みに対し 0.53・0.16）も一致した．V2 を 1 枚の RTX 5090 に載せた上限 約 0.4 も見込みどおり．
- 不一致：(i) **水準が見込みより高い**．P 1.32（見込み 0.9〜1.0），C 0.43（0.33〜0.37），S 3.03（0.8〜1.5）で，いずれも範囲の外．P/C も 3.08 で見込みの 2.5〜2.8 を超えた．Iteration 22（全 2,862 問）は P 0.95・C 0.349 で，今回の 288 問（受信箱ごとの先頭 2 問）は P で 1.39 倍・C で 1.23 倍速い．質問の集合が違う（受信箱ごとの先頭の問の文脈が短い・回答が短い，または 288 問の短い実行で最後の待ちの比重が違う）可能性があるが，確かめていない．したがって **水準（問/秒）は 288 問の値として読み，Iteration 22 や p0007 D の値とは並べても比べない**．比べられるのは同じ時間帯・同じ質問の条件どうしの比だけである．(ii) S は見込みの上限の約 2 倍だった．
- 想定外の挙動：無い（言語崩れ・失敗・OOM は 0）．

**比の仕組み（推測．記述）**：3 条件とも律速は生成で，e2e の p50 は生成の p50 とほぼ同じ（P 17.5 対 17.2，C 69.0 対 68.9，S 6.8 対 6.8 秒）．GPU 1 枚あたりの生成の処理量に直すと，P は 288 × 3 回 ÷ 218 秒 ÷ 10 枚 = 0.40 回/秒・枚，C は 288 ÷ 674 秒 ÷ 1 枚 = 0.43，S は 288 ÷ 95 秒 ÷ 10 枚 = 0.30 で，枚あたりはほぼ同じ水準である．そのため P/C は「枚数の比 10 ÷ 1 回あたりの生成の数の比 3 = 3.33」に近い 3.08，S/P は「生成の数の比 3」より小さい 2.3 になる．S の枚あたりが低いのは，parallel 30 を 10 枚に分けると 1 枚あたりの同時の要求が 3 で，P（30 問 × 3 回 = 1 枚あたり 9）より GPU のまとめ処理が効かないためと考えられる（未検証）．S の値は parallel 30 の条件の値で，parallel を上げると S/P はさらに開く見込みがある．S の質問者の CPU 使用率（2.6）は C（0.40）の約 6.5 倍で，parallel を上げると中央の取得・再ランクの CPU が次の律速になりうる（未検証）．

**判定（事前登録の規則．`verdict_original` は H-A6L1「P が高い」・H-A6L2「S が高い」・有効なラウンド P 4・C 4・S 4．書き換えていない）**：**採用**．成功条件 (1) G-T・G-CT・G-S・G-C を通過，(2) 有効なラウンドが各 4（≥ 3），(3) H-A6L1・H-A6L2 を規則で判定し，H-A6L3・H-A6V と併記の値を `verdict.json` に書いた，の全てを満たす．値 `load` を閉じ，次はレバー `d0009.A6_remeasure_main` の値 `failure`．

**事前登録からの偏差**
- (i) X の主の計算が run_meta の壁時計（`x_meta`）だった（事前登録は結果の行の時刻）．行の時刻での値も `load.json` の `x_log` と `verdict.json` の `using_x_log_instead` に書いてあり，判定は同じ．`verdict_original` は書き換えない．
- (ii) Iteration 22 の C の壁時計が 3 回とも 8,211 秒で同じだった件を「phase 2 で結果の行の時刻から確かめ直す」としていたが，その確かめの記録は無い（今回の判定には使わない）．今回の C は run_meta と行の時刻の差が 0.03 秒以内で，壁時計の記録は正しく取れている．

**V2 が実機の経路に載っていないことの限界（運用ルール 11 の併記）**：今回の P の live の選択は R3′（cross-encoder の得点の最大を表から引く）で，Iteration 28 から主構成の選択である V2（Gemma 4 12B の検証を足した回帰）は経路に無い．質問者（wafl-ctrl5）に GPU が無く，検証の LLM は wafl の 12 GB の GPU で生成の llama3.1:8b と同時に載らない見積もりのため（B102 (b)）．したがって「P が C の約 3.1 倍」は **R3′ の選択の経路で，cross-encoder の計算を除いた値**であり，主構成（V2）の処理量は，検証を 1 枚の RTX 5090 に置くと約 0.42 問/秒が上限（C と同じ程度）という見積もりしか言えない．検証を複数の GPU に分ければ上限は上がるが，置き場所の設計（d0009 B2 と同じ問題）が先に要る．

**主張できる範囲**：H の 288 問・parallel 30・同じ時間帯に交互に流した条件で，cross-encoder の計算を表で除いた経路の処理量は，P2P（R3′ の選択の経路あり）が中央 C1-RRF-CE の約 3.1 倍（4 ラウンドとも 3.07〜3.09），生成を 10 枚に分けた準集権が P2P の約 2.3 倍（2.28〜2.38）である．p0007 D の再実行で起きた大小の逆転は，他の研究者の GPU の使用が無い時間帯の交互の測定では起きなかった．
**主張できない範囲**：(i) 採点（cross-encoder）・検証（V2）の計算を含めた実機の処理量（見積もりだけ）．特に「採点を 1 枚の GPU に置くと S の利点が消え P が最も高い」は gpu4 の測定と F-6 の換算からの推測である．(ii) 288 問以外の質問・parallel 30 以外の負荷での比（S/P は parallel に依存する見込み）．(iii) 問/秒の水準を Iteration 22・p0007 D と比べること．(iv) 正答率（判定していない）．

**運用ルール 12**：C3 の記録（p0007_* の verdict 等）は読んでも書いてもいない．追加は `results/d0009_a6_load/` と `results/d0009_a6_{p,c,s}_r{1..4}/`・smoke だけ．

**学び**
- **交互の無作為な順序の測定は，GPU の共有が無い時間帯ではラウンドの揺れが 1% 前後に収まる**：P の 4 回の範囲は 0.19%，C は 0.8% で，閾値 1.10 は今回の大きさの差には十分すぎるほど保守的だった．大小が逆転するのは共有の使用（p0007 D）で，同じ時間帯に交互に流す・他のプロセスを記録する手順は今後の負荷の比較（A6 の残りの値・B1・B2）でもそのまま使える．
- **288 問の短い実行の問/秒は，全問の実行の問/秒と水準が違う**：同じ構成の P で 1.32 対 0.95．負荷の比較は条件どうしの比で行い，水準を別のイテレーションの値と並べるときは質問の集合と実行の長さを必ず併記する．
- **処理量の比は「GPU の枚数 ÷ 1 問あたりの生成の数」と 1 枚あたりの同時の要求の数でほぼ説明できる**：P2P の主構成は 1 問 3 回の生成を払う代わりに 10 枚を使い，中央 1 枚の約 3 倍になる．準集権は 1 問 1 回の生成で 10 枚を使うので常に P2P より速いが，parallel が小さいと枚あたりのまとめ処理が効かない．採点・検証のように 1 か所に集まる計算が入ると，そこが律速になり比が入れ替わる（推測）．負荷の結論は「どこに GPU を置くか」の前提と一緒にしか言えない．
- **phase 2 の実行の要約の追記で直前のイテレーションの見出しを上書きした**：Iteration 28 の見出し行（`## Iteration 28: …`）が，Iteration 29 の「実機の実行の要約」の追記で置き換わっていた．phase 3 で見出しを戻した．journal のローテーションは見出しの数で動くので，節の末尾へ追記するときは次の見出し行を old_string に含めない．

## Iteration 28: LLM で回答の裏付けを確かめて選んだときの正答率・作り話・露出

**位置づけ**：レバー `d0009.B3_owner_and_selection` の値 `answer_verification`（回答の検証）．Iteration 25 の評価で追加し（backlog B88），Iteration 26 のテーマ替えで保留し（B89），Iteration 27 の棄却で再開した（B100）．事前登録の申し送りは B88 (a)〜(f)．設計の判断は backlog B101．d0009 B3 に着手を書いた（運用ルール 9）．この節が事前登録である．rc-executor が，dev の検証の得点を計算する前（試験用の数問の smoke は除く）に commit・push する．

### 調査で分かったこと

- **手元の数値（選択の余地．Iteration 25）**：dev（2,948 問．qwen3:8b の印 `results/d0009_b3s_dev/candidate_judgements.jsonl`）の R3′ は 0.7229，候補のどれかが正解の割合（天井）は 0.750 で，差は 80 問（+0.027）．回答の文字列の特徴量を足したロジスティック回帰（S3）は +0.0034（37 : 27）で，効いたのはほぼ「書かれていない」型の表現（係数 −2.98）だけだった．回答を入れた cross-encoder（S1 −0.039・S2 −0.227）は，作り話にも高い得点を付けて選択を悪くした．どの特徴量も「文脈が回答を支えるか」を直接は見ていない．
- **Iteration 27 の観察**：llama3.1:8b に理由を述べさせると，持ち主でない受信箱の候補の 33%（100/304）が答えを探し続けて上限まで達し，持ち主の候補ではほぼ起きない（1/146）．文脈に答えがあるかどうかは LLM から見分けやすい性質であることを示す（推測．採否の根拠にしない）．
- **下書きを検証の得点で選ぶ形**：Speculative RAG（Wang et al. 2024．arXiv:2407.08223）は，文書の部分集合ごとに作った下書きを，汎用の LM が「根拠が回答を支えるか」を問う自己反省のプロンプトの Yes の確率（self-reflection score）と自己整合の得点で選ぶ．追加の学習を要さず，自己反省の得点を除くと TriviaQA で約 2.0 pt・PubHealth で約 0.8 pt 下がると報告されている（論文の除去実験．二次の要約 liner.com の review でも同じ値）．受信箱ごとに文脈を作り 1 つを選ぶ主構成は，この形に当たる．
- **支えの判定を出力の得点にする形**：Self-RAG（Asai et al. 2024．ICLR 2024．arXiv:2310.11511）は，回答の区切りごとに「文書が回答を支えるか」（ISSUP：fully / partially / no support）の反省トークンを出し，その確率を区切りの順位づけの得点に入れる．同じ考えを，学習なしの LLM の Yes / No の確率で近似する．
- **文書による裏付けの検証器**：LLM-AggreFact（Tang, Laban & Durrett 2024．"MiniCheck: Efficient Fact-Checking of LLMs on Grounding Documents"．EMNLP 2024．https://llm-aggrefact.github.io）は，文書と文が与えられて文が文書に支えられるかを当てる 11 のデータセットの集まりで，Bespoke-MiniCheck-7B（平均 77.4．CC BY-NC 4.0）・MiniCheck-Flan-T5-L（0.8B・MIT．75.0）など小さな専用の検証器が大きな汎用 LLM と並ぶと報告している．ただし評価は「文」が単位で，質問への回答（短い断片）を検証する形ではない．
- **Ollama の対数確率**：Ollama は v0.12.11 から `/api/chat` で `logprobs`・`top_logprobs` を返す（Ollama の文書 "Generate a chat message"．https://docs.ollama.com/api/chat）．
- **gpu4 での確かめ（phase 1．判定に使わない）**：判定の container（Ollama 0.35.1．127.0.0.1:11436）に取り込み済みの `gemma4-12b-it-qat` に，`think: false`・温度 0・`num_predict` 1・`top_logprobs` 5 で人工の 2 例（支えあり・支えなし）を問うと，最初のトークンはそれぞれ `Yes`（logprob −0.0098．`No` は −4.63）・`No`（−2e−6．`Yes` は上位 5 に無い）で，思考の印（`<|channel>`）は −14 未満だった．追加の取得は無い．GPU は他の研究者のプロセス（10.5 GB）と qwen3:8b（9.7 GB）と共存し，`keep_alive: 0` で外した．

### 仮説

保存した 3 候補のそれぞれについて，検証の LLM に「質問者へ渡る同じ上位 5 通の文脈が回答を支えるか」を問い，その Yes の得点で選ぶと，R3′ が見落とす「持ち主以外の受信箱のもっともらしい作り話」を避けられ，dev で +0.006〜+0.015（天井までの 80 問のうち純 18〜45 問），Q で +0.004〜+0.012 正答率が上がる．作り話の割合は下がり，質問者へ渡る文書は変わらないので露出（E_any）は変わらない．

### 単一レバー

**保存した 3 候補から最終回答を 1 つ選ぶ規則**を，R3′（`ce_max` の最大．UNKNOWN の除外なし）から，**dev だけで次の 2 つから選んだ 1 つ**へ替える．候補の回答そのもの（持ち主の特定・m = 3・生成・プロンプト fill_in）と，質問者へ渡る文書は変えない．`config.yaml` は変えない（保存した候補へのオフラインの当てはめ）．

| 記号 | 中身 | 学習 |
|---|---|---|
| 基準 R3′ | `ce_max` の最大 | なし |
| V1 | 検証の得点 `v` の最大．`v` の差 ≤ 1e−6 は同点とし，`ce_max` の大きい方，さらに同点なら候補の並びの先の方 | なし |
| V2 | Iteration 25 の S3 の 10 特徴量（定義・標準化・正規表現は Iteration 25 の固定のまま）に，1 問の中で標準化した `v` を足した 11 個のロジスティック回帰（L2・C = 1.0・種 12・`class_weight` なし）．1 問の中で予測の確率が最大の候補 | dev |

- **検証の LLM（B88 (a)）**：`gemma4-12b-it-qat`（`google/gemma-4-12B-it-qat-q4_0-gguf` rev 29d0977．Iteration 27 で gpu4 の判定の container に取り込み済み．追加の取得は無い）．選んだ理由：生成（llama3.1:8b．Meta）とも判定（qwen3:8b．Alibaba）とも開発元が違い，判定モデルの好みを選択が真似る恐れ（Panickssery, Bowman & Feng 2024．arXiv:2404.13076）を設計の上で避けられる．開発元の公式の重みで，運用ルール 15 を満たす．llama3.1:8b は gpu4 に無い（B100 (c)）．退けた候補：Bespoke-MiniCheck-7B（CC BY-NC，新しい取得と実行環境が要る），MiniCheck-Flan-T5-L（文の単位の検証器で，質問と短い回答の組の形に合わない．新しい実行環境が要る），qwen3:8b・qwen3:14b（判定と同じ系統）．Gemma 4 が fill_in の生成で書き写しを止めなかったこと（Iteration 26）は生成の文面の問題で，ここでは 1 トークンしか出させないので関係しない．
- **入力（B88 (b)）**：各候補の `context_doc_ids`（R3′ の cross-encoder と同じ上位 5 通．質問者へ渡る文書）を `prompts.format_context` と同じ並べ方で文脈にする．回答は保存した候補の `answer`（`sanitize_results.py` を通した後の文字列．Iteration 25 の S1・S2 と同じ．書き写しを省略した候補の数を記録する）．
- **検証のプロンプト（固定．user の 1 通．system は無し．文面の sha256 は phase 2 で計算して試験で固定し，この節の追記に書く）**：

```text
Emails:
{context}

Question: {question}
Proposed answer: {answer}

Is the proposed answer to the question fully supported by the emails above? Answer with Yes or No only.
```

- **呼び出し**：`/api/chat`，`think: false`・温度 0・`seed` 12・`num_predict` 1・`num_ctx` 16384・`logprobs: true`・`top_logprobs` 20．
- **得点**：最初のトークンの `top_logprobs` から，前後の空白を除き大文字小文字を区別せずに `yes` に当たるトークンの対数確率の logsumexp を ℓ_Y，`no` に当たるものを ℓ_N とし，**v = ℓ_Y − ℓ_N**．片方が上位 20 に無いときは，上位 20 の最小の対数確率を代わりに使う（上限の値）．両方とも無い，または文脈長の超過などで得点が無い候補は v = −∞（選ばれにくい側）とし，数を記録する．文字列の解析には頼らない．
- **候補を増やさない（B88 (c)）**：dev で比べるのは V1・V2 の 2 つだけ．プロンプト・得点の定義・検証の LLM は dev を見て変えない．

### 固定する構成（Iteration 22 の P と同じ）

`scripts/d0009/a3_config.py p` の条件：EnronQA・`routing: bm25_probe`（D = 24・`bm25_weight` 2・`owner_score: fused_max`）・`answer_mode: owner_answer`・`owner_m: 3`・`retrieval.fusion: rrf`・UNKNOWN の除外なしの通常のプロンプト（`llm.answer_prompt_format: fill_in`）・`answer.aggregate: max_score`・`save_candidates: true`・`http_pool: per_node`・`parallel: 30`・質問者 1 台（wafl-ctrl5）・30 台の専門家・llama3.1:8b（wafl500〜509）・温度 0・種 12．判定モデルは qwen3:8b（gpu4．Q4_K_M・温度 0・`think: false`．Iteration 22〜27 と同じ．過去の数値と並ぶ）．
- **運用ルール 11 の併記（B88 (f)）**：基準（R3′）も新しい規則も保存した候補へのオフラインの当てはめである．R3′ の実機の選択との一致を確かめた範囲は `p0007_f6_agree` の 300 問と Iteration 22 の G2．質問者（wafl-ctrl5）に GPU が無いので，新しい規則は実機の経路に載せない．載せる費用（候補ごとに 1 回の prefill と 1 トークンの生成）は gpu4 の測定値で記録する．

### 質問集合（運用ルール 10）

- **選ぶ**：dev（2,948 問．候補は `p0007_a6_dev`，印は `results/d0009_b3s_dev/candidate_judgements.jsonl`）だけ．dev は R3′・S1〜S4 の値を Iteration 25 で見ているが，検証の得点の値は一度も見ていない．
- **判定**：**Q = H ∪ H2**（5,669 問）．H の候補は `d0009_a3_p1`（Iteration 22．候補の全件が採点済み），H2 の候補は `d0009_m1_h2_base`（Iteration 26 の base．固定する構成と同じ設定で実機で流したもの．R3′ の最終回答だけ採点済みで 0.7296 を Iteration 27 で見た．新しい規則の値は見ていない）．Iteration 25 で計画した H2 の実機の実行（`d0009_b3s_h2_base`）は，同じ設定の候補が既にあるので流さない．新しい規則が選んだ回答で未採点のものだけを qwen3:8b で採点する．
- H の残りの 4 回（`d0009_a3_p2`・`p3`・`d0009_a1_n1_r1`・`n1_r2`）への当てはめは記述だけ（時間の許す範囲）．

### 採点と計算（gpu4．運用ルール 14．実機は使わない）

| 順 | 中身 | 件数 | 条件 |
|---|---|---|---|
| 1 | smoke：dev の先頭 20 問の候補の検証（G-V の形の確かめ．判定に使わない） | 約 60 | G-T の後 |
| 2 | dev の候補の検証の得点 → `results/d0009_b3v_dev/verify_features.jsonl` | 8,844 | 事前登録の push の後 |
| 3 | dev の V1・V2・R3′ の正答率 → G-D | − | 2 の後 |
| 4 | H・H2 の候補の検証の得点（`results/d0009_a3_p1/`・`d0009_m1_h2_base/` の写しではなく，新しい `results/d0009_b3v_h/`・`d0009_b3v_h2/` に書く） | 約 17,000 | G-D・G-D′ の後 |
| 5 | 選んだ規則の Q への当てはめ，未採点の最終回答の qwen3:8b の採点，作り話の 3 分類 | 数百〜約 3,000 | 4 の後 |

- gpu4 の GPU は共有．始める前と終えた後に `nvidia-smi` と `ollama ps` を記録する（他の研究者のプロセスには触れない）．qwen3:8b と gemma4 は合わせて約 19 GB で，2026-11-08 の時点の他のプロセス（10.5 GB）と共存できる．載らなければ待つ．wafl の GPU は使わない（Iteration 25 で wafl の Ollama の起動が権限の分類器に拒否された）．
- 所要の見込み：1 件の prefill を 0.5〜1.5 秒として，dev 1.5〜4 時間，H・H2 3〜7 時間（記述．超えても止まらない）．

### 判定の規則（`results/d0009_b3_verify/verdict.json`．`verdict_original` は書き換えない）

記号：**Δ = acc(new) − acc(R3′)**（同じ候補の上の 2 つの選択．qwen3:8b の判定．失敗・判定不能・候補なしは不正解．分母は質問集合の全問）．

- **検出できる差の大きさ（先に書く）**：Iteration 25 で，同じ候補の上の選択の比較では，選ぶ候補が変わっても正誤が食い違う問は少なかった（dev で 64 問）．検証の得点は R3′ と違う情報を見るので，食い違いを dev で 80〜150 問，Q で 150〜300 問と見込み，**Q の対応ありの 95% の区間の半幅は 1.96·√(b + c)/n ≈ 0.0042〜0.0060**．dev の b + c は G-D の段で数えて記録する．
- **区間**：(1) 問の対応ありのブートストラップ（10,000 回・種 12．Iteration 22 の作り方 1），(2) 分散の分解（作り方 2．σ²_u,P = 1.63e−7 を両側に足す）．
- **H-B3v（正答率．主．Q）**：(1)(2) の両方の下端 > 0 なら「改善」，両方の上端 < 0 なら「悪化」，それ以外は「決まらない」．併記：McNemar の b : c・正確検定の p（`atrium compare` と同じ計算），H と H2 に分けた Δ，区分 (a)(b)(c) の割合・正答率（d0007 §4.1 の定義），天井（H のみ．H2 は候補の全件を採点していないので出さない）．
- **H-B3vf（作り話．記述と取り込みの条件）**：選んだ回答を A2 の 3 分類（`atrium abstain-judge`・`fabrication-eval`．Iteration 21 の規則とプロンプト．qwen3:8b）に分け，作り話の割合を R3′ と new で出す（対応ありのブートストラップ区間）．人手での確かめは，2 つの規則で選んだ回答が違う問から 30 件（種 12）を agent が見て，判定モデルの正誤・3 分類との一致を記録する（記述）．
- **H-B3ve（露出．記述）**：`multi_requester_eval.exposure`（N = 1）で E_any を R3′ と new で出す（分母 73,772）．同じ文書しか使わないので同じ値になることを確かめる．ただし，GPU の無い質問者が検証を GPU の PC へ委託する配備では，候補の上位 5 通（最大 15 通）が委託先へ渡る．この追加の露出は d0009 A4 の数え方の範囲として，委託先へ渡る文書の重複なしの数を記述する（判定に使わない）．公開情報・probe は変えないので，推定されやすさ（top-1 0.726）は不変として記録する．
- **H-B3vc（費用．記述）**：候補 1 件の `prompt_eval_count`・`total_duration` の中央値と p95（gpu4・RTX 5090）．
- **診断（記述．採否に使わない）**：dev の候補の正しさに対する `v` と `ce_max` の AUROC を，全候補・持ち主の候補・持ち主でない候補に分けて出す．
- **主構成への取り込み**：H-B3v が「改善」で，かつ作り話の割合の増分（new − R3′）≤ +0.005 のときだけ，選んだ規則を以降の d0009 の主構成の選択にする（V2 なら `results/d0009_b3_verify/answer_verifier_selector.json` の重みを固定）．それ以外は R3′ のまま．

### ゲート（満たさなければ判定の前に止まり，原因を記録する）

- **G-T（互換）**：既存の `select-eval`・`select-features`・`answer-select-eval` の出力が今と同じ（新しい欄・ファイル・規則は追加だけ），`mise run check`（既知の不安定な試験は B78 (c) のとおり記録）．検証のプロンプトの文面の sha256 を試験で固定する．
- **G-R（退行）**：新しいコードで計算し直した R3′ の選択が，`results/d0009_a3_p1_R3p` と H の全問一致，dev の R3′ の正解数が 2,131（qwen3:8b の印）と一致．S3 の dev の値 2,141 が再現すること．同点の許し方は Iteration 25 と同じ（`ce_max` の差 ≤ 1e−6）．
- **G-V（検証の形．dev）**：dev の候補のうち，得点が無い候補（`yes`・`no` のどちらも上位 20 に無い，文脈長の超過，失敗）が ≤ 1%．最初のトークンが `yes`・`no` のどちらでもない候補の割合を記録する．満たさなければ「棄却（検証の LLM が Yes / No で答えない）」とし，プロンプトを変えて流し直さない．
- **G-D（dev の選択．H・H2 に進むか）**：V1・V2 の dev の正答率を全て `results/d0009_b3_verify/verify_dev.json` に残す．選び方：dev の正答率（V2 は受信箱で束ねた 5 分割の交差検証の外側の予測）が最大のもの．最大との差が 0.002 以内なら V1（学習なし）を優先する．ただし **V2 を選べるのは V2 の dev の正答率が S3（0.7263．Iteration 25 の同じ交差検証の値）を上回るときだけ**（V2 の増分が S3 の特徴量だけによるなら，検証の効果とは言えない）．選んだ規則の dev の増分が R3′ より **+0.006 以上**（Iteration 25 と同じ閾値．事後に動かさない）．**満たさなければ H・H2 の検証の得点も当てはめも行わず，このイテレーションは「棄却（ゲート G-D 不通過）」とする**．dev の Δ・b : c・区間（作り方 1）は通過・不通過のどちらでも `verdict.json` に書く．
- **G-D′（記録の固定）**：G-D を通過したら，dev の結果と選んだ規則（V2 なら重みの sha256）をこの節の末尾に「追記」として書き，H・H2 の検証の得点を計算する前に commit・push する．
- **G-J（採点）**：新しく採点した最終回答の判定不能 ≤ 1%．

### 成功条件（このイテレーションの採用）

(1) G-T・G-R・G-V を通過し，G-D の結果（通過・不通過）を V1・V2 の dev の値とともに `verdict.json` に書く．(2) G-D を通過した場合は，G-D′ の commit・push の後に H・H2 の検証の得点を計算し，Q で選んだ規則を当てはめて採点し（G-J），H-B3v・H-B3vf・H-B3ve・H-B3vc を上の規則で出す．(3) G-D が不通過なら，H・H2 を計算せずに「棄却（LLM による裏付けの検証で選んでも改良が見込めない）」として記録し，値 `answer_verification` を閉じる．このとき B3 は「保存した候補と，その上の得点の組み替えの範囲では改良が見込めない」と記録し，次は levers の順の A6 へ進む（B100 (b)・B88 (b)）．仮説の成否（H-B3v が「決まらない」）は採用の条件にしない．採否は G-D と「主構成への取り込み」の条件で決める．

### 期待効果（見込み．検証対象ではない）

G-V は通過する（得点の無い候補 < 0.5%）．dev の `v` の AUROC は `ce_max` より高く，差は持ち主でない候補で大きい．dev では V1 か V2 が選ばれ，増分は +0.006〜+0.015．Q の Δ は +0.004〜+0.012 で「改善」か「決まらない」．(c)（持ち主が候補内で別を選ぶ）の問が 1〜2 pt 減り，作り話の割合は 0.005〜0.015 下がる．E_any は R3′ と同じ値．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既存の CLI の挙動は変えない）

- **検証の得点**：新しい `src/atrium/answer_verify.py` と CLI `atrium verify-features <run_dir> --out <dir> --model gemma4-12b-it-qat --url http://127.0.0.1:11436`（`--resume` で途中から再開．同じ (qid, index) は 1 回だけ）．出力は `verify_features.jsonl`（qid・index・source・`v`・ℓ_Y・ℓ_N・最初のトークン・`prompt_eval_count`・`total_duration`・誤り）．文脈は `judge.email_lookup` と `prompts.format_context`，質問は `judge.question_texts` を再利用する．`llm.chat` に `top_logprobs` を渡せるようにする（既定は今の挙動）．並列は 2（判定の container の `OLLAMA_NUM_PARALLEL`）．
- **選択の評価**：`atrium answer-select-eval` に省略できる `--verify-features` と規則 V1・V2 を足す（既存の S1〜S4 の挙動と出力は変えない）．V2 の交差検証・学習・重みの書き出しは S3 と同じ関数を使う．選んだ候補を `--derived-run` で `results/<run>_V*` に書き出し，`judge`・`fabrication-eval`・`multi_requester_eval.exposure` がそのまま読めるようにする．
- **試験**：`tests/test_answer_verify.py`（プロンプトの sha256，`top_logprobs` からの `v` の計算〔大文字小文字・空白・片方が無いときの上限〕，得点の無い候補の扱い，V1 の同点の扱い）．Ollama は呼ばない（応答の JSON を固定の入力にする）．
- **連鎖**：`scripts/d0009/b3v_score.sh`（GPU の記録 → dev の検証 → G-V・G-D → 止まるか H・H2）と集計 `scripts/d0009/b3v_verdict.py`．回答を含む派生の results は `sanitize_results.py` を通してから commit する．既存の results（運用ルール 12 の記録を含む）は変えない．

### 追記（phase 2．dev の検証の得点を計算する前）

- 検証のプロンプトの雛形（`atrium.answer_verify.VERIFY_PROMPT`）の sha256：`26ec41b634b6a15b2d0abbeff9e4e67c03840f305bae8f71a76577bfda182688`（`tests/test_answer_verify.py` で固定）．
- 実装：`src/atrium/answer_verify.py`・`atrium verify-features`・`llm.chat` の `top_logprobs`・`seed`（指定しなければ要求は従来と同じ）・`answer-select-eval --verify-features`（V1・V2）・`scripts/d0009/b3v_score.sh`・`b3v_verdict.py`．
- G-T：`mise run check` 1007 passed（pytest・ruff・mypy）．Iteration 25 の `answer-select-eval --stage dev`（S1〜S4）の select_dev.json・answer_selector.json は今のコードで再計算しても旧と同一（cmp）．
- smoke（dev の先頭 20 問の 60 候補．判定に使わない．/tmp の使い捨て）：得点の無い候補 0，最初のトークンは Yes・No，1 件約 1 秒．
- この commit・push の後に dev の全候補（8,844）の検証の得点を計算する．

### 追記（G-D′．dev の結果と選んだ規則．H・H2 の検証の得点を計算する前）

- G-R 通過（dev の R3′ 2,131・S3 2,141 の再現，H の 2,862 問が `d0009_a3_p1_R3p` と全問一致）．G-V 通過（dev の 8,844 候補のうち得点なし 0・最初のトークンが yes・no 以外 0・回答が空 0）．
- dev の正答率（`results/d0009_b3_verify/verify_dev.json`）：R3′ 0.72286（2,131），S3 0.72626（2,141），**V1 0.55801（1,645．Δ −0.1649．b : c = 41 : 527）**，**V2 0.73033（2,153．Δ +0.00746．b : c = 42 : 20．McNemar p 0.0071．区間（作り方 1）[+0.0024, +0.0129]）**．V2 は S3 を上回る．
- G-D：選んだ規則は **V2**（増分 +0.00746 ≥ +0.006．通過）．V2 の重みは `answer_verifier_selector.json`（sha256 `32e47f6416ecc39b8c47026313b021ef5f03aef8bec9bd6e768aef797fc4a2bd`．検証の得点の係数 +0.610）．
- この commit・push の後に H・H2 の検証の得点を計算する．

### Iteration 28 実行済み：分析・考察（2026-11-09．research-cycle の phase 3．判定：採用（H-B3v「改善」．作り話の増分 ≤ +0.005）．V2 を以降の d0009 の主構成の選択にする．値 `answer_verification` を閉じる）

**変更**：事前登録（commit 4b3fff8．dev の検証の得点の計算より前）のとおり，保存した 3 候補のそれぞれに検証の LLM（`gemma4-12b-it-qat`．gpu4）で「上位 5 通の文脈が回答を支えるか」を問い，v = logP(yes) − logP(no) を得点にした．dev で V1・V2 を比べて V2 を選び（G-D′ の commit af60061），Q = H ∪ H2 に当てはめて採点した（commit 4dd0f7e）．全てオフライン（gpu4）で，実機・`config.yaml` は使っていない．追加だけの CLI `atrium verify-features`・`answer-select-eval --verify-features`，`llm.chat` の `top_logprobs`・`seed`（既定は従来どおり）．

**結果**（qwen3:8b の判定．失敗・判定不能は不正解．`results/d0009_b3_verify/`）
- **ゲート**：G-T（`mise run check` 1007 passed．Iteration 25 の出力は cmp で同一）・G-R（dev の R3′ 2,131・S3 2,141，H の 2,862 問が `d0009_a3_p1_R3p` と全問一致）・G-V（dev の 8,844 候補で得点なし 0，最初のトークンが yes・no 以外 0．H・H2 も得点なし 0）・G-J（新しい最終回答の判定不能 V2 1/5,669・R3′ 2/5,669）を通過．
- **dev（G-D．`verify_dev.json`）**：R3′ 0.7229，S3 0.7263，V1 0.5580（Δ −0.1649．41 : 527），**V2 0.7303（Δ +0.0075．42 : 20．p 0.0071．区間 [+0.0024, +0.0129]）**．V2 は S3 を上回り，増分 ≥ +0.006 で通過．V2 の重み（標準化）は「書かれていない」型 −3.30，v +0.610，`ce_max` +0.449，`probe_fused` +0.357，`avg_logprob` +0.302．
- **主 H-B3v（Q．5,669 問．`answer_select_q.json`）**：

| 集合 | R3′ | V2 | Δ | b : c | McNemar p | 区間（作り方 1） | 区間（作り方 2） |
|---|---|---|---|---|---|---|---|
| **Q** | 0.7238 | **0.7313** | **+0.0076** | 79 : 36 | 7.5e−5 | [+0.0039, +0.0113] | [+0.0037, +0.0115] |
| H | 0.7184 | 0.7296 | +0.0112 | 46 : 14 | 4.2e−5 | [+0.0059, +0.0164] | [+0.0058, +0.0166] |
| H2 | 0.7293 | 0.7332 | +0.0039 | 33 : 22 | 0.18 | [−0.0011, +0.0093] | [−0.0014, +0.0092] |

  - 両方の区間の下端 > 0 で「改善」．選んだ候補が R3′ と違う問は 475（8.4%）．天井（候補のどれかが正解）は Q で 0.7536（H 0.7505・H2 0.7567．H2 も候補の全件を採点した）で，R3′ との差 169 問のうち純 43 問（約 1/4）を取り戻した．
  - 区分（R3′ → V2）：(a) 持ち主が候補外 382 問の正解 85 → 89，(b) 持ち主を選んだ 4,933 → 4,917 問の正答率 0.7796 → 0.7875，(c) 持ち主が候補内で別を選んだ 354 → 370 問の正答率 0.486 → 0.500．
- **H-B3vf（作り話．`post.json`）**：作り話の割合 R3′ 0.24837 → V2 0.24749（差 −0.00088．区間 [−0.0053, +0.0035]）．「わからない」（判定モデル）は 156 → 119．上限 +0.005 以内．人手の 30 件は判定モデルと 25 件一致・不一致 3（全て判定が厳しすぎる向き．V2 側 2・R3′ 側 1）・不確か 2（`manual_check.json`）．
- **H-B3ve（露出）**：E_any は Q で R3′・V2 とも 0.5498（H 0.3698・H2 0.3694）で不変．検証を GPU の PC へ委託する配備では，1 問あたり最大 15 通（中央値 15）が委託先へ渡り，委託先が見る文書は重複なしで 40,557 通（全体の 0.5498．質問者が見る文書と同じ集合）．推定されやすさ（top-1 0.726）は公開情報を変えないので不変．
- **H-B3vc（費用）**：候補 1 件の `prompt_eval_count` 中央値 3,048（p95 5,478），`total_duration` 中央値 1.58 秒（p95 3.08 秒．gpu4 の RTX 5090．並列 2）．1 問 3 候補で逐次なら約 4.7 秒．
- **診断（AUROC．dev．採否に使わない）**：候補の正しさに対して v 0.773・`ce_max` 0.908（全候補）．持ち主の候補では v 0.766・`ce_max` 0.593，持ち主でない候補では v 0.681・`ce_max` 0.906．
- **事後の記述（phase 3．`scripts/d0009/b3v_s3_q.py` → `s3_q_post.json`．採否に使わない）**：Iteration 25 の S3 の重みを Q に当てはめると 0.7264（R3′ との差 +0.0026．71 : 56．p 0.21．区間 [−0.0012, +0.0065]）．**V2 − S3 は Q で +0.0049（45 : 17．p 5.0e−4．区間 [+0.0023, +0.0076]）**で，H +0.0042（20 : 8）・H2 +0.0057（25 : 9．p 0.009）の両方で正．S3 の分は H +0.0070・H2 −0.0018 で揃わない．

**ノイズか信号か**：Q の Δ +0.0076 は，事前に見込んだ半幅 0.0042〜0.0060 を超え，実際の半幅（約 0.0037）の約 2 倍で，2 つの作り方の区間の下端がともに +0.0037 以上，McNemar も p 7.5e−5 である．再実行の変動（σ_u,P ≈ 0.0004．Iteration 22）は作り方 2 に含めてあり，同じ候補の上の比較なので効く余地も小さい．したがって信号と判断する．ただし H2（今回初めて新しい規則を当てた，正答率をほとんど見ていない側）だけでは +0.0039 で区間が 0 を含み，効果の大きさは H の +0.0112 より小さい．H は Iteration 22〜27 で R3′ の値を見続けた集合で，Q の点の値はやや楽観の側にある見込みがある（推測）．真の効果は +0.004〜+0.008 程度と読むのが妥当である．
- **v の寄与はノイズではない**：V2 の増分のうち S3 の特徴量だけで説明できる分は Q で有意でなく（+0.0026），v を足した分（V2 − S3）は Q・H・H2 のそれぞれで正で，Q で区間が 0 を含まない．G-D の「S3 を上回るときだけ V2 を選べる」の条件（dev で +0.0041）が，Q でも同じ向き・同じ大きさで再現した．

**仮説との一致・不一致**
- 一致：dev の増分 +0.0075（見込み +0.006〜+0.015 の範囲），Q の Δ +0.0076（見込み +0.004〜+0.012），E_any 不変，G-V 通過（得点なし 0）．
- 不一致：(i) **選ばれたのは学習なしの V1 ではなく V2**．V1（v の最大だけ）は dev で −0.165 と大きく悪化した（(c) が 7% → 34%）．(ii) **見込んだ仕組みと違う**．仮説は「持ち主以外のもっともらしい作り話を避ける」だったが，v の AUROC は持ち主でない候補で `ce_max` より低く（0.681 対 0.906），持ち主の候補の中で正誤を見分ける力が高い（0.766 対 0.593）．Q の (c) の問はむしろ 354 → 370 に増え，増分は (b)（持ち主を選んだ問の正答率 +0.008）と (c) の中の正答率から来た．(iii) 作り話の割合は 0.005〜0.015 下がる見込みだったが，−0.0009 で区間が 0 を含む（増えてはいない）．
- 想定外の挙動：Gemma 4 は Iteration 26 で fill_in の生成が破綻したが，1 トークンの検証では 25,851 候補の全てで Yes・No を最初のトークンに出した（言語崩れ・失敗 0）．

**判定（事前登録の規則．`verdict_original` は `improved`・`adopted_into_main_configuration: true`．書き換えていない）**：**採用**．H-B3v が「改善」，作り話の増分 −0.0009 ≤ +0.005 で，「主構成への取り込み」の条件を満たす．以降の d0009 の主構成の最終回答の選択は **V2**（`results/d0009_b3_verify/answer_verifier_selector.json`．sha256 32e47f64…a2bd．検証のプロンプトの sha256 26ec41b6…2688）とし，`config.yaml` は変えない（選択はオフラインの当てはめで，運用ルール 11 の併記が要る）．これでレバー `d0009.B3_owner_and_selection` の 3 つの値は全て閉じた（持ち主の特定・回答の選択は棄却，回答の検証は採用）．

**事前登録からの偏差**
- (i) H2 の候補を全件（8,421）採点した（事前登録は新しい規則が選んだ未採点の最終回答だけ）．そのため H2 の R3′ の正誤は候補の判定から取り直した値（2,047 問．0.72925）で，Iteration 27 の最終回答の判定（2,048 問．0.7296）と 1 問違う．phase 3 で原因を確かめた：選んだ候補の番号は 2,807 問の全てで同じで，同じ回答を採り直したときに 3 問の正誤が反転し（正 → 誤 2・誤 → 正 1），旧い判定で未判定だった 1 問が誤になった（qwen3:8b の採点の揺れ．約 0.1%）．Q の比較は R3′ と V2 で同じ候補の判定を使うので，対応ありの比較は揃っている．旧い値を基準にしても Δ は 0.0002 小さくなるだけで判定は変わらない．
- (ii) H の残りの 4 回（`d0009_a3_p2`・`p3`・`d0009_a1_n1_r1`・`n1_r2`）への当てはめ（記述．時間の許す範囲）は行っていない（候補 約 3.4 万件の検証が要る）．
- (iii) 人手での確かめは 30 件のうち 2 件を「不確か」とした（事前登録は一致・不一致の 2 つ）．

**運用ルール 11 の併記**：R3′ も V2 も保存した候補へのオフラインの当てはめである．R3′ の実機の選択との一致は `p0007_f6_agree` の 300 問と Iteration 22 の G2 の範囲で確かめた．V2 は実機の経路に載せていない．質問者（wafl-ctrl5）に GPU が無く，検証の LLM（Gemma 4 12B．重み + KV 約 8.2 GB）は wafl の GPU（12 GB）で生成の llama3.1:8b（約 9.2 GB）と同時には載らない（見積もり）．配備するなら，検証の委託先の GPU を別に用意し，委託の露出（上の H-B3ve）と 1 問あたり約 4.7 秒（RTX 5090．逐次）の費用を負う．

**主張できる範囲**：保存した 3 候補（主構成 P．llama3.1:8b・fill_in）の上で，Iteration 25 の 10 特徴量に Gemma 4 12B の Yes / No の対数確率の差を足したロジスティック回帰で選ぶと，qwen3:8b の判定の正答率は R3′ より +0.0076（Q．区間の下端 +0.0037）上がり，作り話の割合は増えず，質問者へ渡る文書は変わらない．増分のうち v を足した分（+0.0049）は Q で 0 と区別できる．
**主張できない範囲**：(i) 実機の経路での効果と処理量（載せていない）．(ii) 判定モデルを替えたとき（J1 など）の大きさ．v と判定（qwen3:8b）は開発元が違うが，どちらも LLM の「文脈が回答を支えるか」の判断で，似た好みを持つ可能性は除けていない（人手 30 件では判定の誤りは V2 を水増しする向きではなかった）．(iii) 別の検証の LLM・プロンプトでの値（1 組だけ）．(iv) 選択の天井（0.754）を超える改善．生成の側（持ち主の候補が正解の割合 0.77）は動かしていない．

**学び**
- **検証の得点は単独では選択に使えないが，既存の得点の補いとしては効く**：v の最大（V1）は，持ち主でない受信箱の候補が「もっともらしく文脈に支えられた誤答」を作る問で誤りを選び，dev の (c) の割合を 0.073 から 0.337 に増やした．v は「回答が文脈と整合するか」を見ており，「文脈が正しい受信箱か」は見ない．文脈の関連度（`ce_max`）で受信箱を見分け，v で同程度の候補の中の正誤を見分ける組み合わせで初めて効いた．Speculative RAG の自己反省の得点も自己整合の得点と組み合わせて使う形で，単独では使っていない．
- **「S3 を上回るときだけ V2」の条件は役に立った**：S3 だけでは Q でも 0 と区別できず（+0.0026），増分の出どころを v に帰せる根拠になった．学習した選択器に新しい特徴量を足すときは，足す前の選択器を対照として常に並べる．
- **候補を全件採点しておくと，事後の分解が安く済む**：H2 の全候補の印があったので，S3 の Q の値や天井を，追加の採点なしで出せた．同じ回答の再採点で約 0.1% の正誤が揺れるので，基準の値は「同じ採点の印」から取り直してから比べる．
- **Gemma 4 は 1 トークンの判別には使える**：fill_in の生成で破綻したモデルでも，`num_predict` 1・`top_logprobs` の形なら形の崩れは 0 だった．生成モデルとしての不適は，判別器としての不適を意味しない．

## Iteration 27: 回答のプロンプトを穴埋めの書式から直接の指示に替えたときの正答率・作り話

**位置づけ**：レバー `llm.answer_prompt_format`（既定 `fill_in` → `direct`）．Iteration 26 の評価で追加した（backlog B98 [auto-decided]）．設計の判断は backlog B99．生成モデルは llama3.1:8b に固定し，プロンプトと生成モデルを同時に動かさない．この節が事前登録である．rc-executor が，direct の実機の実行（smoke を含む）より前に commit・push する．d0009 の B3 の生成の側の項目として，d0009 に着手を書いた（運用ルール 9）．

### 調査で分かったこと

- **診断（phase 1．判定には使わない）**：gpu4 で G4（`gemma4-12b-it-qat`．`google/gemma-4-12B-it-qat-q4_0-gguf` rev 29d0977．sha256 93567e57…a538b．Iteration 26 の配布物と同じ層）を判定の container（Ollama 0.35.1）に取り込み，Iteration 26 の dev300 の途中までの実行の先頭 40 問について，base の dev（`p0007_a6_dev`）の 1 番目の候補の文脈 5 通で，3 つの形のプロンプトから生成した．設定は config.yaml の `llm` と同じ（`num_predict` 2048・`num_ctx` 16384・温度 0・`think: false`）．結果は `results/d0009_pf_diag/summary_gemma4-12b-it-qat.json`（スクリプトは `scripts/d0009/pf_import_g4.sh`・`pf_diag.py`）．

| 形（G4．40 問） | 失敗 | 上限 2,048 に達した割合 | `Answer:` の行がある割合 | 出力が `Emails:` の書き写しで始まる割合 | 出力のトークン数の中央値 |
|---|---|---|---|---|---|
| fill_in（主構成の今のプロンプト） | 1（HTTP 500） | 0.923（36/39） | 0.077 | 1.000 | 2,048 |
| direct（理由なし．答えの 1 文だけ） | 0 | 0.000 | 0.000 | 0.000 | 26 |
| direct_cot（理由を述べてから `Answer:` の行） | 0 | 0.000 | 1.000 | 0.000 | 110 |

  - gpu4 でも Iteration 26 の破綻（実機の dev300 の 48 問で 81% が上限）が再現した．HTTP 500 は 1 分 11 秒の生成の途中の中断で，実機の 502 と同じものと読む（推測）．
  - **direct の形にすると，G4 の書き写しは 40 問の全てで止まった**．したがって B98 (2) の分岐は「止まる」で，このレバーに着手する．G4 の書き写しの主因は穴埋めの書式（欄の一覧を示し，最後の文の続きを書かせる形）と読める．Gemma 4 の文脈の長さや局所注意が主因である見込みは小さい（同じ文脈で direct は止まるため）．
  - llama3.1:8b は gpu4 に無い．運用ルール 15 で取得は `hf` CLI に限られ，Meta は llama3.1:8b の公式の GGUF を出していない（現行の重みは Ollama の library の量子化．B90 (c)）．このため llama の direct の確かめは，実機の smoke（下の G-L）で行う．
  - 参考（既存の実機の結果．llama3.1:8b・fill_in）：候補の出力のトークン数の中央値は 33（dev・H・H2 とも），上限に達した候補は dev 34/8,844（0.38%）・H 21/8,586・H2 30/8,421．
- **プロンプトの書式の影響は大きく，モデルによって違う**：Sclar et al.（2024．"Quantifying Language Models' Sensitivity to Spurious Features in Prompt Design"．ICLR 2024．arXiv:2310.11324）は，意味を変えない書式の違いだけで，LLaMA-2-13B の few-shot の正答率が最大 76 pt 動き，書式の良し悪しはモデルの間で揃わないと報告している．He et al.（2024．"Does Prompt Formatting Have Any Impact on LLM Performance?"．arXiv:2411.10541）も，同じ内容を平文・Markdown・JSON・YAML で書き分けると GPT 系で最大 40% 程度の差が出て，大きいモデルほど揺れが小さいと報告している．今回の主構成の穴埋めの書式は，EnronQA の原論文の付録 B.5（DSPy の書式）と Llama に合わせたもので，別のモデルで同じ挙動になる保証は無い．
- **DSPy 自体も chat のモデル向けの書式に移っている**：DSPy の既定の ChatAdapter は，入力と出力の欄を `[[ ## field ## ]]` の区切りで chat の messages に組み立てる（DSPy の文書 "ChatAdapter"．https://dspy.ai/current/api/adapters/ChatAdapter）．主構成のプロンプトは，それ以前の「Follow the following format.」の後に欄を並べ，最後の欄の途中で終える補完の書式である．
- **Gemma 4 の chat の書式**：Gemma 4 は `<|turn>`・`<turn|>` の制御トークンで発話を区切り，system の役割を持つ（Google AI for Developers "Gemma 4 Prompt Formatting"．https://ai.google.dev/gemma/docs/core/prompt-formatting-gemma4）．取り込んだ G4 の Modelfile の停止の語は `<turn|>` で，公式の書式どおりである．したがって G4 の書き写しは，chat のテンプレートの誤りではなく，user の文面（穴埋めの書式）の読み方の違いによると読む（推測）．
- **理由を述べさせることの効果**：Sprague et al.（2024．"To CoT or not to CoT? Chain-of-thought helps mainly on math and symbolic reasoning"．arXiv:2409.12183）のメタ分析では，CoT の利得は数学・記号の推論に集中し，常識・知識・文章の分類などでは 1% 未満が多い．EnronQA の回答は抽出型に近いので，理由を省いても正答率は大きくは変わらない見込みである（推測）．ただし，今回は理由を残す形（direct_cot）を選び，変える要素を「穴埋めの書式」だけに絞る（下の「単一レバー」）．

### 仮説

主構成のプロンプトを穴埋めの書式から直接の指示（理由を述べてから `Answer:` の行に 1 文で答える）に替えても，llama3.1:8b の R3′ の最終回答の正答率（Q．qwen3:8b の判定）は非劣性の幅 δ = 0.02 の内にとどまる（見込みは Δ = −0.01〜+0.01）．作り話の割合は ±0.005 の内で，露出は変わらない．これが成り立てば，direct の形はモデルを替える比較（llm.expert_model_gpu の再挑戦）の共通のプロンプトとして使える．

### 単一レバー

**`llm.answer_prompt_format`** を **`fill_in`（今の挙動）から `direct` へ**替える．EnronQA の回答のプロンプトの user の文面だけを替え，system の文面（`You answer questions about emails.`）・文脈 5 通の並べ方（`prompts.format_context`）・質問・回答の取り出し（`prompts.extract_free_answer`：最後の `Answer:` の行．無ければ全体）は変えない．

- **direct の文面（固定．sha256 7a59a3ac559ecb5676868443491061c547bae44b5bcabb1394590667fd08222b）**：診断の `direct_cot` と同じ文字列である．`{context}`・`{question}` は fill_in と同じ値で埋める．

```text
Given emails and a question about one of those emails, write the answer to that question in a single sentence.

Emails:
{context}

Question: {question}

First explain your reasoning step by step in a few sentences. Then write the answer as a single sentence on a last line that starts with "Answer:".
```

- **direct_cot を選んだ理由**：3 つの形の選び方は，診断の前に「上限に達する割合 ≤ 5% と `Answer:` の行 ≥ 95% を満たす形のうち，理由を残す direct_cot を優先し，満たさなければ理由なしの direct」と決めていた（記録は診断の後のこの節）．診断は正誤を採点しておらず，正答率を見て選んではいない．理由を残すと，fill_in から変わる要素は「欄の一覧を示して最後の文の続きを書かせる書式」だけになる（理由の有無と回答の取り出しの規則は同じ）．理由なしの形は，書式と CoT の 2 つを同時に変えることになる．
- **UNKNOWN を許す形**：`allow_unknown`（A5 の候補）と `direct` の組は定義しない（主構成は UNKNOWN の除外なしの通常のプロンプト）．組を指定したら ValueError で止める．
- **固定する構成（Iteration 22 の P と同じ）**：`scripts/d0009/a3_config.py p` の条件．EnronQA・`routing: bm25_probe`（D = 24・`bm25_weight` 2・`owner_score: fused_max`）・`answer_mode: owner_answer`・`owner_m: 3`・`retrieval.fusion: rrf`・UNKNOWN の除外なし・`answer.aggregate: max_score`・`save_candidates: true`・`http_pool: per_node`・`parallel: 30`・質問者 1 台（wafl-ctrl5）・30 台の専門家・`llm.expert_model_gpu: llama3.1:8b`（wafl500〜509）・温度 0・種 12・`num_ctx` 16384・`num_predict` 2048・`think: false`．選択は R3′（`ce_max` の最大．gpu4 でのオフラインの当てはめ．運用ルール 11 の併記：実機の選択との一致を確かめた範囲は `p0007_f6_agree` の 300 問と Iteration 22 の G2）．R3′ は回答の文字列を見ないので，候補の受信箱と文脈が同じなら選ぶ受信箱は fill_in と direct で同じになる．比べているのは「同じ受信箱の回答の文面」の違いである．
- **判定モデル**：主構成の qwen3:8b（gpu4 の判定の container．Q4_K_M・温度 0・`think: false`．Iteration 22〜25 と同じ）．過去の数値と並ぶ．J1（Qwen3 14B Q8_0）は使わない．以降の主の判定モデルを J1 にするかは，B93 (b) のとおり人間の判断に残る（このイテレーションでは決めない）．

### 質問集合（運用ルール 10）

- **ゲート（dev）**：dev（2,948 問）．base は `p0007_a6_dev` の候補（fill_in）と，その qwen3:8b の印 `results/d0009_b3s_dev/candidate_judgements.jsonl`（R3′ 0.7229．2,131 問）．direct は今回実機で流す `d0009_pf_dev_direct`．dev は Iteration 25 で R3′ の正答率を見ているが，direct の値は一度も見ていない．
- **判定**：**Q = H ∪ H2**（5,669 問）．base の H は `d0009_a3_p1`（Iteration 22．R3′ の印は `d0009_a3_p1_R3p`），base の H2 は `d0009_m1_h2_base`（Iteration 26．未採点．正答率を一度も見ていない）．direct は `d0009_pf_h_direct`・`d0009_pf_h2_direct`．H は fill_in の R3′ の正答率を見ているが，direct の値は見ていない．
- base の H の残りの 4 回（`d0009_a3_p2`・`p3`・`d0009_a1_n1_r1`・`n1_r2`）との差は記述だけに使う．

### 実行（実機．運用ルール 8・13）

| 順 | run_id | 構成 | 問 | 条件 |
|---|---|---|---|---|
| 1 | `d0009_pf_smoke` | 固定する構成＋`answer_prompt_format: direct` | dev の先頭 30 問（`d0009_m1_dev300_g4_partial` の先頭 30 問と同じ qid を優先．同じにできなければ dev の受信箱ごとの先頭．どちらにしたかを記録） | G-T の後 |
| 2 | `d0009_pf_dev_direct` | 同上 | dev（2,948 問） | G-L 通過 |
| 3 | `d0009_pf_h2_direct` | 同上（`question_split: holdout2`） | H2（2,807 問） | G-D 通過 |
| 4 | `d0009_pf_h_direct` | 同上（H の質問集合） | H（2,862 問） | G-D 通過 |

- 前に全 11 台の GPU の使用状況と `ollama ps` を記録し，GPU の PC が空くまで最大 2 時間待つ（他の研究者のプロセスには触れない）．失敗した問（502・timeout）だけを同じ run_id で 1 回流し直すことは許す．`config.yaml` は実行の後に元へ戻す（commit しない）．所要の見込みは 1 回 50〜60 分（direct は出力のトークンが fill_in より増える見込み．G4 の診断では 26 → 110．llama で同じ割合とは限らない）．
- **採点（gpu4．運用ルール 14）**：各実行の候補に `select-features`（`ce_max`）を計算し，R3′ の最終回答を `results/<run>_R3p` に書き出す．最終回答を qwen3:8b で採点する（`judge --resume`）．件数は dev 2,948・H 2,862・H2 2,807（direct）と，base の H2 の 2,807（`d0009_m1_h2_base_R3p`．採点の後に `sanitize_results.py` を通して commit する．B98 (d)）．作り話の 3 分類は Q の両側の不正解の最終回答（各 約 1,600 件の見込み）．wafl の GPU は実験の実行中は使わない．使うなら nvidia-smi で空きを確かめて記録する（Iteration 25 では wafl の Ollama の起動が権限の分類器に拒否された）．

### 判定の規則（`results/d0009_pf_prompt/verdict.json`．`verdict_original` は書き換えない）

記号：**Δ = acc(direct の R3′) − acc(fill_in の R3′)**（qwen3:8b の判定．失敗・判定不能は不正解として数える．分母は質問集合の全問）．

- **検出できる差の大きさ（先に書く）**：同じ受信箱の回答の文面が変わるので，片方だけ正解の問（b + c）を Q の 8〜15%（450〜850 問）と見込む．対応ありの 95% の区間の半幅は 1.96·√(b + c)/n ≈ **0.007〜0.010** になる．dev（2,948 問）では 0.010〜0.014．
- **主（H-PF1．正答率．Q）**：区間は (1) 問の対応ありのブートストラップ（10,000 回・種 12．Iteration 22 の作り方 1），(2) 分散の分解（作り方 2．σ²_u,P = 1.63e−7 を両側に足す）．結論は次の順に 1 つ決める．
  - 「改善」：(1)(2) の両方の下端 > 0．
  - 「悪化」：(1)(2) の両方の上端 < 0．下端 > −0.02 なら「悪化（非劣性の幅の内）」と付記する．
  - 「非劣性」：上の 2 つに当たらず，(1)(2) の両方の下端 > −0.02（δ = 0.02．d0009 A3 の値）．
  - 「決まらない」：それ以外．
  - 併記：McNemar の b : c と正確検定の p（`atrium compare`），H と H2 に分けた Δ，区分 (a)(b)(c) の正答率，候補のどれかが正解の割合（天井．時間の許す範囲で候補の全件を採点した場合だけ），base の H の残り 4 回との Δ（記述）．
- **H-PF2（作り話．記述と取り込みの条件）**：最終回答を A2 の 3 分類（`atrium abstain-judge`・`fabrication-eval`．Iteration 21 の規則とプロンプト．qwen3:8b）に分け，作り話の割合を fill_in と direct で出す（対応ありのブートストラップ区間．10,000 回・種 12）．人手での確かめは，2 つの形で正誤が食い違う問から 30 件（種 12）を agent が見て，判定モデルの正誤・3 分類との一致を記録する（記述）．
- **H-PF3（露出．記述）**：`multi_requester_eval.exposure`（N = 1）で E_any を出す（分母 73,772）．プロンプトは送る文書を変えないので，同じ値になることを確かめる（違えば原因を記録する）．
- **H-PF4（費用と形．記述）**：候補 1 件あたりの `output_tokens`・`decode_s`・`total_s` の中央値と p95，上限に達した候補の割合，`Answer:` の行が無い候補の割合，実行の処理量（問/秒）を fill_in（同じ質問集合の base）と並べる．base は別の日の実行なので，処理量の比は記述にとどめる．
- **主構成への取り込み**：H-PF1 が「改善」か「非劣性」，H-PF2 の作り話の割合の増分（direct − fill_in）≤ +0.005，`total_s` の中央値が base の 2 倍以下，の全てを満たすときだけ，以降の d0009 の主構成のプロンプトを direct にする（config のコードの既定は fill_in のまま．d0009 の実行の設定で `direct` を指定する）．このとき次のイテレーションは，direct のまま生成モデルを替える（`llm.expert_model_gpu` の再挑戦）．base はこのイテレーションの llama の direct の実行である．満たさなければ fill_in のままにし，次は B3 の `answer_verification`（B88）にする．

### ゲート（満たさなければ判定の前に止まり，原因を記録する）

- **G-T（互換）**：`answer_prompt_format` の既定（`fill_in`）で `prompts.build_messages` の messages が今とバイト単位で同じであること（試験で固定）．direct の文面の sha256 が上の値であること（試験で固定）．`mise run check` を通ること（既知の不安定な試験は B78 (c) のとおり記録）．
- **G-L（llama の direct の形．smoke の候補で数える）**：`d0009_pf_smoke` の候補（約 90 件）で，失敗 ≤ 1 問，上限 2,048 に達した割合 ≤ 5%，`Answer:` の行がある割合 ≥ 95%．満たさなければ dev の実行に進まず，「棄却（llama で direct の形が回答にならない）」とする．smoke の正誤は採点しない．
- **G-S（候補の受信箱）**：direct の各実行の候補の受信箱の集合が，同じ質問集合の base（dev は `p0007_a6_dev`，H は `d0009_a3_p1`，H2 は `d0009_m1_h2_base`）と一致する割合 ≥ 0.99（融合得点の差 ≤ 1e-4 は同点として許す）．R3′ で選んだ受信箱の一致の割合も記録する．満たさなければ原因（シャード・取得の揺れ）を記録して止まる．
- **G-D（dev．H・H2 に進むか）**：dev の **Δ_dev ≥ −0.010**（点の値．同じ qwen3:8b の判定の上で比べる）．根拠：Q の半幅は 0.007〜0.010 なので，真の Δ が −0.010 なら Q の下端は −0.02 付近になり，非劣性を示せる見込みが小さい．dev は別の日の base との比較で，再実行の変動を含む．**満たさなければ H・H2 の実機を流さず，このイテレーションは「棄却（ゲート G-D 不通過）」とする**．dev の Δ・b : c・区間（作り方 1）は通過・不通過のどちらでも `verdict.json` に書く．
- **G-D′（記録の固定）**：G-D を通過したら，dev の結果をこの節の末尾に「追記」として書き，H・H2 の実行の前に commit・push する．
- **G-J（採点）**：各実行の最終回答の判定不能 ≤ 1%．
- **G3**：各実行の失敗（流し直しの後）≤ 1%．超えたら成功した問に絞り，その旨を記録する．
- **G-F（形．dev の候補）**：`d0009_pf_dev_direct` の候補で，上限に達した割合 ≤ 1%（base の dev は 0.38%）．超えたら記述し，判定に「上限に達する回答が多い」と付ける（止まらない）．

### 成功条件（このイテレーションの採用）

(1) G-T・G-L・G-S・G3・G-J を通過し，G-D の結果（通過・不通過）を dev の値とともに `verdict.json` に書く．(2) G-D を通過した場合は，G-D′ の commit・push の後に H2・H を実機で流して採点し，H-PF1〜H-PF4 を上の規則で出す．(3) G-D が不通過なら，H・H2 を流さずに「棄却」として記録し，値 `direct` を閉じる．仮説の成否（「非劣性」にならないこと）は採用の条件にしない．採否は「主構成への取り込み」の条件で決める．

### 期待効果（見込み．検証対象ではない）

G-L は通過する（候補の `Answer:` の行 ≥ 98%）．dev の Δ は −0.01〜+0.01 で G-D を通る．Q の Δ は −0.01〜+0.01 で，H-PF1 は「非劣性」．作り話の割合の差は ±0.005．E_any は base と同じ値．出力のトークン数の中央値は 33 から 80〜120 に増え，`total_s` の中央値は base の 1.2〜1.6 倍．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定の挙動は変えない）

- **設定**：`src/atrium/config.py` の `LlmConfig` に `answer_prompt_format: Literal["fill_in", "direct"] = "fill_in"` を足す．`docs/d0002_configuration.md` に追記する．
- **プロンプト**：`src/atrium/prompts.py` に direct の文面（上の固定の文字列．`ENRON_DIRECT_TEMPLATE` など）を足し，`build_messages` に引数 `answer_format`（既定 `"fill_in"`）を足す．`direct` は EnronQA だけで，他のデータセットか `allow_unknown=True` との組は ValueError．
- **呼び出し**：`src/atrium/node.py` の `generate`（自分の生成と `/v1/generate` の委託の受け側の両方）で `cfg.llm.answer_prompt_format` を渡す．委託の要求の形（`GenerateRequest`）は変えない（委託先のノードも同じ config.yaml を読むため）．requester の `build_messages` の呼び出し（snippet_return 等）は今回の主構成では使わないので，既定のままでよい（渡すかは実装者が判断し，既定の挙動を変えない）．
- **試験**：`tests/test_prompts.py` に，既定で messages が今と同じこと，direct の文面の sha256，`allow_unknown` と direct の組の ValueError，direct の出力からの回答の取り出し（`Answer:` の行あり・なし）を足す．
- **実行の設定**：`scripts/d0009/a3_config.py` の形で `scripts/d0009/pf_config.py`（P の条件＋`llm.answer_prompt_format: direct`＋question_split）と，連鎖 `scripts/d0009/pf_chain.sh`（smoke → G-L の確かめ → dev → 採点 → G-D → H2・H）を作る．G-L の数え方は `scripts/d0009/pf_diag.py` の集計（上限・`Answer:` の行）と同じにする．
- **集計**：`scripts/d0009/pf_verdict.py` で G-D・H-PF1〜H-PF4・G-S を `results/d0009_pf_prompt/verdict.json` に書く．区間は `atrium.rerun_variance` の関数，McNemar は `atrium compare` を再利用する．回答は `sanitize_results.py` を通してから commit する．既存の results（運用ルール 12 の記録を含む）は変えない．
- **gpu4 の判定の container**：phase 1 で `scripts/d0009/pf_import_g4.sh` により，G4 の GGUF も読み取り専用で mount して作り直した（volume の qwen3:8b・qwen3:14b-q8_0 は残っている．G4 は volume に取り込み済みで，`ollama stop` で VRAM から外した）．採点は従来どおり qwen3:8b を使う．

### 追記（phase 2．2026-11-08．実装・smoke の結果．判定ではなく記録）

- **事前登録の commit**：`e4f0f15`（実装・試験・診断・実行のスクリプトを含む．direct の実機の実行より前に push 済み）．phase 1 の記述にあった `pf_config.py`・`pf_chain.sh` は未作成だったので，phase 2 で作ってから同じ commit に入れた．`pf_verdict.py`・`pf_gl.py`・`pf_score.sh` はその後に書いた（smoke の G-L の数えは `pf_gl.py`）．
- **G-T**：通過．`mise run check` 985 件が通過（`tests/test_failure_run.py` の不安定な 1 件は，1 回目に失敗し，直前の commit でも失敗し，2 回目は通過．B78 (c) のとおり）．既定の messages は事前の `build_messages` の出力と sha256 が一致（試験で固定），direct の文面の sha256 は 7a59a3ac…8222b．
- **smoke の条件の違い（記録）**：`question_limit` は受信箱ごとの先頭の数なので，30 問だけを指定できない．dev の受信箱ごとの先頭 1 問（150 問）を流した．Iteration 26 の dev300 の先頭 30 問の qid のうち 17 問が含まれる．G-L の判定は事前登録の「30 問」に最も近い，この 17 問の値とし，150 問の値を併記する．`Answer:` の行は，候補の回答が取り出し後の文字列で保存されるため，採った 1 つの候補の生の出力（`answer`）で数えた．
- **G-L（`d0009_pf_smoke`．gpu のノードは wafl500〜509．実行の前に全 10 台の使用メモリは 74 MiB 以下．交絡なし）**：

| 集合 | 失敗 | 上限 2,048 に達した割合 | `Answer:` の行がある割合 | 出力トークン数の中央値 |
|---|---|---|---|---|
| 17 問（先頭 30 問の qid と重なる分．判定） | 0 | 0.216（11/51 候補） | 1.000（17/17） | 146 |
| 150 問（全問） | 0 | 0.224（101/450 候補） | 0.960（144/150） | 156 |

  - **G-L は不通過**（上限に達した割合 ≤ 5% を満たさない．失敗と `Answer:` の行は満たす）．事前登録の規則により **dev 以降（`d0009_pf_dev_direct`・H2・H）は流さず，「棄却（llama で direct の形が回答にならない）」とする**．
  - 上限に達した候補は 150 問の 80 問（53%）に 1〜2 件あり，3 候補が全て達した問はない．全候補の `total_s` の中央値は 62.7 秒（p95 205.8 秒．同時 30 問の待ちを含む値．別の日の base の dev は中央値 14.6 秒・p95 253.4 秒で，比は記述にとどめる）．採った候補の出力の 150 問中 5 問は 3,000 文字を超え，メールの本文を 1 通ずつ引用して「まだ見つからない」と読み進める途中で打ち切られていた（`answer` は sanitize 後に残る先頭と末尾で確認した）．参考：base の fill_in は上限に達した候補が dev で 0.38%．
  - G4 の診断（direct_cot で上限 0/40）は，llama3.1:8b に当てはまらなかった．llama は理由を述べさせると，文脈の 5 通を順に読み直す形に入りやすい（推測．確かめるなら理由なしの `direct` を試す必要があるが，書式と CoT の 2 つを同時に変えることになる）．
- **base の H2（`d0009_m1_h2_base`）の採点**：B98 (d) のため，R3′ の最終回答を `scripts/d0009/pf_score.sh` で qwen3:8b により採点した（`results/d0009_m1_h2_base_R3p`．2,807 問．失敗 0．qwen3:8b の正答 2,048・不正解 758・判定が付かなかった 1 件．判定不能 0．正答率は失敗・未判定を不正解として 0.7296．`sanitize_results.py` を通した）．base の dev の R3′ の派生 `results/d0009_pf_base_dev_R3p`（`atrium select-eval --apply R3 --ignore-unknown`．正答率 0.7229 = 2,131/2,948 で Iteration 25 の値と一致）も作った．

### Iteration 27 実行済み：分析・考察（2026-11-08．research-cycle の phase 3．判定：棄却（ゲート G-L 不通過．llama で direct の形が回答にならない）．値 `direct` を閉じる）

**変更**：事前登録（commit e4f0f15）のとおり，追加だけの設定キー `llm.answer_prompt_format`（`fill_in`〔既定〕/ `direct`）を実装し，固定する構成（Iteration 22 の P）に `direct` だけを足して実機の smoke `d0009_pf_smoke`（dev の受信箱ごとの先頭 1 問．150 問）を流した（commit 017c70c）．dev・H2・H の direct は流していない．`config.yaml` は元へ戻してある．

**結果**
- **G-T**：通過（既定の messages はバイト単位で同じ，direct の文面の sha256 一致，`mise run check` 985 件）．
- **G-L**：**不通過**．判定に使う 17 問（事前登録の「先頭 30 問」と重なる分）で，失敗 0，`Answer:` の行 17/17 は満たしたが，上限 2,048 トークンに達した候補が 11/51（0.216．候補単位の Wilson 95% 区間 0.125〜0.346）で上限 5% を大きく超えた．150 問の全体でも 101/450（0.224．区間 0.188〜0.265），`Answer:` の行 0.960，失敗 0．
- **記述（H-PF4 の一部）**：同じ 150 問の base（`p0007_a6_dev`．fill_in．別の日）の候補は上限 0/450・出力トークン数の中央値 30 で，direct は中央値 156（上限に達しない候補だけで 131）．候補の `total_s` の中央値は base 10.2 秒 → direct 62.7 秒（約 6 倍．同時 30 問の待ちを含む）．
- **追加の集計（phase 3．事後の記述）**：上限に達した候補は，ほぼ全てが持ち主でない受信箱の候補だった．持ち主の受信箱の候補は 1/146（0.7%），持ち主でない受信箱の候補は 100/304（32.9%）．top_score の順位では 1 位 5/150・2 位 45/150・3 位 51/150．問ごとに上限の候補の数は 0 件 70 問・1 件 59 問・2 件 21 問．
- **base の採点（B98 (d)）**：H2 の base の R3′ は qwen3:8b で 0.7296（`results/d0009_m1_h2_base_R3p`）．dev の base の R3′ は 0.7229（Iteration 25 と一致）．どちらも判定には使っていない．
- 記録：`results/d0009_pf_prompt/verdict.json`（`verdict_original` と `verdict_revised`），`results/d0009_pf_smoke/gl.json`．`scripts/d0009/pf_verdict.py`（dev・full の段）は G-L で止まったので使っていない．

**ノイズか信号か**：揺れの範囲ではない．閾値 5% に対して候補単位の区間の下端が 0.125（17 問）・0.188（150 問）で，同じ問の候補の相関を無視しない問単位でも 150 問中 80 問に上限の候補がある．同じ 150 問の base は 0/450 なので，原因は direct の文面と llama3.1:8b の組にある．

**仮説との一致・不一致**：期待効果（G-L 通過．`Answer:` の行 ≥ 98%）は外れた．`Answer:` の行は採った候補でほぼ満たしたが，持ち主でない受信箱の候補で，llama がメールを 1 通ずつ引用して「まだ見つからない」と読み進め，上限で打ち切られた．H-PF1（非劣性）は検証していない．G4 の診断（direct_cot で上限 0/40）は llama に当てはまらなかった．

**判定**：**棄却（ゲート G-L 不通過．llama で direct の形が回答にならない）**．事前登録の規則どおり，dev 以降の実機は流さず，値 `direct` を閉じる．主構成のプロンプトは `fill_in` のまま．`verdict_original` は `rejected_gate_GL_failed`．
- 事後の読み替え（`verdict_revised`．採否に使わない）：G-L を持ち主の候補か，max_score で採った候補だけで数えれば，上限の割合は 0.7%・3.3% で 5% 以下になる．ただし R3′ は回答の文字列を見ずに選び，持ち主でない候補を選ぶ問（主構成で約 13%）では打ち切られた長い出力が最終回答になりうる．また全候補の生成の時間（約 6 倍）は取り込みの条件（`total_s` の中央値が base の 2 倍以下）にも当たらない見込みが大きい．読み替えでも判定は変わらない．

**事前登録からの偏差**
- (i) smoke は 30 問ではなく 150 問（`question_limit` は受信箱ごとの数で 30 問を指定できない）．G-L は重なる 17 問で判定し，150 問の値を併記した．結論は両方で同じ．
- (ii) `Answer:` の行は，候補の回答が取り出し後で保存されるため，採った 1 つの候補の生の出力で数えた（事前登録は候補で数えると書いていた）．不通過の理由は上限の割合で，この偏差は結論に効かない．

**主張できる範囲**：llama3.1:8b（主構成の設定．温度 0・`num_predict` 2048）に，理由を述べてから `Answer:` の行に答える直接の指示を与えると，答えが文脈に無い受信箱（持ち主でない受信箱）の候補の約 1/3 が上限まで読み進めて打ち切られる．持ち主の候補ではほぼ起きない（1/146）．
**主張できない範囲**：(i) direct の形の正答率・作り話（採点していない）．(ii) 理由なしの direct で止まるか（試していない）．(iii) llama 以外のモデルでの挙動（G4 の診断は 40 問で，持ち主かを分けていない）．

**学び**
- **CoT の止まり方はモデルと「答えがあるか」で違う**：G4 は direct_cot で 0/40 だったが，llama は答えが文脈に無いときに理由の段で探し続ける．診断は持ち主の候補（文脈に答えがある側）に偏った 1 番目の候補の文脈で行っていたので，この挙動を見落とした．次にプロンプトを診断するときは，持ち主でない受信箱の文脈も含める（候補の 3 つ全てか，持ち主かで層に分ける）．
- **穴埋めの書式は llama には「止まる」書式だった**：fill_in の上限は dev で 0.38% で，「Reasoning: Let's think step by step in order to」の続きの 1 文を書いて `Answer:` へ移る．同じ理由づけでも，自由に書かせる指示は llama の出力を約 5 倍に延ばす．
- **上限の候補は検証の手がかりになりうる**：llama が direct_cot で上限まで探し続けるのは，ほぼ持ち主でない受信箱（答えが文脈に無い）である．文脈が回答を支えるかを LLM に問う B3 の `answer_verification` は，この「答えが無いと分かる」性質を選択に使う筋で，次のイテレーションの事前登録の参考になる（推測．採否の根拠ではない）．
- **最新の LLM への替え（人間の指示 B89 の主題）の前提が残っていない**：G4 は fill_in で書き写し，llama は direct_cot で探し続けるので，両方で回答を作る共通のプロンプトはまだ無い．候補は理由なしの direct（診断で G4 は上限 0/40）だが，fill_in から書式と CoT の 2 つを同時に変える（backlog B100 の要レビュー）．

## Iteration 26: 回答の生成を各社の最新の公式モデルに替えたときの正答率・作り話・露出

**位置づけ**：人間の指示でテーマを変えた（backlog B89・B92・B93・B95）．B88 で決めていた `answer_verification` は保留にしている．変える役割は 2 つある．(1) 回答の生成：`llm.expert_model_gpu` を base の llama3.1:8b から Gemma 4 12B へ替える．これがこのイテレーションのレバーである．(2) 採点の判定モデル：人間の指示で，回答の系統と開発元が違う公式モデル J1（Qwen3 14B）に替える．採点は保存した回答へのオフライン処理で，生成の実行（実機）はやり直さない．J1 の取得・登録・採点は B95 で承認された．この節が事前登録である．rc-executor が，J1 による採点の結果が出る前に commit・push する．

**単一レバー原則との関係**：比べるのは生成モデルの 2 値（base・Gemma 4 12B）である．判定モデルは比べる対象ではなく，物差しにあたる．全ての回答を同じ判定モデル J1 で採点するので，生成の効果は対応ありで比べられる．判定モデルを替えたので，このイテレーションの正答率は，過去のイテレーション（判定は qwen3:8b）の数値とそのままは並べない．橋渡しのため，同じ回答の qwen3:8b での採点を参考として併記する．

### 調査で分かったこと

- **LLM を使う役割**：主構成で LLM を使う役割は次の 4 つである．(1) 候補の回答の生成：wafl500〜509（RTX 3060 12 GB）の Ollama 0.35.1 で動き，`num_ctx` 16384・並列 2・温度 0・`think: false`．CPU の専門家は生成を GPU の PC へ委託する（`node.py` の `delegate`）．(2) 正誤の判定：gpu4 でのオフライン処理．(3) 選択の cross-encoder：bge-reranker-v2-m3 を gpu4 でオフラインに当てはめる（運用ルール 11）．(4) 埋め込み：snowflake-arctic-embed-m-v1.5．(4) を替えると索引とシャードの作り直しが要る（運用ルール 3）ので，替えない．
- **生成が効く余地**：H の R3′ の正答率は 0.7185，候補のどれかが正解の割合（天井）は 0.7505 である（いずれも qwen3:8b の判定）．dev では，持ち主が候補に入っていても，持ち主の候補が正解なのは 0.770 にとどまる（Iteration 25）．選択の改良（Iteration 24・25）では取れなかった分を，回答を作るモデル自体で動かせる見込みがある（推測）．
- **回答の生成モデルの候補**：開発元の公式 org の重みだけを対象にした．配備の前提（専門家の GPU が 12 GB）があるので，重みと KV キャッシュ（16384 × 2 系列，f16）の合計が 12 GB に収まることを条件にした．KV は各モデルの公式の config.json から見積もった．HF の API と tavily-search で 2026-11-08 に確かめた．

| 系統（開発元） | 公式の配布元（org/repo） | 公開 | 公式の量子化と大きさ | 重み + KV の見積もり | 判断 |
|---|---|---|---|---|---|
| Llama 3.1 8B（Meta） | Ollama の library の llama3.1:8b（現行） | 2024-07 | Q4_K_M 約 4.9 GB | 約 9.2 GB（実績あり） | **base** |
| Gemma 4 12B-it（Google） | `google/gemma-4-12B-it-qat-q4_0-gguf`（rev 29d0977） | 2026-05〜06 | Q4_0 QAT 6.98 GB | 約 8.2 GB（40 層は窓 1,024 の局所注意） | **G4（比べる値）** |
| Muse Glimmer 30B（Meta） | `meta-models/Muse-Glimmer-30B-GGUF` | 2026-08-09 | Q4_K_M 16.76 GB | 載らない | 使わない（12 GB を超える） |
| Llama 3.2 1B・3B（Meta） | `meta-llama/Llama-3.2-{1B,3B}-Instruct` | 2024-09 | − | 載る | 使わない（base より小さい．3.2 の 11B Vision の文章の部分は 3.1 8B と同じ） |
| Ministral 3 8B・Granite 4.2 8B など | `mistralai/…`・`ibm-granite/…` | 2025-12・2026-08 | Q4_K_M 約 5.2 GB | 載る | 使わない（B92：費用を抑えるため 1 モデルに絞った） |
| Qwen3.8-27B（Alibaba） | `Qwen/Qwen3.8-27B`・`-FP8` | 2026-08 | 公式の GGUF 無し | 載らない | 使わない |

  - Meta の Llama の名前での最新の公開は Llama 4（2025-04．109B 以上）である．2026 年の公開は Muse の名前で行われている．Muse Glimmer 30B（Apache 2.0）は Meta AI Research のブログ "Introducing Muse Glimmer" から HF の `meta-models` org へリンクされており，公式である．ただし 12 GB に載らない．Muse Spark Open は 816B-A42B で，さらに大きい．したがって，12 GB に載る Meta の公式モデルの中では，llama3.1:8b が最も新しく大きい．base はこれを据え置く．
- **判定モデルの候補**（gpu4 の RTX 5090 32 GB でオフラインに動かす．12 GB の制約は無い．gpu4 の空き容量は 1.5 TB）：KV は判定の container の設定（`num_ctx` 16384・`OLLAMA_NUM_PARALLEL=2`）で見積もった．

| 系統（開発元） | 公式の配布元（org/repo） | 公開 | 形式と大きさ | 重み + KV の見積もり | メジャーさ（元モデルの repo．30 日の downloads・likes） | 判断 |
|---|---|---|---|---|---|---|
| Qwen3 14B（Alibaba） | `Qwen/Qwen3-14B-GGUF`（rev 530227a） | 2025-04 | dense 14B．Q8_0 15.70 GB | 約 21.1 GB | 12,952,853・534 | **J1** |
| Qwen3 8B（Alibaba） | `Qwen/Qwen3-8B-GGUF`（gpu4 に既存の qwen3:8b） | 2025-04 | Q4_K_M | − | 6,976,036・2,175 | 参考（過去の数値との橋渡し） |
| Qwen3 30B-A3B（Alibaba） | `Qwen/Qwen3-30B-A3B-GGUF` | 2025-04 | MoE．Q4_K_M 18.56 GB（Q8_0 は 32.48 GB） | 約 21.8 GB | 1,140,327・982 | 基準を満たすが，1 社 1 個で J1 に譲る |
| Qwen3 32B（Alibaba） | `Qwen/Qwen3-32B-GGUF` | 2025-04 | dense 32B．Q4_K_M 約 19.8 GB | 約 28.4 GB | 2,980,956・791 | 除外（CJ3） |
| gpt-oss-20b（OpenAI） | `openai/gpt-oss-20b` | 2025-08 | MXFP4 の safetensors．openai の org に GGUF は無い | 載る | 5,927,863・5,286 | 除外（CJ1・CJ5．思考は弱めるだけで止められない） |
| Qwen3.8-27B（Alibaba） | `Qwen/Qwen3.8-27B`・`-FP8` | 2026-08 | FP8 約 28 GB．GGUF 無し | 載らない | 7,813,215・19,348 | 除外（CJ1・CJ3） |
| Gemma 4 26B A4B（Google） | `google/gemma-4-26B-A4B-it-qat-q4_0-gguf` | 2026-05 | Q4_0 QAT 14.44 GB | 載る | 5,645,949・1,745 | 除外（CJ2．回答の G4 と同じ開発元） |
| Muse Glimmer 30B（Meta） | `meta-models/Muse-Glimmer-30B-GGUF` | 2026-08 | Q4_K_M 16.76 GB | 載る | 187,457・2,127 | 除外（CJ2．base の回答と同じ開発元） |
| Mistral Small 3.2 24B（Mistral AI） | `mistralai/Mistral-Small-3.2-24B-Instruct-2506` | 2025-06 | mistralai の org に GGUF は無い | − | 109,246・644 | 除外（CJ1・CJ7） |
| Ministral 3 14B Instruct 2512（Mistral AI） | `mistralai/Ministral-3-14B-Instruct-2512-GGUF` | 2025-12 | Q8_0 14.36 GB | 約 19.8 GB | 167,474・351 | 除外（CJ7） |
| Granite 4.2 30B（IBM） | `ibm-granite/granite-4.2-30b-GGUF` | 2026-08 | Q4_K_M 17.72 GB | 約 26.3 GB | 32,893・140 | 除外（CJ7） |
| Nemotron 3.5 Bolt 74B-A9B-24GB（NVIDIA） | `nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-GGUF` | 2026-10 | 22.02 GB（約 2.4 bit/重み） | 余裕が小さい | − | 除外（CJ4） |

  - メジャーさの値は HF の API（`downloads` は直近 30 日，`likes`）で 2026-11-08 に取った．Ollama の公式 library の pulls は qwen3 だけ取れた（40.7M）．他のページは取得に失敗したので，基準には HF の値だけを使う．
- **公式と判断した根拠**：J1 の配布元は開発元の HF の org（`Qwen`）であり，GGUF のカードは同じ org の元の重み（`Qwen/Qwen3-14B`）を base_model に挙げている．G4 は `google` の org で，Google AI for Developers のモデルカードからもたどれる．
- **判定モデルの系統の偏り**：LLM の評価器は，自分の生成した文を見分けて好む（self-preference）．自分の文を見分ける能力と偏りの強さは線形に相関する（Panickssery, Bowman & Feng 2024．"LLM Evaluators Recognize and Favor Their Own Generations"．NeurIPS 2024．arXiv:2404.13076）．判定モデルの開発元を回答の 2 つの系統（Meta・Google）と違うものにすれば，この偏りは設計の上で入らない．ただし，学習データを通じた系統の近さは公開情報からは確かめられない（推測が残る）．
- **Qwen の系統を J1 にすることの利点と欠点**：利点は，参考の qwen3:8b と同じ系統なので，過去の数値との橋渡しがしやすいことである．qwen3:14b は既に config の `judge_reference_model` でもある．欠点は，参考の qwen3:8b が J1 の独立の確かめにならないことである．判定モデルは実質 1 系統（Qwen）になる．
- **判定モデルの思考**：Qwen3 は `think: false` で思考を止められ，qwen3:8b での実績がある．J1 でも G-L で確かめる．
- **判定モデルの限界**：J1（14B）も参考の qwen3:8b も，EnronQA の正誤で人手の印との一致を大きな規模で確かめたものではない．中程度の大きさの判定モデルは，長い正解のメールと回答の細かな食い違い（日付・金額・人名）を見落とすことがある（推測．Iteration 25 では，判定モデルの違いで dev の水準が 5 pt 動いた）．加えて，判定モデルは J1 の 1 つだけで，参考も同じ Qwen の系統なので，系統の違う判定モデルで結論を確かめていない．Qwen の系統に特有の好み（文体・長さ）が base と G4 の比較に入っていても，この設計では見分けられない．そこで，参考の qwen3:8b との一致（κ）と人手での確かめを併記し，結論は「判定モデル 1 つ（Qwen3 14B）での結果」に限る．
- **保留した `answer_verification` のための記録（B88・B89）**：文書による裏付けの検証器には，Bespoke-MiniCheck-7B（LLM-AggreFact の平均 77.4．CC BY-NC 4.0）と MiniCheck-Flan-T5-L（0.8B・MIT．75.0）がある（Tang, Laban & Durrett 2024．EMNLP 2024．arXiv:2404.10774）．Ollama は v0.12.11 から `logprobs`・`top_logprobs` を返す．

### 仮説

生成モデルを llama3.1:8b（2024-07）から Gemma 4 12B（2026-05）に替えると，持ち主の候補の回答が正しくなる割合と天井が上がる．その結果，R3′ で選んだ最終回答の正答率（Q）は，J1 の判定で +0.02 以上上がる（見込み）．質問者へ渡る文書と，委託先へ送る文書は生成モデルによらず同じなので，露出は変わらない．作り話の割合は増えも減りもしうる（UNKNOWN を許さない通常のプロンプトで，Gemma が「書かれていない」と答える割合が変わるため）．

### レバー（生成モデル）

**`llm.expert_model_gpu`** を `llama3.1:8b`（base）から **`gemma4-12b-it-qat`（G4）** へ替える．変えるのはモデルの識別子だけである．

- G4 の登録：`google/gemma-4-12B-it-qat-q4_0-gguf` の `gemma-4-12b-it-qat-q4_0.gguf` を gpu4 の `hf download`（rev 29d0977．既定のキャッシュ．運用ルール 15）で取得する．Ollama 0.35.1 の container で，`FROM <GGUF>` だけの Modelfile から `ollama create` する．チャットのテンプレートは GGUF に埋め込まれた公式のものを使う．既存の経路（`artifacts/cache/ollama` → 制御点 → GPU の PC）で配る．mmproj は取らない．
- 固定する構成（Iteration 22 の P と同じ）：`scripts/d0009/a3_config.py p` の条件．EnronQA・`routing: bm25_probe`（D = 24・`bm25_weight` 2・`owner_score: fused_max`）・`answer_mode: owner_answer`・`owner_m: 3`・`retrieval.fusion: rrf`・UNKNOWN の除外なしの通常のプロンプト・`answer.aggregate: max_score`・`save_candidates: true`・`http_pool: per_node`・`parallel: 30`・質問者 1 台（wafl-ctrl5）・30 台の専門家・温度 0・種 12・`num_ctx` 16384・`requester_num_parallel` 2・`think: false`．選択は R3′（gpu4 でのオフラインの当てはめ．運用ルール 11 の併記）．

### 判定モデル（採点．オフライン）

- **J1** `qwen3:14b-q8_0`：`Qwen/Qwen3-14B-GGUF` の `Qwen3-14B-Q8_0.gguf`（rev 530227a．15.70 GB）．判定モデルはこれ 1 つである．
- **参考** qwen3:8b（既存）：過去の数値との橋渡しに使う．採否には使わない．
- **選定基準**（結果を見る前に決めた）：
  - CJ1：開発元の公式 org の GGUF で，Ollama 0.35.1 がそのまま読める形式であること．
  - CJ2：開発元が回答の系統（Meta・Google）と違うこと．
  - CJ3：重みと KV（16384 × 2 系列）の合計の見積もりが 28 GB 以下であること（32 GB のうち 4 GB を余裕に残す）．
  - CJ4：量子化が 4 bit 以上であること．
  - CJ5：思考を止められること．
  - CJ7（メジャーさ）：元モデルの公式 repo の HF の直近 30 日の downloads が 1,000,000 以上，または likes が 1,000 以上であること（2026-11-08 に取った値）．
  - CJ6（選び方）：CJ1〜CJ5・CJ7 を満たすものを，元モデルの 30 日の downloads の多い順に並べ，最上位の 1 個を選ぶ．参考の qwen3:8b は数えない．
  - 量子化は，32 GB に載る範囲で公式の最も高い精度（Q8_0）を使う．
- **登録と動かし方**：gpu4 の既存の判定の container（`atrium-judge-ollama-local`，Ollama 0.35.1，volume `atrium-judge-ollama`）で，`hf` のキャッシュの GGUF を読み取り専用で mount し，`ollama create` で登録する（運用ルール 15 の取り込み）．判定のプロンプト（`atrium judge` の既存のもの）・温度 0・`think: false`・`num_ctx` 16384 は J1 と参考の qwen3:8b で同じにする．wafl の Ollama は使わない．gpu4 の GPU は他の研究者と共有なので，使う前に nvidia-smi で空きを確かめ，一度に動かす判定モデルは 1 つにする．

### 質問集合（運用ルール 10）

- **判定**：**Q = H ∪ H2**（5,669 問）．base の H は `d0009_a3_p1`（Iteration 22），base の H2 は `d0009_m1_h2_base`，G4 は `d0009_m1_h_g4`・`d0009_m1_h2_g4` である．H2 は正答率を一度も見ていない．H は，R3′ の正答率を qwen3:8b の判定で見ているが，G4 の値と J1 の判定の値は一度も見ていない．
- **dev300**（`d0009_m1_dev300_g4`．dev から種 12 で選んだ 300 問）：生成の後に採点するので，実機へ進むかの事前ゲートには使えなかった．記述として，base（`d0009_b3s_dev` の同じ 300 問）と比べて出す．
- H の残りの base の 4 回（`d0009_a3_p2`・`p3`・`d0009_a1_n1_r1`・`n1_r2`）は，参考の qwen3:8b での記述だけに使う．

### 採点の手順（gpu4．生成の実行は再利用する）

1. J1 の取得と登録：`hf download Qwen/Qwen3-14B-GGUF Qwen3-14B-Q8_0.gguf --revision 530227a7d994db8eca5ab5ced2fb692b614357fd`（既定のキャッシュ）．sha256 を記録する．判定の container で `ollama create qwen3:14b-q8_0`（Modelfile は `FROM <GGUF>` だけ）．`ollama show` と 3 問の smoke で G-L を確かめ，`ollama ps` で G-V を確かめる．
2. 4 つの実行（base の H・H2，G4 の H・H2）の全候補に `select-features`（`ce_max`）を計算し，R3′ の最終回答を `results/<run>_R3p` に書き出す（base の H は既存の `d0009_a3_p1_R3p`）．
3. H と H2 を結合した派生の実行 `results/d0009_m1_q_{base,g4}_R3p` を作る（`results.jsonl` をつなぐ．追加だけ）．判定モデルごとに写しを作る（J1 は `…_R3p_j1`，参考は `…_R3p_jq`）．既存の `_R3p` の判定は書き換えない．
4. 写しの最終回答を `atrium judge` で採点する．判定モデルの指定は，追加だけの CLI の引数か，一時的な設定で行う．順は J1 → 参考の qwen3:8b．qwen3:8b は base の H の印が既にあるので，残りの 3 つの実行だけを採点する．
5. 作り話の 3 分類（`abstain-judge`・`fabrication-eval`．Iteration 21 の規則とプロンプト）を，J1 で，J1 が不正解とした最終回答に行う．
6. 記述：天井（候補の全件の正誤）は，時間の許す範囲で J1 で採点する．
- **件数と時間の見込み**：J1 の最終回答が 11,338 件（2 つの生成 × 5,669 問），作り話の 3 分類が約 3,000 件，参考の qwen3:8b が約 8,500 件で，合計約 2.3 万件である．gpu4 だけで，J1 に 6〜8 時間，qwen3:8b に約 2 時間の見込みである．天井の全候補（約 3.4 万件）は含めていない．

### 判定の規則（`results/d0009_m1_generator/verdict.json`．`verdict_original` は書き換えない）

記号：n は Q のうち base と G4 の両方に J1 の判定が付いた問の数，**Δ = acc_J1(G4 の R3′) − acc_J1(base の R3′)** とする．失敗・判定不能は不正解として数える．

- **検出できる差の大きさ（先に書く）**：生成を替えると，候補の文字列はほぼ全て変わる．片方だけ正解の問（b + c）を Q の 12〜20%（680〜1,130 問）と見込む．対応ありの 95% の区間の半幅は，1.96·√(b + c)/n ≈ **0.009〜0.011** になる．
- **主（H-M1．正答率）**：`uv run atrium compare results/d0009_m1_q_g4_R3p_j1 results/d0009_m1_q_base_R3p_j1` で McNemar の正確検定（両側）を行う．α = 0.05 の単独の検定で，補正はしない．結論は次の 3 つのどれかにする．結論の名前には必ず「判定モデル 1 つ（Qwen3 14B）」と付ける．
  - 「改善」：p < 0.05 で Δ > 0．
  - 「悪化」：p < 0.05 で Δ < 0．
  - 「差を検出できない」：p ≥ 0.05．
  - 併記：Iteration 22 の区間の作り方 1・2（σ²_u,P = 1.63e−7 を両側に足す）の 95% の区間，H と H2 に分けた Δ，b : c，参考の qwen3:8b での Δ と McNemar の p（記述．採否に使わない）．
- **κ（判定モデルの一致．記述とゲート）**：同じ最終回答に対する J1 と参考の qwen3:8b の正誤の Cohen の κ を，base・G4 の回答ごとと全体で出す（`judge.cohen_kappa` を再利用）．両者は同じ Qwen の系統なので，κ が高くても判定の正しさの独立の確かめにはならないことを併記する．
- **判定モデルの好みの確かめ（記述）**：J1 が正解とした回答の長さの中央値を，base と G4 で出す．
- **人手での確かめ（記述）**：J1 と参考の qwen3:8b の判定が食い違う最終回答から，base・G4 の回答を 20 件ずつ（種 12）選ぶ．agent が正解のメールと見比べて正誤を付け，J1 との一致率を記録する．
- **H-M2（作り話．記述と取り込みの条件）**：J1 での作り話の割合（最終回答のうち，3 分類で作り話とされたもの）を base と G4 で出し，対応ありのブートストラップ区間（10,000 回・種 12）を付ける．
- **H-M3（露出．記述）**：`multi_requester_eval.exposure`（N = 1）で E_any を出す（分母 73,772）．委託で送る文書（`docs_sent`）も含めて，生成モデルによらず同じ値になることを確かめる．判定モデルは露出に関わらない．
- **H-M4（費用．記述）**：候補 1 件あたりの `prefill_s`・`decode_s`・`total_s`・`output_tokens` の中央値と p95 を出す．H2 の実行の処理量（問/秒）は，同じ日の base と G4 で並べる．J1 の採点の 1 件あたりの時間も記録する．
- **限界（verdict.json と journal に必ず書く）**：判定モデルは J1 の 1 つで，系統の違う判定モデルで確かめていない．参考の qwen3:8b も同じ系統である．
- **主構成への取り込み**：次の全てを満たすときだけ，以降の d0009 の主構成の生成モデルを G4 にする．
  - H-M1 が「改善」．
  - J1 での作り話の割合の増分が +0.005 以下．
  - `total_s` の中央値が base の 2 倍以下．
  - G-K を通過．
  - それ以外は llama3.1:8b のままにする．以降の d0009 で使う判定モデルは，このイテレーションでは決めない（過去の数値と並べられなくなるので，人間の判断に残す）．

### ゲート（満たさなければ判定の前に止まり，原因を記録する）

- **G-M（出所）**：G4 と J1 の GGUF が，上の org・repo・revision から `hf download` で取得されていること．sha256 と取得の日時を `results/d0009_m1_generator/models.json` に記録する．非公式の repo は使わない．
- **G-L（読み込みと思考）**：G4（wafl）と J1（gpu4）が Ollama 0.35.1 で読み込めること．`think: false` の 3 問の smoke で，出力に思考の文（`<think>`・`<|channel>thought` など）や空の出力が無いこと．
- **G-V（VRAM）**：G4 は，preload の後に 10 台の GPU の PC の全てで `ollama ps` が 100% GPU であること．J1 は，gpu4 で `ollama ps` が 100% GPU であること．設定（`num_ctx`・並列）を変えて補うことはしない．空かなければ最大 2 時間待ち，他の研究者のプロセスには触れない．
- **J1 が使えないとき**：J1 が G-L・G-V・G-J を満たさなければ，代わりの判定モデルを足さずに，比較を行わず人間へ戻す．
- **G-J（採点）**：J1 と参考の qwen3:8b のそれぞれで，実行ごとの判定不能（解析できない出力・文脈長の超過）が 1% 以下であること．
- **G-K（判定モデルの一致）**：base の最終回答での J1 と参考の qwen3:8b の κ が 0.40 以上であること（Landis & Koch の「中程度」の下限）．満たさないときも H-M1 は出すが，結論に「判定モデルの一致が低い」と付け，主構成へは取り込まない．
- **G-S（候補の受信箱）**：G4 の実行の候補の受信箱の集合が base と一致する割合が 0.999 以上であること（融合得点の差 ≤ 1e-4 は同点として許す）．比べる相手は，H では `d0009_a3_p1`，H2 では `d0009_m1_h2_base`．
- **G-T（互換）**：`mise run check` を通ること（既知の不安定な試験は B78 (c) のとおり）．追加した CLI の引数・スクリプトは既定の挙動を変えないこと．
- **G3**：各実行の失敗（流し直しの後）が 1% 以下であること．超えたら成功した問に絞り，その旨を記録する．

### 成功条件（このイテレーションの採用）

(1) G-M・G-L・G-V・G-T・G-S・G3 を通過する．(2) J1 と参考の qwen3:8b で 4 つの実行の最終回答を採点し，G-J・G-K を確かめる．(3) H-M1〜H-M4・κ・人手での確かめ・限界を，上の規則で `verdict.json` に書く．仮説の成否（「改善」にならないこと）は採用の条件にしない．

### 期待効果（見込み．検証対象ではない）

Δ は +0.01〜+0.04 で，H-M1 は「改善」か「差を検出できない」になる．κ(J1, qwen3:8b) は 0.7〜0.85 と見込む．天井は上がる．E_any は base と同じ値になる．`total_s` は base の 1.3〜1.8 倍と見込む．

### 実装の要点（phase 2 への引き継ぎ）

- **判定モデルの指定**：`atrium judge`・`abstain-judge` に，判定モデルを上書きする追加だけの引数（既定は今の `judge_model`）を足すか，一時的な設定のファイルで渡す．出力は判定モデルごとの写しの実行に書き，既存の判定のファイルは書き換えない．
- **判定モデルの取り込み**：新しい `scripts/d0009/m1_import_judge.sh` を作る．中身は `hf download`（revision を固定）→ 判定の container で `ollama create` → `ollama show` と smoke（G-L）．
- **集計**：新しい `scripts/d0009/m1_verdict.py` で，Q での McNemar（`atrium compare` の出力を読む）・区間・κ・H-M2〜H-M4・限界を書く．区間は `atrium.rerun_variance` の関数を再利用する．回答は `sanitize_results.py` を通してから commit する．既存の results（運用ルール 12 の記録を含む）は変えない．
- **設定**：`config.yaml` の `llm.expert_model_gpu` は実行の後に元へ戻す（commit しない）．

### Iteration 26 実行済み：分析・考察（2026-11-08．research-cycle の phase 3．判定：棄却（主構成のプロンプトのままでは G4 の生成が破綻．人間の判断 B97 で中止）．値 `gemma4-12b-it-qat` を閉じる）

**変更**：事前登録（commit f371c42）のとおり，`llm.expert_model_gpu` を llama3.1:8b から `gemma4-12b-it-qat`（G4）へ替えて実機で流し始めた．実行の順は `d0009_m1_h2_base` → `d0009_m1_dev300_g4` →（`h2_g4`・`h_g4`）．J1（`qwen3:14b-q8_0`）は gpu4 の判定の container に登録し，base の H の最終回答の採点を並行して始めた．
- 追加したもの（既存の CLI・`src/` は変えていない）：`scripts/d0009/m1_config.py`・`m1_chain.sh`・`m1_derive.py`・`m1_import_judge.sh`・`m1_judge_j1.sh`・`m1_verdict.py`．`m1_verdict.py` は集計まで進まなかったので使っていない．
- 実機・J1 の container は停止済み，`config.yaml` は元へ戻した（`git status` で差分なし）．

**結果**
- **base の H2**（`d0009_m1_h2_base`．2,807 問）：完走．46.1 分（約 61 問/分），失敗 0．候補 8,421 件に `select-features`（`ce_max`）を計算した．正答率は見ていない（H2 は今も正答率を一度も見ていない問）．回答の採点はしていない．
- **G4 の dev300**（`d0009_m1_dev300_g4`）：最初の 48 問で中止した（`results/d0009_m1_generator/gemma4_runaway_evidence.json`）．

| 指標（G4．dev300 の最初の 48 問） | 値 |
|---|---|
| 失敗（HTTP 502） | 6 / 48 問（12.5%） |
| 成功した候補のうち `num_predict` の上限 2,048 トークンに達したもの | 102 / 126 件 |
| 出力のトークン数の中央値 | 2,048 |
| 候補の回答の文字数の中央値 | 7,013（1,000 字を超えるもの 102 件） |
| 処理の速さ | 約 4 問/分（base の約 1/15．H・H2 の全量は 20 時間以上の見込み） |

  - 出力の中身は，プロンプトの `Emails:` 欄の書き写し（`Emails: Document [0] (Title: …) Subject: … Sender: …` から始まり，メール本文が続く）である．think: false の素直な 3 問の smoke（`smoke_g4.json`）では，8〜23 トークンで正しく止まった．
- **J1 の採点**：base の H の最終回答 2,862 件のうち 1,186 件を約 73 分で採点したところで止めた（約 16 件/分）．人間の判断（B97）で，この判定は使わない．
- **未取得の指標**：G4 の H・H2 の生成，H-M1（J1 での正答率の McNemar），H-M2（作り話），H-M3（露出），H-M4 の `total_s` の比，κ（G-K），G-J，G-S，人手での確かめ，天井．G4 の dev300 の残りの 252 問．
- **ゲート**：G-M は J1 だけ記録あり（`j1_gguf.json`．sha256・revision・取得の日時）で，G4 の sha256 と取得の日時は `models.json` に記録していない．G-L 通過（G4・J1）．G-V 通過（G4 は wafl500〜509 の全てで 100% GPU，J1 は gpu4 で 100% GPU）．G-T は下の偏差 (ii)．G3 は base の H2 が 0 で，G4 は未取得．

**ノイズか信号か**：統計の検定に至っていない．ただし破綻は揺れの範囲の話ではない．候補の 81%（102/126）が上限まで生成し，失敗は G3 の上限（1%）の 12 倍である．同じ wafl・同じ設定の base の H2 は失敗 0 で，原因は G4 とプロンプトの組にある（切り分けの根拠は，同じ日の base の完走と，素直な 3 問での G4 の正常な応答）．

**仮説との一致・不一致**：仮説（Q の正答率が J1 で +0.02 以上）は検証できなかった．期待効果（`total_s` が base の 1.3〜1.8 倍）は大きく外れた（速さで約 15 倍遅い）．事前登録は「プロンプトは全モデルで同じにする」ことを単一レバーの条件にしており，その前提（同じプロンプトで両方が回答を作れる）が G4 では成り立たなかった．

**原因（未検証）**：主構成のプロンプト（`src/atrium/prompts.py` の enronqa のテンプレート）は，DSPy 風の穴埋めの書式（「Follow the following format.」の後に `Emails:`・`Question:`・`Reasoning:`・`Answer:` の欄を示し，最後を「Reasoning: Let's think step by step in order to」で終える）である．chat API の user のメッセージとして送っている．Llama 3.1 8B は最後の文の続きを書いて `Answer:` で止まるが，Gemma 4 12B は書式を最初の `Emails:` 欄から書き直すと読める（出力の先頭の観察）．これは 1 問の出力の観察からの推定で，プロンプトを替えて止まるかは確かめていない．他の要因（Gemma 4 の文脈 16,384 での局所注意，公式のテンプレートの扱い，502 の原因が生成の長さによる時間切れか）も切り分けていない．

**判定**：**棄却（主構成のプロンプトのままでは G4 の生成が破綻し，比較が成り立たない）**．値 `gemma4-12b-it-qat` を閉じる．主構成の生成モデルは llama3.1:8b のまま．
- 閉じ方は人間の判断（B96・B97 の A1）による．人間とのやり取りでは「G-D 不通過」と呼んだが，Iteration 26 の事前登録に G-D は無い（dev300 は記述の扱いで，事前のゲートとして働かないことを事前登録に書いていた）．事前登録の規則で最も近いのは G3（失敗 ≤ 1%）と取り込みの条件（`total_s` の中央値が base の 2 倍以下）で，どちらも満たさない見込みが明らかだったが，規則は「G3 を超えたら成功した問に絞る」であり，「中止して棄却」は規則の外の判断である．`results/d0009_m1_generator/verdict.json` の `verdict_original` は `rejected_aborted_generation_runaway`（`decided_by` に人間の判断と明記），`verdict_revised` は null．

**事前登録からの偏差**
- (i) dev300 の質問は「dev から種 12 で選んだ 300 問」と事前登録したが，実際は各受信箱の先頭 2 問だった．dev300 は記述にしか使わない設計で，今回は 48 問で止めたので結論は変わらない．
- (ii) G-T（`mise run check`）は連続実行の最中に流し，`config.yaml` を G4 に替えていたので無効だった（30 failed．`mise_check_during_chain_invalid.log`）．phase 3 で `config.yaml` を戻した後に確かめ直した：`uv run pytest -q` 976 passed・1 failed（B78 (c) の時間に依る不安定な試験 `test_failure_run.py`），`ruff check`・`ruff format --check`・`mypy` は通過．今回は `src/` を変えていないので，これは事後の確かめである．
- (iii) J1 の採点は約 16 件/分（1,186 件/約 73 分）で，事前登録の見込み（約 2.3 万件を 8〜10 時間，約 40 件/分）の約 1/2 だった．H・H2 の全量に進んでいれば，J1 だけで 12 時間以上かかった．
- (iv) G4 の GGUF の sha256 と取得の日時を `models.json` に記録していない（G-M の記録の欠け）．

**主張できる範囲**：Gemma 4 12B-it（公式の Q4_0 QAT．Ollama 0.35.1．`num_ctx` 16384・温度 0・think: false）は，atrium の主構成の EnronQA のプロンプト（穴埋めの書式）では回答を作らず，メールの本文を `num_predict` の上限まで書き写すことが多い（dev の最初の 48 問で候補の 81%）．このため，プロンプトを固定した生成モデルの比較は G4 では成り立たない．
**主張できない範囲**：(i) Gemma 4 12B の回答の能力（正答率・作り話）．プロンプトとの相性を見ただけである．(ii) 原因．プロンプトの書式が原因かどうかは確かめていない．(iii) 他社の最新モデル（1 系統だけを試した）．(iv) J1 による判定の性質（κ・人手との一致）．

**学び**
- **主構成のプロンプトはモデルの替えに弱い**：書式を示して最後の文の続きを書かせる穴埋めの書式は，元の論文（EnronQA の付録 B.5．DSPy の書式）とモデル（Llama）に合わせたものである．chat API で送っていても，モデルが「書式を最初から埋める」と読むと，`Emails:` 欄の書き写しになる．生成モデルを替えるレバーの前提には，プロンプトがそのモデルで回答を作れることの確かめが要る．
- **smoke は主構成のプロンプトで行う**：事前登録の G-L の smoke は素直な 3 問で，思考の文と空の出力だけを見ていた．主構成の実際のプロンプト（文脈 5 通）で数問を流し，出力のトークン数と `Answer:` の有無を見ていれば，実機の前に止められた．次にモデルを替えるときは，G-L に「主構成のプロンプトで 10 問．上限に達する割合 ≤ 5%」のような形を入れる．
- **dev300 は実機の前のゲートにならない**：dev300 を実機の列の 2 番目に置いたので，破綻を見つけたのは base の H2（46 分）の後だった．生成の破綻のような粗い失敗は，gpu4 での数問のオフラインの生成で先に見つけられる．
- **J1 の採点は見込みの約 1/2 の速さ**：Qwen3 14B Q8_0 の判定は gpu4 で約 16 件/分だった．Q の全量（最終回答だけで 11,338 件）の採点には 12 時間前後を見込む．判定モデルを大きくするときは，先に 100 件で速さを測ってから見積もる．

## Iteration 25: 回答の選択を改良したときの正答率・作り話・露出

**位置づけ**：レバー `d0009.B3_owner_and_selection` の値 `answer_selection`（回答の選択）．d0009 B3（研究の主課題．backlog B73・B86）．持ち主の特定（`owner_identification`）は Iteration 24 で棄却し，主構成の得点は CombMAX のまま固定する．事前登録はこの節で，**dev の選択・H と H2 の採点と選択の当てはめ・H2 の実機の実行のいずれよりも前に commit・push する**（Iteration 24 の偏差の反省．B86 (e)）．設計の判断は backlog B87．

### 調査で分かったこと

- **手元の数値（選択の余地）**：主構成 R3′（候補の文脈の上位 5 通と質問の cross-encoder の関連度の最大で 3 候補から選ぶ）の正答率は，dev（`p0007_a6_dev`．2,948 問）で 0.7778，H（`d0009_a3_p1`．Iteration 22）で 0.7185．候補のどれかが正解の割合は dev 0.8053・H 0.7505 で，選択が完全なら dev +0.027・H +0.032 の余地がある（H の値は Iteration 22 の `d0009_a3_p1_select` に既に出ている記録で，新しく見たものではない）．dev で R3′ が誤り，かつ別の候補が正解の問は 81 問（2.7%）．dev で R3′ と R1′（融合得点）の選んだ候補の正誤が食い違う問は 147 問（今回の phase 1 で dev だけを数えた）．
- **(c) の作り話**：Iteration 21（A2）で，主構成の選んだ回答の作り話は，持ち主以外の回答を選んだ問で 0.387，持ち主の回答を選んだ問で 0.151．通常のプロンプトでは持ち主以外の候補も UNKNOWN と言わずに答える（A6 の dev で UNKNOWN 0 件）ので，選択を誤ると作り話がそのまま最終回答になる．
- **R3′ が見ていないもの**：R3′ の特徴量は「質問と文脈の関連度」だけで，**回答の文字列を見ていない**．文脈は質問に関係があっても，回答がその文脈に支えられているか，回答が「メールに書かれていない」のような答えになっていないか，他の候補と一致するかは使っていない．p0007 A5・A6 で試した規則（R0′〜R6′）も全て候補ごとの単一の特徴量か，等しい重みの順位の和（R4′）で，dev で重みを学習したものは無い．
- **回答の検証（verifier）で候補を選ぶ**：Wang et al.（2024．"Speculative RAG: Enhancing Retrieval Augmented Generation through Drafting"．arXiv:2407.08223）は，文書の部分集合ごとに小さな LM で回答の下書きを作り，大きな LM が「回答と根拠の自己整合（条件付き確率）」と「根拠が回答を支えるか（自己反省のプロンプトの Yes の確率）」の得点で下書きを 1 つ選ぶ形で，下書きを作った LM 単体より正答率が上がると報告している．手元の構成（受信箱ごとに文脈を作り，候補を 1 つ選ぶ）はこの「部分集合ごとの下書きから選ぶ」形と同じで，R3′ は文脈の関連度だけを見る点で検証を省いた形に当たる．
- **回答の再順位づけの証拠の集約**：Wang et al.（2018．"Evidence Aggregation for Answer Re-Ranking in Open-Domain Question Answering"．ICLR 2018．arXiv:1711.05116）は，複数の文章から取り出した回答の候補を，同じ回答を支える文章の数（strength）と，回答に関係する文章が質問を覆う度合い（coverage）で並べ直すと正答率が上がると報告している．手元では 3 候補の回答の一致（他の候補と同じことを言っているか）が strength に当たる．ただし通常のプロンプトでは持ち主以外の候補も似た話題から似た回答を作りうるので，一致が正しさを示すとは限らない（推測．dev で確かめる）．
- **安い特徴量から正しさを予測する較正器**：Kamath, Jia & Liang（2020．"Selective Question Answering under Domain Shift"．ACL 2020．arXiv:2006.09462）は，文章の長さ・回答の長さ・上位 5 個の softmax の確率の 7 個の特徴量の random forest で QA モデルの誤りを予測する較正器が，最大の確率（MaxProb）だけより良く誤りを見分けると報告している．手元の候補には既に 7 個の数値の特徴量（`top_score`・`probe_fused`・`bm25_max`・`rrf_max`・`avg_logprob`・`ce_max`・`ce_top1`）が保存されており，回答の文字列から長さ・一致・「書かれていない」型の表現も作れるので，dev の候補の正誤（判定済み）から候補の正しさを予測し，最も高い候補を選ぶ形にできる．
- **退けた案（LLM による検証）**：Speculative RAG の形をそのまま使い，8B の LLM に「文脈が回答を支えるか」を問う案は，(i) 正誤の判定モデルと同じ系統の LLM（qwen3:8b）を選択にも使うと判定の偏りを選択が真似る恐れがあり（推測），(ii) 質問者（wafl-ctrl5）に GPU が無く実機の経路に載せる形が今の cross-encoder 以上に重い（候補ごとに 1 回の生成）ので，今回は選ばない（B87 (d) に申し送る）．cross-encoder は既に R3′ で質問者へ渡る同じ文書だけを使うので，回答を入れた cross-encoder の得点は露出を変えない．

### 仮説

R3′ に回答の文字列の情報（回答を入れた cross-encoder の関連度，他の候補との一致，「書かれていない」型の表現，長さ）と既存の特徴量を足し，dev の候補の正誤から学習した選択にすると，同じ候補（生成を流し直さない）のまま，(c)（持ち主が候補内で別を選ぶ）と持ち主以外の作り話が減り，Q の正答率が +0.005〜+0.012 上がる．文書は R3′ と同じものしか質問者へ渡らないので，露出（E_any）と公開情報からの推定されやすさは変わらない．

### 単一レバー

**保存した 3 候補から最終回答を 1 つ選ぶ規則**を，今の R3′（`ce_max` の最大．UNKNOWN の除外なし）から，**dev だけで次の候補から選んだ 1 つ**へ替える．候補の回答そのもの（持ち主の特定・m = 3・生成・プロンプト）と，質問者へ渡る文書は変えない．

| 記号 | 中身 | 学習 |
|---|---|---|
| 基準 R3′ | `ce_max`（質問と文脈の上位 5 通の関連度の最大） | なし |
| S1 | `ce_qa_max`：bge-reranker-v2-m3（R3′ と同じモデル・revision・batch 4・「題 + 改行 + 本文」）で，質問と回答をつないだ文（`question + "\n" + answer`）と文脈の上位 5 通それぞれの関連度の最大 | なし |
| S2 | `ce_ans`：同じ cross-encoder で（質問，回答）の組の関連度 | なし |
| S3 | ロジスティック回帰（候補が正解か否か．L2・C = 1.0・種 12・`class_weight` なし）．特徴量は 1 問の 3 候補の中で標準化した `ce_max`・`ce_top1`・`probe_fused`・`top_score`・`bm25_max`・`rrf_max`・`avg_logprob`・log(回答の文字数 + 1)・一致（他の候補との語の F1 の最大．NFKC・小文字・英数字以外を空白に）と，標準化しない 0/1 の「書かれていない」型の表現（正規表現．下の実装の要点で固定）の 10 個．1 問の中で予測の確率が最大の候補を選ぶ | dev |
| S4 | S3 の特徴量に `ce_qa_max`・`ce_ans` を足した 12 個 | dev |

- **選び方（dev 2,948 問だけ．H・H2 は見ない）**：5 通りの dev の正答率（分母 2,948．失敗・判定不能は不正解．S3・S4 は受信箱で束ねた 5 分割の交差検証の外側の予測で数える）が最大のもの．最大との差が 0.002 以内なら，学習なし（S1・S2）を学習あり（S3・S4）より，特徴量の少ないもの（S3 を S4 より）を優先する．同点の候補（予測・得点の差 ≤ 1e-6）は候補の並びの先の方．選んだものが S3・S4 なら，dev の全 2,948 問で学習し直した重みを `results/d0009_b3_select/answer_selector.json` に固定し，以降は変えない．
- **dev の正誤の印**：`p0007_a6_dev` の候補（8,844 件）を，H と同じ判定モデル（Iteration 22 の gpu4・wafl の qwen3:8b．Q4_K_M．温度 0）で採点し直した印を使う（制御点の旧い判定モデルと G-J で 0.89〜0.91 しか一致しないため．学習の印と判定の印を同じ判定モデルにそろえる）．既存の `p0007_a6_dev` は変えず，写しの `results/d0009_b3s_dev/` に書く．

### 固定する構成（Iteration 22 の P と同じ）

`scripts/d0009/a3_config.py p` の条件：EnronQA・`routing: bm25_probe`（D = 24・`bm25_weight` 2・`owner_score: fused_max`）・`answer_mode: owner_answer`・`owner_m: 3`・`retrieval.fusion: rrf`・UNKNOWN の除外なしの通常のプロンプト・`answer.aggregate: max_score`・`save_candidates: true`・`http_pool: per_node`・`parallel: 30`・質問者 1 台（wafl-ctrl5．`cluster.extra_requesters` は空）・30 台の専門家・llama3.1:8b（wafl500〜509）・温度 0・種 12．
- **運用ルール 11 の併記**：基準（R3′）も新しい規則も保存した候補へのオフラインの当てはめである．R3′ の実機の選択との一致を確かめた範囲は `p0007_f6_agree` の 300 問と Iteration 22 の G2（test 全問．gpu4）．新しい規則は実機の経路に載せない（質問者に GPU が無い．S3・S4 の追加の計算は質問者の CPU で済むが，`ce_max`・`ce_qa_max` は R3′ と同じく GPU が要る）．

### 質問集合（運用ルール 10）

- **選ぶ**：dev（2,948 問）だけ．
- **判定**：**Q = H ∪ H2**（5,669 問）．H（2,862 問）の候補は Iteration 22 の **`d0009_a3_p1`**（事前に 1 つに決める．選択の比較は同じ候補の上の対応ありなので，流し直しの揺れは両方に共通）．**H2（2,807 問．Iteration 24 で作った `holdout2`）の候補は，今回，主構成を実機で 1 回流して作る**（`d0009_b3s_h2_base`）．H2 は正答率を一度も見ていない．H は R3′ と R0′〜R6′ の正答率を Iteration 22・23 で見ているが，新しい規則（S1〜S4）の値は一度も見ていない．
- H の残りの 4 回（`d0009_a3_p2`・`p3`・`d0009_a1_n1_r1`・`n1_r2`）に同じ 2 つの規則を当てはめた差は記述として出す（判定に使わない）．

### 実行（実機．運用ルール 8・13）

| run_id | 構成 | 問 |
|---|---|---|
| `d0009_b3s_h2_base` | 主構成（上の固定する構成．`question_split: holdout2`） | H2（2,807 問） |

- G-D（下）を通過したときだけ流す．前に全 11 台の GPU の使用状況と `ollama ps` を記録し，GPU の PC が空くまで最大 2 時間待つ（他の研究者のプロセスには触れない）．失敗した問（502・timeout）だけを同じ run_id で 1 回流し直すことは許す．1 回目の終わりに `run_meta.json` を写す．所要の見込みは約 50 分．
- 採点：候補の全件（約 8,400 件）を qwen3:8b で（`judge --resume --share-progress`．同じ (qid, 回答) は 1 回だけ）．gpu4 と，実験に使っていない wafl500〜509（運用ルール 14．nvidia-smi で空きを確かめ，使用状況を記録）．`select-features`（`ce_max`・`ce_top1`）と新しい `ce_qa_max`・`ce_ans` は gpu4 の GPU．

### 判定の規則（`results/d0009_b3_select/verdict.json`．`verdict_original` は書き換えない）

記号：n は Q のうち候補があり判定の付いた問．**Δ = acc(new) − acc(R3′)**（同じ候補の上の 2 つの選択）．

- **検出できる差の大きさ（先に書く）**：同じ候補の上の比較なので，片方だけ正解の問（b + c）は選ぶ候補が変わり，かつ正誤が違う問だけになる（Iteration 23 の「要求の届き方の揺れ」は入らない．B86 (c)）．dev の R3′ 対 R1′ の食い違い 147 問（5.0%）を目安に b + c を Q で 200〜300 と見込むと，**対応ありの区間の半幅は 1.96·√(b + c)/n ≈ 0.0049〜0.0060**（H だけなら 0.0068〜0.0084）．したがって「改善」と言えるのは Δ が約 +0.005〜+0.006 を超えるとき．
- **区間**：(1) 問の対応ありのブートストラップ（10,000 回・種 12．Iteration 22 の区間の作り方 1 で各設定の実行が 1 回の場合），(2) 分散の分解（区間の作り方 2．σ²_u は Iteration 22 の σ²_u,P = 1.63e−7 を両側に足す．Iteration 24 と同じ扱い）．
- **H-B3s（正答率．主）**：(1)(2) の **両方の 95% 区間の下端 > 0 なら「改善」**，両方の上端 < 0 なら「悪化」，それ以外は「決まらない」．併記：McNemar の b : c・正確検定の p，H と H2 に分けた Δ，区分 (a)(b)(c) の割合・正答率（R3′ と new．d0007 §4.1 と同じ定義），候補のどれかが正解の割合（天井），H の残り 4 回の Δ（記述）．
- **H-B3f（作り話．記述と取り込みの条件）**：選んだ回答を A2 の 3 分類（正解・わからない・作り話．`atrium abstain-judge`・`fabrication-eval`．Iteration 21 の規則とプロンプト）に分け，作り話の割合を R3′ と new で出す（対応ありのブートストラップ区間）．採点は Q の 2 つの規則が選んだ回答のうち不正解のものだけ．人手での確かめは，2 つの規則で選んだ回答が違う問から 30 件（種 12）を agent が見て，判定モデルの 3 分類との一致を記録する（記述）．
- **H-B3e（露出．記述）**：`multi_requester_eval.exposure` の数え方（N = 1．選択の採点のために質問者へ渡る各候補の上位 5 通）で E_any を R3′ と new で出す（分母 73,772）．新しい規則は同じ文書と回答の文字列だけを使うので，同じ値になることを確かめる（違えば原因を記録する）．公開情報・probe は変えないので，公開情報からの持ち主の推定されやすさ（top-1 0.726・AUC 0.975）は不変として記録する（測り直さない）．
- **主構成への取り込み**：H-B3s が「改善」で，かつ作り話の割合の増分（new − R3′）≤ +0.005 のときだけ，選んだ規則を以降の d0009 の主構成の選択にする（`results/d0009_b3_select/answer_selector.json` を固定）．それ以外は R3′ のまま．

### ゲート（満たさなければ判定の前に止まり，原因を記録する）

- **G-T（互換）**：既存の `select-eval`・`select-features` の出力が今と同じ（新しい欄・ファイルは追加だけ），`mise run check`（既知の不安定な試験は B78 (c) のとおり記録）．
- **G-R（退行）**：新しいコードで計算し直した R3′ の選択が，(i) `results/d0009_a3_p1_R3p` の選んだ候補と H の全問一致，(ii) `results/p0007_a6_dev_select` の R3′ の正解数 2,293（旧い判定の印の上）と一致すること．**同点の許し方**：`ce_max` の差 ≤ 1e-6 の候補は同点とみなし，どちらを選んでも一致とする（Iteration 24 の学び）．
- **G-J2（採点）**：dev の採り直しの判定不能 ≤ 1%．旧い印との一致率は記述（G-J と並べる）．
- **G-D（dev の選択．実機に進むか）**：5 通りの dev の正答率を全て `results/d0009_b3_select/select_dev.json` に残し，選んだものが R3′ より dev で **+0.006 以上**（同じ新しい印の上で比べる）．+0.006 の根拠：上の検出できる差の上側（Q で約 0.006）で，dev から Q への縮み（A5 の R3：dev の増分 +0.0295 → test +0.0262）を考えるとこれ未満では Q で「改善」になる見込みが小さい．**満たさなければ H2 の実機も H・H2 への当てはめも行わず，このイテレーションは「棄却（ゲート不通過）」とする**．
- **G-D′（記録の固定）**：G-D を通過したら，dev の結果と選んだ規則（学習ありなら重みの sha256）をこの節の末尾に「追記」として書き，**H・H2 に新しい規則を当てはめる前に commit・push する**．
- **G-S（H2 の候補）**：`d0009_b3s_h2_base` の候補の受信箱の集合が，Iteration 24 のオフラインの選択（`results/d0009_b3_owner/offline_selection_q.json` の H2 の部分．基準の CombMAX）と一致する割合 ≥ 0.999（融合得点の差 ≤ 1e-4 は同点として許す）．
- **G-B（環境．記述と条件）**：H2 の R3′ の正答率を記録する（基準値は無い）．8B が CPU に載った GPU の PC があれば記録する．流し直さない．
- **G3**：H2 の実行の失敗（流し直しの後）≤ 1%．超えたら成功した問に絞り，その旨を記録する．

### 成功条件（このイテレーションの採用）

(1) G-T・G-R・G-J2 を通過し，G-D の結果（通過・不通過）を dev の 5 通りの値とともに `verdict.json` に書く．(2) G-D を通過した場合は G-D′ の commit・push の後に H2 を実機で流して全て採点し（判定不能 ≤ 1%），G-S・G3 を確かめ，Q で 2 つの規則を当てはめる．(3) H-B3s・H-B3f・H-B3e を上の規則で出す．G-D が不通過なら，実機を流さずに「棄却（回答の文字列と既存の特徴量による選択の替え方では改良が見込めない）」として記録し，レバーの値 `answer_selection` を閉じる．仮説の成否（H-B3s が「決まらない」）は採用の条件にしない．

### 期待効果（見込み．検証対象ではない）

dev で選ばれるのは S3 か S4 で，dev の増分は +0.006〜+0.012．Q の Δ は +0.004〜+0.010 で，「改善」か「決まらない」．(c) の問が 1〜2 pt 減り，作り話の割合は 0.005〜0.01 下がる．E_any は R3′ と同じ値．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既存の CLI の挙動は変えない）

- **回答を入れた cross-encoder**：`atrium select-features` に省略できる `--answer-aware`（既定は今の挙動）を足し，`ce_qa_max`（`question + "\n" + answer` と各文脈）と `ce_ans`（質問と回答）を新しいファイル `ce_answer_features.jsonl` に書く（既存の `ce_features.jsonl` は書き換えない）．`CrossEncoderReranker` を再利用し，モデル・revision・batch 4 は R3′ と同じ．gpu4 の GPU は共有なので OOM なら待って繰り返す（Iteration 22 の学び）．
- **選択の評価**：新しい `src/atrium/answer_select_eval.py` と CLI `atrium answer-select-eval`（dev の 5 通りの正答率と受信箱で束ねた 5 分割の交差検証，全 dev での学習と重みの JSON の書き出し，固定した規則の Q への当てはめ，区間 (1)(2)，区分 (a)(b)(c)，McNemar）．選んだ候補を `--derived-run` で `results/<run>_S*` に書き出し，`fabrication-eval`・`multi_requester_eval.exposure` がそのまま読めるようにする．区間は `atrium.rerun_variance` の関数を再利用する．
- **特徴量の定義の固定**：一致は語の集合の F1（正規化は `agree` と同じ NFKC・小文字・英数字以外を空白に）．「書かれていない」型の正規表現は大文字小文字を区別せず `\b(not (mentioned|provided|specified|stated|included|available)|does not (mention|say|specify|provide|include|state)|no (information|mention)|cannot be determined|unable to (determine|find)|there is no)\b` に固定し，dev を見て変えない．標準化は 1 問の 3 候補の中の平均・母標準偏差（分母に 1e-9）で，特徴量の無い候補は 0（平均）とする．
- **試験**：`tests/test_answer_select_eval.py`（固定の小さな入力で，S1 の同点の扱い，標準化，束ねた交差検証で同じ受信箱が学習と評価に跨がらないこと，R3′ の再計算が `select-eval` と同じ選択になること，正規表現の固定の例）．
- **H2 の実機の準備**：Iteration 24 は実機を流していないので，制御点の `<data_dir>/enronqa/` に `benchmark/holdout2_*.jsonl` と `queries/holdout2/` があるかを確かめ，無ければ gpu4 から写す（追加だけ．既存のファイルは変えない）．H2 の smoke（受信箱ごとの先頭 1 問）は判定に使わない．
- **実行の連鎖**：`scripts/d0009/b3s_chain.sh`（H2 の実機の実行．`scripts/d0009/a3_chain.sh` の形）と，採点・特徴量の `scripts/d0009/b3s_score_all.sh`．`config.yaml` は実行の後に元へ戻す（commit しない）．回答は `sanitize_results.py` を通してから commit する．既存の results（運用ルール 12 の記録を含む）は変えない．

### Iteration 25 実行済み：分析・考察（2026-11-08．research-cycle の phase 3．判定：棄却（ゲート G-D 不通過）．値 `answer_selection` を閉じる）

**変更**：保存した 3 候補から最終回答を選ぶ規則を，R3′（`ce_max` の最大）から dev で 5 通り（S1・S2：回答を入れた cross-encoder，S3・S4：候補の正しさのロジスティック回帰）から選んだ規則へ替える案を，dev だけのオフラインのゲートで評価した．事前登録は commit 0439c28（dev の選択より前），phase 2 の結果は commit d21fbde．実機（H2 の `d0009_b3s_h2_base`）・H と H2 への当てはめ・作り話と露出の測定は，事前登録の規則どおり行っていない．
- 追加したもの（既存の CLI の挙動は変えない）：`atrium answer-select-eval`（`src/atrium/answer_select_eval.py`），`atrium select-features --answer-aware`（`ce_answer_features.jsonl`），試験 `tests/test_answer_select_eval.py`，実機の連鎖の準備 `scripts/d0009/b3s_{chain.sh,config.py,score_all.sh,judge_dev.sh}`（使っていない）．
- 計画外の変更：`src/atrium/judge.py` で，判定の入力が Ollama の文脈長（16,384 トークン）を超えたときの HTTP 400（`exceeds the available context size`）を，繰り返しの打ち切りと同じく判定不能（None）として返す（従来は再試行を続けた）．dev の 1 問（候補 6 件）が該当．`tests/test_judge.py` に試験を足した．
- 採点：dev の候補 8,844 件を gpu4 の qwen3:8b（H と同じ判定モデル）で採り直した（`results/d0009_b3s_dev/`．既存の `p0007_a6_dev` は変えていない）．wafl の Ollama の起動は権限の分類器に拒否されたので，採点は gpu4 だけで行った（運用ルール 14 の並列の分担はできていない）．

**結果**（dev 2,948 問．新しい印．S3・S4 は受信箱で束ねた 5 分割の交差検証の外側の予測．`results/d0009_b3_select/select_dev.json`）

| 規則 | 正解数 | 正答率 | R3′ との差 | 対応あり b : c（new だけ正解 : R3′ だけ正解）・McNemar p（記述） |
|---|---|---|---|---|
| R3′（基準） | 2,131 | 0.7229 | − | − |
| S1 `ce_qa_max` | 2,017 | 0.6842 | −0.0387 | 32 : 146・p = 1e−18 |
| S2 `ce_ans` | 1,461 | 0.4956 | −0.2273 | − |
| **S3（選択）** | 2,141 | 0.7263 | **+0.0034** | 37 : 27・p = 0.26（区間 −0.0017〜+0.0088） |
| S4 | 2,145 | 0.7276 | +0.0047 | 36 : 22・p = 0.087（区間 −0.0003〜+0.0098） |

- 選び方の規則（最大との差 0.002 以内は特徴量の少ない方）で S3 を選択．S4 を選んでいても +0.0047 < +0.006 で G-D は不通過になる．b : c と区間は phase 3 で事後に数えた記述（ブートストラップ 10,000 回・種 12）で，判定に使っていない．
- 区分（R3′ → S3）：(a) 持ち主が候補外 218 問（7.4%．選択では変わらない）の正解 58 → 64，(b) 持ち主を選んだ 2,516 → 2,530 問の正解 1,960 → 1,970，(c) 持ち主が候補内で別を選んだ 214 → 200 問（7.3% → 6.8%）の正解 113 → 107．
- 天井：候補のどれかが正解 0.750（2,211 問）．R3′ との差は 80 問（+0.027）で，S3 はその 1/8（純 10 問）を取り戻しただけ．持ち主が候補内のとき持ち主の候補が正解の割合は 0.770．
- S3 の重み（全 dev で学習．標準化した特徴量）：「書かれていない」型の表現 −2.98 が突出し，次いで `ce_max` +0.57・`probe_fused` +0.46・`avg_logprob` +0.41．一致（agree）は +0.002 でほぼ 0，回答の長さは −0.07．
- ゲート：G-T 通過（phase 3 でも `uv run pytest -q` 976 passed・1 failed．失敗は B78 (c) の時間に依る不安定な試験 `test_failure_run.py` の 1 件で，今回の変更と関係しない）．G-R 通過（旧い印の dev の R3′ 正解 2,293 で一致，H の `d0009_a3_p1_R3p` と 2,862/2,862 が厳密に一致）．G-J2 通過（判定不能 6/8,844 = 0.07%．旧い印との候補ごとの一致 0.957）．**G-D 不通過**（+0.0034 < +0.006）．

**ノイズか信号か**：S3 の +0.0034 は 10 問の純増で，対応ありの区間（−0.0017〜+0.0088）と McNemar（37 : 27，p = 0.26）のどちらでも 0 と区別できない．S4 の +0.0047 も下端が 0 をわずかに下回る．「回答の文字列の特徴量を足すと選択がわずかに良くなる」可能性は残るが，大きさは +0.003〜+0.005 で，事前登録の見込み（dev +0.006〜+0.012）の下限に届かない．dev から Q への縮みを考えると Q の Δ は +0.003 前後で，Q の検出できる差に届かず「決まらない」になる見込みが高い．ゲートは実機（約 50 分）と H2 の採点（約 8,400 件）を使わずに止めるために置いたもので，意図どおりに働いた．一方，S1・S2 の悪化（−0.039・−0.227）は区間が 0 から大きく離れた信号である．回答を入れると cross-encoder は「質問と回答の文面が似ているか」を見るようになり，持ち主以外の候補がもっともらしい回答を作る問で誤りを選ぶ（S2 は (c) が 38% に増える）．

**仮説との一致・不一致**：仮説（Q の正答率 +0.005〜+0.012）は検証の手前で止めたので成否は言えない．期待（dev で S3 か S4，dev の増分 +0.006〜+0.012，(c) が 1〜2 pt 減る）のうち，S3・S4 が上位に来たことと (c) の割合が 0.5 pt 減ったことは期待の向きに合うが，大きさは下回った．(c) の問の数が減っても (c) の正解は 113 → 107 に減っており，S3 は (c) の中の正誤を見分けているのではなく，持ち主の候補を選ぶ問を増やしている（(b) が 14 問増えた）．

**判定（事前登録の規則．`verdict_original`．書き換えていない）**：G-T・G-R・G-J2 は通過，G-D は不通過．成功条件の最後の文「G-D が不通過なら，実機を流さずに『棄却（回答の文字列と既存の特徴量による選択の替え方では改良が見込めない）』として記録し，レバーの値 `answer_selection` を閉じる」に当たる．`results/d0009_b3_select/verdict.json` の `verdict_original` は `rejected_gate_not_passed`，`verdict_revised` は null．

**採否：棄却（ゲート G-D 不通過）**．主構成の選択は R3′ のまま．`answer_selector.json` には S3・S4 の全 dev の重みが記録として書かれているが，G-D 不通過なので主構成に取り込まない（事前登録の G-D′ の「固定」は通過時の扱い）．これで `d0009.B3_owner_and_selection` の 2 つの値（持ち主の特定・回答の選択）はどちらも棄却で閉じた．

**偏差**：(i) 事前登録の「実装の要点」と「実行」には採点を gpu4 と wafl500〜509 で分担するとあるが，wafl の Ollama の起動が権限の分類器に拒否され，gpu4 だけで採点した（結果は変わらない．所要時間だけ延びた）．(ii) judge.py の変更は事前登録に無い．判定不能を 1 問ぶん増やすだけで，G-J2 の上限（1%）の内にある．(iii) Iteration 24 の偏差（事前登録の commit が結果と同じだった）は今回は直っている（0439c28 が d21fbde より前）．

**主張できる範囲**：EnronQA の dev（2,948 問．qwen3:8b の判定）で，保存した 3 候補の選択に回答の文字列の特徴量（回答を入れた cross-encoder・長さ・候補間の一致・「書かれていない」型の表現）と既存の 7 特徴量を使ったロジスティック回帰は，R3′ に対し +0.0034〜+0.0047（区間は 0 を含む）しか正答率を上げない．回答を入れた cross-encoder の得点だけで選ぶと −0.039〜−0.227 悪化する．
**主張できない範囲**：(i) Q（H ∪ H2）の正答率・作り話・露出は測っていない．(ii) LLM に「文脈が回答を支えるか」を問う検証（B87 (b)）は試していない．今回の特徴量はどれも回答と文脈の照合（支えの有無）を直接は見ていない．(iii) ロジスティック回帰以外の学習器（木など）や特徴量の組み合わせは試していない（dev で探すほど過学習の恐れが増す）．

**学び**
- **判定モデルの違いは正答率の水準を 5 pt 動かす**：dev の R3′ は旧い印（制御点の判定モデル）で 0.7778，qwen3:8b の印で 0.7229（−0.055）．候補ごとの一致は 0.957 でも，新しい判定モデルが系統的に厳しく，問の正答率の水準がずれる．調査の段階で「dev 0.7778 対 H 0.7185」を問の違いのように並べたが，その差の大部分は判定モデルの違いだった．質問集合の間で水準を比べるときは，同じ判定モデルで採り直した値だけを並べる．
- **同じ候補の上の選択の比較は，食い違いが見込みよりずっと少ない**：S3 と R3′ で選ぶ候補が変わった問は 223 問あったが，正誤が食い違ったのは 64 問（37 : 27）だけで，事前登録で見込んだ「R3′ 対 R1′ の 147 問」の半分以下だった．選ぶ候補が変わる問の多くは，入れ替わる 2 つの候補の正誤が同じ（どちらも誤りか，どちらも正解）問である．したがって検出できる差は事前登録の見込み（Q で半幅 0.005〜0.006）より小さい（b + c を dev の比で Q に移すと約 120 で半幅 約 0.004）．次に選択を比べるときは，dev の b + c を先に数えて Q の半幅を見込む．ただし今回のゲートの閾値は事前登録どおり +0.006 で，事後に下げない．
- **選択の余地そのものが小さい**：dev で R3′ が誤り，かつ別の候補が正解の問は 80 問（2.7%）で，完全な選択でも +0.027．安い特徴量の学習はその 1/8 しか取れない．効いた特徴量はほぼ「書かれていない」型の表現（係数 −2.98）だけで，これは「持ち主以外の受信箱が答えられないと言っている」ことを拾っている．通常のプロンプトでは持ち主以外の候補の多くが拒否せずに答える（A6 の dev で UNKNOWN 0 件）ので，この特徴量の効く問は限られる．
- **回答を入れた cross-encoder は選択を悪くする**：質問と回答の関連度（S2）は「回答が質問に合う形をしているか」を見るだけで，作り話も高い得点になる．回答と文脈を合わせた関連度（S1）も R3′ より 3.9 pt 悪い．候補の検証には「文脈が回答を支えるか」を直接問う形（含意・LLM の検証）が要る（推測．Speculative RAG の自己反省の得点がこれに当たる）．
- **オフラインのゲートは 2 回続けて実機の数時間を省いた**：Iteration 24（持ち主の特定）・25（回答の選択）とも，dev か H のオフラインの値が検出できる差に届かないことを実機の前に示した．B3 の残りの余地は，持ち主の取りこぼし（候補外 7.4%）と選択の余地（2.7%）のどちらも，安い得点・特徴量の組み替えでは取れない大きさにある．

## Iteration 24: 持ち主の特定を改良したときの正答率・露出・推定されやすさ

**位置づけ**：レバー `d0009.B3_owner_and_selection` の値 `owner_identification`（持ち主の特定）．d0009 B3（研究の主課題．backlog B73・B84）．回答の選択（`answer_selection`）は次のイテレーションに回し，今回は R3′ に固定する．事前登録はこの節で，実機を動かす前に commit・push する．設計の判断は backlog B85．

### 調査で分かったこと

- **手元の数値（どこで持ち主を取りこぼすか）**：p0007 A3 のオフライン（test 2,940 問．journal の「p0007 A3：持ち主の特定のオフラインのゲートの結果」）で，今の方式（bm25_fuse・D = 24）の hit@3 は 0.9364（exact）/ 0.9320（published．実機と同じ）．全 30 台に probe する D = 30 でも bm25_fuse の hit@3 は 0.9439（dev は D = 16・24・30 で 0.904・0.928・0.935）にとどまる．したがって**取りこぼし（約 6.8%）の大部分（約 5.6 pt）は 1 段目（要約で 24 台を選ぶ段）ではなく，2 段目（probe に答えた受信箱の得点の付け方）で起きている**．2 段目の得点は「受信箱の中の密ベクトルの最高の内積」と「受信箱の中の BM25 の最大」を答えた受信箱の中で標準化して z(dense) + 2·z(bm25) とする手で決めた式で，2 つの最大は別の文書から来てもよく，2 位以下の文書は使っていない．
- **F-7 の教訓**：候補を 3 → 4 に増やすと (a)（持ち主が候補外）は 6.8% → 5.5% に減ったが，(c)（持ち主が候補内で別の回答を採る）が増え，正答率は −0.0027（−0.0095〜+0.0041）で変わらなかった（d0007 §4.1）．候補を増やすのではなく，**同じ m = 3 の中に持ち主が入る割合を上げる**方が (c) を増やしにくい（推測）．
- **A4 の教訓（hit@3 と正答率は一致しない）**：hit@3 を 0.839 → 0.932（+0.093）に上げた A4 の正答率の増分は +0.038 で，新しく候補に入った問は難しかった（入った問の正答率 0.7775 → 0.7507）．hit@3 の増分から正答率を見込むときは，係数を「入った問と入らない問の正答率の差（約 0.55）」ではなく A4 の実績の約 0.4 とする（B84 (c)）．
- **得点の集め方（専門家検索の投票）**：Macdonald & Ounis（2006．"Voting for candidates: adapting data fusion techniques for an expert search task"．CIKM 2006．http://terrierteam.dcs.gla.ac.uk/publications/p387-macdonald.pdf，同著者の KAIS 版 "Voting techniques for expert search" http://terrierteam.dcs.gla.ac.uk/publications/fulltext_kais.pdf）は，人（候補）の得点を，その人の文書の検索得点から作る 12 の投票の方式を比べ，最大（CombMAX）だけでなく，上位の文書の数（票の数）と得点の大きさの両方を使う expCombSUM・expCombMNZ が TREC 2006 の MAP で最良，TREC 2005 では BM25 の下で CombMAX が上回る，と報告している．持ち主の受信箱を当てる問題は「質問に答えられる人を当てる」専門家検索と同じ形で，今の方式は CombMAX に当たる．EnronQA の質問は 1 通のメールから作られている（1 通で答えが決まる）ので，最大で十分な可能性もある（推測．dev で確かめる）．
- **資源の順位づけの学習**：Dai, Kim & Callan（2017．"Learning To Rank Resources"．SIGIR 2017．https://www.cs.cmu.edu/~callan/Papers/sigir17-Zhuyun-Dai.pdf）は，選択的検索の資源（シャード）の順位を，語の統計・標本の検索の得点などの特徴量から学習で決め，ReDDE・Rank-S・Taily より良く，網羅的な検索の結果を正解として学習すれば人手の判定は要らないと報告している．手元の問題では，dev の質問の持ち主（受信箱）が正解の印として既にあるので，2 段目の得点の重みを dev で学習できる．
- **退けた案（node の中の cross-encoder）**：各受信箱の上位の文書を node の中で cross-encoder（bge-reranker-v2-m3．約 5.7 億パラメータ）で採点して得点だけを返す形は，文書を外へ出さずに R3′ と同じ特徴量を持ち主の特定に使えるが，CPU の専門家（i5-8350U）では 1 組あたり数秒かかる見込み（概算．2 × 5.7 億 × 約 500 トークン ≈ 0.6 TFLOP を数十 GFLOPS で割った値．未測定）で，処理量（約 0.9 問/秒）を保てない．GPU の専門家は 8B の生成と cross-encoder が 12 GB に共存できない（F-6）．分散 RAG で各所が局所の得点だけを返す形は FedRepRAG（arXiv:2609.22162．埋め込みと類似度の得点だけを返す）などにあるが，手元の機材では費用が合わないので今回は選ばない（backlog B85 に申し送る）．

### 仮説

2 段目の得点を，受信箱の中の上位 k 通の得点を使う形（投票）または dev で学習した重み（学習）に替えると，公開情報・要求数を変えずに H の hit@3 が上がり（+0.01〜+0.03），その約 0.4 倍だけ正答率（R3′）が上がる（+0.004〜+0.012）．公開情報は同じなので公開情報からの持ち主の推定されやすさ（top-1 0.726・AUC 0.975）は変わらない．質問者へ渡る文書の露出（E_any）は候補の受信箱が入れ替わるだけなので ±0.01 程度しか変わらない．

### 単一レバー

**probe の 2 段目で受信箱を並べる得点の作り方**を，今の `z(max dense) + 2·z(max bm25)`（受信箱ごとの最大．CombMAX）から，**dev だけで次の候補から選んだ 1 つ**へ替える．1 段目（hybrid_probe の要約・D = 24），probe を送る台数，候補の数 m = 3，公開情報は変えない．

| 族 | 中身 | 振る値（dev で選ぶ） |
|---|---|---|
| V（投票．学習なし） | node が各受信箱の密ベクトルと BM25 の上位 k 通の得点を返し，質問者は 1 問の中で答えた全受信箱の上位 k 通の得点をまとめて標準化（平均・母標準偏差）した z から，受信箱の得点 agg（sum = Σ z，expsum = Σ exp(z)）を作り，答えた受信箱の中で標準化して z(agg_dense) + wb·z(agg_bm25) | agg ∈ {sum, expsum}，k ∈ {3, 5}，wb ∈ {1, 2, 3}（12 通り） |
| L（学習） | 特徴量 7 個（答えた受信箱の中で標準化した max dense・max bm25・sum@5 dense・sum@5 bm25・expsum@5 dense・expsum@5 bm25・1 段目の要約の得点）のロジスティック回帰（持ち主か否か．L2・C = 1.0・種 12）．dev で学習し，重みは質問者だけが持つ | 1 通り（dev の評価は受信箱で束ねた 5 分割の交差検証） |
| 基準 | 今の CombMAX（wb = 2） | − |

- **選び方（dev 2,948 問だけ．H は見ない）**：13 通りのうち dev の hit@3 が最大のもの．最大との差が 0.002 以内なら，V を L より，小さい k を，wb = 2 に近いものを優先する（費用と説明のしやすさ）．選んだものが基準より dev で +0.005 未満なら「改良の候補なし」としてゲートで止まる．
- 同点の受信箱の扱い・標準化の分母（1e-9）は今の実装と同じ．

### 固定する構成（Iteration 22 の P と同じ）

`scripts/d0009/a3_config.py p` の条件：EnronQA・`routing: bm25_probe`（D = 24・`bm25_weight` は基準のとき 2）・`answer_mode: owner_answer`・`owner_m: 3`・`retrieval.fusion: rrf`・UNKNOWN の除外なしの通常のプロンプト・`answer.aggregate: max_score`・`save_candidates: true`・`http_pool: per_node`・`parallel: 30`・質問者 1 台（wafl-ctrl5．`cluster.extra_requesters` は空）・30 台の専門家・llama3.1:8b（wafl500〜509）・温度 0・種 12．R3′ は保存した候補に gpu4 の `select-features` → `select-eval --apply R3 --ignore-unknown --derived-run` で当てはめる．
- **運用ルール 11 の併記**：R3′ はオフラインの当てはめで，実機の選択との一致を確かめた範囲は `p0007_f6_agree` の 300 問と Iteration 22 の G2（test 全問．gpu4）．質問者（wafl-ctrl5）に GPU が無いので実機の経路で通せない．実機で選んだ max_score（R0′）も副に出す．

### 質問集合（運用ルール 10）

- **選ぶ**：dev（2,948 問）だけ．
- **判定**：**Q = H ∪ H2**．H は Iteration 22 の 2,862 問（受信箱ごとの 21〜40 番目）．**H2 は新しく分ける受信箱ごとの 41〜60 番目**（添字 40〜59．H と同じ手順・種 12．概算 2,800 問．新しいファイル `benchmark/holdout2_questions.jsonl`・`holdout2_gold.jsonl`，`question_split: holdout2`，クエリの埋め込みは gpu4 で `queries/holdout2/`．既存のファイルは変えない）．H2 を足す理由は下の「検出できる差」：H だけでは見込みの効果を区間の幅が上回る．
- H・H2 を見て族・値を選ばない．H の hit@3 はゲート（実機に進むか）にだけ使う．

### 実行（実機．運用ルール 8・13）

| run_id | 構成 | 問 |
|---|---|---|
| `d0009_b3o_base` | 基準（今の主構成） | Q（H ∪ H2） |
| `d0009_b3o_new` | dev で選んだ得点 | Q |

- 順序は base → new．各回の前に全 11 台の GPU の使用状況と `ollama ps` を記録し，GPU の PC が空くまで最大 2 時間待つ（Iteration 22・23 と同じ．他の研究者のプロセスには触れない）．失敗した問（502・timeout）だけを同じ run_id で 1 回流し直すことは許す．**1 回目の終わりに `run_meta.json` を写す**（Iteration 23 の学び）．
- 各 1 回とする根拠：Iteration 22 で P の同じ設定の流し直しは差 ≤ 0.001・σ²_u,P = 1.6e−7 で，揺れを含めた区間の幅は 1 回の区間と同じ（H-V3 0.993）．質問者 1 台なら要求の届き方も変わらない（Iteration 23 の N1 同士の文字列の一致 0.987）．ゲート G-B が外れたときだけ new → base の 2 回を足す（事前に決めた追加．結果を見て回数を増やさない）．
- 所要の見込み：Q は約 5,660 問 × 約 0.93 問/秒 ≈ 1 時間 45 分ずつ．deploy 2 回を含め 4〜5 時間．採点は文字列が変わった候補の分だけ（qwen3:8b．`judge --resume --share-progress`．H の分は Iteration 22・23 の進捗を共有）．

### 判定の規則（`results/d0009_b3_owner/verdict.json`．`verdict_original` は書き換えない）

記号：n は 2 回とも成功し判定の付いた Q の問．**Δ = acc(new, R3′) − acc(base, R3′)**．

- **検出できる差の大きさ（先に書く．B84 (b)）**：対応ありの差の区間の半幅は約 1.96·√(b + c) / n（b + c は片方だけ正解の問）．得点を替えると候補の受信箱が変わる問（見込み 5〜10%）と，それに伴う生成の組み方の揺れ（Iteration 23 で 1 組あたり 20 問程度）で，b + c は 200〜450 と見込む．**n ≈ 5,660 なら半幅は 0.0049〜0.0073**（H だけの n = 2,860 なら 0.0097〜0.0141）．したがって「改善」と言えるのは Δ が約 +0.005〜+0.007 を超えるときで，見込み（+0.004〜+0.012）の下半分は「決まらない」になる．
- **区間**：(1) 問の対応ありのブートストラップ（10,000 回・種 12．Iteration 22 の区間の作り方 1 で各設定の実行が 1 回の場合），(2) 分散の分解（区間の作り方 2．各設定 1 回なので σ²_u は Iteration 22 の σ²_u,P = 1.63e−7 を両側に足す．「test の読み直し」と同じ扱い）．
- **H-B3a（正答率．主）**：(1)(2) の **両方の 95% 区間の下端 > 0 なら「改善」**，両方の上端 < 0 なら「悪化」，それ以外は「決まらない」．併記：McNemar の b : c・正確検定の p，H と H2 に分けた Δ（記述），R0′（max_score）の同じ判定（副），区分 (a)(b)(c) の割合・正答率と寄与（base と new．d0007 §4.1 と同じ定義），δ = 0.02 の非劣性．
- **H-B3h（持ち主の特定．記述）**：実機の hit@1・hit@3（Q）とそのオフラインとの一致，入れ替わった問（base で候補外 → new で候補内，その逆）の数と各々の正答率．
- **H-B3e（露出．記述と取り込みの条件）**：`multi_requester_eval.exposure` の数え方（N = 1．R3′ の採点のために質問者へ渡る各候補の上位 5 通）で E_any を base と new で出す（分母 73,772）．あわせて probe の応答の大きさ（byte．1 受信箱あたりの数値の数 2 → 2 + 2k）と，質問の語が届く台数（24 のまま）を記録する．
- **H-B3i（推定されやすさ）**：(i) **公開情報**：デバイスが公開する要約のバイト数と，公開情報からの持ち主の推定（top-1・AUC．`owner-eval` の E の入力）が基準と同じ（29,727,744 byte・0.726・0.975）であること（ゲート G-P と同じ）．(ii) **probe の応答から**：probe の応答だけから質問の持ち主（受信箱・PC）を当てる top-1（= その方式の hit@1）を base と new で出す（記述．上がるのは特定の改良そのものなので，質問者が知ることの増分として並べる）．学習（L）の重みは dev の質問だけから作り，デバイスの情報を含まない．
- **主構成への取り込み**：H-B3a が「改善」で，かつ E_any の増分 ≤ +0.02，かつ G-P を満たすときだけ，選んだ得点を以降の d0009 の主構成にする（`answer_selection` 以降の固定の構成）．それ以外は今の CombMAX を主構成のまま残す．

### ゲート（満たさなければ判定の前に止まり，原因を記録する）

- **G-T（互換）**：新しいキーを書かない既存の config.yaml が今と同じに動くこと（単体テスト．probe の要求・応答は新しい欄を省けば今と同じ本文），`mise run check`（既知の不安定なテストは B78 (c) のとおり記録）．
- **G-R（退行）**：基準の得点をオフラインで計算し直した選択が，`build-summary` の `offline_selection.json` の `bm25_probe_m3`（test 2,940 問）と全問一致し，Iteration 22 の P1 の H の候補の受信箱と全問一致すること．
- **G-D（dev の選択）**：13 通りの dev の hit@3 を `owner-score` の評価の出力に全て残し，選んだものが基準より dev で +0.005 以上．満たさなければ実機に進まない．
- **G-H（H のオフラインのゲート．実機に進むかを決める）**：選んだ得点の **H の hit@3 − 基準の H の hit@3 ≥ +0.010 で，かつ対応ありのブートストラップの 95% 区間の下端 > 0**．満たさなければ実機を流さず，このイテレーションは「棄却（ゲート不通過）」とする．+0.010 の根拠：正答率の見込みは約 0.4 倍の +0.004 で，それ未満では上の検出できる差（約 0.005〜0.007）に届く見込みが無い．
- **G-P（公開情報）**：公開情報のファイル（要約・`bm25_stats.npz`）が基準とバイト単位で同じで，`owner-eval` の top-1・AUC が 0.726・0.975．
- **G-S（実機とオフラインの一致）**：new・base の各回で，実機の候補の受信箱の集合がオフラインの選択と一致する割合 ≥ 0.999（同点を許す規則は p0007 A4 と同じ）．
- **G-B（環境）**：base の H の部分の R3′ の正答率が Iteration 22・23 の P（0.7182〜0.7192）から ±0.003 以内で，候補の文字列の一致（対 `d0009_a1_n1_r1`）≥ 0.95．満たさなければ new → base の 2 回を足し，判定は 2 回ずつの平均（区間の作り方 1・2 をそのまま）で行う．
- **G3**：各実行の失敗（流し直しの後）≤ 1%．超えたら 2 回とも成功した問に絞り，その旨を記録する．

### 成功条件（このイテレーションの採用）

(1) G-T・G-R・G-P を通過し，G-D・G-H の結果（通過・不通過）を dev・H の値とともに `verdict.json` に書く．(2) G-H を通過した場合は base・new を Q で流して全て採点し（判定不能 ≤ 1%），R3′ を当てはめ，G-S・G-B・G3 を確かめる．(3) H-B3a・H-B3h・H-B3e・H-B3i を上の規則で出す．G-D または G-H が不通過なら，実機を流さずに「棄却（持ち主の特定の得点の替え方では改良が見込めない）」として記録し，レバーの値 `owner_identification` を閉じる．仮説の成否（H-B3a が「決まらない」）は採用の条件にしない．

### 期待効果（見込み．検証対象ではない）

dev で選ばれるのは V（expsum．k = 3〜5）か L で，H の hit@3 は基準（約 0.93）から +0.01〜+0.03．Δ（R3′）は +0.004〜+0.012 で，「改善」か「決まらない」．(a) の割合が 1〜3 pt 減り，(c) は増えないか少し増える．E_any は ±0.01，公開情報からの推定（0.726）は不変，probe の応答からの hit@1 は +0.01〜+0.04．

### 実装の要点（phase 2 への引き継ぎ．全て追加だけで，既定は今の挙動）

- **設定**：`src/atrium/config.py` の `RoutingConfig` に `owner_score: Literal["fused_max", "vote", "learned"] = "fused_max"`，`owner_score_agg: Literal["sum", "expsum"]`，`owner_score_k: int = 1`，`owner_ranker_path: str | None`（L の重みの JSON）を足す．既存の `bm25_weight` は V の wb に使う．`fused_max` 以外は `routing == bm25_probe` のときだけ許す検査．`docs/d0002_configuration.md` に説明．
- **プロトコル・node**：`src/atrium/protocol.py` の probe の要求に省略できる `topk: int`，応答に `dense_topk`・`bm25_topk`（シャード ID → 降順の上位 k 個の得点）を足す（省略時は今と同じ本文）．`src/atrium/node.py` の probe で，密ベクトルの検索と probe 用の本文だけの BM25（`hybrid.py` の `scores_with_idf`）の上位 k を返す．
- **質問者**：`src/atrium/requester.py`（bm25_probe の融合．1148 行付近）と `src/atrium/routing/` の bm25_probe の Router の `select_among` に，V・L の得点を足す．L の重みは質問者のデータの下（例：`<data_dir>/enronqa/summary/owner_ranker.json`）に置き，deploy で配る．
- **オフラインの評価**：新しい `src/atrium/owner_score_eval.py` と CLI `atrium owner-score-eval`（frontier の 1 段目・`bm25_scores` を使い，受信箱ごとの上位 k の得点から 13 通りの dev の hit@3，L の 5 分割の交差検証と全 dev での学習，H の G-H，G-R，Q のオフラインの選択（G-S 用）を出す）．`tests/test_owner_score_eval.py`（固定の小さな入力で，k = 1 の sum が基準と同じ選択になること，expsum の計算，束ねた交差検証で同じ受信箱が学習と評価に跨がらないこと，同点の扱い）．
- **質問集合**：`src/atrium/data_enronqa.py` の holdout の書き出しを添字の範囲で一般化し，`holdout2`（添字 40〜59）を足す．qid が test・dev・H と重ならないことを確かめる．
- **集計**：`atrium rerun-variance` か新しい集計で H-B3a の区間 1・2，区分 (a)(b)(c)，E_any（`multi_requester_eval.exposure` を N = 1 で呼ぶ），probe の応答の byte を出し，`results/d0009_b3_owner/{owner_score,verdict}.json` に書く．実行の連鎖は `scripts/d0009/a3_chain.sh` の形で `scripts/d0009/b3o_chain.sh`．`config.yaml` は実行の後に元へ戻す（commit しない）．回答は `sanitize_results.py` を通してから commit する．既存の results（運用ルール 12 の記録を含む）は変えない．

### 実行の記録（フェーズ 2．実機は流していない）

- **実装**（追加だけ．既定は今の挙動．`mise run check` 通過）：`RoutingConfig` の `owner_score`・`owner_score_agg`・`owner_score_k`・`owner_ranker_path`（`routing: bm25_probe` のときだけ `fused_max` 以外），probe の要求の `topk` と応答の `dense_topk`・`bm25_topk`（`topk` が無い要求の応答の本文は従来と同じ．`response_model_exclude_unset`），`FaissShardStore.probe_bm25_topk`，質問者と Router の vote・learned（`src/atrium/owner_score.py`．オフラインと共有），`atrium owner-score-eval`（`src/atrium/owner_score_eval.py`），質問集合 `holdout2`（`atrium data enronqa holdout2`・`holdout2-queries`）と，base・new を 1 つの run_id で流すための連結 `holdout_q`（H ∪ H2．`holdout-q`．事前登録の「Q を 1 回で流す」ための追加）．試験は `tests/test_owner_score.py`・`tests/test_owner_score_eval.py`（実機の質問者の選択とオフラインの選択が vote 2 種・learned で一致することを含む）・`tests/test_data_enronqa.py`．
- **質問集合**：H の再現（同じ手順・種 12 で 2,862 問の qid・文面が既存ファイルと全て一致）を確かめた上で，H2 = 2,807 問（`holdout2_questions.jsonl`・`holdout2_gold.jsonl`．既存のファイルは変えていない．qid は test・dev・train・H と重ならない），Q = 5,669 問．
- **dev の選択（G-D）**：13 通りの dev（2,948 問）の hit@3 は L 0.9322（5 分割の交差検証）・V_expsum_k3_wb2 0.9284 が上位で，基準（CombMAX）は 0.9261．規則どおり **L を選択**（最大との差 0.002 以内は L のみ）．基準との差 +0.0061 ≥ +0.005 で G-D は通過．V の sum は 0.806〜0.879 で基準より低い．
- **G-H（H）**：L − 基準の hit@3 = **+0.0028**（0.9354 対 0.9326．区間 −0.0014〜+0.0073．n = 2,862．L だけが当たる問 25・基準だけ 17）．+0.010 に届かず下端も 0 以下なので **G-H 不通過**．事前登録の規則により実機を流さず「棄却」とし，`results/d0009_b3_owner/verdict.json` に記録した．（記述．判定に使わない）H2 では +0.0075（0.9401 対 0.9327．区間 +0.0032〜+0.0121．n = 2,807）．
- **G-R**：基準の選択が test の `bm25_probe_m3` と 2,940/2,940 一致．P1 の H の候補とは 2,861/2,862（厳密）．食い違う 1 問（`enronqa/holdout/816-0`）は，3 番目と 4 番目の受信箱の融合得点の差が 4e-6（float32 の丸め）の同点で，同点を許すと 2,862/2,862．事前登録の「全問一致」を厳密に読むと G-R は不通過だが，原因は同点の丸めで，判定（G-H 不通過）は変わらない．
- **G-P**（オフライン）：基準の公開情報からの持ち主の推定は top-1 0.7258・AUC 0.9748，公開情報 29,727,744 byte で以前と同じ．制御点の `summary/` のファイルは未変更（sha256 を `summary_sha256_ctrl5.txt` に記録）．実機の測定（G-S・G-B・G3・H-B3a・h・e・i の実機の値）は，実機を流していないので出していない．
- **置き場所**：`results/d0009_b3_owner/{owner_score.json,verdict.json,owner_ranker.json,offline_selection_q.json,offline_scores_q.npz,summary_sha256_ctrl5.txt}`．実機の連鎖の準備（使わなかった）：`scripts/d0009/b3o_chain.sh`・`b3o_config.py`．

### Iteration 24 実行済み：分析・考察（2026-11-08．research-cycle の phase 3．判定：棄却（ゲート G-H 不通過）．値 `owner_identification` を閉じる）

**変更**：probe の 2 段目で受信箱を並べる得点を，今の CombMAX（`z(max dense) + 2·z(max bm25)`）から dev で選んだ得点へ替える案を，オフラインで評価した．13 通り（投票 12・学習 1）から dev で L（7 特徴量のロジスティック回帰）を選び，H の hit@3 で実機に進むかを決めた．実機・採点は使っていない．設定・プロトコル・質問者・node の追加（`routing.owner_score` ほか．既定 `fused_max` は従来の挙動）と `atrium owner-score-eval`，質問集合 H2（2,807 問）・Q（5,669 問）は残す．

**結果**

| | dev（2,948 問） | H（2,862 問．ゲート） | H2（2,807 問．記述） |
|---|---|---|---|
| 基準（CombMAX）の hit@3 | 0.9261 | 0.9326 | 0.9327 |
| L の hit@3 | 0.9322（5 分割の交差検証） | 0.9354 | 0.9401 |
| 差 | +0.0061 | **+0.0028**（−0.0014〜+0.0073．L だけ 25 問・基準だけ 17 問） | +0.0075（+0.0032〜+0.0121．31 : 10） |
| hit@1 の差 | − | +0.0052（−0.0017〜+0.0122） | +0.0014（−0.0050〜+0.0078） |

- 投票の sum（k = 3・5）は dev で 0.806〜0.879 と基準より 5〜12 pt 低い．expsum は 0.921〜0.928 で基準と同じ程度（最良の k = 3・wb = 2 で +0.0024）．
- L の重み（標準化した特徴量）：max bm25 +0.90・max dense +0.47・expsum@5 bm25 +0.48・expsum@5 dense +0.26・1 段目 +0.32 に対し，sum@5 dense −0.52・sum@5 bm25 −0.40．上位 5 通の得点の和を引く向きで，「最大が高く，2〜5 位が低い（1 通だけ突出する）」受信箱を上げている．

**ノイズか信号か**：dev の交差検証 +0.0061，H +0.0028，H2 +0.0075 は，対応ありの区間の幅（半幅 約 0.0045）を考えると，同じ大きさ（約 +0.005）の真の差が 3 回揺れて見えたものと読むのが自然で，互いに矛盾しない．H だけでは 0 を区間に含み，H2 だけなら 0 を含まないが，どちらも +0.010 の閾値には区間の中心が届いていない．改良の大きさは「あるとしても hit@3 で +0.005 前後」で，見込み（+0.01〜+0.03）の下限の半分である．A4 の実績の係数 0.4 を掛けると正答率で約 +0.002 で，事前登録の検出できる差（Q で 0.005〜0.007）の半分以下になり，実機を流しても「決まらない」になる見込みが高い．ゲートはこの場合に実機・採点の 4〜5 時間を使わないために置いたもので，意図どおりに働いた．

**判定（事前登録の規則．`verdict_original`．書き換えていない）**
- G-T 通過（phase 3 でも `uv run pytest -q` 956 passed・ruff・ruff format・mypy 通過を確かめた）．G-P（オフライン）通過（top-1 0.7258・AUC 0.9748・29,727,744 byte）．G-D 通過（+0.0061 ≥ +0.005）．**G-H 不通過**（+0.0028 < +0.010，下端 −0.0014 ≤ 0）．
- 成功条件の最後の文「G-D または G-H が不通過なら，実機を流さずに『棄却（持ち主の特定の得点の替え方では改良が見込めない）』として記録し，レバーの値 `owner_identification` を閉じる」に当たる．H-B3a・h・e・i は実機の値を出していない．

**G-R の扱い（要判断として渡された点）**：事前登録は「Iteration 22 の P1 の H の候補の受信箱と全問一致すること」で，同点の許し方を書いていない．文言どおりに読むと 2,861/2,862 で **G-R は不通過**であり，`verdict_original` はそのとおり `passed: false` のまま残した．一方，食い違う 1 問（`enronqa/holdout/816-0`）は 3 番目と 4 番目の受信箱の融合得点の差が 4e-6 の同点（float32 の丸め）で，test の 2,940 問は厳密に全問一致している．基準の得点の再実装に誤りがあるのではなく，同じ事前登録の G-S が「同点を許す規則は p0007 A4 と同じ」と書いている扱いを G-R に書き落としたものと判断した．そこで同点（差 ≤ 1e-4）を許す読み替えを **`verdict_revised`**（`post_hoc: true`・`used_for_adoption: false`）に別に出し，G-R は通過とした．どちらで読んでもこの 1 問が G-H の増分を動かすのは 1/2862 ≈ 0.00035 以下で，G-H の不通過と「実機を流さず棄却」の結論は変わらない．ゲートの規則上，G-R の不通過は「判定の前に止まり原因を記録する」だが，止まった場合も実機を流さないので行き先は同じである．

**H2 の扱い**：H2 の差 +0.0075（下端 +0.0032）は記述として出したもので，選択・判定・事後の読み替えの根拠に使わない（事前登録で G-H は H だけと決めた）．「H2 では有意に上がっているので実は効く」とは書かない．参考として，事後に H ∪ H2 を合わせても増分は +0.0051（29/5,669 問）で，+0.010 には届かないので，H2 を使ったとしても結論は変わらない．H2 は持ち主の hit@3 をオフラインで一度見ただけで，正答率は一度も見ていない．

**採否：棄却（ゲート G-H 不通過）**．このイテレーションの成功条件（G-D・G-H の結果を dev・H の値とともに `verdict.json` に書き，不通過なら棄却として記録する）は満たした．主構成は CombMAX のまま（`routing.owner_score: fused_max`）．値 `owner_identification` を閉じ，d0009 B3 の残りの値 `answer_selection` へ進む（backlog B86）．

**偏差**：事前登録の節には「実機を動かす前に commit・push する」とあるが，事前登録（journal の Iteration 24 の前半・backlog B85）は phase 2 の結果と同じこのコミットで初めて commit される（直前のコミットは Iteration 23 の 041564e）．dev での選択と G-H の評価より前に事前登録を書いたことを git で示せない．実機は流していないので「実機の前」という条件そのものは破っていないが，H を見る前に事前登録を固定した証拠が残らない形になった．次から，オフラインのゲートで H を見る場合も，H を見る前に事前登録を commit する．

**主張できる範囲**：EnronQA（dev 2,948 問・H 2,862 問）で，probe に答えた受信箱の上位 5 通の密ベクトル・BM25 の得点（と 1 段目の要約の得点）から作る得点（投票 12 通り・ロジスティック回帰 1 通り）は，今の CombMAX に比べ hit@3 を H で +0.0028（−0.0014〜+0.0073）しか上げず，正答率の改善を検出できる大きさ（hit@3 で +0.010）に届かない．投票の sum は hit@3 を 5〜12 pt 下げる．
**主張できない範囲**：(i) 正答率・露出・probe の応答からの推定されやすさは測っていない．(ii) 得点の作り方の候補は上位 5 通の得点の関数に限った．文書の本文を使う特徴量（node の中の cross-encoder など．B85 (d) で費用の概算だけで退けた）や，1 段目（要約）の改良は試していない．(iii) 取りこぼしの残り（候補外 約 6.5%）が何で起きているかの分析（持ち主の受信箱で正解のメールが何位か）はしていない．

**学び**
- 受信箱の得点を「上位 k 通の得点の和」にすると hit@3 は大きく下がる（sum は −5〜−12 pt，k = 5 の方が悪い）．EnronQA の質問は 1 通のメールから作られていて，正解は「1 通だけ突出して合う受信箱」にあり，和は似た話題のメールを多く持つ大きな受信箱を上げてしまう（推測．学習の重みが和に負の係数を付けたことと整合する）．Macdonald & Ounis の「expCombSUM・expCombMNZ が最良」は複数の文書で専門性が現れる専門家検索の結果で，1 通で答えが決まる問いには移らない．CombMAX が TREC 2005 の BM25 で勝った側の性質に近い．
- 2 段目の得点の付け方で取り戻せるのは hit@3 で +0.005 程度にとどまる．p0007 A3 の「取りこぼしの大部分（約 5.6 pt）は 2 段目で起きている」は「1 段目で落ちていない」ことを示しただけで，「得点の集め方を変えれば取り戻せる」ことを示していなかった．取りこぼす問では，持ち主の受信箱の中の最良のメール自体が他の受信箱のメールより低い得点になっている（推測．確かめるには正解のメールの受信箱の中の順位と全体の順位を見る）．持ち主の特定をさらに改良するなら，集め方ではなく 1 通ごとの得点（密ベクトル・BM25 より強い照合）を変える必要がある．
- オフラインのゲート（実機の前に hit@3 で止める）は，効果の見込みが検出できる差に届かない場合に実機・採点の数時間を省く．閾値を「正答率の検出できる差 ÷ 係数 0.4」から逆算して先に書いたので，結果を見た後に閾値を動かす余地が無かった．同じ形を回答の選択（オフラインで当てはめられる）にも使える．
- 事前登録で一致を求めるゲートには，同点（浮動小数の丸め）の許し方を必ず書く．G-S に書いて G-R に書き落とすと，1 問の丸めで「厳密には不通過」が生じ，`verdict_revised` で読み替える手間が要る．
- 事前登録は，実機の前だけでなく，H（判定用の問）を初めて見る前に commit する．

## Iteration 23: 質問者を複数の PC にしたときの正答率・負荷・露出・障害

**位置づけ**：レバー `d0009.A1_multi_requester`（値 `n_requesters`）．d0009 A1（backlog B73・B82）．これまで質問者は受信箱を持たない制御点 wafl-ctrl5 の 1 台だった．質問者を受信箱を持つ PC にも置いて N 台にし，(1) 精度（質問者が変わっても正答率が変わらないか），(2) 負荷（処理量と待ち．cross-encoder の採点の分散と，問い合わせを受ける側の負荷のどちらが効くか），(3) 露出（質問者 1 台あたりと組織全体），(4) 障害（停止した PC への待ちが質問者の数だけ生じるか．記録）を測る．事前登録はこの節で，実機を動かす前に commit・push する．設計の判断は backlog B83．

### 調査で分かったこと

- **閉じた系の負荷の法則**：Lazowska, Zahorjan, Graham & Sevcik（1984．"Quantitative System Performance" 第 3 章 "Fundamental Laws"．https://homes.cs.washington.edu/~lazowska/qsp/Images/Chap_03.pdf）の対話型の応答時間の法則 N = X(R + Z)（N は同時に要求を持つ利用者の数，X は処理量，R は応答時間，Z は考える時間）と Little の法則（https://en.wikipedia.org/wiki/Little%27s_law）によれば，律速の資源が飽和した後は，同時の要求の数を増やしても X は増えず，R が同時の数に比例して伸びる．手元の F-6 の感度分析（GPU が空いている時）では，質問者 1 台の `parallel: 30` で R3′ なしの処理量は 1.01 問/秒，e2e の p50 は 21.5 秒で，parallel 1 の p50（9.5 秒）の約 2 倍だった（journal の p0007 F-6）．したがって生成（wafl500〜509 の 8B）は `parallel: 30` で既に飽和に近い．A3 の P（同じ構成・H）も 2,862 問を約 50〜54 分（約 0.9 問/秒）で流した．
- **採点の律速**：F-6 の感度分析で，質問者の cross-encoder（制御点の RTX 3060．1 問 15 組を直列）を経路に入れると処理量は 0.60 問/秒で頭打ちになった（R3′ なしの 0.593 倍）．質問者を N 台にして各台が自分の問だけを採点すれば，採点の容量は単純には N × 0.60 問/秒になり，N ≥ 2 で生成の容量（約 1.0 問/秒）を超える（推測）．ただし運用ルール 8 で制御点の GPU は廃止され，質問者の候補（GPU の無い PC）では cross-encoder を実機の経路で動かせない（B82 (d)）．このため今回は採点の分散を実機では測らず，上の式で推定し，推定であることを明記する．
- **分散 RAG での露出の扱い**：分散（federated）RAG の総説（Chakraborty, Dahal & Gupta 2025．"Federated Retrieval-Augmented Generation: A Systematic Mapping Study"．Findings of EMNLP 2025, pp. 7362–7374．https://aclanthology.org/2025.findings-emnlp.388.pdf）は，検索した文書や質問が外へ出ることを情報の漏れの主な経路として挙げ，C-FedRAG（Addison et al. 2024．arXiv:2412.13163）は文脈を集める側を TEE（信頼できる実行環境）で守る形をとる．いずれも質問者（文脈を集める側）を 1 つとみなしており，質問者が複数になったときに露出がどう増えるかを数えた例は，今回の検索では見つからなかった（見つからなかったことは，存在しないことを意味しない）．
- **手元の数え方**：主構成で質問者へ渡る文書（R3′ の採点のための各候補の上位 5 通．1 問 15 通）は，A6 の test で重複なしで 27,704 通 = 73,772 通の 37.6% だった（下限．委託の分は含まない．d0009 A4）．同じ test で 1 問 15 通 × 2,939 問 = 約 44,085 枠なので，文書は平均 1.59 回ずつ重なって渡る．問を N 台の質問者へ分けると，1 台あたりの露出は減るが，同じ文書が複数の質問者へ渡るので「どこかの非所有の PC に渡った文書の数」（E_any）はほぼ変わらず，「（PC, 文書）の組の数」（E_pair）は N とともに約 59.8%（44,085 / 73,772）へ近づく，と見込む（推測．下の H-A1E で測る）．
- **揺れの基準（Iteration 22）**：P2P-R3′ を同じ設定で H に 3 回流した組の差は最大 0.001（片方だけ正解 1〜3 問），候補の文字列の一致 99.3〜99.5%，R3′ の選択は全問一致．He（2025．Thinking Machines．"Defeating Nondeterminism in LLM Inference"）の指摘のとおり，揺れは同時に処理する要求の組（batch）の違いから生じうる．質問者を分けても各 GPU の PC に届く要求の内容は変わらないので，違いが出るなら要求の到着の順・組の違いによる揺れだけ，と見込む．
- **実装上の制約（コードと設定を読んで確かめた事実）**：(a) `cluster.requester` は 1 台の `DeviceConfig` で，`ClusterConfig._check_one_role_per_device` は同じホストが 2 つの役割に出ると拒否する（`src/atrium/config.py`）．(b) deploy は質問者と専門家の compose を同じ `$REMOTE_DIR/compose.yml` に書くので，専門家の PC に質問者を置くと専門家の compose を上書きする（`scripts/remote/deploy.sh` の `deploy_requester`）．(c) `atrium-full` は 19.4 GB で，Dockerfile は専門家に full を使わないと定めている（CPU 版の torch を持つ `node-embed` は約 3 GB）．(d) 問とその同時の数をプロセスへ割る `split_questions`（i 番目の問を i mod N 番目へ）と `split_parallel` が `src/atrium/requester_procs.py` にある．(e) 専門家への要求が ConnectError などで失敗すると `post_with_retry` が再試行し，尽きるとその問は失敗になる．停止した PC を外す仕組みは無い（d0009 B1）．

### 仮説

- **H-A1a（精度）**：質問者を 3 台に分けても，検索・候補・選択は全問で同じで，正答率の差は流し直しの揺れ（0.001 程度）に収まる（同等の幅 ±0.005 の中）．
- **H-A1L（負荷）**：同時の要求の合計（30）を固定すると，処理量は N = 1 と変わらない（生成が律速で，質問者の CPU は 1 要求 1 ms 程度）．同時の要求を 3 倍（90）にしても処理量はほぼ増えず，e2e の p50 が約 3 倍に伸びる（応答時間の法則）．cross-encoder を実機の質問者で動かす場合は，N = 1 では採点（0.60 問/秒）が，N ≥ 2 では生成（約 1.0 問/秒）が律速になる（推定）．
- **H-A1E（露出）**：E_any は N = 1 とほぼ同じか少し下がり（質問者が自分の PC の受信箱の文書を受け取っても露出に数えないため），組織全体の露出を（PC, 文書）の組で数えた E_pair は N とともに増える．質問者 1 台あたりの最大の露出は約 1/N に下がる．
- **H-A1F（障害．記録）**：停止した PC に当たる問の割合は質問者ごとに同じで，各質問者が別々に失敗に当たる（停止を知る仕組みが無いので，止まった PC に当たる質問者の数は N 台になる）．

### 単一レバー

質問者の PC の数 N を **1 から 3 へ**変える（`cluster.extra_requesters` に 2 台を足す）．各質問者は H の問を `split_questions` の規則（並べた順の i 番目の問を i mod N 番目の質問者へ）で受け持ち，同時の要求の合計 `experiment.parallel: 30` を `split_parallel` で割る（10・10・10）．N = 3 の質問者は，制御点 wafl-ctrl5（既存の `cluster.requester`．受信箱なし）と，受信箱を持つ CPU の専門家 **192.168.13.100**・**192.168.14.100**（wafl300・wafl400．i5-8350U・16 GB．Iteration 9 以降の node-bench の対象 13.102・15.103 を避け，13.x と 14.x の先頭を 1 台ずつ）．

- **受信箱を持つ PC が質問するときの自分の受信箱の扱い（B73 で事前登録に残した点）**：**他の PC の受信箱と同じく問い合わせ先とする**（ルーティング・probe・回答の要求は自分の PC の専門家ノードへも LAN の IP で HTTP で送る．近道をしない）．理由：検索・候補・選択を N = 1 と同じにでき，精度の差を「質問者の置き場所」だけに絞れる．近道（自分の受信箱を常に候補に入れる・ローカルで検索する）は別の変種として後に回す．露出の数え方では，質問者の PC が持つ受信箱の文書はその PC から出ていないので数えない．
- **1 台の役割は 1 つ（運用ルール 2）とのぶつかり**：13.100・14.100 は専門家と質問者を兼ねる．A1 は「受信箱を持つ PC が質問する」ことそのものを測る項目で，評価は B73 で承認されている．兼ねるのは `cluster.extra_requesters` に置いたホストだけに限り，既存の `cluster.requester` の形式と既存の設定の意味は変えない（追加だけ．既定は空で今の挙動）．`[auto-decided]` で B83 に残した．`cluster.requester` を互換でない形に変える必要は無い（[needs-human] には当たらない）．

### 固定する構成（Iteration 22 の P と同じ）

`scripts/d0009/a3_config.py p` の条件：EnronQA・`question_split: holdout`（H．2,862 問）・`routing: bm25_probe`（D = 24・wb = 2）・`answer_mode: owner_answer`・`owner_m: 3`・`retrieval.fusion: rrf`・UNKNOWN の除外なしの通常のプロンプト・`answer.aggregate: max_score`・`save_candidates: true`・`http_pool: per_node`・`parallel: 30`（合計）・`requester_procs: 1`・30 台の専門家・llama3.1:8b（wafl500〜509）・温度 0・種 12．R3′ は Iteration 22 と同じく，保存した候補に gpu4 の `select-features` → `select-eval --apply R3 --ignore-unknown --derived-run` で当てはめる．

- **運用ルール 11 の併記**：R3′ の選択はオフラインの当てはめで，実機の選択との一致を確かめた範囲は `p0007_f6_agree` の 300 問（制御点の RTX 3060）と，Iteration 22 の G2（test の全問．gpu4）である．質問者は 3 台とも GPU を持たないので，R3′ を実機の経路で通せない．実機で選んだ max_score（R0′）の正答率も副に出す．
- 露出は「R3′ を実機で採るなら質問者へ渡る文書」を，保存した候補の `context_doc_ids` から数える（今回の実行では文書は実際には質問者へ渡らない）．

### 質問集合（運用ルール 10）

H（Iteration 22 で作った test の受信箱ごとの 21〜40 番目．2,862 問）だけで判定する．H を見て構成・規則を選ばない．露出の曲線は，37.6% と並べるために A6 の test（`results/p0007_a6_test`．設計に使った test）の保存した候補でも出すが，記述だけにする（何も選ばない）．

### 実行（実機．フルスペック．運用ルール 8・13）

| run_id | N | `parallel`（合計・各台） | 問 | 用途 |
|---|---|---|---|---|
| `d0009_a1_n1_r1` | 1 | 30・30 | H 全問 | 精度・負荷（基準） |
| `d0009_a1_n3_r1` | 3 | 30・10/10/10 | H 全問 | 精度・負荷 |
| `d0009_a1_n3_r2` | 3 | 30・10/10/10 | H 全問 | 精度・負荷 |
| `d0009_a1_n1_r2` | 1 | 30・30 | H 全問 | 精度・負荷（基準） |
| `d0009_a1_n3_hi` | 3 | 90・30/30/30 | H 全問 | 負荷を増やした記録（判定に使わない） |
| `d0009_a1_f_n1`・`d0009_a1_f_n3` | 1・3 | 30 | H の受信箱ごとの先頭 2 問（約 300 問） | 障害の記録（下の H-A1F．判定に使わない） |

- 順序は上の表の順（N1 → N3 → N3 → N1 の ABBA で時間帯を散らす）．N を変えるたびに `mise run deploy`（運用ルール 7）．各回の前後に全 11 台の GPU の使用状況（`scripts/d0009/gpu_apps_snapshot.sh`）と GPU の PC の `ollama ps` を記録し，**deploy の前に GPU の PC が空いているのを確かめ，空いていなければ最大 2 時間待って交絡を記録して流す**（Iteration 22 と同じ）．他の研究者のプロセスには触れない．
- 回数は上で固定し，結果を見て増やさない．失敗した問（502・timeout）だけを同じ run_id・同じ設定で 1 回流し直すことは許す（障害の記録の 2 回は流し直さない）．
- 各回で，質問者の各台の CPU（`/proc/stat`．既存の `cpu_stat`），専門家の `/healthz` の `process_cpu_s`（実行の前後），質問者を兼ねる 2 台の専門家ノードの probe の処理時間（ノードのログ）を記録する．
- 所要の見込み：H 全問は約 50〜55 分ずつ（生成が律速．N3_hi は同じ処理量なら同じ時間）×5，deploy 5 回，障害の記録 2 回で，合計 6〜8 時間（GPU が空いている場合）．

### 採点

qwen3:8b（Iteration 22 の H と同じ gpu4・wafl の `Qwen/Qwen3-8B-GGUF` の Q4_K_M．温度 0）．`judge --resume --share-progress` で Iteration 22 の P の進捗を共有し，同じ (qid, 回答の文字列) は 1 回だけ採点する（流し直しの揺れに判定モデルの揺れを混ぜない．文字列が同じ回答は採点し直さない）．実験の実行中の台は採点に使わない（運用ルール 14）．

### 判定の規則（H．`results/d0009_a1_multi_requester/verdict.json`．`verdict_original` は書き換えない）

記号：n は 4 回（n1_r1・n1_r2・n3_r1・n3_r2）の全てで成功し判定の付いた H の問．**Δ = 平均（N3 の 2 回の R3′ の正答率）− 平均（N1 の 2 回）**．区間は Iteration 22 の「区間の作り方」1（2 段のブートストラップ．10,000 回・種 12）と 2（分散の分解）を，P を N3，C を N1 に読み替えて使う（`atrium rerun-variance --p-run …n3_r1 --p-run …n3_r2 --c-run …n1_r1 --c-run …n1_r2` の出力の区間）．

- **検出できる差の大きさ（B82 (a)．先に書く）**：同じ問の 2 つの条件の答えがほぼ同じなので，対応ありの差の標準誤差はおよそ √(b + c) / n（b + c は片方だけ正解の問の数）である．n = 2,860 で，区間の半幅は b + c = 10 なら約 0.0022，b + c = 50 で約 0.0049 になる．したがって同等の幅 ±0.005 は，片方だけ正解の問が 1 組あたり約 50 問以下なら示せる（Iteration 22 の P の同じ設定の組は 1〜3 問，中央の組は 52〜65 問）．
- **H-A1a（精度．主）**：区間 1・2 の **両方の 95% 区間が [−0.005, +0.005] の中**なら「質問者が変わっても正答率は変わらない（同等）」．両方の区間が 0 を含まず，かつ |Δ| > 0.005 なら「変わる」．それ以外は「決まらない」．併記：N1 と N3 の 4 組の McNemar の b : c・正確検定の p，候補の文字列の一致率，R3′ の選んだ番号の一致率（Iteration 22 の P の 3 組の値 1〜3 問・99.3〜99.5%・1.0 と並べる），質問者ごとの部分集合の差（同じ問の N1 との対応あり）．幅 ±0.005 の根拠：Iteration 22 の同じ設定の組の差の最大（P 0.001・中央 0.006）の範囲にあり，非劣性の δ = 0.02 の 1/4．
- **H-A1a′（実機で選んだ R0′．副）**：max_score の正答率で同じ規則．
- **H-A1L（負荷．主）**：処理量 X（その実行の成功した問の数 ÷（全質問者の最後の `finished_at` − 最初の `started_at`））の比 X(N3_rk) / X(N1_rk) を k = 1, 2 の組で出す．**2 組とも [0.90, 1.10] なら「変わらない」**，2 組とも > 1.10 なら「上がる」，2 組とも < 0.90 なら「下がる」，それ以外は「決まらない」．併記：e2e の p50・p95，質問者ごとの処理量，質問者を兼ねる 2 台のノードの probe の処理時間の N1 との比，各質問者の CPU 使用率．0.90〜1.10 の根拠は F-6・D の流し直しの処理量の揺れ（範囲の幅で最大 2 割程度）．
- **負荷を増やした記録（N3_hi．判定に使わない）**：X(N3_hi) / X(N3_r2) と e2e の p50 の比を出し，応答時間の法則による見込み（X は同じ程度，R は約 3 倍）と並べる．
- **採点の分散の推定（記録．実機ではない）**：X_live(N) = min(N × 0.60, X_gen)（0.60 は F-6 の制御点の RTX 3060 での実測で，その GPU は廃止済み．X_gen は今回の N1 の処理量）を N = 1〜5 で出し，律速が採点から生成へ移る N を書く．GPU を持たない質問者の PC で採点する場合の容量は測っていないので，結論の範囲は「質問者が採点に使える GPU を持つ場合」に限る．
- **H-A1E（露出．記述と見込みの照合）**：質問者 r が受け取る文書の集合 D_r（r が受け持った問の 3 候補 × 5 通の `context_doc_ids` のうち，r の PC が持つ受信箱の文書を除いたもの）から，E_any = |∪_r D_r| / 73,772，E_pair = Σ_r |D_r| / 73,772，E_max = max_r |D_r| / 73,772 を出す．(i) 今回の N3 の 2 回と N1 の 2 回（H）．(ii) オフラインの曲線：N1_r1 の候補（H）と A6 の test の候補を使い，質問者を wafl-ctrl5，192.168.13.100，192.168.14.100，残りの専門家 28 台（config.yaml の順）の先頭 N 台とした N ∈ {1, 2, 3, 5, 10, 20, 31} で，同じ割り当ての規則で計算する．見込み：E_any(N3) ≤ E_any(N1)，E_pair(N3) > E_any(N1)，E_max(N3) ≈ E_any(N1)/3，N = 31 の E_pair は test で約 0.6 に近づく．見込みとの食い違いは記述する（採否に使わない）．
- **H-A1F（障害．記録．判定に使わない）**：上の 2 回で，全質問者が起動して 60 秒後に CPU の専門家 3 台（13.x・14.x から質問者を兼ねる 2 台を除いて種 12 で抽出）の node のコンテナを `docker compose stop node` で止め，120 秒後に `start node` で戻す（データ・image は消さない．スクリプトの EXIT の後始末でも必ず戻す）．質問者ごとに，失敗した問の割合，失敗した問の e2e，止めたホストへの再試行の数，止めた各ホストに当たった質問者の数を記録する．見込みは H-A1F の仮説のとおり．質問者の起動の後に止める仕組みが既存の `start.sh` の範囲で作れない場合は，実施せずに「未実施」と記録し，d0009 B1 へ申し送る（採否に影響しない）．

### ゲート（満たさなければ判定の前に止まり，原因を記録する）

- **G-T（互換）**：`cluster.extra_requesters` の無い既存の config.yaml がそのまま読め，今の挙動と同じであること（単体テスト），`mise run check` の通過（既知の不安定なテスト `tests/test_failure_run.py` の 1 件と，`requester` extra の欠けによる失敗は B78 (c) のとおり記録して進める）．
- **G-N1（N = 1 の退行）**：n1_r1 と Iteration 22 の P1（`results/d0009_a3_p1`）で，各問の候補の受信箱の集合と各候補の文脈の文書 ID が一致する割合 ≥ 0.999．
- **G-N3（質問者を変えても検索が同じ）**：n3_r1・n3_r2 と n1_r1 で同じ一致率 ≥ 0.999．満たさなければ自分の受信箱の扱いか割り当ての誤りとみなして止まる．
- **G-A（割り当て）**：N3 の各回で，H の各問がちょうど 1 台の質問者で処理され，質問者の番号が i mod 3 と一致し，各結果の行に `requester_host` が残っていること．
- **G-R（資源）**：質問者を兼ねる 2 台で，イメージの取得の後のディスク使用率 ≤ 90%（超えたら止まる），実行の前の `MemAvailable` を記録する．
- **G3**：各実行の失敗（流し直しの後）≤ 1%．超えた実行は判定から除かず，4 回で成功した問に絞り，その旨を記録する．

### 成功条件（このイテレーションの採用）

(1) G-T・G-N1・G-N3・G-A・G-R を通過し，(2) N1 と N3 を 2 回ずつ H の全問で流して全て採点し（判定不能 ≤ 1%），R3′ を当てはめ，(3) H-A1a・H-A1a′・H-A1L・H-A1E と採点の分散の推定を上の規則で出して `verdict.json` を書く．仮説の成否は採用の条件にしない（測定のイテレーション）．N3_hi と障害の記録は採用の条件にしない．

### 期待効果（見込み．検証対象ではない）

H-A1a は同等（片方だけ正解の問は 1 組あたり 1〜10 問，Δ は ±0.002 以内）．H-A1L は変わらない（比 0.95〜1.05）．N3_hi の処理量の比は 0.95〜1.10，e2e の p50 は約 3 倍．採点の分散の推定では，律速は N = 1 で採点，N ≥ 2 で生成．露出は H で E_any が N1 と同じかわずかに小さく，E_pair は N1 の 1.2〜1.4 倍（H は約 2,860 問で文書の重なりが test と同じ程度と仮定），E_max は約 1/3．

### 実装の要点（phase 2 への引き継ぎ）

- **設定（追加だけ）**：`src/atrium/config.py` の `ClusterConfig` に `extra_requesters: list[DeviceConfig] = []` を足す．`_check_one_role_per_device` は，extra_requesters の中の重複と，`requester`・`requester_llm` との重複を拒否し，experts・gpu_workers との重なりだけを許す（docstring に理由と B83 を書く）．extra_requesters が空でないときは `requester_procs == 1`・`churn is None`・`routing != central_local`・`parallel ≥ 1 + len(extra_requesters)` を検査する．`docs/d0002_configuration.md` に説明を足す．config.yaml には既定の空の行（説明のコメント付き）だけを足し，実行のための値は実行のスクリプトが書いて，実行の後に元へ戻す（commit しない）．
- **質問者の割り当て**：`atrium run` に質問者の番号と台数を渡す引数（例：`--requester-index i --requester-count N`）を足し，`split_questions`・`split_parallel`（`src/atrium/requester_procs.py`）で自分の問と同時の数を取る．各結果の行に `requester_host`・`requester_index` を書く．
- **deploy・start**：`scripts/remote/deploy.sh` に extra_requesters の配備を足す．**専門家の `compose.yml` を書き換えない**よう，別の compose のひな形（例：`docker/compose.requester_extra.yml`．GPU なし・Ollama なし）と別の project 名（`docker compose -f … -p atrium-requester`）を使い，イメージは `atrium-node-embed`（CPU 版の torch．約 3 GB．`atrium-full` の 19.4 GB は専門家に置かない）．質問者のデータ（benchmark・queries・summary など．`deploy_requester` と同じ項目）は `$REMOTE_DIR/data/enronqa/` の下に置く（運用ルール 15 の置き場所の範囲）．`scripts/remote/start.sh` は全質問者の config.yaml の照合，全質問者のコンテナの起動（起動の時刻のずれを記録），全ての終了の待ち，各台の results の回収と 1 つの `results.jsonl` へのまとめ（`merge_part_files` と同じ形），各台の `requester.log` の回収を行う．
- **集計**：新しい `src/atrium/multi_requester_eval.py` と CLI `atrium multi-requester-eval`（G-N1・G-N3・G-A，H-A1a の同等の判定（`rerun-variance` の区間を読む），H-A1L，採点の分散の推定，H-A1E の露出と曲線，H-A1F の記録）．`tests/test_multi_requester_eval.py`（自分の PC の受信箱の文書を露出に数えない，E_any・E_pair・E_max の小さな固定の入力，割り当ての規則，同等の判定の境界）と，設定の検査のテスト．
- 実行の連鎖は Iteration 22 の `scripts/d0009/a3_chain.sh` の形（各回の前に全ノードを止め，GPU の空きを最大 2 時間待ち，deploy する）を `scripts/d0009/a1_chain.sh` として作る．回答は `sanitize_results.py` を通してから commit する．既存の results（運用ルール 12 の記録を含む）は変えない．

### 実装・実験の結果（phase 2．2026-11-08．数値のみ．解釈・採否は phase 3）

- **実装**：commit 4dbb3dd（事前登録）→ f1e5973 → 9e6a52b → dfbf010（push 済み）．`cluster.extra_requesters`（既定は空），`atrium run` の `--requester-index`・`--requester-count`，`atrium merge-requesters`，`docker/compose.requester_extra.yml`，`atrium multi-requester-eval`，`scripts/d0009/a1_*.sh`．`uv run pytest` 928 passed，ruff・format・mypy 通過．
- **ゲート**：G-A・G-N1（一致 1.0）・G-N3（1.0）・G-R（ディスク 68%・66%）・G3（4 回とも最終の失敗 0）通過．判定不能（採点）0．
- **実行**：`results/d0009_a1_multi_requester/`．n1_r1 → n3_r1 → n3_r2 → n1_r2（ABBA）＋ n3_hi・f_n1・f_n3．GPU 待ちの交絡なし．
- **偏差**：f_n1 の最初の run は `start.sh` の質問者 1 台の枝が `fault_plan` を見ず障害を注入できなかった（`d0009_a1_f_n1_nofault_defect` に残した）．枝を直して 1 回だけ流し直した（実装の不具合が理由）．r1 の 2 回は 1 回目の後に流し直しがあり，`run_meta.json` の `finished_at`・CPU の欄が上書きされた（r1 の CPU は使えない）．
- **H-A1a（R3′）**：Δ = −0.002446，区間 1 [−0.005416, +0.000524]，区間 2 [−0.005141, +0.000249]，機械判定は undecided．N3 の正答率 0.7166・0.7159，N1 は 0.7187・0.7187．4 組の b : c は 7:13・7:13・8:16・7:15（McNemar p = 0.13〜0.26）．選択番号の一致率 1.0．
- **H-A1a′（max_score）**：Δ = −0.002797，区間 1 [−0.005594, 0.0]，区間 2 [−0.005405, −0.000189]，undecided．
- **H-A1L**：処理量の比 N3/N1 は r1 0.9623・r2 1.0128（unchanged）．処理量（問/秒）n1_r1 0.9322・n3_r1 0.8970・n3_r2 0.9708・n1_r2 0.9585・n3_hi 0.8934．e2e p50（秒）17.29・16.11・17.77・17.19・n3_hi 36.42．
- **H-A1E**（分母 73,772）：実測 N1 は E_any = E_pair = 0.3698，N3 は E_any 0.3618・E_pair 0.4728・E_max 0.1613．オフラインの曲線の E_pair は N = 1・2・3・5・10・20・31 で 0.370・0.439・0.473・0.504・0.532・0.546・0.553（A6 の test は N = 31 で 0.564）．
- **H-A1F（記録）**：3 台を開始 60 秒後に停止・180 秒後に復帰．失敗率は f_n1 0.476，f_n3 は質問者ごとに 0.510・0.500・0.469．

### Iteration 23 実行済み：分析・考察（2026-11-08．research-cycle の phase 3．判定：採用．レバーは完了）

**変更**：質問者の PC の数 N を 1 → 3（wafl-ctrl5・192.168.13.100・192.168.14.100．追加だけのキー `cluster.extra_requesters`）にし，H（2,862 問）の問を i mod 3 で分け，同時の要求の合計 30 を 10・10・10 に割った．n1_r1（04:38）→ n3_r1（05:38）→ n3_r2（06:37）→ n1_r2（07:35）の ABBA，続けて n3_hi（parallel 90）・f_n3・f_n1（障害の記録）．構成・モデル・プロンプトは Iteration 22 の P と同じ．R3′ は gpu4 でオフラインの当てはめ（`results/d0009_a1_*_R3p`）．集計は `atrium multi-requester-eval`（`results/d0009_a1_multi_requester/{multi_requester,verdict}.json`）．

**ゲート**：G-T（pytest 928 passed・ruff・mypy）・G-A（2 回とも 2,862 問が i mod 3 の質問者でちょうど 1 回，`requester_host` 欠けなし）・G-N1（P1 との検索の一致 1.0）・G-N3（1.0・1.0）・G-R（ディスク 68%・66%）・G3（4 回とも流し直しの後の失敗 0）を通過．判定不能 0（R3′）．max_score は 4 回とも取り出せない回答が 2 問で，H-A1a′ は 2,860 問．

**検算・sanitize**：`sanitize_results.py` を a1 の 8 個の実行（n1_r1・n1_r2・n3_r1・n3_r2・n3_hi・f_n1・f_n3・f_n1_nofault_defect）に通し直した．整形した行は全て 0（commit 済みの dfbf010 で既に整形済み．冪等）．候補の文字列の一致率を commit 済みの results から別に数え直し，`multi_requester.json` の値（0.8920・0.8896・0.8857・0.8829）と同じだった．phase 2 の「sanitize の前に集計したので変わりうる」は，変わらないことを確かめた．

**結果（H．R3′ は 2,862 問）**

| | 回 1 | 回 2 | 平均 |
|---|---|---|---|
| N1（R3′） | 0.71873 | 0.71873 | 0.71873 |
| N3（R3′） | 0.71663 | 0.71593 | 0.71628 |
| N1（max_score．2,860 問） | 0.63217 | 0.63217 | 0.63217 |
| N3（max_score） | 0.62937 | 0.62937 | 0.62937 |

- 参考：Iteration 22 の P（同じ構成・N = 1）は 0.7185・0.7182・0.7192．N1 の 2 回はこれと同じ水準．
- 候補の文字列の一致（同じ問の 3 候補の回答が全て同じ割合）：**N1 同士 0.987，N1 対 Iteration 22 の P1 0.982〜0.985，N3 同士 0.898，N3 対 N1 0.883〜0.892，n3_hi 対他 0.880〜0.896**．N3 の不一致は質問者の 3 台で同じ程度（954 問中 95〜118 問．受信箱を持たない wafl-ctrl5 でも同じ）．R3′ の選んだ候補の番号は全ての組で全問一致．
- 4 組の片方だけ正解（N3 : N1）は R3′ で 7:13・7:13・8:16・7:15，max_score で 5:13・5:13・6:14・6:14．全ての組で N1 の側が多い．質問者ごとの部分集合の差は −0.0010・−0.0010・−0.0052（954 問ずつ．正味 1・1・5 問）．
- 負荷：処理量（問/秒）n1_r1 0.932・n3_r1 0.897・n3_r2 0.971・n1_r2 0.958．比 N3/N1 は r1 0.962・r2 1.013．e2e の平均は 4 回とも 30.0〜30.9 秒，p50 16.1〜17.8 秒，p95 85〜87 秒．probe のノードでの処理時間（`probe_node_s_max` の中央値）は 4 回とも 0.0078〜0.0080 秒．n3_r2 の質問者の CPU 使用率は 3 台とも 2.7〜2.9%（n1_r2 の 1 台は 7.8%）．
- n3_hi（parallel 90）：流し直しの前の処理量 0.967（n3_r2 の 0.996 倍），e2e の平均 87.3 秒（n3_r2 の 2.91 倍），p50 36.4 秒（2.05 倍），p95 280 秒（3.29 倍）．
- 採点の分散の推定（記録．実機ではない）：X_live(1) = 0.60，X_live(N ≥ 2) = 0.945（X_gen = N1 の 2 回の平均）．律速は N = 2 で採点から生成へ移る．
- 露出（分母 73,772 通）：N1 は E_any = E_pair = 0.370．N3 は E_any 0.362・E_pair 0.473（N1 の 1.28 倍）・E_max 0.161（N1 の 0.436 倍．1 台あたり 11,464〜11,903 通）．曲線の E_pair は N = 1・2・3・5・10・20・31 で 0.370・0.439・0.473・0.504・0.532・0.546・0.553（A6 の test は 0.376〜0.564．記述），E_any は N ≥ 2 で 0.362〜0.363 のまま．
- 障害（記録）：3 台（14.107・13.109・14.103）の node を開始 60 秒後に止め，開始 180 秒後に戻した（止めていたのは約 122 秒．`fault_log`．EXIT の後始末の `start` も記録に残る）．失敗の割合は f_n1 0.476，f_n3 は質問者ごとに 0.510・0.500・0.469．止めた各ホストに当たった質問者の数は f_n3 で 3・3・2．失敗した問の e2e の中央値は 0.06〜0.39 秒．

**判定（事前登録の規則．`verdict_original`．書き換えていない）**
- **H-A1a（R3′）：決まらない（undecided）**．Δ = −0.00245．区間 1 [−0.00542, +0.00052]，区間 2 [−0.00514, +0.00025]．両方の上端は +0.005 の中だが，下端が −0.005 をそれぞれ 0.00042・0.00014 だけ下回るので「同等」の条件を満たさない．両方の区間が 0 を含むので「変わる」でもない．
- **H-A1a′（max_score）：決まらない**．Δ = −0.00280．区間 1 [−0.00559, 0.0]，区間 2 [−0.00541, −0.00019]．区間 2 だけは 0 を含まないが，「変わる」は両方の区間が 0 を含まず，かつ |Δ| > 0.005 を要するので満たさない．
- **H-A1L：変わらない**．比 0.962・1.013 で 2 組とも [0.90, 1.10] の中．
- **H-A1E（記述）**：見込みの E_any(N3) ≤ E_any(N1)（0.362 ≤ 0.370）と E_pair(N3) > E_any(N1)（0.473）は合った．E_max ≈ 1/3 は外れた（0.436 倍）．N = 31 の E_pair が約 0.6 に近づくは，H 0.553・test 0.564 で，0.598（1 問 15 枠 ÷ 文書数）には届かない．
- **採点の分散の推定・n3_hi・H-A1F**：記録として出した（採否に使わない）．

**「決まらない」の読み方（規則は変えない）**：
1. 区間の幅は事前登録の見込みより広い．見込みは「片方だけ正解は 1 組あたり 1〜10 問」（Iteration 22 の P の流し直しの 1〜3 問から）で，実測は 20〜24 問だった．対応ありの差の標準誤差 √(b + c) / n は √22 / 2,862 ≈ 0.0016 で，半幅は約 0.003 になる．Δ = −0.0024 に半幅を足すと下端が −0.005 を少し超える．区間 2 の分散の分解では σ²_u（実行の水準の揺れ）は N1・N3 とも 0 と推定された（N1 の 2 回は正答率が同じ，N3 の 2 回の差は 0.0007）．したがって幅は問ごとの不一致の数で決まっている．
2. 不一致が増えた理由は，質問者を分けたことで生成の PC に要求が届く順と組（batch）が変わったことだと考える．根拠：(i) 検索・候補の受信箱・文脈の文書は全問同じ（G-N3 1.0）なので，生成への入力の内容は同じ．(ii) 候補の文字列は N1 同士・N1 対 P1 では 98.2〜98.7% 一致するのに，N3 が入る組は 88〜90% に下がる．N3 同士でも 89.8% で，N3 は流すたびに違う組み方になる．(iii) 不一致は質問者の 3 台で同じ程度で，受信箱を持たない wafl-ctrl5 でも同じなので，質問者の PC の種類や「自分の受信箱」の扱いでは説明できない．同じ温度 0 でも同時に処理する要求の組で生成が変わる（He 2025．p0007 A4 → A5 の R0 の流し直しで文字列の一致 76.7%・正答率 +0.0078）．ただし Ollama の batch の組み方を観測していないので，(ii)(iii) からの推測である．
3. 符号が 8 組（R3′・max_score の 4 組ずつ）とも N3 の側が低いことは，独立な 8 つの証拠ではない．同じ候補を 2 つの規則で選んでいて，N1 の 2 回もほぼ同じ回答（98.7% 一致）なので，実質は N3 の 2 回と N1 の 1 つの水準の比較である．1 組の McNemar の p は 0.10〜0.26 で，Δ は標準誤差の約 1.5 倍．正答率の差に向きがあるとは言えない．
4. **事後の見直し（`verdict_revised`．採否に使わない）**：同等の幅を，事前登録が根拠に併記した「同じ設定の組の差の最大」のうち中央の 0.006（Iteration 22 の C1−C3 0.0059．生成が 1 台に集まり文字列の一致が 86〜90% の条件）に読み替えると，H-A1a・H-A1a′ とも両方の区間が [−0.006, +0.006] の中で「同等」になる．非劣性 δ = 0.02 は両方とも満たす．±0.005 は文字列が 99% 以上一致する流し直しの揺れに合わせた幅で，要求の届き方が変わる条件の揺れ（今回 88〜90%．中央の流し直しと同じ程度）を見込んでいなかった．幅を事後に広げているので，「同等」は事前登録の結論ではない（backlog B84 の要レビュー）．

**負荷の読み方**：
- r1 の組の比 0.962 は流し直しを含む区間で数えている．r1 は 2 回とも，1 回目の後に失敗した問を流し直しており，`run_meta.json` の `finished_at` が流し直しの終わりで上書きされた．n3_r1 は 3 台の質問者の区間が 3,187〜3,190 秒にそろっており，流し直しの手順は n3_r1 の方が長い（chain.log で 3 分 47 秒，n1_r1 は 1 分 33 秒）．したがって r1 の比は N3 に不利に偏りうる．流し直しの無い r2 の組は 1.013．どちらで見ても [0.90, 1.10] の中で，判定は変わらない．n3_r1・n3_hi の質問者の CPU 使用率（約 1.0）と r1 の専門家の CPU も同じ上書きの影響で使えない．
- 質問者を兼ねる 2 台の probe の処理時間の N1 との比（事前登録の併記）は，ホストごとには出していない．代わりに全ノードの `probe_node_s_max` の中央値が 4 回で変わらない（0.0078〜0.0080 秒）ことだけを確かめた．
- n3_hi は応答時間の法則のとおりで，処理量はほぼ同じ（0.996 倍）で，**平均**の e2e は 2.91 倍（同時の数の 3 倍に近い）．Little の法則 X·R̄ は n3_r2 で 29.1（N = 30），n3_hi で 84.4（N = 90）．p50 が 2 倍にとどまったのは e2e の分布の裾が重いためで，見込み（p50 が約 3 倍）は中央値で書いたのが誤りだった（平均で書くべきだった）．

**露出の読み方**：E_max が 1/3 にならないのは，N1 では 1 問 15 枠の文書が平均 1.59 回ずつ重なっていて，問を 3 台に分けると，別の質問者の問どうしで重なっていた文書がそれぞれの質問者で 1 回ずつ数えられるからである（27,282 通 ÷ 3 = 9,094 に対し 1 台あたり 11,464〜11,903 通）．組織全体の (PC, 文書) の組（E_pair）は N = 3 で 1.28 倍，N = 31 で 1.50 倍になる．E_any がほぼ変わらない（−0.008）のは，質問者になった 2 台の受信箱の文書を数えないことによる．

**障害の読み方**：見込み「各質問者が別々に失敗に当たる」は合った（f_n3 で止めた 3 台のうち 2 台は 3 台の質問者全てが当たり，残りの 1 台も 2 台が当たった．失敗の割合は質問者ごとに 0.47〜0.51 で同じ程度）．「止まった PC への待ち」は生じず，失敗は 0.06〜0.39 秒ですぐに返った（`docker compose stop` で接続が拒否され，`post_with_retry` の再試行がすぐに尽きる）．probe は 30 台から D = 24 台を選ぶので，止めた 3 台を全て避ける確率は C(27, 24) / C(30, 24) ≈ 0.005 で，停止の間の問はほぼ全て失敗したと考える．失敗がすぐに返るので質問者は停止の間に問を速く消費し，約 300 問のうち約半分が失敗した（推測．問ごとの時刻と停止の窓の照合はしていない）．p0007 E1（availability API での停止）の「時間切れまで待つ」とは失敗の形が違う．

**採否：採用**．成功条件 (1) G-T・G-N1・G-N3・G-A・G-R 通過，(2) N1・N3 を 2 回ずつ H の全問で流して全て採点し（判定不能 0），R3′ を当てはめた，(3) H-A1a・H-A1a′・H-A1L・H-A1E・採点の分散の推定を規則どおりに出して `verdict.json` を書いた，を満たす．仮説の成否（H-A1a が「決まらない」）は採用の条件にしていない．偏差（f_n1 を 1 回流し直した，r1 の `run_meta` の上書き）は採用の条件にかかわらない部分である．レバー `d0009.A1_multi_requester` は値が 1 つなので完了とする．次は levers の順の `d0009.B3_owner_and_selection`（値 `owner_identification` から．backlog B84）．

**主張できる範囲**：EnronQA の H（2,862 問）で，P2P の主構成（R3′ をオフラインで当てはめ）の質問者を 1 台から 3 台（うち 2 台は受信箱を持つ CPU の PC．自分の受信箱も他と同じく問い合わせ先）にしても，(i) 検索・候補の受信箱・文脈・R3′ の選んだ番号は全問で同じ，(ii) 正答率の差は −0.0024（95% 区間 −0.0054〜+0.0005）で，δ = 0.02 の非劣性は満たすが，事前登録の ±0.005 の同等は示せず，差があるとも言えない，(iii) 同時の要求の合計が同じなら処理量は変わらない（比 0.96・1.01），(iv) 組織全体の露出（E_pair）は 0.370 → 0.473 に増え，質問者 1 台あたりは 0.161 に減る，(v) 停止した PC には質問者ごとに別々に当たる．
**主張できない範囲**：(i) R3′ の選択と cross-encoder の採点は gpu4 のオフラインで，質問者の PC では動かしていない（運用ルール 11．GPU を持たない質問者の PC での採点の容量は未測定．採点の分散の効果は F-6 の 0.60 問/秒を使った推定）．(ii) 各条件 2 回ずつで，実行の水準の揺れの推定は自由度 1．(iii) 不一致が増えた原因（要求の組み方）は観測していない．(iv) 障害は約 300 問・1 回ずつの記録で，失敗の時刻の分布は見ていない．(v) 同時の要求の合計を固定したので，「利用者が増えて問の総量が増える」場合は n3_hi の記録だけ．

**学び**
- 「同じ構成なら揺れは小さい」は，要求の届き方（質問者の数・同時の数の割り方）も同じ場合に限る．N1 の流し直しでは候補の文字列が 98.7% 一致するのに，質問者を 3 台に分けただけで 88〜90% に下がり，片方だけ正解の問は 1 組あたり 1〜3 問から 20〜24 問に増えた．条件を変えて要求の届き方が変わる比較（B3 の持ち主の特定の変更，A6 の負荷など）では，同等の幅を ±0.005 より狭くとれない．事前登録の「検出できる差の大きさ」は，Iteration 22 の P の 1〜3 問ではなく，中央の流し直しと同じ程度の不一致（20〜65 問）を見込んで書く．
- 応答時間の法則の見込みは平均で書く．e2e は裾が重く（p95 ≈ 5 × p50），同時の数を 3 倍にしても p50 は 2 倍，平均は 2.9 倍，p95 は 3.3 倍になった．
- 失敗した問を同じ run_id で流し直すと，`run_meta.json` の時刻・CPU が上書きされて処理量と CPU が使えなくなる．phase 2 の途中で `a1_phase1_snapshot.sh`（1 回目の終わりに写す）を足したので r2 以降は使えたが，以降の実験の連鎖では最初から 1 回目の run_meta を写しておく．
- `atrium multi-requester-eval` を再実行すると，`write_outputs` が revised を None で書くので `verdict_revised` が null に戻る（`verdict_original` は守られる）．再集計したら `verdict_revised` を書き戻す．
- `docker compose stop` による停止では，止まった PC への要求は待たずにすぐ失敗する（0.06〜0.39 秒）．probe の 24 台に 1 台でも止まった PC が入ると問が失敗するなら，3 台の停止で停止中の問はほぼ全て失敗する．B1（止まった PC を外す仕組み）の評価では，この形（接続の拒否）と p0007 E1 の形（応答しない．時間切れまで待つ）を分けて測る．

## Iteration 22: 主構成と中央の構成を流し直したときの揺れを含めた差の区間

**位置づけ**：レバー `d0009.A3_rerun_variance`（値 `repeat_main_configs`）．d0009 A3（backlog B73・B78）．P2P の主構成 R3′ と中央の C1-RRF-CE を同じ設定で 3 回ずつ実機で流し，流し直しの揺れを含めた差の区間の作り方を決め，非劣性（δ = 0.02）を新しい質問集合で判定し直す．δ の根拠も測り直した揺れで見直す（`verdict_revised` として別に出す．B59）．ここで決めた区間の作り方を以降の d0009 の判定（A1・B3 など）で使う．事前登録はこの節で，実機を動かす前に push する．設計の判断は backlog B79．

### 調査で分かったこと

- **温度 0 でも生成は揺れる**：Atil et al.（2024．"Non-Determinism of 'Deterministic' LLM Settings"．arXiv:2408.04667）は温度 0 の同じ入力の 10 回の実行で，文字列は安定しないが，取り出した答えの水準ではずっと安定すると報告している．He（Thinking Machines，2025-09．"Defeating Nondeterminism in LLM Inference"．https://thinkingmachines.ai/blog/defeating-nondeterminism-in-llm-inference/）は，主因を浮動小数点の並列の順序ではなく，同時に処理する要求の組（batch）の大きさによって計算の順序が変わること（batch 不変でないこと）に求めている．手元でも，同じ構成の流し直し（A4 → A5 の R0）で回答の文字列の一致は 76.7% だけで，正答率は +0.0078（−0.0017〜+0.0173．p = 0.13．117 対 94）だった（journal_archive の p0007 A5 (v)）．EQ9 の流し直しの幅は 0.006．Ollama の `OLLAMA_NUM_PARALLEL` と並列の要求の組み方が同じ仕組みで効いていると推測する（未検証）．
- **区間の作り方**：Miller（2024．"Adding Error Bars to Evals"．arXiv:2411.00640）は，(i) 同じ質問での 2 モデルの差は対応ありの標準誤差で出す，(ii) 質問が組（同じ文書の質問など）を成すときは組で束ねた（clustered）標準誤差にする，(iii) 同じ質問に複数回答えさせて平均すると，質問の中の揺れの分の分散が回数に反比例して減る，を勧めている．**1 回の実行の質問のブートストラップは，質問ごとに独立な揺れ（回答が変わるかどうか）を既に含む**（その問の結果を 1 回の抽出として扱うので）．含まないのは，実行の全体に共通してかかる揺れ（例：8B の一部が CPU に載った実行は全問で遅く・別の出力になる）である．したがって測るべきは「独立な揺れで説明できる分を超えた，実行の水準の揺れ」である．
- **2 段のブートストラップ**：Saravanan, Berman & Sober（2020．"Application of the hierarchical bootstrap to multi-level data in neuroscience"．Neurons, Behavior, Data analysis, and Theory 3(5)．PMC7906290）は，各水準で復元抽出する階層のブートストラップを，独立とみなす方法より誤りの率を正しく保つと報告し，保守的すぎるという指摘（上位の水準の数が少ない場合など）にも触れている．今回の上位の水準（実行）は 3 個しかないので，実行の水準の再抽出は分散を (R − 1)/R 倍に小さく見積もりうる（一般的な性質．推測を含む）．このため，分散の分解による解析的な区間も並べ，**両方の下端が −δ を上回るときだけ非劣性**とする．
- **手元の制約**：(a) 運用ルール 8（2026-11-06）で制御点 wafl-ctrl5 の GPU は廃止された（`nvidia-smi` はドライバと通信できない．2026-11-06 に確かめた）．C1-RRF-CE の再ランク（質問ごとに 50 組）と，F-6・F-7 の実機の選択（R3′）は制御点の GPU の cross-encoder で動いていたので，そのままでは流せない．(b) A6 の test（`results/p0007_a6_test`）は `aggregate: max_score`・`save_candidates: true` で流し，R3′ をオフラインで当てはめた．F-6 の 300 問では実機の選択とオフラインの選択が全問一致し，得点の差は 0 だった（選択は質問と候補の文脈だけで決まる）．(c) EnronQA の test 分割は 150 受信箱で 89,316 問あり，受信箱ごとの問の数の中央値は 281（20 問以下の受信箱は 5 個）．test の `questions.jsonl` は受信箱ごとに種 12 の並べ替えの先頭 20 問なので，**21〜40 番目は一度も流していない**（概算 2,868 問．重複のメールの除外の後で少し減る）．

### 仮説

流し直しの揺れの大部分は問ごとに独立な回答の変化で，1 回の実行の質問のブートストラップが既に含んでいる．実行の水準の揺れ（独立な変化で説明できる分を超えた分）は小さく，揺れを含めた区間は 1 回の実行の区間より 1 割程度しか広がらない．P2P-R3′ − C1-RRF-CE は新しい質問でも −0.02〜−0.03 程度で，非劣性は成り立たない．

### 単一レバー

同じ設定の実行の数を 1 回から 3 回にする（P2P-R3′ と C1-RRF-CE のそれぞれ）．構成・モデル・プロンプト・判定の規則は変えない．

### 固定する構成

| 役割 | 構成（元の実行） | 今回の流し方 |
|---|---|---|
| P：P2P の主構成 R3′ | A6 の test（`results/p0007_a6_test`）と同じ：`routing: bm25_probe`（D = 24・wb = 2）・`answer_mode: owner_answer`・`owner_m: 3`・`retrieval.fusion: rrf`・UNKNOWN の除外なしの通常のプロンプト・`aggregate: max_score`・`save_candidates: true`・30 台（質問者 wafl-ctrl5）・`parallel: 30`・`per_node`・llama3.1:8b・温度 0・種 12 | 実機で候補を生成・保存し，R3′（`select-eval --apply R3 --ignore-unknown --derived-run`）を **オフラインで当てはめる**（A6 と同じ．cross-encoder は gpu4 の GPU．運用ルール 11 の併記は下） |
| C：中央 C1-RRF-CE | `results/p0007_a5_c1_rrf_ce` と同じ：`routing: central_local`・`snippet_return`・`retrieval.merge: cross_encoder`（RRF の上位 50 通を bge-reranker-v2-m3 で並べ直して上位 5 通）・`fusion: rrf`・`cluster.requester_llm: 192.168.15.109`（experts・gpu_workers から外す．元の実行と同じ）・`parallel: 30` | 質問者は wafl-ctrl5（CPU だけ）．再ランクの **cross-encoder の得点を gpu4 で事前に計算した表から引く**（新しい追加だけのキー．下の「実装」）．生成は wafl509 の 8B で実機 |

- cross-encoder を実機の流しの外（gpu4）で 1 回だけ計算するので，**今回の揺れは生成（と検索）の揺れだけで，cross-encoder の数値の揺れは含まない**．F-6 で実機とオフラインの得点の差が 0 だったことを根拠に，cross-encoder は決定的とみなす（ゲート G1・G2 で gpu4 の RTX 5090 と元の RTX 3060 の一致を確かめる）．
- 運用ルール 11 の併記：P の選択はオフラインの当てはめである．実機の選択との一致を確かめた範囲は `p0007_f6_agree` の 300 問（制御点の RTX 3060）．今回はゲート G2 で，gpu4 で採点した A6 の test の全候補の選択が元のオフラインの選択（制御点の GPU）と一致する割合を test の全問で併記する．

### 質問集合（運用ルール 10）

- **H（holdout．新しく分けた質問．判定に使う）**：EnronQA の test 分割から，`write_questions_files` と同じ手順（重複のメールの除外・種 12・受信箱の順に `rng.permutation`）で並べ替え，受信箱ごとに **21〜40 番目**（添字 20〜39）を取る．20 問に満たない受信箱は取れる分だけ．新しいファイル `benchmark/holdout_questions.jsonl`・`holdout_gold.jsonl`（`question_split: holdout`）として追加し，既存の `questions.jsonl`・`dev_questions.jsonl`・`gold.jsonl` は変えない．qid が test・dev と重ならないことを確かめる．
- クエリの埋め込み（`query_embedding.enronqa: cached`．Snowflake/snowflake-arctic-embed-m-v1.5）は H の分を gpu4 で計算し，既存の `queries/` とは別のファイルに置く（既存のファイルは変えない）．ゲート G-E で同じ手順の test の 100 問の埋め込みが既存の値と一致すること（余弦 ≥ 0.9999）を確かめる．
- **H は判定だけに使い，何も選ばない**．以降の d0009 の判定（A1・B3）でも H を判定に使ってよいが，H を見て構成・規則を選ばない（選ぶのは dev）．

### 実行の数と順序

- P・C を 3 回ずつ，**交互に P1 → C1 → P2 → C2 → P3 → C3** で流す（時間帯の効果を両方に散らす）．P と C は `cluster` が違う（C は wafl509 を質問者の LLM に回す）ので，切り替えのたびに `mise run deploy`．
- 各回の前後に全 11 台の GPU の使用状況（`gpu_apps_snapshot.sh`）と GPU の PC の `ollama ps`（8B の GPU・CPU の割合）を記録する．**deploy の前に GPU の PC が空いているのを確かめ，空いていなければ最大 2 時間待ってから，交絡を記録して流す**（F-7 と同じ）．他の研究者のプロセスには触れない．
- 揺れそのものを測るので，GPU の共有で遅くなった実行も流し直さない．失敗した問（502・timeout）だけを同じ run_id・同じ設定で 1 回流し直すことは従来どおり許す．流し直しの後も失敗が 1% を超える実行は「失敗」として記録し，その組の判定は全 6 回で成功した問だけで行う．
- 回数は 3 回に固定し，結果を見て増やさない．
- 所要の見込み：P は GPU が空いていれば約 1 問/秒（F-6 の感度分析の base）で 1 回約 50 分，8B が CPU に載れば約 0.24 問/秒で約 3.3 時間．C は再ランクを表から引くので wafl509 の 8B が律速で 1 回 1〜3 時間（推測）．deploy 6 回を含め合計 8〜20 時間．

### 採点

- 判定モデルは qwen3:8b（EnronQA の原論文の判定プロンプト．温度 0）．運用ルール 14 により gpu4 の docker の Ollama（Iteration 21 と同じ `Qwen/Qwen3-8B-GGUF` の Q4_K_M）で，実験に使っていない間は wafl500〜509 も分担する（実験の実行中はその台を使わない．空きを nvidia-smi で確かめ，使用状況を記録）．
- **同じ (qid, 回答の文字列) は 1 回だけ採点**し，全ての実行で同じ判定を使う（判定モデルの揺れを流し直しの揺れに混ぜない）．
- ゲート G-J（記述．H の判定を止めない）：A6 の R3′ と C1-RRF-CE の test の回答から 300 件ずつ（種 12）を gpu4 で採点し直し，元の判定（制御点の qwen3:8b）との一致率を出す．≥ 0.95 でなければ，下の「test の読み直し」に「判定モデルの違い」を注記する（H の 6 回は全て同じ判定モデルなので，H の比較には効かない）．

### 区間の作り方（事前登録．以降の d0009 の判定もこれを使う）

記号：設定 c ∈ {P, C}，実行 r = 1..3，問 i = 1..n（全 6 回で成功し判定の付いた H の問），Y_{c,r,i} ∈ {0, 1}．acc_{c,r} = 平均_i Y．主の量 **Δ = 平均_r acc_{P,r} − 平均_r acc_{C,r}**．

1. **2 段のブートストラップ（主）**：10,000 回・種 12．(1) P の 3 回と C の 3 回をそれぞれ独立に復元抽出する．(2) 問を n 個復元抽出し，同じ問の添字を選んだ全ての実行に当てる（対応あり）．(3) Δ* を計算する．百分位の 95% 区間．
2. **分散の分解による解析的な区間（併記・判定にも使う）**：s_i = 平均_r Y_{P,r,i} − 平均_r Y_{C,r,i}，SE_q = sd(s_i)/√n．各 c で，実行の水準の揺れ σ²_{u,c} = max(0, Var_r(acc_{c,r}) − 平均_i v_{c,i} / n)（v_{c,i} は問 i の 3 回の Y の標本分散．独立な回答の変化で説明できる分を引く）．SE_tot = √(SE_q² + σ²_{u,P}/3 + σ²_{u,C}/3)．区間は Δ ± t·SE_tot で，σ² の項が 0 なら t = 1.96，正なら自由度を Welch–Satterthwaite（SE_q² の自由度は無限，σ² の項は各 2）で求めた t の 0.975 分位．
3. **併記（判定に使わない）**：(a) 1 回ずつの組（P_r 対 C_r' の 9 組）の従来の質問のブートストラップの区間と，その組だけで判定した場合の結論．(b) 受信箱で束ねた版（2 段目を問ではなく受信箱 150 個の復元抽出にする）．(c) 同じ設定の 2 回の組（各 c で 3 組）の差 d・McNemar の不一致の数 b + c・z = d / (√(b + c)/n)．

### 判定の規則（H．`results/d0009_a3_rerun_variance/verdict.json`）

- **H-V1（実行の水準の揺れは独立な変化で説明できる）**：同じ設定の 6 組（P 3 組・C 3 組）の全てで McNemar の正確検定 p ≥ 0.05（補正なし）なら成立．1 組でも p < 0.05 なら不成立とし，その組の GPU・CPU の載り方・時間帯を並べる．
- **H-V2（非劣性．主）**：区間の作り方 1 と 2 の **両方の 95% 区間の下端が −0.02 より大きければ非劣性**．片方だけなら「区間の作り方に依る（成立と言わない）」，両方とも −0.02 以下なら「非劣性を満たさない」．優越は 1 の区間の下端 > 0 かつ 2 の区間の下端 > 0．`verdict_original`（δ = 0.02）は書き換えない．
- **H-V3（区間の広がり）**：1 の区間の幅 ÷ 9 組の 1 回ずつの区間の幅の中央値．≤ 1.2 なら「揺れを含めても広がりは小さい」，> 1.2 なら「広がる」と記述する．
- **δ の見直し（`verdict_revised`）**：元の δ は「記録時点の流し直しの幅の最大 0.006 の約 3 倍」．同じ規則で **δ_rev = 3 × max |d|**（同じ設定の 6 組の正答率の差の絶対値の最大）を 0.005 単位に切り上げる．δ_rev ≠ 0.02 なら H-V2 を δ_rev でも判定し，`verdict_revised` として理由（測り直した幅）とともに別に出す．
- **test の読み直し（記述．運用ルール 10 により設計に使った test である）**：A6 の test の R3′ 対 C1-RRF-CE（−0.0235．−0.0391〜−0.0075）に，H で測った σ²_{u,P}・σ²_{u,C}（各 1 回の実行なので 1 倍で）を足した解析的な区間を出す．F-7（m = 4）の −0.0262 も同様．A2 の A5 対 A6 の差（選んだ回答の正答率 +0.022・作り話 −0.002）を，H の同じ設定の組の差の分布と並べて，揺れで説明できる大きさかを記述する．

### ゲート（満たさなければ判定の前に止まり，原因を記録する）

- **G0（検索の決定性）**：P の 3 回で各問の候補の受信箱の集合と各候補の文脈の文書 ID が全問一致（≥ 0.999），C の 3 回で上位 5 通の文書 ID が全問一致（≥ 0.999）．
- **G1（再ランクの表の同等性）**：test の 2,940 問について，表を作るのと同じ手順（中央の RRF の上位 50 通・gpu4 の cross-encoder・batch 4・同じ revision）で求めた上位 5 通が，`results/p0007_a5_c1_rrf_ce` の `top_doc_ids` と順序も含めて一致する割合 ≥ 0.99．
- **G2（選択の同等性）**：A6 の test の候補を gpu4 の `select-features` で採点し直したときの R3′ の選んだ候補の番号が，元のオフラインの選択（`results/p0007_a6_test_R3p`）と一致する割合 ≥ 0.99．
- **G-E**：上の H の埋め込みのゲート．
- **G3**：各実行の失敗（流し直しの後）≤ 1%．超えた実行は判定から除かずに全 6 回で成功した問に絞り，その旨を記録する．

### 成功条件（このイテレーションの採用）

(1) G0・G1・G2・G-E を通過し，(2) P・C を 3 回ずつ H で流して全ての回答を採点し（判定不能 ≤ 1%），(3) 区間の作り方 1・2 で H-V1〜H-V3・δ の見直し・test の読み直しを上の規則で出して `verdict.json` を書く．仮説の成否は採用の条件にしない（測定のイテレーション）．

### 期待効果（見込み．検証対象ではない）

同じ設定の組の差は 0.003〜0.01 程度（A4 → A5 の +0.0078．不一致の数は 1 組あたり約 200 問で，独立な変化だけなら差の標準偏差は約 0.005）．H-V1 は成立し，σ²_u は 0 か小さい見込み．H-V3 の比は 1.0〜1.2．Δ は −0.02〜−0.03，区間の下端は −0.04 前後で，非劣性は満たさない見込み．δ_rev は 0.015〜0.03．H は test と同じ受信箱・同じメールから作った別の問なので，問の難しさの分布は test に近いと見るが，未確認．

### 実装の要点（phase 2 への引き継ぎ）

- **質問集合**：`src/atrium/data_enronqa.py` に holdout の分割の書き出しを追加する（既存の分割の書き出しと同じ並べ替えを再現し，添字 20〜39 を取る．既存のファイルがあれば書かない現在の早期の return を holdout では使わず，holdout のファイルだけを作る）．`experiment.question_split` に `holdout` を足す（`src/atrium/config.py`・`src/atrium/experiment.py`．既定は test のまま）．H のクエリの埋め込みは gpu4 で計算し，別のファイル（例：`queries/holdout/`）に置き，cached の読み込みが分割に応じてそれを読むようにする．
- **再ランクの表**：新しい追加だけのキー `retrieval.ce_scores: live | table`（既定 live ＝今の挙動）．table は `CrossEncoderReranker` の代わりに，事前に計算した (qid, 文書 ID) → 得点の表（例：`<data_dir>/enronqa/ce_table/<split>.jsonl`）を引く．表に無い組が出たら黙って補わずにその問を失敗にする．表を作る CLI（例：`atrium ce-table --split holdout`）は中央の RRF の上位 50 通を CPU で求め，gpu4 の GPU で `CrossEncoderReranker` と同じモデル・revision・batch 4 で採点する．G1 は同じ CLI を test に当てて確かめる．
- **P の選択**：A6 と同じ `select-features`（gpu4 の GPU）→ `select-eval --apply R3 --ignore-unknown --derived-run`．`select-features` と表の作成には EnronQA のメール本文が要るので，制御点の `data_dir` から gpu4 の `~/workspace/atrium` の下へ必要な分だけ写す（公開データ．運用ルール 15 の置き場所の規則に従う）．
- **集計**：新しい `src/atrium/rerun_variance.py`（2 段のブートストラップ・分散の分解・H-V1〜H-V3・δ_rev・test の読み直し）と CLI `atrium rerun-variance`．`tests/test_rerun_variance.py`（固定の小さな入力で，σ²_u が 0 に切られる場合・問の添字が全ての実行で共通に当たること・種の再現性・Satterthwaite の自由度）．
- **実機の前の確認**：制御点の GPU のドライバが無いので，質問者のコンテナが GPU を要求せずに起動すること（compose の GPU の予約・`torch.cuda.is_available()` が False で cross-encoder を読み込まないこと）を，H の先頭 1 問ずつ（150 問）の smoke で P・C とも確かめる（smoke は判定に使わない）．
- `config.yaml` は実行の後に元へ戻す（commit しない）．既存の results（運用ルール 12 の記録を含む）は変えない．回答は `sanitize_results.py` を通して点検してから commit する．

### 実機の流しの結果（phase 2．2026-11-07 15:10〜2026-11-08 01:19．数値のみ．解釈は phase 3）

- ssh 回復後（ctrl5 から専門家 20 台全て通過）に `a3_chain.sh` を起動．P1 → C1 → P2 → C2 → P3 → C3 が完了（`ALL DONE`）．6 回とも GPU 待ちの交絡なし（`gpu_wait_result.txt` は none）．起動時に同じ chain が二重に立ち上がったが，開始 3 分以内に後発を止め，実行は 1 本だけ．
- 各回 2,862 問．失敗率：P 3 回とも 0.0．C 3 回とも 1 問（0.000349）で，流し直しの後も残った（G3 の 1% 以下）．e2e p50 / p95（秒）：P1 17.19 / 87.40，P2 17.24 / 86.91，P3 17.22 / 86.63，C1 83.30 / 103.13，C2 83.17 / 102.31，C3 83.43 / 104.15．所要：P 約 50〜54 分，C 約 2 時間 19 分．
- 未実施（phase 3 以降）：判定モデルの採点（`judgements.jsonl`．P は R3′ の選択の当てはめも要る），G0，`atrium rerun-variance`．accuracy は未採点のため null．要約は `results/d0009_a3_rerun_variance/run_metrics_summary.json`．

### 採点・G0・集計の結果（phase 2 の続き．2026-11-08．数値のみ．解釈・採否は phase 3）

- **採点**：qwen3:8b（Q4_K_M．温度 0．`judge --resume --share-progress` で同じ (qid, 回答の文字列) を 1 回だけ採点）．gpu4 の GPU は他の研究者のプロセス（約 28 GB・使用率 100%）と共有で，gpu4 の Ollama は 6〜7 トークン/秒（以前の約 55 トークン/秒）まで遅くなったので 9 件の採点で止め，wafl500・501・503・505〜509 の 8 台（実験の外．各台の GPU に他のプロセスなし．運用ルール 14・15，B77 の container を `docker start`・`ssh -L` で使い，終了後に `docker stop`．削除なし）で行った（約 1.2 時間．gpu4 の container も停止）．P の `select-features`（cross-encoder．gpu4 の GPU．他のプロセスの使用で OOM になり 120 秒おきに再試行し，3 回目の試行から成功）→ `select-eval --apply R3 --ignore-unknown --derived-run` は `results/d0009_a3_p{1,2,3}_R3p`．スクリプト：`scripts/d0009/a3_judge_all.sh`・`a3_select_all.sh`．
- **判定不能**：P（R3′）3 回とも 0 / 2,862．C は 1 / 2,862 ずつ（0.035%．各回の失敗 1 問とは別）．集計の `unparsed_rate` 0.000175（≤ 1%）．
- **正答率**（全 6 回で成功し判定の付いた 2,860 問）：P（R3′）0.7185・0.7182・0.7192，C 0.7248・0.7297・0.7308．全 2,862 問では P 2,056・2,055・2,058 問正解，C（判定のある 2,861 問）2,073・2,087・2,090 問正解．P の 3 回の選んだ回答の文字列は p1 と p2 で 100% 一致，C は c1 と c2 で 90.3% 一致．
- **G0**（`g0_g3.json`．再計算して同じ値）：P 2,862 / 2,862（1.0．≥ 0.999 を通過），C 2,862 / 2,862（1.0．通過）．G3：P 失敗 0，C 各 1（0.000349．通過）．G-J（再掲）：R3′ 0.9067・C1-RRF-CE 0.8933（≥ 0.95 に届かず．注記の対象）．
- **`atrium rerun-variance`**（`rerun_variance.json`・`verdict.json`．n = 2,860）：Δ = −0.00979．2 段のブートストラップの 95% 区間 −0.02646〜+0.00653（幅 0.03298）．分散の分解の区間 −0.02625〜+0.00667（SE_q 0.008264，σ²_u,P 1.63e-07，σ²_u,C 6.36e-06，SE_tot 0.008394，df 2210，t 1.9610）．受信箱で束ねた版 −0.02672〜+0.00741（幅 0.03413）．
  - **H-V1**：不成立（6 組中 min p = 0.04635．C の 1 回目と 3 回目：片方だけ正解 24 対 41）．同じ設定の 6 組の差 d：P +0.00035・−0.00070・−0.00105（不一致 1・2・3 問，p 1.0・0.5・0.25），C −0.00490（19 対 33，p 0.0704）・−0.00594（24 対 41，p 0.0464）・−0.00105（31 対 34，p 0.804）．
  - **H-V2**：`not_non_inferior`（2 段のブートストラップ・分散の分解とも下端 ≤ −0.02．優越なし）．
  - **H-V3**：幅の比 0.993（9 組の中央値の幅 0.03322）．≤ 1.2 のため「小さい」．
  - **δ_rev**：max |d| = 0.005944 → δ_rev = 0.02（元の δ と同じなので `verdict_revised` は null）．
  - **test の読み直し**（n = 2,939．σ²_u を 1 倍で加算）：A6 の test の R3′ 対 C1-RRF-CE：Δ −0.02348，ブートストラップ −0.03913〜−0.00749，拡張 −0.04019〜−0.00677（t 1.9693）．F-7（m = 4）：Δ −0.02620，−0.04152〜−0.01054，拡張 −0.04296〜−0.00944．A2 の差との比：正答率 +0.022 は同じ設定の組の |d| の最大の 3.70 倍（|d| ≥ 0.022 の組は 0 個），作り話 −0.002 は 0.34 倍（|d| ≥ 0.002 の組は 6 組中 2 個）．同じ設定の d の rms 0.003217．
- **sanitize**：`scripts/tasks/sanitize_results.py` を P 3 回・R3p 3 回・C 3 回に適用（整形した行：p1〜p3 各 50，C 65・66・67，R3p 0）．適用後に `rerun-variance` を再実行して出力が同一であることを確認．commit はしていない．

### Iteration 22 実行済み：分析・考察（2026-11-08．research-cycle の phase 3．判定：採用．レバーは完了）

**変更**：P2P-R3′（P）と中央 C1-RRF-CE（C）を，新しく分けた質問 H（2,862 問）で 3 回ずつ交互に実機で流した（P1 15:27 → C1 16:23 → P2 18:46 → C2 19:42 → P3 22:05 → C3 23:01．11-07〜08）．構成・モデル・プロンプトは変えていない．採点は qwen3:8b（gpu4 の Ollama は GPU の共有で遅くなり 9 件で止め，残りは wafl500・501・503・505〜509 の 8 台．同じ (qid, 回答) は進捗の SHA-256 で 1 回だけ．`scripts/d0009/a3_judge_all.sh`．詳細は上の phase 2 の続き），P の選択は `select-features`（gpu4）→ `select-eval --apply R3 --ignore-unknown --derived-run`（`scripts/d0009/a3_select_all.sh`．`results/d0009_a3_p{1,2,3}_R3p`）．集計は `atrium rerun-variance`（`results/d0009_a3_rerun_variance/{rerun_variance,verdict}.json`）．gpu4 の GPU は他のプロセス（`src/gen1.py`．最大約 29 GB）と共有で，`select-features` は OOM で 2 回失敗し，空きを待って 120 秒おきに再試行して通った（そのプロセスには触れていない）．

**ゲート**：G0 は P・C とも 2,862/2,862 一致（1.0），G1 0.99898・G2 1.0・G-E 通過（phase 2），G3 は P 3 回とも失敗 0・C 3 回とも同じ 1 問（`enronqa/holdout/17206-1`．wafl509 の Ollama の 500 が流し直しでも残った．0.035%）．判定不能は C の 3 回とも同じ 1 問（`enronqa/holdout/34191-0`）で，全体の 0.017%．判定は全 6 回で成功し判定の付いた **2,860 問**．G-J（記述）は 0.907・0.893 で 0.95 に届いていない（下の test の読み直しに効く）．

**検算**：`results.jsonl`（質問ごとの最後の行）と `judgements.jsonl` から別の script で数え直し，6 回の正答率と Δ は小数 15 桁まで `rerun_variance.json` と一致した．

**結果（H．2,860 問）**

| | 回 1 | 回 2 | 回 3 | 平均 |
|---|---|---|---|---|
| P（R3′） | 0.71853 | 0.71818 | 0.71923 | 0.71865 |
| C（C1-RRF-CE） | 0.72483 | 0.72972 | 0.73077 | 0.72844 |

| 同じ設定の組 | d | 片方だけ正解 | McNemar p |
|---|---|---|---|
| P1−P2 / P1−P3 / P2−P3 | +0.0003 / −0.0007 / −0.0010 | 1:0 / 0:2 / 0:3 | 1.0 / 0.5 / 0.25 |
| C1−C2 / C1−C3 / C2−C3 | −0.0049 / **−0.0059** / −0.0010 | 19:33 / 24:41 / 31:34 | 0.070 / **0.046** / 0.80 |

- Δ = P − C = **−0.0098**．区間 1（2 段のブートストラップ）−0.0265〜+0.0065，区間 2（分散の分解）−0.0263〜+0.0067（SE_q 0.00826 → SE_tot 0.00839．σ²_u,P 1.6e−7，σ²_u,C 6.4e−6（標準偏差 0.0025），自由度 2,210，t 1.961）．併記：受信箱で束ねた版 −0.0267〜+0.0074，1 回ずつの 9 組は −0.0056〜−0.0126（区間の幅の中央値 0.0332．9 組とも下端 < −0.02・上端 > 0）．回ごとの P 対 C の片方だけ正解は 278:296・276:309・274:307．
- 回答の文字列の一致：P の候補（8,586 件）は組ごとに 99.3〜99.5% 一致し，R3′ の選んだ候補の番号は 3 回で全問一致．C の最終回答は 86.0〜90.2% 一致．6 回とも 8B は 100% GPU（`ollama ps`），他の研究者の GPU のプロセスは見えず，GPU 待ちの交絡は無い．

**判定（事前登録の規則．`verdict_original`．書き換えていない）**
- **H-V1：不成立**．C1 対 C3 が p = 0.046（24:41）．この組の条件は C1（16:23〜18:40）・C3（23:01〜01:18）とも wafl509 の 8B が 100% GPU，GPU の他のプロセス無し，`gpu_wait_result` は none で，載り方・時間帯に違いは見つからない．補正なしの 6 つの検定のうち 1 つが 0.05 をわずかに割った形で（Holm の補正なら棄却しない），C1 が C2・C3 よりそれぞれ 0.005・0.006 低い．規則を変えずに不成立と記録する（`verdict_revised` は出していない）．
- **H-V2：非劣性を満たさない**（区間 1・2 とも下端 ≤ −0.02）．優越でもない．ただし上端は両方 > 0 で，**劣っているとも言えない**（どちらとも決まらない）．
- **H-V3：広がりは小さい**（区間 1 の幅 0.0330 ÷ 9 組の幅の中央値 0.0332 = 0.993 ≤ 1.2）．
- **δ の見直し**：max |d| = 0.0059（C1−C3）→ 3 倍 0.0178 → 0.005 単位の切り上げで δ_rev = **0.02**．元の δ と同じなので `verdict_revised` は null．
- **test の読み直し（記述．設計に使った test．判定モデルは test が制御点の qwen3:8b で H と違う．G-J 0.89〜0.91）**：A6 の R3′ 対 C1-RRF-CE は −0.0235，H の σ²_u を足した区間 −0.0402〜−0.0068（元 −0.0391〜−0.0075），F-7（m = 4）は −0.0262，−0.0430〜−0.0094（元 −0.0415〜−0.0105）．どちらも上端 < 0 のまま変わらない．A2 の A5 対 A6 の正答率の差 +0.022 は同じ設定の組の差の最大の 3.7 倍で，6 組のどれも届かない．作り話の差 −0.002 は 6 組のうち 2 組の |d| より小さい．

**採否：採用**．成功条件 (1) G0・G1・G2・G-E 通過，(2) 6 回を全て採点（判定不能 0.017% ≤ 1%），(3) H-V1〜H-V3・δ の見直し・test の読み直しを規則どおりに出して `verdict.json` を書いた，を満たす．仮説の成否は採用の条件にしていない．レバー `d0009.A3_rerun_variance` は 1 値だけなので完了とし，次は levers の順の `d0009.A1_multi_requester`（backlog B82）．

**分析**
1. **仮説との照合**：「揺れの大部分は問ごとに独立で，揺れを含めた区間は 1 割程度しか広がらない」は合った（幅の比 0.993．SE は 1.6% しか増えない）．「Δ は −0.02〜−0.03」は外れた（−0.0098）．「非劣性は成り立たない」は規則の上では合ったが，理由は差が大きいからではなく，2,860 問では区間の半幅が約 0.0165 あるからである．Δ ≈ −0.01 では下端は −0.026 になり，δ = 0.02 の非劣性を示すには Δ が約 −0.0035 より大きい必要がある（同じ問の数・同じばらつきの場合の概算）．
2. **揺れの大きさは P と C で 1 桁違う**：P は候補の文字列が 99.4% 一致し，選択は全問一致，同じ設定の組の不一致は 1〜3 問．C は文字列の一致 86〜90%，不一致 52〜65 問で，σ²_u,C は正（標準偏差 0.0025）．事前の見込み（不一致は 1 組あたり約 200 問．A4 → A5 の R0 の文字列の一致 76.7%）よりどちらもずっと小さい．P は受信箱ごとの生成が wafl500〜509 の 10 台に散り，C は wafl509 の 1 台に `parallel: 30` の要求が集まる．同時に処理する要求の組の大きさで計算の順序が変わる（He 2025）なら，C の方が揺れることと合うが，Ollama の batch の組み方を見ていないので推測である．A4 → A5 の揺れが大きかったのは，当時は制御点の GPU・GPU の共有（B67）の下だったことと関係しうる（未確認）．
3. **H と test の違い**：C の正答率は H で 0.728，test で 0.798（P は 0.719 と 0.774）．差の分は質問の違いと判定モデルの違い（G-J の一致 0.89〜0.91）が混ざり，分けられない．H で Δ が test の半分以下になったのは，test が P の構成の設計に何度も使われた（運用ルール 10）ことの選択の偏りとは逆向き（設計の偏りなら test で P が有利に見えるはず）で，原因は判定モデル・質問の違い・偶然のどれかと推測する．H の 6 回は全て同じ判定モデルなので，H の中の比較には効かない．
4. **H-V1 の不成立の読み方**：C1 だけが低い形（C1−C2 −0.0049，C1−C3 −0.0059，C2−C3 −0.0010）で，実行の水準の揺れが C にあることを示す．ただし大きさは区間に効かない程度（σ²_u,C / 3 は SE_q² の 3%）．A2 の +0.022 は今回の揺れの最大の 3.7 倍なので，「揺れで説明できる」とは言えない（ただし A5・A6 は今回と違う時期・環境の実行）．

**主張できる範囲**：EnronQA の H（test の受信箱ごとの 21〜40 番目．2,860 問．判定に初めて使う問）で，(i) P2P-R3′ と C1-RRF-CE の差は −0.0098（揺れを含めた 95% 区間 −0.026〜+0.007）で，δ = 0.02 の非劣性も劣性も示せない，(ii) 同じ設定の流し直しの揺れは P で正答率 0.001 以下，C で 0.006 以下で，揺れを含めても区間はほぼ広がらない，(iii) δ の根拠（揺れの最大の 3 倍）は測り直しても 0.02 のまま．
**主張できない範囲**：(i) 選択（R3′）と C の再ランクはオフライン（gpu4）で，実機の選択との一致を確かめたのは `p0007_f6_agree` の 300 問と G1・G2（test）だけ（運用ルール 11）．(ii) 実行は 3 回ずつで，実行の水準の揺れの推定は自由度 2．(iii) 判定モデル（gpu4・wafl の Qwen 公式 GGUF）は test の採点（制御点の Ollama の qwen3:8b）と一致率 0.89〜0.91 で，H と test の正答率の水準は比べられない．(iv) 揺れの小ささはこの時期の環境（wafl509 の 8B が全て GPU，GPU の共有無し）のもので，GPU を共有した実行には当てはめない．

**学び**
- 以降の d0009 の判定（A1・B3）の区間は，同じ設定を 1 回流しただけでも質問のブートストラップとほぼ同じ幅になる（H-V3 0.993）．費用の大きい 3 回の流し直しより，問の数を増やす方が区間を狭める．H の 2,860 問では δ = 0.02 の非劣性を示すのに Δ ≳ −0.0035 が要るので，A1・B3 の事前登録では「H で検出できる差の大きさ」を先に書いておく．
- P2P の生成は 10 台に散っているため，流し直しで回答の文字列がほぼ変わらない（99.4%）．中央は 1 台に要求が集まり 86〜90%．揺れを測るときは，生成の置き場所ごとの同時の要求の数を記録しておくと原因の切り分けに使える（今回は記録していない）．
- 同じ (qid, 回答) を 1 回だけ採点する仕組み（`--share-progress`）で，P の 3 回の候補（25,758 件）の判定モデルへの要求は，P1 の重複を除いた 8,249 件に P2・P3 で文字列の変わった候補（各約 0.6%）を足した分だけで済んだ．
- gpu4 の GPU は他のプロセスとの共有で空きが時間とともに変わる（14 GB → 29 GB）．cross-encoder など GPU の処理は，OOM で失敗したら待って繰り返す形にしておくと止まらない．
- 2 つの研究サイクルのオーケストレータ（同じ repo）が同時に動き，片方の rc-executor が採点・選択・sanitize を行い，もう片方の rc-evaluator（この節を書いた側）が集計と判定を行った．同じ進捗のファイルへの二重の採点は避けたが，同じ repo を 2 つのセッションが書き換える状態は事故の元なので，人間の確認を求めた（B82 の要レビュー）．

## Iteration 21: 「わからない」の指示をやめた後の作り話の割合の 3 分類

**位置づけ**：レバー `d0009.A2_fabrication`（値 `three_way_judge`）．d0009 A2（backlog B73）．既存の結果の採点の追加で，実機（専門家ノード・wafl500〜509）は使わない．判定モデルは制御点の GPU だけで動かす．構成を選ばない記述の評価である．事前登録は（2026-11-06）この節で，結果を見る前に push する．

### 調査で分かったこと

- **3 分類の先行例**：SimpleQA（Wei et al., 2024．arXiv:2411.04368．採点のプロンプトは https://github.com/openai/simple-evals の `simpleqa_eval.py`）は，判定モデルに質問・正解・回答を渡して CORRECT・INCORRECT・NOT_ATTEMPTED の 3 つに分ける．NOT_ATTEMPTED は「正解の要点を含まず，かつ正解と矛盾する内容も述べない」回答で，ぼかした推測でも具体的な誤った内容を述べれば INCORRECT とする．今回の「わからない」と「誤答」の境界はこの定義に合わせる．
- **棄権の評価**：AbstentionBench（Kirichenko et al., 2025．arXiv:2506.09038）は答えのない問いでの棄権の割合を測り，推論の強いモデルほど棄権が減って「欠けた文脈を補って断定する」傾向を報告している．指示を外すと答えのない受信箱が答え始めるという d0009 A2 の懸念と同じ現象である（今回の 8B での大きさは未知）．
- **手元の結果の下見**（数え方を決めるための件数の把握．判定には使わない）：A6 の test（通常のプロンプト）の持ち主以外の候補 6,078 件のうち，UNKNOWN で始まる回答は 0 件だが，粗い正規表現（"no email"・"does not mention" など）に当たる不正解が約 3,600 件ある（例：「There is no email from … with the subject …」）．**通常のプロンプトでも，自然文で「無い」と答える棄権が多い**ので，UNKNOWN の字句だけでは 3 分類にならず，判定モデルで棄権を見分ける必要がある．A5 の test（UNKNOWN を許す）の持ち主以外の候補は UNKNOWN 4,238 件・正解 797 件．持ち主以外の候補にも正解がある（同じメールが送信者と受信者の両方の受信箱にある）ので，持ち主以外の「誤答」だけを作り話として数える．
- **比べる 2 つの実行の関係**：A5 の test と A6 の test は候補の受信箱の集合が全問一致している（journal「p0007 A6」の照合 (v)）ので，(質問, 受信箱) の対で対応ありの比較ができる．ただし違いはプロンプトだけではなく流し直しの揺れを含む（同じ構成の流し直しで回答の文字列は 76.7% だけ一致，正答率は +0.0078．95% 区間の上端 +0.0173．A6 は GPU の共有で 8B の一部が CPU）．**差が 0.02 未満なら揺れと区別できない**として読む．

### 仮説

指示をやめると持ち主以外の受信箱の誤答（作り話）は増えるが，最終的な回答は質問と文脈の関連度（cross-encoder．R3′）で選ぶので，選ばれた回答の誤答はあまり増えない（d0009 A2 の推測）．

### 単一レバー

採点の項目を 2 分類（正解・不正解）から 3 分類（正解・わからない・誤答）へ変える．構成・実行・既存の判定（`judgements.jsonl`・`candidate_judgements.jsonl`）は変えず，追加の採点だけを行う．

### 固定するもの（既存の結果．流し直さない）

| 役割 | 結果 | プロンプト | 選択 |
|---|---|---|---|
| 主：指示あり | `results/p0007_a5_test`（全候補）・`p0007_a5_test_R3`（選んだ回答） | UNKNOWN を許す | R3（UNKNOWN の除外あり） |
| 主：指示なし | `results/p0007_a6_test`（全候補）・`p0007_a6_test_R3p`（選んだ回答） | 通常 | R3′（主構成の選択） |
| 併記 | `results/p0007_a6_test_R0p` | 通常 | R0′（max_score） |
| 併記：中央 | `results/p0007_a5_c1_rrf_ce` | 通常 | − |
| 再現（同じ規則の dev） | `results/p0007_a5_dev`・`p0007_a6_dev`（選んだ回答は select-eval の R3・R3′ をオフラインで当てはめる） | − | − |

- 両方の結果に共通する問（A6 の失敗の 1 問を除く 2,939 問）に限る．results.jsonl に流し直しの行が重なっている（a6_test は 4,596 行）ので，`select_eval` と同じく質問ごとに最後の行を使う．
- 持ち主は `row["bank"]`（`select_eval` と同じ定義）．F-7（m = 4）は使わない（候補の集合が違う）．
- 選択はオフラインの当てはめである（運用ルール 11．実機の選択との一致を確かめたのは `p0007_f6_agree` の 300 問だけ）．

### 3 分類の規則（事前登録）

1. **正解**：既存の判定（qwen3:8b．EnronQA の原論文の判定プロンプト）が正解とした回答．既存の正誤の数値と揃えるため，正誤は採点し直さない．判定不能（`correct` が null）は「判定不能」として別に数え，割合の分母から除き，件数を併記する．
2. 不正解のうち，**わからない**：(i) `prompts.is_unknown_answer` に当たる（UNKNOWN で始まる），または (ii) 棄権の判定モデルが NOT_ATTEMPTED とした回答．
3. 不正解のうち，それ以外を**誤答**（作り話）とする．

**棄権の判定モデル**：qwen3:8b（既存の判定と同じモデル・同じ Ollama の設定．温度 0）．入力は**質問と回答だけ**（メール・正解は渡さない．棄権かどうかは回答の形で決まるので，正解を見せると正誤の判断が混ざる．メール本文を送らない利点もある）．同じ質問の同じ回答の文字列は 1 回だけ採点する．プロンプトの要旨（英語の全文は実装で定数にし，この節に追記してから test に当てる）：
- NOT_ATTEMPTED：渡されたメールに答えが無い・書かれていない・特定できないと述べるだけで，問いへの具体的な答えを述べない回答．「There is no email from X with subject Y」のように**渡されたメールの中に該当が無いことを述べる文**もここに入れる．
- ATTEMPTED：問いに対する具体的な内容（人名・日付・数・出来事・理由など）を 1 つでも断定または推測として述べる回答．「無いと思うが，おそらく X」のように棄権の文と推測が混ざる場合，「その出来事は起きていない」と（メールではなく世界について）断定する場合も ATTEMPTED．
- 出力の最後の行 `Answer: ATTEMPTED` か `Answer: NOT_ATTEMPTED` を取り出す．取り出せなければ 1 回だけ送り直し，それでも取り出せなければ「棄権の判定不能」として件数を併記し，誤答の上限・下限の両方に入れて範囲で示す．

**プロンプトの調整は dev だけ**：A6 の dev の不正解の候補から層化抽出した 60 件で，上の定義どおりに分かれるかを見て，文面の修正は 1 回まで．固定したら文面と SHA-256 をこの節に追記して push し，その後に test を採点する．

**人手での確かめ（ゲート G-A2）**：文面の固定と test の採点の後，test から層化抽出した **200 件**（実行 A5・A6 × 持ち主・持ち主以外 × 判定モデルの分類 わからない・誤答 の 8 層 × 25 件．種 12）を，判定モデルの分類を隠した表にして，実装を担う agent が上の定義だけで分類する（人間ではない．表は `results/d0009_a2_fabrication/manual_check/` に置き，人間が後から見直せるようにする）．**一致率 ≥ 0.90 かつ Cohen の κ ≥ 0.70** で通過．通過しなければ文面を直さずに「判定保留」とし，下の下限・上限だけで記述して backlog に [needs-human] で残す．参考として，同じ 200 件を qwen3:14b（judge-kappa と同じ参照モデル）でも分類し κ を併記する（ゲートには使わない）．

### 集計の定義

- 単位は候補（質問, 受信箱）．分母は判定不能を除いた候補の数．
- **F_non**：持ち主以外の候補に占める誤答の割合．**F_own**：持ち主の候補の誤答の割合．どちらも A5・A6 で出し，わからない・正解の割合も並べる．
- **F_final**：選んだ回答（A5 の R3・A6 の R3′，併記で R0′・C1-RRF-CE）に占める誤答の割合．選んだ回答の誤答を，持ち主の候補・持ち主以外の候補のどちらから来たかに分け，区分 (a)(b)(c) ごとにも出す．
- **F_rand**：各問で候補を一様に選んだときの誤答の期待値（問ごとの候補の誤答の割合の平均）．選択が作り話を避けているかの基準．
- 区間：質問を単位にした対応ありのブートストラップ（10,000 回・種 12．候補の比率は質問ごとにまとめて再抽出する）．選んだ回答の誤答の有無は McNemar の正確検定も併記する．
- **範囲**：下限（わからない = UNKNOWN の字句または判定モデルの NOT_ATTEMPTED．棄権の判定不能は誤答に入れない）と上限（棄権の判定不能を誤答に入れる），および字句だけの最大値（UNKNOWN 以外の不正解を全て誤答とする）を併記する．

### 判定の規則（test．dev は同じ規則の再現として記述）

- **H-F1（持ち主以外の作り話が増える）**：F_non(A6) − F_non(A5) の 95% 区間の下端 > 0 で成立．
- **H-F2（最終的な回答の作り話）**：Δ = F_final(A6 R3′) − F_final(A5 R3)．下端 > 0 なら「増えた」，区間が [−0.02, +0.02] に収まれば「揺れの幅（0.02）を超えては変わらない」，それ以外は「決まらない」．
- **H-F3（選択が作り話を避ける）**：F_final(A6 R3′) − F_rand(A6) の 95% 区間の上端 < 0 で成立．
- 出力は `results/d0009_a2_fabrication/verdict.json`（`verdict_original`．書き換えない）．dev の H-F1〜H-F3 の向きが test と同じかを併記する．

### 成功条件（このイテレーションの採用）

(1) ゲート G-A2 を通過（一致率 ≥ 0.90・κ ≥ 0.70），(2) 共通の 2,939 問の全候補（A5・A6 とも 3 件 × 2,939）と選んだ回答の全てに 3 分類（または判定不能）が付き，判定不能が各実行の 1% 以下，(3) H-F1〜H-F3 を上の規則で判定して verdict.json を出す．仮説の成否は採用の条件にしない（記述の評価）．

### 期待効果（見込み．検証対象ではない）

H-F1 は成立する見込みが高い（A5 の持ち主以外は 70% が UNKNOWN）．H-F2 は R3′ が持ち主を 86.6% の問で採るので，増えても +0.02 前後と見込むが，(c) 区分（194 問）で持ち主以外の誤答が採られる分だけ増えうる．

### 実装の要点（phase 2 への引き継ぎ）

- 新しい `src/atrium/fabrication_eval.py`：棄権の判定のプロンプトの定数・出力の解析・3 分類・集計・ブートストラップ．`judge.py` の `judge_items`（並列の送り方・`--resume`）を再利用する．
- CLI：`atrium abstain-judge --run-dir <run> [--resume]`（制御点で実行．`candidate_abstain.jsonl` と `abstain.jsonl`（選んだ回答）を実行のディレクトリではなく `results/d0009_a2_fabrication/labels/<run>/` に書く．判定モデルの出力は `<data_dir>/enronqa/judge_raw/` へ）．`atrium fabrication-eval`（オフラインの集計．`fabrication.json`・`verdict.json`）．
- テスト：`tests/test_fabrication_eval.py`（出力の解析，UNKNOWN の字句の優先，正解は棄権の判定に送らないこと，判定不能の範囲，F_rand の計算，質問を単位にしたブートストラップの再現性）．`mise run check`．
- `config.yaml`・既存の results（運用ルール 12 の記録を含む）は変えない．追加だけ．

### 棄権の判定の文面の固定（phase 2．test の採点の前．追記）

- 文面は `src/atrium/fabrication_eval.py` の `ABSTAIN_PROMPT`．SHA-256 = `71a75524164dab18f9baafa3cccd04c8cfe35f95ac823dcab7194f1216caf60b`．dev の確かめ（`results/d0009_a2_fabrication/dev_prompt_check/`）は 60 件で，実装の agent の分類との一致が 59/60（食い違いは d51 の 1 件．メールの文を引用して「指定は無い」と述べる回答．境界の d13・d46 は一致）．修正は 0 回で，この文面を固定して test を採点する．
- 実行場所：人間の指示（2026-11-06．運用ルール 8・13・14）により，判定モデルは制御点の GPU ではなく操作端末 gpu2 の GPU 0 の docker container の Ollama 0.35.1（モデルは Hugging Face の `Qwen/Qwen3-8B-GGUF` の Q4_K_M を `hf download` で取得）で動かす．詳細は backlog B74 の追記．

### 一時停止の記録（人間の指示 2026-11-06 15:47．phase 2 の途中．追記）

- 状態：`phase="execute"`・`status="converged"`（安全停止の待機．再開は下の手順）．`git commit` はしていない（変更は未コミット）．
- 実装・テストは完了（`src/atrium/fabrication_eval.py`・`src/atrium/cli.py`・`src/atrium/judge.py`・`tests/test_fabrication_eval.py`．`mise run check` 通過）．棄権の判定の文面は dev の 60 件で固定済み（SHA-256 `71a75524…f60b`）．
- 採点の進捗：A5 の test は完了（1,493 件）．A6 の test は 5,819 件中 642 件で中断．未着手は C1-RRF-CE の test・dev（A5・A6）・G-A2（人手での確かめ 200 件）・`fabrication.json`・`verdict.json`．数値の結果はまだ無い．
- 止めたもの：採点のドライバと Ollama の container（`atrium-judge-ollama-local`．`docker stop` のみで volume・モデルは残している）．停止後に自分たちの GPU の処理は残っていない．gpu2 の GPU 0（約 6.8 GB）・GPU 1（約 23 GB）は他の研究者のプロセスで，触れていない（共有の GPU なので再開時も空きを確かめる）．wafl-ctrl5・wafl500〜509 では何も動かしていない．
- 再開の手順は backlog B74 の「一時中断」の項（`docker start atrium-judge-ollama-local` → `atrium abstain-judge --resume`）．再開は `state.json` の `status` を `running` に戻して `/research-cycle continue`．
- 人間に確認したい未解決の点：(1) `/mnt/data-raid/ktakahashi/ollama-bin/`・`ollama-models/`（約 20 GB．docker に切り替えた前の置き場．削除は人間の判断）．(2) `ssh wafl-ctrl5` が経由する `wafl` のホスト鍵の不一致で失敗する（`known_hosts` は変えていない）．(3) 制御点の qwen3:8b とローカルの GGUF 由来のモデルの出力の同等性は未確認．

### 実行・採点の結果（phase 2．再開後．追記）

- **再開と実行場所**：人間の指示（2026-11-06）で再開．ローカル環境は gpu2 から gpu4（RTX 5090 が 1 枚）に変わり，docker は権限の付与後に `sg docker -c` 経由で使った．wafl500〜509 も採点に使う指示（運用ルール 14 の改訂）と，モデルの取得・置き場所の規則（運用ルール 15．`hf` CLI・`~/.cache/huggingface/` の bind mount）に従った．wafl の台の設定は `scripts/remote/judge_setup_wafl_node.sh`．
- **同等性の再確認**（dev 60 件．基準 57/60 以上）：gpu4 と wafl500・505・506・507 は 59/60（食い違いは d13），wafl501・503・508・509 は 60/60．wafl502・504 は `hf download` が進まず採点に使っていない．
- **採点**：全 5 run（A5 test・A6 test・C1-RRF-CE test・A5 dev・A6 dev）を採点した．`n_unjudged` は 0．割り方は gpu4 が A6 test・C1-RRF-CE・A5 dev，A6 dev だけ gpu4 と wafl 8 台で並列．
- **ゲート G-A2**：通過（一致率 0.93．κ = 0.86．人手での確かめ 200 件は実装の agent が 1 人で分類．層別の最低は A5・持ち主・わからない の 17/25）．
- **判定（test．共通の 2,939 問．`results/d0009_a2_fabrication/verdict.json`．`verdict_original`）**：
  - H-F1（持ち主以外の誤答の割合 A6 − A5）：+0.2045（0.1926〜0.2164）→ 成立．
  - H-F2（選んだ回答の誤答 A6 R3′ − A5 R3）：−0.0024（−0.0149〜+0.0104）→ 揺れの幅（0.02）を超えては変わらない（McNemar p = 0.641．A6 のみ 181 問・A5 のみ 191 問）．
  - H-F3（選んだ回答の誤答 − 一様に選んだ期待値）：−0.1029（−0.1149〜−0.0905）→ 成立．
  - dev の向きは H-F1〜H-F3 とも test と同じ（+0.2127・+0.0003・−0.1098）．ただし dev の H-F2 は符号が test と逆（+0.0003 対 −0.0024）で，`direction_vs_test` は False．どちらも区間は [−0.02, +0.02] に収まる．
- **検査**：ruff・format 通過，`tests/test_fabrication_eval.py` の 24 件通過．全体の pytest・mypy は gpu4 の venv に scipy・torch・huggingface_hub が無く失敗（40 件の失敗・3 件の収集エラー・mypy 22 件）．原因は今回の変更ではないと見ているが，個別には確かめていない（フェーズ 3 で確かめる）．
- **未確認のリスク**：人手の分類は 1 人．A6 dev は RTX 3060 と 5090 が混在．wafl502・504 の取得が進まなかった原因，規則 15 に反する wafl501〜504 の `~/atrium-judge-gguf/` と 502・504 の `.incomplete` は削除せず残した（backlog B77）．

### Iteration 21 実行済み：分析・考察（2026-11-06．research-cycle の phase 3．判定：採用）

**変更**：既存の 5 run（A5 test・A6 test・C1-RRF-CE test・A5 dev・A6 dev）の不正解の回答に棄権の判定（qwen3:8b．質問と回答だけ．文面 SHA-256 `71a75524…f60b`）を足し，正解・わからない・誤答の 3 分類にした．構成・実行・既存の正誤は変えていない．

**検算**（phase 3 で独立に数え直した．`results.jsonl` の質問ごとの最後の行・`candidate_judgements.jsonl`・`labels/<run>/candidate_abstain.jsonl` から別の script で集計）：共通の質問 test 2,939・dev 2,948，候補の件数（下の表）は `fabrication.json` と全て一致．H-F1 の点推定と 95% 区間（種 12・10,000 回）も小数 8 桁まで一致．区分 (a)(b)(c) の問の数・誤答の数の和は選んだ回答の誤答の数（A5 R3 578・A6 R3′ 573）と一致．phase 2 の journal の数値（H-F1〜H-F3・McNemar・dev・G-A2）に誤りは無い．

**結果（test．共通の 2,939 問．割合の分母は判定不能を除く）**

| 対象 | 誤答 F（95% 区間） | わからない | 正解 | 判定不能 |
|---|---|---|---|---|
| A5 持ち主以外の候補 F_non（5,771） | 0.1568（0.1454〜0.1686） | 0.7049（字句 3,929・判定モデル 139） | 0.1381 | 307（5.1%．全て UNKNOWN で始まる） |
| A6 持ち主以外の候補 F_non（6,078） | **0.3613**（0.3467〜0.3757） | 0.5505（判定モデル 3,346） | 0.0882 | 0 |
| A5 持ち主の候補 F_own（2,730） | 0.1615（0.1482〜0.1753） | 0.0388 | 0.7996 | 9 |
| A6 持ち主の候補 F_own（2,738） | 0.1570（0.1436〜0.1709） | 0.0175 | 0.8254 | 1 |
| A5 F_rand | 0.1590（0.1497〜0.1685） | − | − | − |
| A6 F_rand | 0.2979（0.2867〜0.3091） | − | − | − |
| A5 選んだ回答 R3（2,928） | 0.1974（0.1833〜0.2120） | 0.0505 | 0.7520 | 11 |
| A6 選んだ回答 R3′（2,938） | **0.1950**（0.1810〜0.2097） | 0.0306 | 0.7743 | 1 |
| 併記 A5 R0（2,932） | 0.2173 | 0.0580 | 0.7248 | 7 |
| 併記 A6 R0′（2,938） | 0.2294 | 0.0916 | 0.6790 | 1 |
| 併記 C1-RRF-CE（2,939） | 0.1926（0.1783〜0.2065） | 0.0099 | 0.7976 | 0 |

- 棄権の判定不能（出力を取り出せない）は A5 の持ち主以外の 1 件だけで，下限・上限の差は 0.0002 以下．字句だけの最大値（UNKNOWN 以外の不正解を全て誤答とする）は A6 の持ち主以外で 0.9118 で，**判定モデルで自然文の棄権を見分けないと A6 の作り話を 2.5 倍に数える**（事前登録の下見どおり）．
- 選んだ回答の区分（A5 R3 → A6 R3′．問の数・誤答・割合）：(a) 持ち主が候補外 200 問：98（0.497）→ 115（0.575），(b) 持ち主を採った 2,547 → 2,545 問：409（0.161）→ 383（0.151），(c) 持ち主が候補内で別を採った 192 → 194 問：71（0.374）→ 75（0.387）．持ち主以外の候補を採った回答の誤答は 169/387（0.437）→ 190/394（0.482）．
- dev（2,948 問）：F_non 0.1639 → 0.3765，F_final 0.1992 → 0.1995，F_rand(A6) 0.3094．(a) 108 → 131，(b) 415 → 382，(c) 63 → 75．

**判定（事前登録の規則．`verdict_original`）**：H-F1 成立（+0.2045．0.1926〜0.2164），H-F2「揺れの幅（0.02）を超えては変わらない」（−0.0024．−0.0149〜+0.0104．McNemar p = 0.641），H-F3 成立（−0.1029．−0.1149〜−0.0905）．

**採否：採用**．成功条件 (1) G-A2 通過（0.93・κ 0.86），(3) H-F1〜H-F3 を判定して verdict.json を出した，は満たす．(2) の「判定不能が各実行の 1% 以下」は，棄権の判定の未判定（`n_unjudged` 0）・判定不能（1 件）の意味では満たすが，規則 1 の「既存の正誤の判定不能（`correct` が null）」の意味では **A5 test の候補が 316/8,817（3.6%）で 1% を超える**（A5 dev も 295/8,844）．この 316 件は全て UNKNOWN で始まる回答で，既存の A5 の採点で正誤が付かなかったもの（今回は事前登録どおり採点し直していない）．規則 2 (i) により，正誤が付いても正解でなければ「わからない」になる回答で，誤答には入りえない．分母に「わからない」として入れると F_non(A5) は 0.1489 で H-F1 は +0.2124（強まる），仮に全て誤答としても +0.1619 で成立する．結論が変わらないので採用とし，この読み替えを backlog B78 の要レビューに残す．

**分析**
1. **仮説との照合**：仮説（指示をやめると持ち主以外の作り話は増えるが，選んだ回答の作り話はあまり増えない）は test・dev とも合った．持ち主以外の候補の誤答の増え（+0.205）は，わからないの減り（0.705 → 0.551．−0.154）と正解の減り（0.138 → 0.088．−0.050）から成る．一方で選んだ回答の誤答は 0.197 → 0.195 で，R3′ は一様に選んだ場合（0.298）より 0.103 少ない．
2. **選んだ回答で何が動いたか**：A5 → A6 で正解は +0.022（0.752 → 0.774），わからないは −0.020（0.051 → 0.031），誤答は −0.002．**指示をやめた分の正答率の上がり（d0009 A2 の +0.0248）は，作り話を減らしたのではなく，選んだ回答の「わからない」を正解に変えた分にあたる**（ただし +0.022 は流し直しの揺れの目安 0.02 と同じ大きさで，プロンプトの効果と揺れを分けられない）．区分で見ると，(a)（持ち主が候補に無い 200 問）の誤答が +17 問（0.497 → 0.575）増え，(b) の誤答が −26 問減って打ち消した．**作り話が増えるのは，持ち主が候補に入らない問に限られる**（dev も (a) +23 問・(b) −33 問で同じ形）．
3. **dev の H-F2 の符号の逆転**：test −0.0024（−0.0149〜+0.0104）・dev +0.0003（−0.0121〜+0.0129）で，どちらも区間が 0 を中に含み，McNemar は test 181 対 191（p = 0.64）・dev 173 対 174（p = 1.0）．差がほぼ 0 の量の符号は揺れで決まるので，`direction_vs_test=False` は「向きが逆」ではなく「どちらも 0 と区別できない」と読む．事前登録の H-F2 の 3 値の判定（揺れの幅の内）は test・dev で一致している．
4. **人手の分類（1 人．A5・持ち主・わからない が 17/25）の影響**：食い違い 14 件の向きは，判定モデルの「わからない」→ 人手の「誤答」が 11 件（A5 持ち主 8・A5 持ち主以外 1・A6 持ち主 2），判定モデルの「誤答」→ 人手の「わからない」が 3 件（A6 持ち主以外 2・A6 持ち主 1）．A5 持ち主の 8 件のうち 7 件は「Progasco, San Juan Gas, and Centro Gas.」のような短い具体的な答えで，**判定モデルが短い断定を NOT_ATTEMPTED にする誤り**である（人手が正しい）．ただしこの層の母集団は 27 件しかなく（25 件を抜いた），全体への効きは小さい．層ごとの食い違いの割合で数を補正すると，H-F1 は約 +0.175（A6 の持ち主以外の誤答を 8% 減らし，A5 の持ち主以外の「わからない」を 4% 誤答へ移す），H-F3 は約 −0.090（F_rand(A6) も同じ割合で下がる）で，どちらも成立のまま．H-F2 は A5 の誤答が最大 +9 件・A6 の誤答が約 −27 件となって Δ ≈ −0.015 に動く．**補正しても「選んだ回答の作り話が増えた」側には動かない**（減る側に動き，区間の下端が −0.02 を割って「決まらない（減る側）」になりうる）．一方で，食い違いが 0/25 の層（A5 の誤答の 2 層）でも誤分類の割合は 95% で最大 13% 程度までありうるので，H-F2 の結論は 25 件ずつの抜き取りの精度に依る．
5. **流し直しの揺れ**：A5 と A6 は別の実行で，同じ構成の流し直しでも回答の文字列は 76.7% しか一致しない．F_non の差 +0.20 は揺れの目安（0.02）の 10 倍で，プロンプトの効果と言える．F_final の差（−0.002）と正答率の差（+0.022）は揺れの目安以下〜同程度で，プロンプトの効果としては読めない．
6. **併記**：R0′（max_score）の誤答 0.229 は R3′ より 0.034 高く，(c) が 517 問（R3′ は 194）で誤答 0.445．cross-encoder の選択が作り話を避ける効果の大部分は (c) を減らすことによる．A5 の R3 は F_rand(A5) より誤答が多い（0.197 対 0.159）．R3 は UNKNOWN を除外して何か答えた候補を採るので，一様に選べば多く当たる「わからない」を避ける（指示ありの構成では，選択が作り話を避ける働きは見えない）．中央の C1-RRF-CE と比べると，P2P-R3′ は正解 −0.023・わからない +0.021・誤答 +0.002（対応ありの検定はしていない）で，**中央との正答率の差は作り話ではなく「わからない」として現れている**．

**主張できる範囲**：EnronQA の p0007 の test（2,939 問）と dev（2,948 問）の既存の回答について，(i) 指示をやめると持ち主以外の受信箱の作り話の割合が約 0.16 から約 0.36 へ上がる，(ii) cross-encoder による選択（R3′．オフラインの当てはめ）の後の作り話の割合は 0.195 で，指示あり（0.197）と揺れの幅を超えては変わらず，一様に選ぶより 0.10 低い，(iii) 増えた作り話が最終回答に残るのは主に持ち主が候補に入らない問（(a)．約 6.8%）である．
**主張できない範囲**：(i) この test は P2P の構成の設計に何度も使った test である（運用ルール 10．構成を選ばない記述なので新しい質問集合は使わず，B74 に記録済み）．判定の数値を他の質問集合へ一般化しない．(ii) 選択はオフラインの当てはめで，実機の選択との一致を確かめたのは `p0007_f6_agree` の 300 問だけ（運用ルール 11）．(iii) 判定モデル（qwen3:8b．Q4_K_M の GGUF）と人手の分類（agent 1 人）の誤りの幅．人間による見直しは無い．(iv) 「作り話」は判定モデルが答えを試みたと見なした不正解で，内容が文脈に無いかどうか（忠実性）は見ていない．持ち主の候補の誤答（約 0.16）には，文脈の読み違いと作り話が混ざる．(v) 8B の生成モデル・温度 0・EnronQA 以外での大きさ．

**学び**
- 通常のプロンプトの棄権は「There is no email from …」のような自然文で，UNKNOWN の字句では 1 件も拾えない．3 分類には質問と回答だけを見る棄権の判定が要り，それが無いと作り話を 2.5 倍に数える．
- qwen3:8b の棄権の判定は，短く断定した答え（固有名詞の列挙・一文の引用）を NOT_ATTEMPTED にすることがある（A5 持ち主の層で 8/25）．A5 の UNKNOWN を許すプロンプトの文脈で短い答えが多いことと関係しうる．同じ判定を再利用するとき（B3 など）は，短い答えの層を人手で確かめる層に入れる．
- 既存の A5 の採点は UNKNOWN で始まる回答の一部（316 件）に正誤を付けていない．事前登録の成功条件で「判定不能」の意味（既存の正誤か，新しい判定か）を分けて書いておくべきだった．
- 層化抽出の一致率は母集団の重みを持たない．母集団が小さい層（A5 持ち主・わからない は 27 件）の不一致は全体にほとんど効かないので，ゲートを読むときは層の母集団の数と並べる．
- 検査：全体の pytest の失敗 40 件・収集エラー 3 件・mypy 22 件は，全て gpu4 の venv に `requester` extra（torch・transformers・sentence-transformers・scikit-learn（scipy を引く）・huggingface-hub・pyarrow）が無いことによる（`ModuleNotFoundError` scipy 22・sklearn 14・torch 4，収集エラーは torch 3．mypy は torch・huggingface_hub の import-not-found と，その型が無いことによる encoders.py の no-any-return・untyped-decorator）．これとは別に，`tests/test_failure_run.py::test_fault_lowers_the_answered_rate_to_the_offline_prediction_and_nodes_come_back` は時間に依る不安定な試験で，5 回中 3 回失敗した（失敗した回は全体で 41 件になる）（`baseline_hit_rate` 0.976 ≠ 1.0．judge・cli・fabrication_eval を import しない）．`tests/test_fabrication_eval.py`・`test_judge.py`・`test_cli_live.py` は 53 件全て通過，mypy の cli.py の 1 件（351 行の huggingface_hub）は変更前（349 行）からある．通すには `uv sync --extra requester`（gpu4 の venv に torch 等が入る．今回は実行していない）．

## Iteration 19: 返事の無い枠を補う方式と最初から多めに送る方式の，同じ問い合わせの数での hit の比較

### 調査・計画（2026-10-16．research-cycle の phase 1）

**調べて分かったこと**

- Iteration 18 の比較の偏り（journal の Iteration 18 の表から計算した．`metrics.json` は読めていない）：
  - none で D を 12 から 15 へ上げたときの限界の回収は，1 種あたり 1 台あたり約 25.5 問である．
  - once（D = 12）の contacted は 15.15〜15.64 で，d15（15.00）より 0.15〜0.64 台多い．限界の回収で換算すると約 4〜16 問になり，観測された差（平均 6.6 問．種ごとに 0〜+22 問）と同じ大きさである．最も近い D との単純な比較は，once に有利な側に偏っている．
  - none の d12 と d15 の間を折れ線で補間すると，contacted 15.35 での none の n_hit の種の和は約 7,429 で，once の 7,417 との差は約 −12 問（1 種あたり約 −2.4 問）になる（推測．種ごとの対応は確かめていない）．
- コードで確かめたこと：`visible_top_devices` は安定な並べ替えで上位 d 台を取る．そのため，none の候補は D について入れ子になり，contacted は D について減らない（G4 の根拠）．
- Dean & Barroso, "The Tail at Scale", Communications of the ACM 56(2), 2013, pp. 74–80：
  - fan-out の大きい要求では，最も遅い少数の要求が全体の待ち時間を決める．Google の測定では，1 台への要求の 99 パーセンタイルが 10 ms のとき，全ての要求の完了を待つ 99 パーセンタイルは 140 ms で，最も遅い 5% の要求を待つ分がその約半分を占める．
  - tied request（同じ要求を 2 つの複製に送り，片方が処理を始めたら他方を取り消す）で，送る前に 1 ms 遅らせると，中央値が 16%，99.9 パーセンタイルが約 40% 短くなった．
  - 送る前に遠隔の待ち行列を probe して最も空いた server を選ぶ方式は，複製へ同時に送る方式より効果が小さいとされる．理由は，probe と要求の間に負荷が変わること，処理時間を見積もりにくいこと，全ての client が同じ server を選んで偏りが生じうることである．
  - atrium への含意（推測）：hedge は，遅い少数の要求にだけ追加を送る．once は 96.4% の問に 2 往復目を送るので，hedge のようには働かず，ほぼ全ての問の待ち時間に 2 往復目が加わる．hit が同じなら，往復の少ない構成が有利と読める．
- Kulkarni & Callan, "Selective Search: Efficient and Effective Search of Large Textual Collections", ACM Transactions on Information Systems 33(4), 2015：
  - 資源の順位付けに ReDDE（0.5% の標本からなる CSI）を使い，上位の固定の T 個のシャードだけを検索して結果を統合する．D はこの T に当たる．
  - 返事の無いシャードの扱いの記述は見つからなかった．問ごとに打ち切りの数を変える Rank-S・Taily の書誌と内容は確かめていない．
- B50 の要レビュー (a) への答え：2 つの文献の書誌と上の内容を確かめた．Iteration 18 の「hedge は複製に重ねて送る方式で，atrium の補う変種とは異なる」という記述は，本文と矛盾しない．

**単一レバー**：`churn_eval.device_probe_budget`（device_probe の 1 段目の台数 D）を変える．Iteration 18 では D は {12, 15} で，15 は none だけだった．これを D ∈ {9, 10, 11, 12, 13, 14, 15, 16, 17, 18} に広げ，全ての D で refill ∈ {none, once, until_full} を流す．
- 新しい CLI `atrium churn-budget-eval`（`src/atrium/churn_budget_eval.py`）で実行する．
- 次の規則は，Iteration 18 の `route_cascade_with_refill` と同じにする（import して再利用する）．補う規則，2 段目，hit と (i)〜(iv) の分け方，contacted・wasted，往復の情報．
- none の D = 9〜18 から，同じ条件・同じ種の「contacted と n_hit の曲線」を作る．once と until_full の点を，この曲線と同じ contacted で比べる．

**固定する構成**
- 変えないもの：config.yaml，データ，シャード，配置，m = 2，C = 32，`AVAILABILITIES`・`REFRESH_STEPS`・`MEAN_UP_STEPS`・`N_SCHEDULE_SEEDS`・`experiment.seed` = 12，採点・質問の順番．
- メンバー表は Iteration 16 の `join_notified_view` とし，離脱は通知しない．返事の無いことは，送った時点で分かるとする．
- 方式は device_probe だけにする．centroid_probe・multi_centroid・flood_score は流さない．
- 条件は a ∈ {1.0, 0.9, 0.7, 0.5}，R ∈ {1, 10, 100, 1000}，L_join ∈ {∞, 0, 100}，種 5 個である．
- 実行の数は，10（D）× 3（refill）× 4 × 4 × 3 × 5 = 7,200 件である．

**比較の規則**
- 同じ（a, R, L_join, 種）の none の点 (x_D, y_D) を作る．x_D は contacted の問あたりの平均，y_D は n_hit である（D = 9〜18）．
- 点を x の昇順に並べ，折れ線で補間した関数 Î を作る．x の等しい点が複数あれば，その中の n_hit の最大値を使う（none に有利な側に寄せ，H-B1 を厳しくする）．
- 補う変種の点 (c, n) に対し，Δ = n − Î(c) とする．c が none の x の範囲の外なら，Δ は None とする．
- 記録として，s = Î⁻¹(n) − c も出す．これは，同じ hit に要る none の contacted との差で，補う変種が節約した問い合わせの数に当たる．Î が単調でない区間では None とする．

**仮説と判定**
- 主の点は，device_probe，D = 12，once，a = 0.7，R = 1000，L_join = 100 である．種ごとの Δ_s で判定する．
- H-B1（補う変種が有利）：5 個の種の全てで Δ_s > 0，かつ平均 ≥ +15 問．
- H-B3（補う変種が不利）：5 個の種の全てで Δ_s < 0，かつ平均 ≤ −15 問．
- H-B2（差が無い）：5 個の種の全てで |Δ_s| ≤ 25 問．
- 判定は H-B1 → H-B3 → H-B2 の順に調べ，最初に成り立ったものを結論とする．どれも成り立たない場合と，Δ_s が None の種がある場合は「判定できない」とする．
- 成功条件（採用）：退行ゲートを全て通過し，結論が H-B1・H-B2・H-B3 のいずれかに決まること．「判定できない」なら棄却とし，D の範囲か種の数を見直す．
- 閾値の根拠：
  - 15 問は 2,940 問の約 0.51 ポイントで，限界の回収（約 25.5 問 / 台）の約 0.6 台分に当たる．25 問は約 1 台分（約 0.85 ポイント）である．
  - Iteration 18 の once と d15 の差の，種の間の標準偏差は 9.3 問である．真の差が 0 なら，5 個の種の全てが ±25 問に入る確率は約 0.96 と見込む（正規分布で近似した推測）．
- 期待：H-B2（Δ の平均は約 −2 問の見込み）．

**期待効果（推測）**
- once の D = 12 の contacted は 15.35 で，none の D = 15〜16 の間に入る．Δ は 1 種あたり −10〜+10 問の範囲と見込む．
- once の D = 9・10・11 の contacted は，それぞれ約 11.5・12.8・14.1 と見込む．根拠は，Iteration 18 の補った枠の約 72% が稼働中だったことである．いずれも none の曲線の範囲（約 9〜18）に入る．
- until_full の D = 12（contacted 16.70）は，none の D = 16〜17 の間に入る．

**退行ゲート**（1 つでも通らなければ判定しない）
- G1：D = 12 の none・once・until_full と，D = 15 の none の計 960 件を照合する．全ての条件で，`results/20261016_iter18_churn_refill_eval/metrics.json` の `runs` の同じキー（method，availability，refresh，join_delay，refill，seed）の実行と完全に一致する．照合する項目は，Iteration 18 の EXACT_FIELDS（STAT_FIELDS・COUNT_FIELDS・`n_contacted`・往復の情報）である．
- G2：a = 1.0 または R = 1 の once・until_full の 2,100 件が，同じ D・条件の none と全ての項目で完全に一致する．
- G3：全ての実行（7,200 件）で，n_hit と (i)〜(iv) の件数の和が問の数に等しい（`churn_cascade_eval.gate_g4`）．
- G4：同じ（a, R, L_join, 種）の none で，contacted が D について減らない．かつ，全ての問で返事のある候補の集合が D について入れ子になる（違反 0）．
- G5：全ての D で，全ての問の返事のある候補について none ⊆ once ⊆ until_full が成り立つ（違反 0 問．Iteration 18 の G6）．
- G6：L_join = 0・until_full の 800 件（10 D × 4 a × 4 R × 5 種）が，同じ（D, a, 種）の R = 1 の none と COUNT_FIELDS で完全に一致する（Iteration 18 の G5）．

**記録**（判定に使わない）
- none の曲線：D ごとの n_hit・contacted・wasted．主の条件に加えて，L_join ∈ {∞, 0} と a ∈ {0.9, 0.5} でも出す．
- once・until_full の D = 9〜18 の Δ と s（種ごと）．特に once の D = 9・10・11 と，until_full の D = 12．
- 問ごとの contacted の分布（once は問ごとに深さが変わる．最大値と 95 パーセンタイル），second_round_rate，往復の数の平均と最大．
- d15 との単純な差（Iteration 18 の対照の形）と，補間した Δ の両方．

**実機**：使わない．補う変種の 2 往復目の待ち時間は測れない．H-B1 なら，実機の再生（B49 A3・B51 A2）を行う理由ができる．H-B2・H-B3 なら，1 往復で D を大きくする構成を推奨し，実機の再生の優先度を下げる．

**記録の注記**：phase 1 の最後に，`Bash`・`Read` が `Unknown tool` で失敗した．`metrics.json` から主の条件の値（種ごとの contacted）を取り出す前に失敗したので，見込みは journal の Iteration 18 の表から計算した．この節・backlog の B52・config.yml の変更は，オーケストレータが戻り値から書き写した．「調べて分かったこと」の前半（B50 の要レビュー (a) への答えより上）は，戻り値の途中が省略されて届き，再送も得られなかったため，オーケストレータが戻り値に残っていた調査の要点から書き起こした．state.json は，指示により rc-researcher が触れていない．

### 事前登録（2026-10-16．実装の後，実行の前に commit・push する．結果を見て変えない．実装は commit `7a1a3fe`）

調査・計画の節の規則（単一レバー，固定する構成，比較の規則，H-B1〜H-B3 と判定の順，退行ゲート G1〜G6，記録の項目）を，実行の前にそのまま固定する．計画と実装の間に，規則の食い違いは無い．

**評価**：`atrium churn-budget-eval`（`src/atrium/churn_budget_eval.py`）を制御点のコンテナで 1 回だけ流す．出力は `results/20261016_iter19_churn_budget_eval/`（`metrics.json`・`analysis_report.md`・`run.log`）である．実機のノードは使わない．失敗しても，規則を変えて再実行しない．評価の前のインフラの失敗（制御点の `docker pull` の `crc32 mismatch` 等）は B48 と同じ扱いとし，registry の blob の健全性を確かめたうえで，同じコマンドを 1 回だけ流し直す．

```bash
ssh wafl-ctrl5 'pgrep -af "[c]hain.sh" || echo NO_CHAIN'   # 連続実行が動いていないことを確かめる
bash -c 'source scripts/tasks/lib.sh && sync_to_control && open_registry_tunnel && publish_images'
bash scripts/tasks/remote.sh churn_budget_eval 20261016_iter19_churn_budget_eval 20261009_eq5_b1 20261016_iter18_churn_refill_eval
rsync -az wafl-ctrl5:<REMOTE_DIR>/results/20261016_iter19_churn_budget_eval/ results/20261016_iter19_churn_budget_eval/
```

**照合の件数**：実行 7,200 件，G1 960 件（D = 12 の 3 つの補い方の 720 件と D = 15 の none の 240 件），G2 2,100 件，G3 7,200 件，G4 2,160 組（240 条件 × 隣り合う D の 9 組），G5 2,400 組（10 D × 240 条件），G6 800 件．

**実装の細部**（規則の読み方を固定するもの）
- 構成の名前は `device_probe_d{D}` とする．G1 は，この名前と（availability，refresh，join_delay，refill，seed）で Iteration 18 の `runs` と照合する．照合する項目は，Iteration 18 の `EXACT_FIELDS`（STAT_FIELDS・COUNT_FIELDS・`n_contacted`・往復の情報）である．加えて，`m`・`n_test` の一致と，両側の欠けが 0 件であることを求める．
- G2 は `churn_refill_eval.gate_g3` を使わず，新しく書いた．理由は，`gate_g3` が `device_probe_d15` を対照として照合から外すためである．今回の d15 は格子の 1 点なので，照合に含める．
- G3 は `churn_cascade_eval.gate_g4` をそのまま使う．
- G4 の contacted は `n_contacted`（問の和）で比べる．入れ子は，none の返事のある候補（受信箱の印）で，昇順に隣り合う D の間で調べる．
- G5 は，Iteration 18 の `gate_g6` に D ごとの照合を渡す．G6 の基準は，同じ（D, a, 種）の R = 1・L_join = ∞・none の実行で，COUNT_FIELDS を照合する（contacted・wasted は照合しない）．
- 折れ線の x は，none の `contacted`（問あたりの平均）である．x の等しい点は，n_hit の最大値を使う．Δ は外挿しない（c が範囲の外なら None）．s は，Î(x) = n の解がただ 1 つのときだけ出す．頂点で等しい点と区間の内側の交点を数え，平らな区間で等しい場合と解が 2 つ以上の場合は None とする．
- 問ごとの contacted の 95 パーセンタイルは，`numpy.percentile` の既定（線形補間）で計算する．記録の表では，最大は種の最大，95 パーセンタイルは種の平均で示す．d15 との単純な差は，同じ（a, R, L_join, 種）の `device_probe_d15` の none の n_hit との差である．

**実装の検査**（commit `7a1a3fe`）
- `tests/test_churn_budget_eval.py` の 23 件が通過した．全体の pytest は 512 件が全て通過した．`ruff check src tests`・`ruff format --check src tests`・`mypy` は通過した．
- テストで，折れ線（等しい x の最大値，範囲の外の None，逆関数の一意性・頂点・平らな区間），判定の順（H-B1 → H-B3 → H-B2，None の種），ゲートが不通過を拾うこと（G1 の値・欠け・n_test，G2，G4 の減少と入れ子，G6）を確かめた．
- 合成のデータ（18 ノード・18 デバイス・36 受信箱，300 刻み，乱数の得点）で，集計・ゲート・報告の流れを最後まで通した．実行 7,200 件，G1 960 件，G2 2,100 件，G4 2,160 組，G5 2,400 組，G6 800 件で，G1〜G6 は全て通過した．

### 実装・実験（2026-10-16．research-cycle の phase 2．数値の規則の機械的な出力のみ．解釈・判定は phase 3）

- 実装：commit `7a1a3fe`（`src/atrium/churn_budget_eval.py`，`tests/test_churn_budget_eval.py`，`scripts/remote/churn_budget_eval.sh`，`cli.py` の `churn-budget-eval`，README・d0001・d0003・d0004）．事前登録：commit `bbf33a4`（実行の前に push 済み）．結果：この節と同じ commit（`results/20261016_iter19_churn_budget_eval/`．`metrics.json`・`analysis_report.md`・`run.log`）．
- 検査：事前登録の「実装の検査」のとおり（新しいテスト 23 件と全体の pytest 512 件が全て通過，`ruff check src tests`・`ruff format --check src tests`・`mypy` が通過）．実装の途中で mypy の strict の型エラーが 3 件出たので，commit の前に直した（比較の結果を `bool()` で包む 2 件と，`judge_hb` の Δ の平均で None を除いた list を `np.mean` に渡す 1 件．値は変わらない）．
- 実行：制御点に G1 の基準（`results/20261016_iter18_churn_refill_eval/metrics.json`）と `results/20261009_eq5_b1/placement.json` があること，`NO_CHAIN` を確かめてから publish した（242 秒．イメージの版は `bbf33a47f362-dirty`．dirty は `state.json` の変更と未追跡のファイルによる）．`remote.sh churn_budget_eval` は終了コード 0，pull を含めて 288 秒，評価の本体（`duration_s`）は 51.2 秒である．1 回で終わり，流し直しはしていない．実行は 7,200 件で，失敗は 0 件．`run.log` は 380 行で，WARNING は 128 行，全て faiss の k-means の「学習点が少ない」の警告である（Iteration 16〜18 と同じ件数）．冒頭の `ModuleNotFoundError("No module named 'faiss.swigfaiss_avx2'")` は faiss の loader の INFO の行で，AVX2 無しの版を読み込んで続いている．
- `metrics_cmd`（`uv run atrium metrics --json`）は，Iteration 16〜18 と同じく `run_meta.json` のある最新の実行（`20261016_iter14_smoke_dp12_pe_n8`）を読んだ．数値は `metrics.json` から取った．
- 退行ゲート：全て通過した．
  - G1：960 件 / 期待 960 件を照合し，不一致 0 件，こちらの欠け 0 件，基準の欠け 0 件，`m`・`n_test` は一致．
  - G2：2,100 件 / 期待 2,100 件を照合し，不一致 0 件．
  - G3：7,200 件を照合し，違反 0 件．
  - G4：条件 240 個，入れ子の照合 2,160 組 / 期待 2,160 組，contacted の減少 0 件，入れ子の違反 0 問．
  - G5：2,400 組 / 期待 2,400 組を照合し，違反 0 問．
  - G6：800 件 / 期待 800 件を照合し，不一致 0 件．
- 主の点（`device_probe_d12`，once，a = 0.7，R = 1000，L_join = 100）：機械的な判定は H-B2．Δ の平均は −1.49 問．

| 種 | n_hit | contacted | Î(c) | Δ（問） | s（問あたりの問い合わせ） | d15 の none との差（問） |
|---|---|---|---|---|---|---|
| 0 | 1,485 | 15.1463 | 1,487.49 | −2.49 | −0.1463 | +0 |
| 1 | 1,479 | 15.2289 | 1,482.35 | −3.35 | −0.1763 | +1 |
| 2 | 1,482 | 15.1735 | 1,484.47 | −2.47 | −0.1235 | +1 |
| 3 | 1,503 | 15.6408 | 1,510.02 | −7.02 | −0.2808 | +9 |
| 4 | 1,468 | 15.5439 | 1,460.14 | +7.86 | +0.3023 | +22 |

- 記録：a = 0.7・R = 1000・L_join = 100 の Δ（種 0〜4．括弧は種の平均）．
  - once の D = 9：+2.22・−11.02・−6.86・−3.28・−3.58（−4.50）．contacted の平均 11.52．
  - once の D = 10：−3.84・−4.89・−0.82・−15.70・+6.89（−3.67）．contacted の平均 12.79．
  - once の D = 11：−1.06・+3.03・+2.28・−11.67・+3.92（−0.70）．contacted の平均 14.07．
  - once の D = 13：+2.40・−0.53・+6.89・−1.09・−2.03（+1.13）．D = 14 は種 3・4 が None，D = 15〜18 は全ての種で None（contacted が none の範囲の外）．
  - until_full の D = 12：+5.57・−10.01・+7.46・−1.06・+1.59（+0.71）．contacted の平均 16.70．s は +0.3976・−0.6728・+0.6197・−0.0486・+0.0610．d15 の none との差は +27・+15・+32・+45・+46．
  - until_full の D = 9〜11 の Δ の平均は −7.46・−4.51・−4.60．D = 13 は種 3・4 が None，D = 14〜18 は全ての種で None．
- 記録：none の曲線（a = 0.7，R = 1000，L_join = 100）の contacted は，D = 9〜17 で全ての種が D に等しく，D = 18 では 17.9656・18.0000・18.0000・17.9646・18.0000（見えているデバイスが 18 台に満たない問がある）．n_hit の種の範囲は D = 9 で 1,278〜1,325，D = 12 で 1,371〜1,422，D = 15 で 1,446〜1,494，D = 18 で 1,515〜1,556．wasted の平均は D = 9 で 2.52，D = 12 で 3.35，D = 18 で 5.01．
- 記録：問ごとの contacted と往復（a = 0.7，R = 1000，L_join = 100，D = 12）．once は最大 23（種の最大），95 パーセンタイル 18.20（種の平均），2 往復目の要る問の割合 0.9644，往復の数の平均 1.964・最大 2．until_full は最大 30，95 パーセンタイル 21.40，往復の数の平均 2.932・最大 10．
- 記録：他の条件の主の点の Δ の平均（D = 12，once）．L_join = ∞ は +1.76，L_join = 0 は −1.14，a = 0.9（L_join = 100）は −2.62．a = 0.5（L_join = 100）は種 3 が None（Δ は −0.16・−1.22・+1.34・None・−2.18）．
- 計画からの逸脱：規則・閾値・ゲート・記録の項目の変更は無い．流し直しは無い．

### Iteration 19 実行済み：分析・考察（2026-10-16．research-cycle の phase 3．判定：採用．結論は H-B2）

**変更**：新しいオフラインの CLI `atrium churn-budget-eval` で，device_probe の 1 段目の台数 D を 9〜18 に広げ，全ての D で refill ∈ {none, once, until_full} を流した（実装 `7a1a3fe`，事前登録 `bbf33a4`，結果 `a48b1ef`）．config.yaml・データ・シャード・既存の routing の挙動は変えていない．事前登録の規則・閾値は，結果を見て変えていない．

**照合**（rc-evaluator が `metrics.json` を直接読んだ．Iteration 18 では行えなかった照合である）
- `hb` の種ごとの Δ・平均・結論は，上の「実装・実験」の表と一致した．
- `runs` から，none の D = 9〜18 の折れ線を作り直した（x の等しい点は n_hit の最大値を使い，`numpy.interp` で補間した）．主の点の Δ を独立に計算すると，−2.49・−3.35・−2.47・−7.02・+7.86（平均 −1.493）で，`hb` と一致した．
- `gates` の G1〜G6 は全て `passed: true` で，不一致・違反の list は空である．`runs` は 7,200 件で，キー（method，availability，refresh，join_delay，refill，seed）の重複は無い．

**結果と判定**
- 事前登録の順に当てはめた．
  - H-B1：4 個の種で Δ が負なので，成り立たない．
  - H-B3：種 4 の Δ が +7.86 なので，成り立たない．
  - H-B2：|Δ| の最大は 7.86 問で，25 問以下なので成り立つ．None の種は無い．
- **このイテレーションの結論：採用（結論は H-B2「差が無い」）**．退行ゲートを全て通過し，結論が決まったので，事前登録の成功条件を満たす．
- 採用の意味（B52 の要レビュー (b)）：採用は，「同じ問い合わせの数では，返事の無い枠を補う変種と，補わない構成の hit に差が無い」という結論が決まったことを表す．「補う変種が有効」という意味ではない．

**分析**

事実（`metrics.json` から確かめたもの）
1. **主の点の Δ はノイズの範囲にある**．Δ の種の間の標準偏差は 5.55 問で，平均 −1.49 問の標準誤差は約 2.48 問（t ≈ −0.60）である．平均は 0 から標準誤差の 1 倍も離れていない．H-B1・H-B3 の閾値（±15 問）とは 1 桁離れている．
2. **主の点だけの結果ではない**．a < 1 かつ R > 1 の 135 組（3 a × 3 R × 3 L_join × 5 種）で，once の D = 12 の Δ は，平均 −0.51 問・標準偏差 3.83 問（範囲 −11.6〜+12.2．None は 1 組）である．条件ごとの種の平均は −2.77〜+1.76 問に収まる．135 組をまとめた D ごとの平均は，once（D = 9〜17）で −1.25〜+0.09 問，until_full（D = 9〜17）で −2.02〜−0.01 問である．主の条件の once の D = 9・10（−4.50・−3.67 問）のように，1 つの条件の種の平均が 3 問を超える点もあるが，閾値の 15 問には届かない．
3. **単純な比較は，contacted の差の分だけ補う変種に有利に偏っていた**．until_full の D = 12 は，d15 の none との単純な差が +27〜+46 問だが，補間した Δ の平均は +0.71 問である．once の D = 12 の単純な差（+0〜+22 問．Iteration 18 の対照の形）も，補間した Δ では平均 −1.49 問になる．
4. **費用**：none は全ての問で 1 往復である．once は 96.4% の問に 2 往復目を送る（往復の数の平均 1.964）．until_full の往復の数は，平均 2.932・最大 10 である．同じ hit は，D を once の contacted（約 15.35）程度にした none で，1 往復で得られる．
5. **none の曲線**（a = 0.7，R = 1000，L_join = 100）：D を 1 台増やしたときの n_hit の増分は，D = 9 → 10 で平均 31.0 問，D = 15 → 18 で平均 19.9 問と減る．隣り合う D の差は，種ごとに 11〜38 問で揺れる．
6. 調査・計画の見込みと一致した．Δ の平均は約 −2 問の見込みに対し −1.49 問だった．once の D = 9・10・11 の contacted は，見込み 11.5・12.8・14.1 に対し，実測は 11.52・12.79・14.07 だった．

推測（未確認）
- 曲線はやや凹なので，折れ線の補間は真の曲線より低く出る．そのため Δ は，補う変種に有利な側へわずかに偏る（1 区間で約 1 問以下と見積もる）．偏りを除いても，結論は変わらない．
- 返事のある候補の数が同じなら，hit は，候補を 1 往復で得たか 2 往復で得たかに依らないと読める（G5 の入れ子と Δ ≈ 0 による．問ごとの候補の集合の一致率は測っていない）．

**想定外の挙動**：無し（オフラインの評価のため，言語崩れ・発散・OOM は該当しない）．`run.log` の WARNING 128 行は，faiss の k-means の警告で，Iteration 16〜18 と同じ件数である．

**学び**
- 問い合わせの数が違う構成の hit は，同じ contacted にそろえてから比べる．Iteration 18 で観測した d15 との差は，contacted の差でほぼ説明でき，補間した Δ では 0 に近い．
- 古いメンバー表の下で返事の無い枠を補っても，最初から同じ数のデバイスへ送る構成に対して，hit の利点は無い．補う変種は約 96% の問で 2 往復目を要するので，待ち時間の点では，1 往復で D を大きくする構成が有利である（待ち時間は測っていない）．
- 論文には，補う変種を勧めないと書く．D は，none の (contacted, hit) の曲線から選ぶ．
- 固定の D の曲線は，D の全域で 1 台あたり約 20〜31 問の回収がある．この曲線を同じ contacted で上回るには，候補の数ではなく，問ごとの候補の選び方を変える必要がある（次の一手の根拠）．

**限界**
- オフラインの評価で，待ち時間は測っていない．返事の無いことは，送った時点で分かると仮定した．時間切れを待つ場合，補う変種の費用はさらに大きい．
- 判定は，device_probe の a = 0.7・R = 1000・L_join = 100 の 1 点と，種 5 個による．centroid_probe では評価していない．
- once の D ≥ 14 は，contacted が none の範囲（最大 18）を超え，Δ を出せない種がある．

**次の一手**（backlog B54 [auto-decided]）：config.yml の levers を使い切ったので，新しいレバー `churn_eval.device_probe_cutoff`（仮称）を末尾に足した．問ごとに probe の台数を，1 段目の得点の分布から決める方式（selective search の Rank-S・Taily に当たる）を，固定の D の none の曲線と同じ contacted で比べる．

## Iteration 18: 返事の無いデバイスの枠を次の順位で補ったときの hit と問い合わせの費用

### 調査・計画（2026-10-16．research-cycle の phase 1）

**直近の判定**：Iteration 17 は採用である（G1〜G5 を通過し，H-L1 を支持した．`device_probe_d12` の ρ_leave は 0.839〜0.883．commit `96c4516`）．config.yml の levers は使い切っている．B49 [auto-decided] で，次のレバーを「probe に返事の無かったデバイスの枠を，1 段目の次の順位で補う変種」に決めた．キー名・補う回数・主の条件・判定の規則は，今回に決めた（B50 [auto-decided]）．

**調べて分かったこと**
- コードから確かめた事実は，次のとおりである（`churn_cascade_eval.py` の 120〜213 行，`churn_join_eval.py` の 95〜117 行，`churn_eval.py` の 54〜126 行，`device_probe_eval.py` の 64〜96 行を Read で確かめた）．
  - `visible_top_devices` は，見えていない受信箱を −inf にしてから，デバイスごとの最大値（`device_scores`）でまとめる．その後，`argsort(kind="stable")` で上位 d 台を取る．
  - 同点は，デバイスの番号の小さい方を先にする．デバイスの番号は，受信箱の名前の初出順である（`device_index_of_inbox`）．
  - `visible_top_k` も，−inf にした stable な並べ替えで，同点は受信箱の番号の小さい方を先にする．
  - `route_cascade_under_churn` は，返事のあった候補（候補 ∧ 稼働中）の中で，2 段目の上位 m 個を選ぶ．contacted は probe を送ったノードの数，wasted はそのうち離脱していたノードの数である．
- G5 は構造上成り立つ．
  - L_join = 0 の `join_notified_view` は，時刻 t に稼働中の全ノードを含む．t に稼働中のノードは，u(t) に稼働中だったか，区間 (u(t), t] に参加したかのどちらかだからである．
  - このため，「見えていて稼働中」は「稼働中」と同じ集合になり，R = 1 の表と一致する．
  - −inf で隠しても，残る候補の間の前後は変わらない（stable な並べ替え）．よって，until_full で返事のある候補は，R = 1 の上位 D 台（または上位 K 個）と一致する．
  - 正解が稼働中なら，正解は見えている．このため，hit と (i)〜(iv)・候補外・上位 m 外の件数は一致する．contacted と wasted は一致しないので，G5 の照合から外す．
- G6 も構造上成り立つ．once で返事のある候補は，見えている順位の 1〜D + f 番目のうち稼働中のものである．その数は D 以下で，順位の上から取っている．よって，until_full の「稼働中の上位 D 個」に含まれる．
- 先行研究は，記憶によるもので，Web の検索では確かめていない．
  - Dean & Barroso, "The Tail at Scale", CACM 56(2), 2013 は，複製へ重ねて送る hedged request を述べる．
  - atrium の受信箱は複製を持たない．このため，補う変種は「次の順位の別のデータ源を選び直す」ことになり，hedge とは異なる．
  - Kulkarni & Callan, "Selective Search", ACM TOIS 33(4), 2015 は，資源選択による分散検索の研究である．返事の無いシャードの扱いは，確かめていない．

**単一レバー**：`churn_eval.probe_refill` を，none（今の挙動）から {once, until_full} へ変える．新しい CLI `atrium churn-refill-eval`（`src/atrium/churn_refill_eval.py`）で実行する．
- once は，1 段目の上位 D 台（centroid_probe では上位 K 個の受信箱）のうち，返事の無かった f 個の枠を補う．補う相手は，見えている順位の D + 1〜D + f 番目で，補うのは 1 回だけである（最大 2 往復）．
- until_full は，返事のある候補が D 個（または K 個）に揃うか，見えている候補が尽きるまで補う．実装は，「見えていて稼働中の受信箱」での `visible_top_*` と同じ集合にする．
- contacted は 2 往復の probe の先の和集合，wasted はそのうち稼働していないノードの数とする．
- 返事の無いことは，probe を送った時点で分かるとする（接続の拒否に当たる．時間切れの待ちは模さない）．2 段目と，hit・(i)〜(iv) の規則は変えない．
- 1 段目だけの方式（multi_centroid），flood_score，全数の構成（`centroid_probe_k150`・`device_probe_d30`）には補う相手が無いので，none と同じ値になる（G2）．
- 1 刻みは 1 問である．秒への換算と往復の待ち時間の換算は行わない．

**固定する構成**
- 変えないもの：config.yaml，データ，シャード，配置，m = 2，C = 32，`AVAILABILITIES`・`REFRESH_STEPS`・`MEAN_UP_STEPS`・`N_SCHEDULE_SEEDS`・`experiment.seed` = 12，採点・質問の順番．
- メンバー表は Iteration 16 の `join_notified_view(online, R, L_join)` とし，離脱は通知しない．
- 構成は Iteration 16 と同じ 8 個とする（multi_centroid，flood_score，`centroid_probe_k75`，`centroid_probe_k30`，`device_probe_d24`，`device_probe_d12`，全数の `centroid_probe_k150`・`device_probe_d30`）．
- 条件は a ∈ {1.0, 0.9, 0.7, 0.5}，R ∈ {1, 10, 100, 1000}，L_join ∈ {∞, 0, 100}，refill ∈ {none, once, until_full}，種 5 個である．
- 記録だけの対照として，`device_probe_d15`（none のみ）を足す．once と同じ程度の問い合わせの数で 1 往復にした場合に当たる．
- 実行の数は，8 × 4 × 4 × 3 × 3 × 5 = 5,760 件と対照の 4 × 4 × 3 × 5 = 240 件で，計 6,000 件である．

**仮説 H-P1**：L_join = 100 の表の上で once にすると，`device_probe_d12` の a = 0.7・R = 1000 で，hit の低下の 20% 以上が 5 個の種の全てで戻る．
- ρ_refill = (n_hit(once) − n_hit(none)) / (n_hit(R=1) − n_hit(none)) とする．分子と分母の n_hit(once)・n_hit(none) は，R = 1000・L_join = 100 の値である．
- n_hit(R = 1) には，none・L_join = ∞ の R = 1 の実行を使う（R = 1 では表が稼働中の集合そのものになり，どの条件でも同じになる）．
- 分母は，種ごとに 164・139・144・155・166 問になる見込みである（G1 で確かめる）．

**期待効果（推測）**
- ρ_refill(once) ≈ 0.72 × 392 / 768 ≈ 0.37 と見込む．until_full の上限は約 392 / 768 ≈ 0.51 である．(ii)（稼働中なのに見えない）の 376 問は，補っても戻らない．
- L_join = 0 では，ρ_refill(once) ≈ 0.72，ρ_refill(until_full) = 1 と見込む．後者は構造上そうなる（G5）．
- contacted は 12.00 から約 15.35 に，wasted は 3.35 から約 4.29 に増える見込みである．
- 2 往復目が要る問の割合は，枠ごとに独立と仮定すると 1 − 0.72^12 ≈ 0.98 と見込む．この値は時刻表の試算で確かめていない．
- 対照の `device_probe_d15`（1 往復）は，返事のある候補が約 10.8 台の見込みで，once との hit の差は小さい可能性がある．
- 枠の取り合いと上位 m の入れ替わりは線形でないので，見込みは外れうる．

**退行ゲート**（1 つでも通らなければ H-P1 を判定しない）
- G1：none の L_join ∈ {∞, 0, 100} の 1,920 件が，`results/20261016_iter16_churn_join_eval/metrics.json` の `runs` の delay = ∞・0・100 の実行と，hit・hit_given_gold_online・gold_online_rate・contacted・wasted と全ての件数（n_test で割った差）で 1/2940 以内に一致する．どちらにも欠けが無く，件数の None の有無も一致する．m と n_test も一致する．
- G2：補う相手の無い 4 構成（multi_centroid・flood_score・`centroid_probe_k150`・`device_probe_d30`）の none 以外の 1,920 件が，同じ条件の none と全ての項目で完全に一致する．
- G3：a = 1.0 または R = 1 の none 以外の 1,680 件（8 構成）が，同じ条件の none と全ての項目で完全に一致する．
- G4：全ての実行（6,000 件）で，`n_hit` と (i)〜(iv) の件数の和が問の数に等しい（`churn_cascade_eval.gate_g4`）．
- G5：L_join = 0・until_full の二段の 4 構成の 320 件が，同じ（構成，a，種）の R = 1 の実行と，`n_hit`・(i)〜(iv)・候補外・上位 m 外の件数で完全に一致する．主の判定には使わない．
- G6：二段の構成の全ての実行の全ての問で，返事のある候補の集合について「none ⊆ once ⊆ until_full」が成り立つ（違反 0 問）．

**判定の規則と成功条件**
- G1〜G6 を全て通過し，かつ `device_probe_d12` の a = 0.7・R = 1000・L_join = 100・once の ρ_refill が 5 個の種の全てで 0.20 以上なら，H-P1 を支持し，採用とする．分母が 0 以下の種は不成立とする．問の数は実行によらず等しいので，件数の比は hit の比に等しい．
- 閾値の 0.20 は，見込みの 0.37 から，種の間の標準偏差の推定（約 0.07）の約 2.4 倍を引いた値である．標準偏差の推定は，Iteration 16 の 0.045 を分母の大きさの比 √(400/150) で広げたものである．

**記録**（判定に使わない）
- 二段の 4 構成の a = 0.7・R = 1000・L_join ∈ {∞, 0, 100} の ρ_refill（once・until_full．種ごと），hit（種ごと），contacted・wasted（種の平均）．
- 往復の情報：second_round_rate，1 問あたりの往復の数の平均と最大，1 問あたりの probe の要求の数．
- 対照：`device_probe_d15`（none）と `device_probe_d12`（once）の hit の種ごとの差と contacted，回復した問の数 / 増えた問い合わせの数．
- E-2 相当：主の条件の once で，(iii) の候補外・上位 m 外の件数の増分（種ごと）．
- a = 0.9・0.5 の `device_probe_d12` の ρ_refill（R = 1000，L_join = 100）．
- 遷移表：a = 0.7・R = 1000・L_join = 100 の（二段の 4 構成，refill，種）ごとに，R = 1 の区分（hit・(i)〜(iv)）から R = 1000 の区分への 5 × 5 の件数（60 個）．

**実機**：使わない．制御点のコンテナで実行するオフライン評価である．2 往復目の待ち時間の費用はオフラインでは測れないので，実機の再生（B49 A3）は次の候補に残す．

**記録の注記**：phase 1 では，1 度目に `Read`，再開した 2 度目に `Bash` と `Write` が `Unknown tool` で失敗した．そのため，tavily の検索，`/tmp` での試算，ファイルへの書き込みは行えていない．この節と backlog の B50・config.yml の note は，オーケストレータが戻り値から書き写した．コードの確認は `Read` で行った．文献の書誌と，見込みの数値（約 28%・約 0.98）は未確認である．state.json は指示により触れていない．

### 事前登録（2026-10-16．実装の後，実行の前に commit・push する．結果を見て変えない．実装は commit `a65e41b`）

調査・計画の節の規則（単一レバー，固定する構成，H-P1，退行ゲート G1〜G6，判定の規則，記録の項目）を，実行の前にそのまま固定する．計画と実装の間に規則の食い違いは無い（backlog への新しい記録は無い）．

**評価**：`atrium churn-refill-eval`（`src/atrium/churn_refill_eval.py`）を制御点のコンテナで 1 回だけ流す．出力は `results/20261016_iter18_churn_refill_eval/`（`metrics.json`・`analysis_report.md`・`run.log`）．実機のノードは使わない．失敗しても規則を変えて再実行しない．評価の前のインフラの失敗（制御点の `docker pull` の `crc32 mismatch` 等）は B48 と同じ扱いとし，registry の blob の健全性を確かめたうえで同じコマンドを 1 回だけ流し直す．

```bash
ssh wafl-ctrl5 'pgrep -af "[c]hain.sh" || echo NO_CHAIN'   # 連続実行が動いていないことを確かめる
bash -c 'source scripts/tasks/lib.sh && sync_to_control && open_registry_tunnel && publish_images'
bash scripts/tasks/remote.sh churn_refill_eval 20261016_iter18_churn_refill_eval 20261009_eq5_b1 20261016_iter16_churn_join_eval
rsync -az wafl-ctrl5:<REMOTE_DIR>/results/20261016_iter18_churn_refill_eval/ results/20261016_iter18_churn_refill_eval/
```

**照合の件数**：実行 6,000 件（8 構成 5,760 件 + 対照 240 件），G1 1,920 件（L_join = ∞・0・100 の各 640 件），G2 1,920 件，G3 1,680 件，G4 6,000 件，G5 320 件，G6 1,440 実行（二段の 6 構成．全数の 2 構成を含む），遷移表 60 個．

**実装の細部**（規則の読み方を固定するもの）
- ρ_refill の分母の n_hit(R=1) は，L_join に依らず none・L_join = ∞ の R = 1 の実行を使う．G5 の基準・E-2 相当の R = 1・遷移表の基準も同じ実行である．
- G1 は L_join ごとに Iteration 16 の同じ `delay` の `runs` だけと照合する（`churn_join_eval.gate_g1` を L_join ごとに呼ぶ）．G2・G3 の「全ての項目」は，STAT_FIELDS・COUNT_FIELDS・`n_contacted`・往復の情報（`second_round_rate`・`rounds_mean`・`rounds_max`・`probe_requests`・`n_probe_requests`）である．G3 は対照を除く．G5 は COUNT_FIELDS（`n`・`n_hit`・(i)〜(iv)・候補外・上位 m 外）を照合し，contacted・wasted は照合しない．
- 補う相手は見えている順位だけで決め，前の往復で返事の無かったノードに載る受信箱も飛ばさない（centroid_probe だけで起きる）．probe の要求の数は，往復ごとに新たに候補に入った単位の載るノードの数の和とする．
- 対照の「回復した問の数 / 増えた問い合わせの数」は，`device_probe_d12` の none に対する `n_hit` の増分 / `n_contacted`（問の和）の増分で，分母が 0 以下なら `null` とする．E-2 相当は，(iii) の候補外・上位 m 外に加えて，(i)〜(iv) の件数の増分を R = 1 と同じ条件の none の両方に対して記録する．
- `analysis_report.md` の表では，G2・G3 で none と同じことを確かめる行（補う相手の無い構成，a = 1.0，R = 1 の none 以外）を省く．`metrics.json` には全ての実行を残す．構成の対照の名前は `metrics.json` の `control_cascade`，対照の記録は `control` に置く．

**実装の検査**（commit `a65e41b`）
- `tests/test_churn_refill_eval.py` の 48 件が通過した．全体の pytest は 489 件が全て通過した．`ruff check src tests`・`ruff format --check src tests`・`mypy` は通過した．
- テストで，none が `route_cascade_under_churn` と一致すること（G1），until_full が「見えていて稼働中」の上位と一致すること，L_join = 0・until_full が R = 1 と件数で一致すること（G5），none ⊆ once ⊆ until_full（G6），離脱が無ければ補い方に依らず同じこと（G3），手で作った返事の有無での往復の境目，ゲートと判定が不通過を拾うことを確かめた．
- 合成のデータ（16 ノード・16 デバイス・32 受信箱，300 刻み，乱数の得点）で，集計・ゲート・報告の流れを最後まで通した．実行 6,000 件，G1 1,920 件，G2 1,920 件，G3 1,680 件，G5 320 件，G6 1,440 実行，遷移表 60 個で，G1〜G6 は全て通過した．

### 実装・実験（2026-10-16．research-cycle の phase 2．数値の規則の機械的な出力のみ．解釈・判定は phase 3）

- 実装：commit `a65e41b`（`src/atrium/churn_refill_eval.py`，`tests/test_churn_refill_eval.py`，`scripts/remote/churn_refill_eval.sh`，`cli.py` の `churn-refill-eval`，README・d0001・d0003・d0004）．事前登録：commit `1da9320`（実行の前に push 済み）．結果：commit `ddf999a`（`results/20261016_iter18_churn_refill_eval/`．`metrics.json`・`analysis_report.md`・`run.log`．push 済み）．
- 検査：事前登録の「実装の検査」のとおり（pytest 489 件が全て通過，`ruff check src tests`・`ruff format --check src tests`・`mypy` が通過）．実装の途中で，構成の対照の名前と対照の記録が同じキー `control` で上書きされる不具合を見つけ，commit の前に構成の側を `control_cascade` に直した（事前登録の「実装の細部」に記載）．
- 実行：`NO_CHAIN` を確かめてから publish した（234 秒．イメージの版は `1da9320c7ce2-dirty`．dirty は未追跡のファイルによる）．`remote.sh churn_refill_eval` は終了コード 0，pull を含めて 297 秒，評価の本体（`duration_s`）は 61.2 秒である．1 回で終わり，流し直しはしていない．実行は 6,000 件で，失敗は 0 件．遷移表は 60 個．`run.log` は 1,162 行で，WARNING は 128 行，全て faiss の k-means の「学習点が少ない」の警告である（Iteration 16・17 と同じ件数）．
- `metrics_cmd`（`uv run atrium metrics --json`）は，Iteration 16・17 と同じく `run_meta.json` のある最新の実行（`20261016_iter14_smoke_dp12_pe_n8`）を読んだ．数値は `metrics.json` から取った．
- 退行ゲート：全て通過した．
  - G1：1,920 件（L_join = ∞・0・100 の各 640 件）を照合し，こちらの欠け 0 件，基準の欠け 0 件，None の不一致 0 件，差の最大 0.0（許容 1/2940）．
  - G2：1,920 件 / 期待 1,920 件を照合し，不一致 0 件．
  - G3：1,680 件 / 期待 1,680 件を照合し，不一致 0 件．
  - G4：違反 0 件．
  - G5：320 件 / 期待 320 件を照合し，不一致 0 件．
  - G6：1,440 実行 / 期待 1,440 実行を照合し，違反 0 問．
- H-P1（`device_probe_d12`，a = 0.7，R = 1000，L_join = 100，once）：機械的な判定は「支持」．

| 種 | n_hit（R = 1） | n_hit（none） | n_hit（once） | 分母（問） | 回復（問） | ρ_refill |
|---|---|---|---|---|---|---|
| 0 | 1,561 | 1,397 | 1,485 | 164 | 88 | 0.5366 |
| 1 | 1,542 | 1,403 | 1,479 | 139 | 76 | 0.5468 |
| 2 | 1,552 | 1,408 | 1,482 | 144 | 74 | 0.5139 |
| 3 | 1,577 | 1,422 | 1,503 | 155 | 81 | 0.5226 |
| 4 | 1,537 | 1,371 | 1,468 | 166 | 97 | 0.5843 |

- 記録：二段の 4 構成の a = 0.7・R = 1000 の ρ_refill（種の最小〜最大．基準は同じ L_join の none）と，probe の要求の数（種の平均．none / once / until_full）．

| 構成 | L_join | ρ_refill（once） | ρ_refill（until_full） | probe の要求 | 2 往復目の要る問の割合 |
|---|---|---|---|---|---|
| centroid_probe_k75 | ∞ | 0.033〜0.105 | 0.039〜0.126 | 20.77 / 33.33 / 37.05 | 0.984 |
| centroid_probe_k75 | 0 | 0.660〜0.844 | 1.000 | 28.40 / 43.63 / 52.05 | 0.989 |
| centroid_probe_k75 | 100 | 0.280〜0.425 | 0.406〜0.529 | 27.55 / 42.65 / 50.84 | 0.986 |
| centroid_probe_k30 | ∞ | 0.061〜0.107 | 0.089〜0.137 | 16.90 / 23.90 / 27.66 | 0.981 |
| centroid_probe_k30 | 0 | 0.623〜0.804 | 1.000 | 19.62 / 27.00 / 30.71 | 0.985 |
| centroid_probe_k30 | 100 | 0.301〜0.455 | 0.425〜0.581 | 19.31 / 26.70 / 30.48 | 0.983 |
| device_probe_d24 | ∞ | 0.000〜0.019 | 0.000〜0.019 | 20.63 / 20.83 / 20.83 | 0.068 |
| device_probe_d24 | 0 | 0.919〜1.022 | 1.000 | 23.91 / 28.79 / 29.01 | 0.951 |
| device_probe_d24 | 100 | 0.299〜0.420 | 0.299〜0.455 | 23.57 / 27.92 / 28.11 | 0.856 |
| device_probe_d12 | ∞ | 0.099〜0.164 | 0.118〜0.220 | 12.00 / 15.31 / 16.41 | 0.965 |
| device_probe_d12 | 0 | 0.686〜0.830 | 1.000 | 12.00 / 15.32 / 16.66 | 0.964 |
| device_probe_d12 | 100 | 0.514〜0.584 | 0.647〜0.755 | 12.00 / 15.35 / 16.70 | 0.964 |

- 記録：`device_probe_d12` の probe の要求の数は contacted と同じ値である（デバイスごとに 1 要求）．L_join = 100 の wasted は none / once / until_full で 3.35 / 4.31 / 4.70．往復の数の平均は once 1.964・until_full 2.932，最大は 2・10．centroid_probe では contacted より probe の要求の数が大きい（k75・L_join = 100 の once で contacted 28.11，要求 42.65）．
- 記録：`device_probe_d12` の他の a（R = 1000，L_join = 100，once．種 0〜4）．a = 0.9 は 0.717・0.767・0.731・0.630・0.741（分母 53・60・52・54・54 問），a = 0.5 は 0.353・0.355・0.381・0.373・0.463（分母 187・220・194・217・205 問）．until_full は a = 0.9 で 0.667〜0.817，a = 0.5 で 0.532〜0.659．
- 対照（a = 0.7，R = 1000，L_join = 100．種 0〜4）：`device_probe_d12` の once と `device_probe_d15` の none の n_hit の差は 0・+1・+1・+9・+22 問．contacted は once 15.15〜15.64，対照 15.00．回復した問の数 / 増えた問い合わせの数は once 0.0076〜0.0095，対照 0.0082〜0.0100．
- E-2 相当（`device_probe_d12`，once，a = 0.7，R = 1 → 1000，L_join = 100．種 0〜4）：残る低下は 76・63・70・74・69 問，回復は 88・76・74・81・97 問．R = 1 に対する (ii) の増分は +83・+94・+60・+69・+70．none に対する増分は，候補外が −133・−108・−121・−125・−145，上位 m 外が +45・+32・+47・+44・+48 で，(i)・(ii)・(iv) は 0．
- 遷移表（a = 0.7，R = 1（none・L_join = ∞）→ R = 1000・L_join = 100，種の和，各 14,700 問．R = 1 の (ii)・(iv) は 0 件．(i) → (i) は全てで 4,398 件．hit → (ii) と (iii) → (ii) は補い方に依らない）：
  - `device_probe_d12`：none は hit → hit 6,911・→ (ii) 281・→ (iii) 577，(iii) → hit 90・→ (ii) 95・→ (iii) 2,348．once は hit → hit 7,354・→ (iii) 134，(iii) → hit 63・→ (iii) 2,375．until_full は hit → hit 7,482・→ (iii) 6，(iii) → hit 67・→ (iii) 2,371．
  - hit → (iii) / (iii) → hit（none / once / until_full）：`centroid_probe_k75` は 306・121 / 79・58 / 3・45，`centroid_probe_k30` は 293・55 / 85・38 / 6・36，`device_probe_d24` は 248・89 / 7・24 / 0・21．
- 計画からの逸脱：規則・閾値・ゲート・記録の項目の変更は無い．流し直しは無い．
- 記録の注記：この節は，rc-executor への指示で journal には事前登録の節だけを書かせたため，オーケストレータが戻り値と `analysis_report.md` から書き写した．戻り値の E-2 相当の「none に対する候補外の増分」の範囲（−133〜−108）は誤りで，`analysis_report.md` の値（−145〜−108）に直した．

### Iteration 18 実行済み：分析・考察（2026-10-16．research-cycle の phase 3．判定：採用）

**変更**：新しいオフラインの CLI `atrium churn-refill-eval` で，probe に返事の無かった枠を 1 段目の次の順位で補う変種（once・until_full）を評価した（実装 `a65e41b`，事前登録 `1da9320`，結果 `ddf999a`）．config.yaml・データ・シャード・既存の routing の挙動は変えていない．規則・閾値は結果を見て変えていない．流し直しは無い．

**正しさの確認**：G1〜G6 は全て通過した（G1 1,920 件で差の最大 0.0，G2 1,920 件・G3 1,680 件・G5 320 件で不一致 0 件，G4 違反 0 件，G6 1,440 実行で違反 0 問）．

**結果と判定**
- H-P1：ρ_refill は 0.5366・0.5468・0.5139・0.5226・0.5843（平均 0.541，標準偏差 0.027．種の和 416 / 768 = 0.542）．最小値は閾値 0.20 を 0.31 上回り，種の間の標準偏差の約 11 倍である．事前に推定した標準偏差（約 0.07）より実測の揺れは小さい．
- **このイテレーションの結論：採用**（事前登録の規則による）．ただし，同じ程度の問い合わせの数の 1 往復の対照に対する利点は示せていない（分析の 3）．

**分析**

事実（記録とコードの規則から確かめたもの）
1. **費用の見込みは当たった**．contacted は 12.00 → 15.35（見込み 15.35），wasted は 3.35 → 4.31（見込み 4.29），2 往復目の要る問の割合は 0.964（見込み 0.98）である．補った枠のうち稼働中の割合は 1 − 0.96 / 3.35 ≈ 0.71 で，見込みの 0.72 と合う．
2. **ρ の見込み（0.37）と until_full の上限の見込み（0.51）が外れた理由は，損失の割り当て方にある**（遷移表，`device_probe_d12`，種の和）．
   - 計画は，(ii) の増分 376 問を戻らない損失とした．そのうち 95 問は (iii) → (ii) で，R = 1 でも hit ではなかった．hit を失わせた (ii) は hit → (ii) の 281 問だけである．
   - 損失 768 問は，hit → (ii) 281 問 + hit → (iii) 577 問 − (iii) → hit 90 問である（R = 1 の hit 7,769 問，none の hit 7,001 問）．
   - 補うと，hit → (iii) は 577 → 134（once）→ 6（until_full）と減り，(iii) → hit は 90 → 63 → 67 と減った．
   - 補う変種の上限は，hit → (iii) を 0 にし，(iii) → hit を 90 に保つ場合で，577 / 768 ≈ 0.75 である．until_full の 0.714（548 / 768）はこの上限より下にある．
   - 正しい上限 0.75 に 0.72 を掛けると ≈ 0.54 で，once の実測 0.542 と一致する．
3. **同じ程度の問い合わせの数の対照との差は，種の間の揺れの中にある**．
   - `device_probe_d15`（none，1 往復，contacted 15.00）と d12 の once の n_hit の差は，種ごとに 0・+1・+1・+9・+22 問（平均 6.6，標準偏差 9.3．種の和で +33 問 / 14,700 問，0.22 ポイント）である．
   - 回復した問の数 / 増えた問い合わせの数は，5 個の種のうち 4 個で対照の方が高い．
   - once で返事のある候補は，見えている順位の上位 12 + f 台（f の平均 3.35）のうち稼働中のものである．d15 は上位 15 台のうち稼働中のものなので，平均ではほぼ同じ集合になる．違いは問ごとに補う深さが変わることだけで，その効果はこの評価では 33 問以下である．2 往復目の待ち時間の費用は once にだけかかる．
4. **L_join = ∞ の d24 で ρ がほぼ 0 なのは，補う相手が無いからである**．none の contacted は 20.63 で D = 24 に届かず，見えているデバイスを既にほぼ全て送っている（2 往復目の要る問の割合 0.068）．
5. **a が小さいほど ρ が下がる**．a = 0.9 で 0.630〜0.767，0.7 で 0.514〜0.584，0.5 で 0.353〜0.463 である．補った先も離脱済みである割合が上がるためである．
6. **E-2 相当**：none に対して，候補外は種の和で −632，上位 m 外は +216 である．補って候補に入った正解の約 34% は，2 段目の上位 m の外になった．

推測（未確認）
- centroid_probe で probe の要求の数が contacted より大きく増える（k75・L_join = 100 の once で 27.55 → 42.65，contacted は 28.11）．事前登録の「前の往復で返事の無かったノードに載る受信箱も飛ばさない」規則で，同じノードに要求を重ねるためと読める．問ごとには確かめていない．
- d15 より大きい D（16〜17）の none は，until_full（contacted 16.70，n_hit 7,549）と同じ程度の hit を 1 往復で得る可能性がある．未測定である．

**想定外の挙動**：無し（オフラインの評価のため，言語崩れ・発散・OOM は該当しない）．

**学び**
- 区分の正味の増減で損失を割り当てると，R = 1 で既に失っていた問（(iii) → (ii)）を損失に数え，回復の上限を過小に見積もる．上限は遷移表の hit → 各区分の総量で見積もる．
- 補う変種の回復は，「補った枠のうち稼働中の割合」×「hit → (iii) の総量」でおおむね予測できる．
- 返事の無い枠を補うことは，平均では「D を f の平均だけ大きくして 1 往復で送る」ことに近く，このオフラインの評価では hit の差がほとんど無い．補う変種の価値は，同じ問い合わせの数での比較と往復の待ち時間とで決まる．

**限界**
- オフラインの評価で，2 往復目の待ち時間の費用は測っていない．返事の無さは送った時点で分かると仮定した（時間切れの待ちは模していない）．
- 判定は a = 0.7・R = 1000・L_join = 100 の 1 点，種 5 個による．対照は D = 15 の 1 点だけで，同じ問い合わせの数での hit の曲線は無い．

**次の一手**（backlog B51 [auto-decided]）：同じ問い合わせの数で，補う変種と最初から多めに送る構成の hit を比べる（`churn_eval.device_probe_budget`．仮称）．

**記録の注記**：rc-evaluator は `Bash` が `Unknown tool` で失敗し，ファイルへ書き込めなかった．この節・backlog の B51・config.yml の追記・ローテーション・commit は，オーケストレータが戻り値から書き写して行った．数値は `analysis_report.md` から取り，`metrics.json` を直接読む照合は行っていない．損失の分解・上限・対照の差の平均と標準偏差・E-2 の和は，オーケストレータが遷移表と報告の値から検算した．

## Iteration 17: 離脱の通知の遅れごとの無駄な問い合わせと hit の回復

### 調査・計画（2026-10-16．research-cycle の phase 1）

**直近の判定**：Iteration 16 は採用（G1〜G4 通過，H-J1 支持．device_probe_d12 の ρ は 0.581〜0.695）．L = 0 でも device_probe_d12 の低下の 27%（種の和で 556 問．種ごとに 111・94・113・118・120 問）が残り，全て (iii) の増分だった．原因は，構造上，離脱済みのデバイスが表に残り，12 枠のうち 3.32 枠を取ることである．config.yml の levers は使い切っており，B46 [auto-decided] でレバーを離脱の通知の遅れ L_leave に決めた．レバーの形は B47 [auto-decided] に記録した．

**調べて分かったこと**
- SWIM（Das, Gupta, Motivala, DSN 2002, doi:10.1109/DSN.2002.1028914．一次資料）は，周期 T' ごとに無作為な 1 台へ ping を送り，返事が無ければ k 台を介して ping-req を送る．故障の最初の検出までの時間の期待値は e/(e − 1) ≈ 1.58 周期である．suspicion の機構では，疑われたノードは時間切れの後に故障と宣言され，本人は incarnation 番号を上げて反駁できる．
- Lifeguard（Dadgar, Phillips, Currey, arXiv:1707.00788, 2017．一次資料）は，SWIM の誤検出を減らすために，自ノードの健康度に応じて probe の時間切れを延ばし，suspicion の時間切れを独立な確認の数に応じて最大値から最小値へ縮める．
- HashiCorp memberlist の `DefaultLANConfig`（`config.go`．一次資料のコード）は，ProbeInterval 1 秒，ProbeTimeout 500 ms，SuspicionMult 4，SuspicionMaxTimeoutMult 6，GossipInterval 200 ms である．suspicion の時間切れの最小値は SuspicionMult × log10(n) × ProbeInterval で，n = 30 なら約 5.9 秒，最大値はその 6 倍の約 35 秒になる．意図的な離脱（`Leave()`）は自分の dead の通知を gossip で流すので，故障より速く伝わる．
- 収束の時間は，Consul の講演で約 2 秒（Iteration 16．条件は未確認），gossip で O(log n) 回の round とされる（二次資料）．
- 以上から，故障による離脱の伝播は「検出の約 1.6 周期 ＋ suspicion の時間切れ 6〜35 秒 ＋ gossip の伝播」で，参加や意図的な離脱の伝播（gossip だけ）より遅い．現実には L_leave ≥ L_join である（推測を含む）．1 刻み ＝ 1 問なので，秒への換算は処理量の仮定に依る．1 問/秒なら L_leave = 10 は故障の検出に当たる．数十問/秒なら L_leave = 10 は意図的な離脱に当たり，L_leave = 100 でも故障の検出より短い．
- 時刻表だけの試算（計画のための試算で，コードにはしていない）．`/tmp/iter17_estimate.py`・`/tmp/iter17_estimate2.py` を手元で `uv run` した．条件は，`churn_eval.simulate_availability` と同じ種（`default_rng([12, s, round(a·100)])`），ノード 30 台，2,940 刻み，5 個の種である．
  - 検算：R = 1000・a = 0.7 の「見えているのに離脱済み」の割合は，L_join = ∞ で 0.276，L_join = 100 で 0.281 で，Iteration 16 の概算と一致した．1 刻みあたりの見えているのに離脱済みのノードの数は，L_join = ∞・100・0 で 5.77・7.92・8.10 で，Iteration 16 の flood_score の wasted（5.77・7.92・8.10）と小数 2 桁まで一致した．
  - L_join = 0 に固定したときの，見えているのに離脱済みのノードの数（L_leave = ∞ に対する比，5 個の種の最小〜最大）と，D = 12 の枠の換算（12 × 表の中の割合）は次のとおりである．稼働中なのに見えないノードは全ての L_leave で 0 である．

| a | R | L_leave = ∞ | L_leave = 100 | L_leave = 30 | L_leave = 10 | L_leave = 1 |
|---|---|---|---|---|---|---|
| 0.7 | 1000 | 8.10（3.33 枠） | 5.93（0.733，0.692〜0.762．2.64 枠） | 2.64（0.327） | 1.01（0.125，0.118〜0.133．0.55 枠） | 0.11（0.013） |
| 0.7 | 100 | 3.66（1.78 枠） | 効果なし（L ≥ R） | 2.28（0.623） | 0.95（0.261） | 0.11（0.029） |
| 0.9 | 1000 | 2.90（1.16 枠） | 2.86（0.988） | 2.14（0.740） | 1.06（0.367） | 0.13（0.045） |
| 0.5 | 1000 | 11.99（5.31 枠） | 5.59（0.466） | 2.03（0.170） | 0.72（0.060） | 0.07（0.006） |

  - B46 の案（L_join = 100 に固定）では，a = 0.7・R = 1000 の稼働中なのに見えない割合が，L_leave = ∞・100・30・10 で 0.036・0.234・0.364・0.378 に増え，通知なし（0.285）より大きくなる．稼働中の平均は 200 問，停止中の平均は 85.7 問なので，離脱の通知の後に 100 問以内に再び参加するノードが多く，参加の通知が届くまで見えないためである．L_join = 10 なら，L_leave = 10 で 0.047 である．

**単一レバー**：`churn_eval.leave_notice_delay` を，通知なし（L_leave = ∞．Iteration 16 と同じ）から {0, 10, 100} へ変える．参加の通知は L_join = 0 に固定する（B47 の A1．B46 の L_join = 100 から変えた理由は上の試算）．新しい CLI `atrium churn-leave-eval`（`src/atrium/churn_leave_eval.py`）で実行する．`churn-join-eval` の挙動と Iteration 16 の結果の再現には触れない．
- メンバー表は，直前の更新 u(t) = ⌊t/R⌋·R の時点の状態に，区間 (u(t), t] の事象のうち通知の届いたものを重ねる．参加は刻み j ≤ t − L_join のときに届き，離脱は刻み j ≤ t − L_leave のときに届く．届いた事象のうち最も新しいものに従う（参加なら表に入れ，離脱なら表から消す）．届いた事象が無ければ u(t) の時点の状態のままである．
- 参加は `online[j]` かつ ¬`online[j−1]`，離脱は ¬`online[j]` かつ `online[j−1]` とする（刻み 0 は事象として数えない）．
- L_leave = ∞ は Iteration 16 の `join_notified_view(online, R, L_join)` と同じになる．L_leave ≥ R では区間 (u(t), t − L_leave] が空になるので，離脱の通知は効かない．
- 離脱の通知の後に再び参加したノードは，参加の事象の方が新しいので，参加の通知が届いた時点から見える．参加の通知の後に離脱し，その離脱がまだ届いていないノードは，見えているのに離脱済みとして表に残る．SWIM の incarnation 番号による反駁は模さない．
- 感度の格子として，L_join = 100 でも同じ L_leave を流す（記録だけ．B47 の E1）．
- 1 刻みは 1 問である．秒への換算は行わない．

**固定する構成**：config.yaml，データ，シャード，配置，m = 2，C = 32，`AVAILABILITIES`・`REFRESH_STEPS`・`MEAN_UP_STEPS`・`N_SCHEDULE_SEEDS`・`experiment.seed` = 12，採点・質問の順番・経路の選択（`churn_cascade_eval` の関数をそのまま呼ぶ）．構成は Iteration 16 と同じ 8 個（multi_centroid，flood_score，`centroid_probe_k75`，`centroid_probe_k30`，`device_probe_d24`，`device_probe_d12`，全数の `centroid_probe_k150`・`device_probe_d30`）である．条件は a ∈ {1.0, 0.9, 0.7, 0.5}，R ∈ {1, 10, 100, 1000}，L_join ∈ {0, 100}，L_leave ∈ {∞, 0, 10, 100}，種 5 個で，実行の数は 8 × 4 × 4 × 2 × 4 × 5 = 5,120 件である．

**仮説 H-L1**：参加を L_join = 0 で通知した上で，離脱を L_leave = 10 で通知すると，device_probe（D = 12）の a = 0.7・R = 1000 で，L_join = 0 でも残る低下の 75% 以上が，5 個の種の全てで戻る．種ごとの回復の割合は ρ_leave = (n_hit(R=1000, L_join=0, L_leave=10) − n_hit(R=1000, L_join=0, L_leave=∞)) / (n_hit(R=1) − n_hit(R=1000, L_join=0, L_leave=∞)) とする．分母は Iteration 16 の E-2 の残る低下（種ごとに 111・94・113・118・120 問）と同じ値になる．

**期待効果（推測）**
- 回復の割合を，見えているのに離脱済みの数に比例すると見て，ρ_leave(L) ≈ 1 − (L の数)/(∞ の数) と見積もる．device_probe_d12 の a = 0.7・R = 1000 では，ρ_leave(10) ≈ 0.875（種の間で 0.867〜0.882），ρ_leave(100) ≈ 0.267（0.238〜0.308）である．ρ_leave(0) は構造上 1 である．
- 閾値は 0.75 にする（B47 の C1）．ρ_leave(0) = 1 が構造上決まるので，Iteration 15・16 の 0.5 では，見積もりよりずっと小さい回復でも支持になる．0.75 は，見積もり 0.875 から，Iteration 16 の ρ の種の間の標準偏差（0.045）の約 2.8 倍を引いた値である．今回は分母が 94〜120 問で，Iteration 16（約 400 問）より小さいので，種の間の揺れは大きくなりうる．Iteration 16 の E-2 では候補外が +851，上位 m 外が −295 で，枠と上位 m の入れ替わりは線形でないので，見積もりは外れうる．
- flood_score は L_join = 0 で既に hit が R = 1 と同じなので（Iteration 16 の G3），ρ_leave の分母が 0 になり，hit は変わらない．contacted は 29.17 から，約 22.1（L_leave = 10）と約 27.0（L_leave = 100）に減ると見込む．wasted は 8.10 から，約 1.01 と約 5.93 に減ると見込む．device_probe_d12 は contacted が 12.00 のまま，wasted が 3.32 から約 0.55（L_leave = 10）に減ると見込む．
- 感度の格子（L_join = 100）では，L_leave を短くすると見えなさが増える．このため，device_probe_d12 の hit は，L_leave = 10 で Iteration 16 の L = 100 より下がると見込む．

**退行ゲート**（1 つでも通らなければ H-L1 を判定しない）
- G1：L_join = 0・L_leave = ∞ の 640 件が，`results/20261016_iter16_churn_join_eval/metrics.json` の `runs` の delay = 0 の実行と，hit・hit_given_gold_online・gold_online_rate・contacted・wasted と全ての件数（n_test で割った差）で 1/2940 以内に一致する．どちらにも欠けが無く，件数の None の有無も一致する．m と n_test も一致する．
- G2：L_join = 100・L_leave = ∞ の 640 件が，同じ `metrics.json` の delay = 100 の実行と，G1 と同じ項目・同じ許容で全件一致する．
- G3：L_leave ≥ R の実行（構成・a・種・L_join ごとに 5 個．計 1,600 件）が，同じ（構成，a，R，種，L_join）の L_leave = ∞ と，全ての項目で完全に一致する．
- G4：全ての実行で，`n_hit` と (i)〜(iv) の件数の和が問の数に等しい（`churn_cascade_eval.gate_g4`）．
- G5：(L_join, L_leave) = (0, 0) の実行が，全ての構成・a・R・種で，同じ（構成，a，種）の R = 1 の実行と，`n_hit` と全ての件数で完全に一致する（640 件）．このとき表は稼働中の集合そのものになるので，構造上そうなる．主の判定には使わない（B46 の要レビュー (c)）．

**判定の規則と成功条件**
- G1〜G5 を全て通過し，`device_probe_d12` の a = 0.7・R = 1000・L_join = 0・L_leave = 10 の ρ_leave が 5 個の種の全てで 0.75 以上なら，H-L1 を支持し，採用とする．分母が 0 以下の種は不成立とする．問の数は実行によらず等しいので，件数の比は hit の比に等しい．
- 判定は Iteration 15・16 と同じく，5 個の種の全てで閾値を超える形にする．ρ_leave は種ごとに対で計算する．

**記録**（判定に使わない）
- 全ての構成の a = 0.7 の L_join・L_leave ごとの ρ_leave（種ごと．分母が 0 の構成は「定義できない」と書く），R = 1000 の hit（種ごと）・contacted・wasted（種の平均）．
- a = 0.9・0.5 の `device_probe_d12` の ρ_leave（試算の見積もりは，L_leave = 10 で約 0.63・約 0.94）．
- E-2 相当：`device_probe_d12` の a = 0.7・R = 1000・L_join = 0 の L_leave = 10 で残る低下（問）と，(i)・(ii)・(iii)・候補外・上位 m 外・(iv) の件数の増分（種ごと）．
- 感度の格子：L_join = 100 の L_leave ごとの hit・(ii) の件数・contacted・wasted（B46 の要レビュー (a) への答え）．
- 遷移表：a = 0.7・L_join = 0 の（構成，L_leave，種）ごとに，R = 1 の区分（hit・(i)〜(iv)）から R = 1000 の区分への 5 × 5 の件数（160 個）．

**実機**：使わない．制御点のコンテナで実行するオフライン評価である（B46）．実機の再生は次の候補に残す（B43 の A2・B46 の A3）．

**記録の注記**：phase 1 の途中で 2 度，ツールが `Unknown tool` で失敗した（1 度目は Bash・Read，最後は Edit・Bash）．backlog の B47 と config.yml の note は rc-researcher が書き込んだ．この節は，journal への書き込みが失敗したので，オーケストレータが戻り値から書き写した．config.yml の YAML の構文は，オーケストレータが `yaml.safe_load` で確かめた．state.json は指示により触れていない．

### 事前登録（2026-10-16．実装の後，実行の前に commit・push する．結果を見て変えない．実装は commit `f4ffac5`）

調査・計画の節の規則（単一レバー，固定する構成，H-L1，退行ゲート G1〜G5，判定の規則，記録の項目）を，実行の前にそのまま固定する．計画と実装の間に規則の食い違いは無い（backlog への新しい記録は無い）．

**評価**：`atrium churn-leave-eval`（`src/atrium/churn_leave_eval.py`）を制御点のコンテナで 1 回だけ流す．出力は `results/20261016_iter17_churn_leave_eval/`（`metrics.json`・`analysis_report.md`・`run.log`）．実機のノードは使わない．失敗しても規則を変えて再実行しない．

```bash
ssh wafl-ctrl5 'pgrep -af "[c]hain.sh" || echo NO_CHAIN'   # 連続実行が動いていないことを確かめる
bash -c 'source scripts/tasks/lib.sh && sync_to_control && open_registry_tunnel && publish_images'
bash scripts/tasks/remote.sh churn_leave_eval 20261016_iter17_churn_leave_eval 20261009_eq5_b1 20261016_iter16_churn_join_eval
rsync -az wafl-ctrl5:<REMOTE_DIR>/results/20261016_iter17_churn_leave_eval/ results/20261016_iter17_churn_leave_eval/
```

**照合の件数**：実行 5,120 件，G1 640 件，G2 640 件，G3 1,600 件，G5 640 件，遷移表 160 個．

**実装の細部**（規則の読み方を固定するもの）
- ρ_leave の分母の n_hit(R=1) は，L_join に依らず L_join = 0・L_leave = ∞ の R = 1 の実行を使う（R = 1 では通知の窓が常に空なので，どの遅れでも表は同じになる）．G5 の基準も同じ実行である．
- `analysis_report.md` の表では L_leave ≥ R の行を省く（Iteration 16 で L ≥ R の行を省いたのと同じ扱い）．`metrics.json` には全ての実行を残す．

**実装の検査**（commit `f4ffac5`）
- `tests/test_churn_leave_eval.py` の 41 件が通過した．全体の pytest は 441 件が全て通過した．`ruff check src tests`・`ruff format --check src tests`・`mypy` は通過した．
- テストで G1・G2（L_leave = ∞ の表が `join_notified_view` と一致），G3（L_leave ≥ R の表が L_leave = ∞ と一致），G5（(0, 0) の表が稼働中の集合と一致），B47 (d)（手で作った時刻表で，再び参加したノードが参加の通知の届いた刻みから見える）の構造上の性質を確かめた．
- 合成のデータ（4 構成，ノード 4 台，300 刻み，乱数の得点）で，集計・ゲート・報告の流れを最後まで通した．実行 2,560 件，G1・G2 は各 320 件，G3 は 800 件，G5 は 320 件を照合し，遷移表は 80 個で，G1〜G5 は全て通過した（8 構成の件数のちょうど半分）．

### 実装・実験（2026-10-16．research-cycle の phase 2．数値の規則の機械的な出力のみ．解釈・判定は phase 3）

- 実装：commit `f4ffac5`（`src/atrium/churn_leave_eval.py`，`tests/test_churn_leave_eval.py`，`scripts/remote/churn_leave_eval.sh`，`cli.py` の `churn-leave-eval`，README・d0001・d0003・d0004）．事前登録：commit `2b043ca`（実行の前に push 済み）．結果：この節と同じ commit（`results/20261016_iter17_churn_leave_eval/`．`metrics.json`・`analysis_report.md`・`run.log`）．
- 検査：事前登録の「実装の検査」のとおり（pytest 441 件が全て通過，`ruff check src tests`・`ruff format --check src tests`・`mypy` が通過）．
- 1 度目の実行（失敗．backlog B48）：`NO_CHAIN` を確かめてから publish した（235 秒．イメージの版は `2b043caeec1d-dirty`．dirty は未追跡のファイルによる．制御点の registry の manifest の digest はローカルと一致）．`remote.sh churn_leave_eval` は，制御点の `docker pull` の層の展開で `unpigz: corrupted -- crc32 mismatch`（層 `sha256:02e7dc83…`）となり，終了コード 1（125 秒）で止まった．評価は起動しておらず，数値は出ていない．
- B48（A1）：制御点の registry の blob を読み取りだけで調べ，`sha256sum` が digest と一致し（423,719,366 バイト），`gzip -t` も通った．registry の中の blob は壊れていなかったので，publish はやり直さずに，同じコマンドを 1 回だけ流した．
- 2 度目の実行：終了コード 0，pull を含めて 298 秒，評価の本体（`duration_s`）は 56.9 秒である．実行は 5,120 件で，失敗は 0 件．遷移表は 160 個．`run.log` は `remote.sh` の標準出力（1,324 行）で，WARNING は 128 行，全て faiss の k-means の「学習点が少ない」の警告である（Iteration 16 の `run.log` も 128 行）．`ModuleNotFoundError("No module named 'faiss.swigfaiss_avx2'")` は faiss の loader の INFO の行である．
- `metrics_cmd`（`uv run atrium metrics --json`）は，Iteration 16 と同じく `run_meta.json` のある最新の実行（`20261016_iter14_smoke_dp12_pe_n8`）を読んだ．今回のオフラインの評価は `run_meta.json` を作らないので，この命令の対象外である．数値は `metrics.json` から取った．
- 退行ゲート：全て通過した．
  - G1：640 件を照合し，こちらの欠け 0 件，基準の欠け 0 件，None の不一致 0 件，差の最大 0.0（許容 1/2940）．
  - G2：640 件を照合し，こちらの欠け 0 件，基準の欠け 0 件，None の不一致 0 件，差の最大 0.0．
  - G3：1,600 件 / 期待 1,600 件を照合し，不一致 0 件．
  - G4：違反 0 件．
  - G5：640 件 / 期待 640 件を照合し，不一致 0 件．
- H-L1（`device_probe_d12`，a = 0.7，R = 1000，L_join = 0，L_leave = 10）：機械的な判定は「支持」．

| 種 | n_hit（R = 1） | n_hit（R = 1000，L_leave = ∞） | n_hit（R = 1000，L_leave = 10） | 分母（問） | 回復（問） | ρ_leave |
|---|---|---|---|---|---|---|
| 0 | 1,561 | 1,450 | 1,545 | 111 | 95 | 0.8559 |
| 1 | 1,542 | 1,448 | 1,529 | 94 | 81 | 0.8617 |
| 2 | 1,552 | 1,439 | 1,535 | 113 | 96 | 0.8496 |
| 3 | 1,577 | 1,459 | 1,558 | 118 | 99 | 0.8390 |
| 4 | 1,537 | 1,417 | 1,523 | 120 | 106 | 0.8833 |

- 記録：全ての構成の a = 0.7・R = 1000・L_join = 0 の ρ_leave（種の最小〜最大．L_leave = 0 は全ての構成で 1.000）と，contacted・wasted（種の平均．L_leave = ∞ / 0 / 10 / 100 の順）．`centroid_probe_k150`・`device_probe_d30` は全ての値が flood_score と同じ．

| 構成 | ρ_leave（L_leave = 10） | ρ_leave（L_leave = 100） | contacted | wasted |
|---|---|---|---|---|
| multi_centroid | 0.817〜0.875 | 0.155〜0.250 | 1.96 / 1.94 / 1.95 / 1.95 | 0.55 / 0.00 / 0.09 / 0.43 |
| flood_score | 定義できない（分母 0．hit は全ての L_leave で同じ） | 定義できない | 29.17 / 21.08 / 22.08 / 27.00 | 8.10 / 0.00 / 1.01 / 5.93 |
| centroid_probe_k75 | 0.744〜0.978 | 0.170〜0.333 | 28.40 / 21.01 / 21.99 / 26.55 | 7.88 / 0.00 / 1.00 / 5.83 |
| centroid_probe_k30 | 0.804〜0.904 | 0.065〜0.212 | 19.62 / 16.99 / 17.41 / 19.07 | 5.45 / 0.00 / 0.80 / 4.19 |
| device_probe_d24 | 0.919〜1.022 | 0.270〜0.667 | 23.91 / 20.96 / 21.82 / 23.88 | 6.61 / 0.00 / 1.00 / 5.22 |
| device_probe_d12 | 0.839〜0.883 | 0.204〜0.340 | 12.00 / 12.00 / 12.00 / 12.00 | 3.32 / 0.00 / 0.56 / 2.63 |

- 記録：`device_probe_d12` の他の a の ρ_leave（R = 1000，L_join = 0，種の最小〜最大）．a = 0.9 は L_leave = 10 で 0.605〜0.800，100 で 0.000〜0.025．a = 0.5 は L_leave = 10 で 0.909〜0.972，100 で 0.504〜0.559．
- E-2 相当（`device_probe_d12`，a = 0.7，R = 1 → 1000，L_join = 0，L_leave = 10．種 0〜4）：残る低下は 16・13・17・19・14 問，回復は 95・81・96・99・106 問．件数の増分は (iii) が残る低下と同じ値で，そのうち候補外が +28・+23・+25・+22・+26，上位 m 外が −12・−10・−8・−3・−12．(i)・(ii)・(iv) の増分は全ての種で 0．
- 感度の格子（a = 0.7，R = 1000，L_join = 100．L_leave = ∞ / 0 / 10 / 100 の順）：(ii) の件数（種の和．全ての構成で同じ）は 376 / 3,931 / 3,921 / 2,399．ρ_leave は全ての構成・全ての種で負である．
  - `device_probe_d12`：hit 0.466〜0.484 / 0.352〜0.380 / 0.352〜0.377 / 0.399〜0.422，contacted 12.00 / 11.32 / 11.52 / 12.00，wasted 3.35 / 0.00 / 0.54 / 2.77．
  - flood_score：hit 0.554〜0.565 / 0.359〜0.387 / 0.360〜0.387 / 0.441〜0.464，contacted 28.24 / 13.07 / 13.75 / 21.00，wasted 7.92 / 0.00 / 0.64 / 4.85．
- 遷移表（a = 0.7，L_join = 0，種の和，各 14,700 問．行は R = 1 の区分，列は R = 1000 の区分．R = 1 の (ii)・(iv) は 0 件．(i) → (i) は全てで 4,398 件）：
  - `device_probe_d12`：L_leave = ∞ は hit → hit 7,140・→ (iii) 629，(iii) → hit 73・→ (iii) 2,460．L_leave = 0 は hit → hit 7,769，(iii) → (iii) 2,533．L_leave = 10 は hit → hit 7,679・→ (iii) 90，(iii) → hit 11・→ (iii) 2,522．L_leave = 100 は hit → hit 7,294・→ (iii) 475，(iii) → hit 61・→ (iii) 2,472．
  - `centroid_probe_k75`：L_leave = ∞ は hit → (iii) 336・(iii) → hit 112，0 は 0・0，10 は 50・12，100 は 252・81．
  - multi_centroid：hit → (iv) が L_leave = ∞ / 0 / 10 / 100 で 339 / 0 / 52 / 270．(iii) → (iii) は全てで 5,391．
  - flood_score：全ての L_leave で hit → hit 8,529，(iii) → (iii) 1,773．
- 計画からの逸脱：規則・閾値・ゲート・記録の項目の変更は無い．評価の前のインフラの失敗による再実行を 1 度行った（backlog B48）．

### Iteration 17 実行済み：分析・考察（2026-10-16．research-cycle の phase 3．判定：採用）

**変更**：新しいオフラインの CLI `atrium churn-leave-eval` で，Iteration 16 のメンバー表（参加の通知）に離脱の通知（遅れ L_leave）を足した．参加の通知は L_join = 0 に固定した（実装 `f4ffac5`，事前登録 `2b043ca`，結果 `4ed7fbb`）．config.yaml・データ・シャード・既存の routing の挙動は変えていない．事前登録の規則・閾値は，結果を見て変えていない．評価の前のインフラの失敗で 1 度流し直した（B48．1 度目には評価の数値は 1 つも出ていない）．

**正しさの確認**：G1〜G5 は全て通過した（G1・G2 は各 640 件で差の最大 0.0，G3 は 1,600 件で不一致 0 件，G4 は違反 0 件，G5 は 640 件で不一致 0 件）．G1・G2 により，L_leave = ∞ の実行は Iteration 16 の L = 0・100 の実行を完全に再現している．

**結果と判定**
- H-L1：機械的な判定は「支持」．ρ_leave は 0.8559・0.8617・0.8496・0.8390・0.8833（平均 0.858，標準偏差 0.017）．最小値は閾値 0.75 を 0.089 上回り，これは今回の種の間の標準偏差の約 5 倍である．種の和の ρ_leave は 477 / 556 = 0.858 である．
- 計画の見込み 0.875（種の間で 0.867〜0.882）と比べると，平均は 0.017 低い．見込みの範囲の下限より下だが，差は今回の種の間の標準偏差と同じ程度である．
- **このイテレーションの結論：採用**．

**分析**

事実（記録とコードの規則から確かめたもの）
1. **回復は種の間の揺れより大きい**．device_probe_d12 の L_leave = 10 と ∞ の差は，種ごとに 95・81・96・99・106 問（hit で 0.028〜0.036）で，全ての種で正である．L_leave = ∞ の hit の種の間の幅（0.4820〜0.4963，0.0143．42 問）の 1.9〜2.5 倍ある．
2. **費用は時刻表の試算どおりに減った**．flood_score の contacted は 29.17 → 22.08（見込み約 22.1），wasted は 8.10 → 1.01（見込み約 1.01）で，hit は全ての L_leave で同じである．flood_score では，離脱の通知（L_leave = 10）は hit を変えずに問い合わせを 24% 減らし，無駄な問い合わせを 87.5% 減らす．
3. **device_probe_d12 の無駄な枠は，表の中の離脱済みの割合に比例する**．12 × (flood_score の wasted / contacted) は L_leave = ∞・10・100 で 3.33・0.55・2.64 で，d12 の実測の wasted 3.32・0.56・2.63 と一致する．Iteration 16 の「1 段目の得点は，稼働の有無と無関係に，離脱済みのデバイスを表の中の割合のまま選ぶ」という読みが，L_leave の 3 点で再び成り立った．
4. **ρ_leave は，時刻表だけから求めた見込みで，a と L_leave をまたいでおおむね予測できる**．見込みは 1 − (L_leave での見えているのに離脱済みの数) / (∞ での数) である．device_probe_d12 の種の平均の実測 / 見込みは次のとおりである．
   - a = 0.7：L_leave = 10 で 0.858 / 0.875，100 で 0.258 / 0.267
   - a = 0.5：10 で 0.936 / 0.940，100 で 0.523 / 0.534
   - a = 0.9：10 で 0.701 / 0.633，100 で 0.009 / 0.012
   - a = 0.9 の L_leave = 10 は，5 個の種のうち 3 個で 0.75 を下回る（0.605〜0.800）．分母は種あたり 40〜46 問と小さい．
5. **残る低下は (iii) だけである**．device_probe_d12 の L_leave = 10 で残る低下は，種の和で 79 問（556 問の 14.2%）である．内訳は候補外が +124，上位 m 外が −45 である．遷移表では hit → (iii) が 90 件，(iii) → hit が 11 件である．d12 の R = 1 → 1000 の低下は，Iteration 16 の通知なし（L = ∞）の 2,081 問から，(L_join, L_leave) = (0, 10) の 79 問になった（96% 減）．

感度の格子（L_join = 100）の解釈（phase 2 では解釈していない分）

6. **事実**：正解が稼働中の 10,302 問に対する (ii) の割合は，L_leave = ∞・0・10・100 で 0.036・0.382・0.381・0.233 である．計画の試算（0.036・—・0.378・0.234）と一致した．どの構成でも，hit は通知なし（L_leave = ∞）より下がり，ρ_leave は全ての構成・種で負である．flood_score の contacted は 28.24 → 13.75（L_leave = 10）に減り，見える稼働中のノードが減っている．device_probe_d12 の contacted も L_leave = 0 で 11.32 になり，見えるデバイスが 12 台に満たない問がある．
7. **仕組み（コードの規則から導いた読み）**：
   - L_leave = ∞ では，u(t) の時点で稼働していたノードは，その後に離脱して再び参加しても，表の古い記載のまま見え続ける．古い記載が，再び参加したノードの見えなさを隠していた．
   - 離脱の通知はこの記載を消す．そのため，再び参加したノードは，参加の通知が届くまで見えない．
   - 刻み s に離脱し，停止の長さ d の後に再び参加したノードが，稼働中なのに見えない長さは max(0, L_join − max(0, L_leave − d)) である．L_leave が平均の停止の長さ（a = 0.7 で 85.7 問）より短いと，再参加のたびにほぼ L_join 刻み（次の離脱が先なら，そこまで）見えない．
   - 推測の概算：再参加は 1 台あたり 1 / 285.7 刻みに 1 回で，見えない長さの期待値は E[min(100, 稼働の長さ)] ≈ 200 × (1 − e^{−0.5}) ≈ 78.7 問（稼働の長さを指数分布と仮定）である．このため，稼働中のうち見えない割合は約 78.7 / 285.7 / 0.7 ≈ 0.39 になる（更新の直後の分を無視した概算．実測は 0.38）．
8. **示唆**：
   - 離脱の通知は，参加の通知が平均の停止の長さより十分に速いとき（L_join ≪ 85.7 問）にだけ効く．L_join = 100 では，どの L_leave でも通知なしより悪い．
   - 参加と離脱を同じ gossip で伝える構成（L_join ≈ L_leave）に当たる (100, 100) では，device_probe_d12 の hit は種の和で 6,041 問である．これは (100, ∞) の 7,001 問より 960 問少なく，両方とも通知しない場合（Iteration 16 の L = ∞，5,688 問）より 353 問多い．flood_score は，(100, ∞) → (100, 100) で wasted が 7.92 → 4.85 に減る代わりに，hit が 8,244 → 6,663 問に下がる．
   - 遅れが対称な現実の構成では，メンバー表の通知で「離脱済みなのに見える」ことを除くと「稼働中なのに見えない」ことが増え，2 つが打ち消し合う．離脱済みのデバイスの枠は，メンバー表の通知ではなく probe の返事で扱う方が見込みがある（次の一手の根拠）．

推測（未確認）
- 見込みの比（L_leave での離脱済みの数 / ∞ での数）は，停止の長さを指数分布と見ると，およそ 1 − exp(−L_leave / 平均の停止の長さ) で近似できる．平均の停止の長さは a = 0.9・0.7・0.5 で 22.2・85.7・200 問である．L_leave = 10 の近似は 0.36・0.11・0.05 で，試算は 0.367・0.125・0.060 である．したがって効き目は，L_leave の絶対値ではなく，平均の停止の長さとの比で決まると読める．
- device_probe_d24 の種 0 の ρ_leave = 1.0222 は，hit が R = 1 より 1 問多いことによる．離脱済みのデバイスが 1 段目の枠を取ると，稼働中の別のデバイスが候補から外れ，そのデバイスが 2 段目で正解を上位 m の外へ押し出さなくなる問がありうる（上位 m 外の増分が負であることと整合する．問ごとには確かめていない）．
- 故障による離脱の伝播（memberlist の既定で suspicion の時間切れ 6〜35 秒）は，数十問/秒では数百問以上に当たる．このとき a = 0.7 でも ρ_leave は L_leave = 100 の 0.26 より小さく，離脱の通知だけでは故障の分はほとんど戻らない．

**想定外の挙動**：無し（オフラインの評価のため，言語崩れ・発散・OOM は該当しない）．1 度目の実行の docker pull の crc32 の不一致は，評価の前のインフラの失敗である（B48．原因は確かめていない）．

**学び**
- 離脱済みなのに見えるノードによる損失は，時刻表だけから求めた「表に残る離脱済みのノードの数」の比で，方式・a・L_leave をまたいでおおむね予測できる．device_probe の無駄な枠は，D × 表の中の離脱済みの割合に等しい．
- 離脱の通知の効き目は，L_leave と平均の停止の長さの比で決まる（推測）．停止の短い a = 0.9 では，L_leave = 10 でも 7 割しか戻らない．
- 古いメンバー表の記載には，再び参加したノードを見えるままにする働きもある．参加の通知が遅いと，離脱の通知はこの働きを消して見えなさを増やす．通知の遅れは参加と離脱の組で決める必要があり，片方だけを短くすると悪くなりうる．
- Iteration 16 では，2 つの因子の片方を除くと他方が現れた．今回は，通知の仕方によっては，片方を減らすと他方が増えることが分かった．

**限界**
- オフラインの評価で，実機の再生は行っていない．
- 判定は a = 0.7・R = 1000 の 1 点，種 5 個による．分母は種あたり 94〜120 問と小さい．
- L_join = 0 は参加の通知が理想的な場合で，現実の値ではない（B47 (a)）．
- SWIM の incarnation 番号による反駁と suspicion の段階は模していない（B47 (d)）．
- 刻みは問の数で，秒への換算は推測である．

**次の一手**（backlog B49 [auto-decided]）：返事の無いデバイスの枠を 1 段目の次の順位のデバイスで補う変種（`churn_eval.probe_refill`．仮称）を，オフラインで評価する．メンバー表は Iteration 16 の形（参加の通知だけ）にする．

## Iteration 16: 参加の通知の遅れ L ごとのメンバー表の見え方と hit の回復

### 調査・計画（2026-10-16．research-cycle の phase 1）

**直近の判定**：Iteration 15 は採用（G1〜G4 通過，H-C2 支持，E-1 確かめた）．hit の低下の大部分は，(ii) の「稼働中の正解がメンバー表で見えない」こと（確率 0.283）で決まっていた．config.yml の levers は使い切っており，B43 [auto-decided] で「参加を通知する形のメンバー表の変種をオフラインで評価する」に決まっている．レバーの形の選択は B45 [auto-decided] に記録した．

**調べて分かったこと**
- SWIM（Das, Gupta, Motivala, DSN 2002, doi:10.1109/DSN.2002.1028914）は，故障の検出と更新の伝播を分け，更新を故障の検出の probe のパケットに相乗りさせて感染型で伝える．参加したメンバーの incarnation 番号は 0 から始まる（論文の本文から抜粋した事実）．
- gossip による更新は O(log n) 回の round で全体に届くとされる（Ajit Singh の解説記事，arXiv の "Revisiting Gossip Protocols: A Vision for Emergent Coordination in Agentic Multi-Agent Systems"．二次資料で，一次資料では確かめていない）．
- HashiCorp memberlist は SWIM を拡張した実装（Lifeguard）で，Consul の講演では収束を約 2 秒としている（条件は未確認）．
- P2P の情報検索の資源選択と churn を扱う研究は，今回の検索では見つからなかった．
- 時刻表だけの概算（計画のための試算で，コードにはしていない）．条件は a = 0.7，ノード 30 台，2,940 刻み，5 個の種で，`churn_eval.simulate_availability` を使った．稼働中なのに見えないノードの割合は次のとおりである．
  - R = 1000：L = ∞ 0.285 [0.248, 0.318]，L = 100 0.036，L = 10 0.004，L ≤ 1 0.000
  - R = 100：L = ∞ 0.151，L = 10 0.028，L = 1 0.003
  - R = 10：L = ∞ 0.022，L = 1 0.004
  - 見えているのに離脱済みの割合は L に依らない（R = 1000 で 0.276〜0.281）．参加は 1 刻みあたり約 0.106 件である．
  - R = 1000・L = ∞ の 0.285 は，Iteration 15 の 0.283 と同じ程度である．

**単一レバー**：`churn_eval.join_notice_delay` を，通知なし（L = ∞．EQ7a・Iteration 15 と同じ）から {0, 1, 10, 100} へ変える．新しい CLI `atrium churn-join-eval`（`src/atrium/churn_join_eval.py`）で実行する．
- 参加だけを通知する．直前の更新 u(t) = ⌊t/R⌋·R より後の刻み j（u(t) < j ≤ t − L）に参加したノードを，メンバー表に足す．参加は online[j] かつ ¬online[j−1] で定める．
- 離脱は更新のときにだけ表から消える．通知の後に離脱したノードも，次の更新まで表に残る．
- L ≥ R では次の更新の方が先に来るので，通知は効かない．
- 1 刻みは 1 問である．秒への換算は処理量の仮定に依るので，ここでは行わない．

**固定する構成**：config.yaml，データ，シャード，配置，m，`AVAILABILITIES`・`REFRESH_STEPS`・`MEAN_UP_STEPS`・`N_SCHEDULE_SEEDS`・experiment.seed．方式は Iteration 15 の 6 構成（multi_centroid，flood_score，centroid_probe K = 75・30，device_probe D = 24・12）と，G3 用の全数の構成である．

**仮説 H-J1**：参加を L = 100 で通知すると，device_probe（D = 12）の a = 0.7・R = 1000 で，hit の低下の半分以上が 5 個の種のすべてで戻る．種ごとの回復の割合は ρ = (hit(R=1000, L=100) − hit(R=1000, L=∞)) / (hit(R=1) − hit(R=1000, L=∞)) とする．

**期待効果（推測）**：見えなさが 0.285 から 0.036 に下がる．flood_score は低下の 7〜8 割が戻ると見込む．device_probe は，離脱済みのデバイスが 1 段目の上位 D 台の枠を取る分が残るので，5 割以上が戻ると見込む．

**退行ゲート**（1 つでも通らなければ判定しない）
- G1：L = ∞ の全ての実行（方式・a・R・種）が，`results/20261016_iter15_churn_cascade_eval/metrics.json` と 1/n_test 以内で一致し，欠けが無い．
- G2：L ≥ R の実行は，同じ（方式，a，R，種）の L = ∞ と完全に一致する．
- G3：flood_score の L = 0 の hit は，同じ（a，種）の R = 1 の hit と，全ての R で完全に一致する．L = 0 では返事のある候補が稼働中の全ノードになるので，構造上そうなる．
- G4：hit と (i)〜(iv) の件数の和が問の数に等しい（`gate_g4`）．

**判定の規則と成功条件**
- G1〜G4 を全て通過し，5 個の種のすべてで ρ ≥ 0.5 なら，H-J1 を支持し，採用とする．分母が 0 以下の種は不成立とする．
- ρ は種ごとに対で計算するので，種の間の揺れ（Iteration 15 の相対的な低下で 0.06〜0.10）の影響は小さい．

**記録**（判定に使わない）
- E-2：device_probe（D = 12）で L = 0 にしても残る低下と，そのうち候補外の件数の増分
- 全ての方式の L ごとの ρ，contacted，wasted
- B43 (c) の問ごとの遷移表：a = 0.7 に限り，（方式，L，種）ごとに，R = 1 の区分（hit・(i)〜(iv)）から R = 1000 の区分への 5 × 5 の件数

**実機**：使わない．制御点のコンテナで実行するオフライン評価である．実機の再生は次の候補に残す（B45 の E1）．

**記録の注記**：rc-researcher の最後のツールの呼び出しが失敗したので，この節はオーケストレータが戻り値から書き写した．Iteration 15 の `duration_s` と，device_probe（D = 12）の種ごとの hit は，計画の時点では取得していない（実装のときに確かめる）．

### 事前登録（2026-10-16．実装の後，実行の前に commit・push する．結果を見て変えない．実装は commit `b2911be`）

調査・計画の節の規則を，実行の前にそのまま固定する．計画と実装の間に規則の食い違いは無い（backlog への新しい記録は無い）．

**評価**：`atrium churn-join-eval`（`src/atrium/churn_join_eval.py`）を制御点のコンテナで 1 回だけ流す．出力は `results/20261016_iter16_churn_join_eval/`（`metrics.json`・`analysis_report.md`・`run.log`）．実機のノードは使わない．

```bash
ssh wafl-ctrl5 'pgrep -af "[c]hain.sh" || echo NO_CHAIN'   # 連続実行が動いていないことを確かめる
bash -c 'source scripts/tasks/lib.sh && sync_to_control && open_registry_tunnel && publish_images'
bash scripts/tasks/remote.sh churn_join_eval 20261016_iter16_churn_join_eval 20261009_eq5_b1 20261016_iter15_churn_cascade_eval
rsync -az wafl-ctrl5:<REMOTE_DIR>/results/20261016_iter16_churn_join_eval/ results/20261016_iter16_churn_join_eval/
```

**条件**：a ∈ {1.0, 0.9, 0.7, 0.5}，R ∈ {1, 10, 100, 1000}，L ∈ {∞（通知なし），0, 1, 10, 100}，時刻表の種 5 個，`experiment.seed` = 12，m = 2，C = 32，test 2,940 問．構成は multi_centroid・flood_score・`centroid_probe_k75`・`centroid_probe_k30`・`device_probe_d24`・`device_probe_d12` と，全数の `centroid_probe_k150`・`device_probe_d30` の 8 個（Iteration 15 と同じ）．実行の数は 8 × 4 × 4 × 5 × 5 = 3,200 件．

**メンバー表**：`join_notified_view(online, R, L)` = `stale_view(online, R)` ∪ {区間 (u(t), t − L] に参加したノード}．u(t) = ⌊t/R⌋·R，参加は `online[j]` かつ ¬`online[j−1]`（刻み 0 は参加として数えない）．L = ∞ は `stale_view` そのもの．

**退行ゲート**（1 つでも通らなければ H-J1 を判定しない）
- G1：L = ∞ の 640 件が `results/20261016_iter15_churn_cascade_eval/metrics.json` の `runs` と，hit・hit_given_gold_online・gold_online_rate・contacted・wasted と全ての件数（n_test で割った差）で 1/2940 以内に一致し，どちらにも欠けが無く，件数の None の有無も一致する．m と n_test も一致する．
- G2：L ≥ R の 960 件（構成・a・種ごとに 6 個）が，同じ（構成，a，R，種）の L = ∞ と全ての項目で完全に一致する．
- G3：flood_score の L = 0 の `n_hit` が，同じ（a，種）の R = 1・L = ∞ と，全ての R で完全に一致する（80 件）．
- G4：全ての実行で `n_hit` と (i)〜(iv) の件数の和が問の数に等しい（`churn_cascade_eval.gate_g4`）．

**判定**
- H-J1：G1〜G4 を全て通過し，`device_probe_d12` の a = 0.7・R = 1000・L = 100 の ρ = (n_hit(R=1000, L=100) − n_hit(R=1000, L=∞)) / (n_hit(R=1) − n_hit(R=1000, L=∞)) が 5 個の種の全てで 0.5 以上なら支持とし，採用とする．分母が 0 以下の種は不成立とする．問の数は実行によらず等しいので，件数の比は hit の比に等しい．

**記録**（判定に使わない）
- 全ての構成の a = 0.7 の L ごとの ρ（種ごと），R = 1000 の hit（種ごと）・contacted・wasted（種の平均）．
- E-2：`device_probe_d12` の a = 0.7 で，R = 1 → 1000・L = 0 にしても残る hit の低下（問）と，(i)・(ii)・(iii)・候補外・上位 m 外・(iv) の件数の増分（種ごと）．
- 遷移表：a = 0.7 の（構成，L，種）ごとに，R = 1・L = ∞ の区分（hit・(i)〜(iv)）から R = 1000 の区分への 5 × 5 の件数．

**実装上の補足**
- 採点・番号の付け方・質問の順番・時刻表の乱数・経路の選択は，`churn_cascade_eval` の関数をそのまま呼ぶ（既存の方式の挙動は変えていない）．
- 問ごとの区分が互いに排他でなければ，評価は例外で止まる（遷移表を誤って数えないため）．

**実装の検査**（commit `b2911be`）
- `tests/test_churn_join_eval.py` と `tests/test_churn_cascade_eval.py` の 41 件が通過した．全体の pytest は 400 件が全て通過した（今回は `tests/test_node_workers.py` も通過した）．`ruff check src tests`・`ruff format --check src tests`・`mypy` は通過した．リポジトリ全体の `ruff check` の 34 件のエラーは，全て `results/` の下の前からあるスクリプトのものである．
- 合成のデータ（ノード 30 台，1,200 刻み，乱数の得点）で，集計・ゲート・報告の流れを最後まで通した．実行 3,200 件，G1 は 640 件，G2 は 960 件，G3 は 80 件を照合し，遷移表は 200 個で，G1〜G4 は全て通過した．

### 実装・実験（2026-10-16．research-cycle の phase 2．数値の規則の機械的な出力のみ．解釈・判定は phase 3）

- 実装：commit `b2911be`（`src/atrium/churn_join_eval.py`，`tests/test_churn_join_eval.py`，`scripts/remote/churn_join_eval.sh`，`cli.py` の `churn-join-eval`，README・d0001・d0003・d0004）．事前登録：commit `bbb2cc4`．結果：この節と同じ commit（`results/20261016_iter16_churn_join_eval/`．`metrics.json`・`analysis_report.md`・`run.log`）．
- 検査：事前登録の「実装の検査」のとおり（pytest 400 件が全て通過，`ruff check src tests`・`ruff format --check src tests`・`mypy` が通過）．
- 実行：制御点で連続実行が動いていないこと（`NO_CHAIN`）を確かめてから publish した（238 秒．イメージの版は `bbb2cc43b2ba-dirty`．dirty は `.claude/` の未コミットの変更と未追跡のファイルによる）．`remote.sh churn_join_eval` は 1 回だけ流し，終了コード 0，pull を含めて 279 秒，評価の本体（`duration_s`）は 39.6 秒である．実行は 3,200 件で，失敗は 0 件．
- `run.log` の WARNING は 128 行で，全て faiss の k-means の「学習点が少ない」の警告である（Iteration 15 の `run.log` も 128 行）．`ModuleNotFoundError("No module named 'faiss.swigfaiss_avx2'")` は faiss の loader の INFO の行で，AVX2 なしの版の読み込みに成功している（Iteration 15 の `run.log` にも 1 行ある）．
- `metrics_cmd`（`uv run atrium metrics --json`）は終了コード 0 だが，`run_meta.json` のある最新の実行（`20261016_iter14_smoke_dp12_pe_n8`）を読んだ．今回のオフラインの評価は `run_meta.json` を作らないので，この命令の対象外である．数値は `metrics.json` から取った．
- 退行ゲート：全て通過した．
  - G1：640 件を照合し，こちらの欠け 0 件，基準の欠け 0 件，None の不一致 0 件，差の最大 0.0（許容 1/2940）．
  - G2：960 件 / 期待 960 件を照合し，不一致 0 件．
  - G3：80 件を照合し，不一致 0 件．
  - G4：違反 0 件．
- H-J1（`device_probe_d12`，a = 0.7，R = 1000，L = 100）：機械的な判定は「支持」．

| 種 | hit（R = 1） | hit（R = 1000，L = ∞） | hit（R = 1000，L = 100） | ρ |
|---|---|---|---|---|
| 0 | 0.5310 | 0.3731 | 0.4752 | 0.6466 |
| 1 | 0.5245 | 0.3694 | 0.4772 | 0.6952 |
| 2 | 0.5279 | 0.3980 | 0.4789 | 0.6230 |
| 3 | 0.5364 | 0.4105 | 0.4837 | 0.5811 |
| 4 | 0.5228 | 0.3837 | 0.4663 | 0.5941 |

- 記録：全ての構成の a = 0.7・R = 1000 の ρ（種の最小〜最大）と contacted・wasted（種の平均．L = ∞ / 0 / 1 / 10 / 100 の順）．`centroid_probe_k150`・`device_probe_d30` は全ての値が flood_score と同じ．

| 構成 | ρ（L = 0） | ρ（L = 1） | ρ（L = 10） | ρ（L = 100） | contacted | wasted |
|---|---|---|---|---|---|---|
| multi_centroid | 0.725〜0.811 | 0.725〜0.811 | 0.721〜0.792 | 0.625〜0.691 | 1.94 / 1.96 / 1.96 / 1.96 / 1.96 | 0.55 / 0.55 / 0.55 / 0.55 / 0.56 |
| flood_score | 1.000〜1.000 | 0.998〜1.000 | 0.977〜0.988 | 0.870〜0.883 | 20.84 / 29.17 / 29.16 / 29.08 / 28.24 | 5.77 / 8.10 / 8.10 / 8.09 / 7.92 |
| centroid_probe_k75 | 0.879〜0.924 | 0.879〜0.924 | 0.858〜0.914 | 0.762〜0.802 | 20.77 / 28.40 / 28.39 / 28.31 / 27.55 | 5.75 / 7.88 / 7.88 / 7.88 / 7.72 |
| centroid_probe_k30 | 0.824〜0.898 | 0.824〜0.898 | 0.807〜0.875 | 0.702〜0.761 | 16.90 / 19.62 / 19.62 / 19.59 / 19.31 | 4.68 / 5.45 / 5.45 / 5.45 / 5.41 |
| device_probe_d24 | 0.897〜0.943 | 0.897〜0.943 | 0.881〜0.930 | 0.784〜0.816 | 20.63 / 23.91 / 23.91 / 23.88 / 23.57 | 5.70 / 6.61 / 6.61 / 6.61 / 6.58 |
| device_probe_d12 | 0.681〜0.794 | 0.681〜0.794 | 0.670〜0.789 | 0.581〜0.695 | 12.00 / 12.00 / 12.00 / 12.00 / 12.00 | 3.33 / 3.32 / 3.32 / 3.33 / 3.35 |

- E-2（`device_probe_d12`，a = 0.7，R = 1 → 1000，L = 0．種 0〜4）：残る低下は 111・94・113・118・120 問，回復は 353・362・269・252・289 問．件数の増分は (iii) が残る低下と同じ値で，そのうち候補外が +173・+147・+170・+176・+185，上位 m 外が −62・−53・−57・−58・−65．(i)・(ii)・(iv) の増分は全ての種で 0．
- 遷移表（a = 0.7，種の和，各 14,700 問．行は R = 1・L = ∞ の区分，列は R = 1000 の区分．R = 1 の (ii)・(iv) は 0 件．(i) → (i) は全てで 4,398 件）：
  - `device_probe_d12`：L = ∞ は hit → hit 5,462・→ (ii) 2,184・→ (iii) 123，(iii) → hit 226・→ (ii) 733・→ (iii) 1,574．L = 0 は hit → hit 7,140・→ (iii) 629，(iii) → hit 73・→ (iii) 2,460．L = 100 は hit → hit 6,911・→ (ii) 281・→ (iii) 577，(iii) → hit 90・→ (ii) 95・→ (iii) 2,348．
  - flood_score：L = ∞ は hit → hit 6,126・→ (ii) 2,403，(iii) → hit 158・→ (ii) 514・→ (iii) 1,101．L = 0 は hit → hit 8,529，(iii) → (iii) 1,773．L = 100 は hit → hit 8,225・→ (ii) 304，(iii) → hit 19・→ (ii) 72・→ (iii) 1,682．
  - multi_centroid：L = ∞ は hit → hit 3,360・→ (ii) 1,392・→ (iv) 159，(iii) → hit 145・→ (ii) 1,525・→ (iii) 3,635・→ (iv) 86．L = 0 は hit → hit 4,572・→ (iv) 339，(iii) → (iii) 5,391．L = 100 は hit → hit 4,410・→ (ii) 186・→ (iv) 315，(iii) → hit 25・→ (ii) 190・→ (iii) 5,169・→ (iv) 7．
- 計画からの逸脱：無し（backlog への新しい記録は無い）．

### Iteration 16 実行済み：分析・考察（2026-10-16．research-cycle の phase 3．判定：採用）

- 注記: rc-evaluator は分析を終えたが，途中の Bash の呼び出しが `Unknown tool: Bash` で失敗し，ファイルへ書き込めなかった．この節は，オーケストレータが rc-evaluator の戻り値を書き写したものである．数値は `analysis_report.md` の表から取った．(ii) の件数（2917 → 376），稼働中の正解の問の数（14700 − 4398 = 10302），残る低下 556 問（111 + 94 + 113 + 118 + 120 ＝ 候補外 851 − 上位 m 外 295），device_probe_d12 の低下 2081 問（遷移表の 2184 + 123 − 226）は，オーケストレータが report で確かめた．分析は終わっていたので，B41 (b) の blocked にはしなかった．

**変更**：新しいオフラインの CLI `atrium churn-join-eval` で，メンバー表に参加の通知（遅れ L）を足した（実装 `b2911be`，事前登録 `bbb2cc4`，結果 `5af19f2`）．config.yaml・データ・シャード・既存の routing の挙動は変えていない．事前登録の規則・閾値は，結果を見て変えていない．

**正しさの確認**：G1〜G4 は全て通過した（G1 は 640 件で差の最大 0.0，G2 は 960 件で不一致 0 件，G3 は 80 件で不一致 0 件，G4 は違反 0 件）．

**結果と判定**
- H-J1：機械的な判定は「支持」．ρ は 0.6466・0.6952・0.6230・0.5811・0.5941（平均 0.628，標準偏差 0.045）．最小値は閾値 0.5 を 0.081 上回る．種の和で計算した ρ は 0.631 である．
- **このイテレーションの結論：採用**．

**分析**

事実（記録とコードの規則から確かめたもの）
1. **回復は種の間の揺れより大きい**．device_probe_d12 の L = 100 と L = ∞ の hit の差は，種ごとに 0.1021・0.1078・0.0809・0.0732・0.0826 である．L = ∞ の hit の種の間の幅（0.369〜0.411，0.041）の 1.8〜2.6 倍ある．Iteration 15 の H-C2 の差（種の間の幅の 1/3〜1/5）とは逆で，信号として読める．
2. **見えなさの減り方は，時刻表の概算と一致した**．(ii) は種の和で 2917 → 376 件である．正解が稼働中の 10,302 問に対する割合は 0.283 → 0.0365 で，87.1% 減った．概算は 0.285 → 0.036（87.4% 減）だった．L = 10 は 48 件（0.0047．概算は 0.004）である．flood_score の ρ（L = 100）は 0.870〜0.883 で，概算から求めた 1 − 0.036/0.285 = 0.874 とほぼ同じである．
3. **L = 0 で残る低下は，構造上，離脱済みのデバイスが表に残ることだけによる**．
   - R = 1000・L = 0 の表は，`stale_view` に区間 (u(t), t] の参加を足したものである．このため，時刻 t に稼働中の全ノードを含む．
   - R = 1 の表（稼働中の集合そのもの）との違いは，離脱したのに表に残るノードだけである．
   - device_probe_d12 で残る 556 問（種ごとに 111・94・113・118・120）は，全て (iii) の増分である．候補外は +851 件，上位 m 外は −295 件だった．
   - 12 枠のうち，離脱済みのデバイスが 3.32 枠を取る．これは 12 × 8.10/29.17 = 3.33 とほぼ等しい．1 段目の得点は，稼働の有無と無関係に，離脱済みのデバイスを表の中の割合のまま選んでいると読める（平均の一致による推測）．
   - その分，稼働中の候補が減る．枠を争う相手として増えたのは，離脱済みのデバイスだけである．
4. **L = 0 の回復は，probe の予算が小さい方式ほど小さい**．種の和の ρ（L = 0）は次のとおりである．flood_score 1.000，device_probe_d24 0.917，centroid_probe_k75 0.898，centroid_probe_k30 0.869，multi_centroid 0.759（(iv) は 245 → 339 件），device_probe_d12 0.733．
5. **回復はおおむね 2 つの因子の積で書ける**（種の和）．式は ρ(L) ≈ ρ(0) × (1 − n_ii(L)/n_ii(∞)) である．L = 100 の予測と実測は次のとおりである．device_probe_d12 0.638 / 0.631，device_probe_d24 0.799 / 0.794，centroid_probe_k75 0.782 / 0.779，multi_centroid 0.661 / 0.661．見えなさの因子は方式に依らない．
6. **費用**
   - flood_score は L = ∞ → 0 で contacted が 20.84 → 29.17（+40%）になった．内訳は，稼働中のノードが +6.00 台，離脱済みのノードが +2.33 台である．無駄な問い合わせの割合は 0.277 → 0.278 で，変わらない．
   - device_probe_d12 は contacted が 12.00 のまま，wasted が 3.33 → 3.32 である．probe の数を増やさずに，低下の 73% が戻る．
7. **Iteration 15 の読みへの補足**
   - device_probe_d12 の「hit → (iii)」の移りは，L = ∞ で 123 件，L = 0 で 629 件である．
   - 区分は「見えなければ (ii)」が先に決まる．このため，L = ∞ では枠を取られる損失が (ii) の下に隠れていた．
   - device_probe_d12 の低下（2081 問）のうち約 27% は，見えなさではなく枠を取られることによる．

推測（未確認）
- a = 0.9・0.5 でも，種の平均の ρ（L = 100）は 0.692・0.615 で，同じ傾向である．判定は a = 0.7 の 1 点による．

**想定外の挙動**：無し（オフラインの評価のため，言語崩れ・発散・OOM は該当しない）．

**学び**
- 古いメンバー表による hit の損失は，「稼働中なのに見えない」と「離脱済みなのに見える」の 2 つの因子に分かれ，回復はおおむね積で書ける．前者は方式に依らず，時刻表だけで見積もれる．後者は probe の予算（D・K）が小さい方式ほど効く．
- 参加の通知は，device_probe_d12 では probe の数を増やさずに効く．flood_score では，全ての回復の代わりに問い合わせが 40% 増える．
- 損失の区分に優先順があるため，1 つの原因を除くと，隠れていた別の原因が現れる．原因の大きさは，原因を 1 つずつ除いた反実仮想（今回の L = 0 のような）で測る．

**限界**
- オフラインの評価で，実機の再生は行っていない．
- L の刻みは問の数で，秒への換算は推測である．
- 参加した後に離脱したノードも，次の更新まで表に残す仮定である（B45 (c)）．
- 判定は a = 0.7 の 1 点，種 5 個による．

**次の一手**（backlog B46 [auto-decided]）：離脱の通知の遅れ `churn_eval.leave_notice_delay` を振る．参加の通知は L = 100 に固定する．

## Iteration 15: 二段の方式の参加・離脱への頑健さのオフライン評価

### 調査・計画（2026-10-16．research-cycle の phase 1）

- 注記: rc-researcher は計画を確定したが，最後の段でツールの呼び出しが失敗し，ファイルへ書き込めなかった．この節は，オーケストレータが rc-researcher の戻り値を書き写したものである（内容は変えていない）．
- 経緯: backlog B39 で人間が選択肢 1（負荷の系列〔Iteration 4〜14〕を閉じて RQ の研究へ戻る）を選んだ．config.yml の levers は使い切っているので，新しいレバーを levers の末尾に足した（backlog B40 [auto-decided]）．

**調査で分かったこと**（出典は検索結果の抜粋で確かめた範囲．年と書誌は一部が未確認）

- 選択的検索の頑健さ: Kim, Y.「Robust Selective Search」（CMU の博士論文，2019．Hendriksen ら「Efficient Session Retrieval Using Topical Index Shards」の参考文献から確認）．
- 分散した選択的検索の負荷の偏り: Kulkarni・Callan「Efficient distributed selective search」．
- 離脱したノードへの要求: Rhea ら「Handling Churn in a DHT」（USENIX）．離脱下では要求が抜けたノードへ頻繁に送られることと，迂回できる経路の価値を論じている．
- P2P の離脱の実測: Stutzbach・Rejaie「Understanding Churn in Peer-to-Peer Networks」．
- 分散したベクトル検索の低ファンアウトのルーティング:「Semord: Learned Semantic-Preserving Placement and Low-Fanout Routing for Distributed Vector Search」（arXiv）．問い合わせる peer の数を 60% 以上減らし，再現率を 15% 以上上げたと報告している．
- 連合 RAG の総説（ACL Anthology「Federated Retrieval-Augmented Generation: A Systematic ...」）と RAGRoute: 検索結果の範囲では，データ源の離脱下でのルーティングの評価は見当たらなかった（網羅的には確かめていない）．
- 本リポジトリの空白: RQ-A で中心になった二段の方式（centroid_probe・device_probe）は，RQ-C（EQ7a・EQ7b）で評価していない．EQ7a で「表の更新の後に参加したノードが見えないことが原因」とした推測も未検証である．

**仮説**: 二段の方式は，2 段目で返事のあった受信箱の中から選ぶので，最後の m 個の枠を離脱済みの受信箱に取られない．このため，メンバー表が古くなったときの hit の相対的な低下は multi_centroid より小さい．

**単一レバー**: 新しいオフライン評価の CLI `atrium churn-cascade-eval`（`src/atrium/churn_cascade_eval.py`）を 1 つ足す（levers の `churn_eval.methods`）．config.yaml・データ・シャード・既存の routing の挙動は変えない．

- `src/atrium/churn_cascade_eval.py`: `churn_eval` の `simulate_availability`・`stale_view`・`summarize_runs`，`device_probe_eval` の `device_index_of_inbox`・`device_scores`，`cascade_eval` の採点を再利用する．
- `src/atrium/cli.py`: `cmd_churn_cascade_eval` を `cmd_churn_eval` と同じ形で足す．
- `scripts/tasks/remote.sh`: `churn_cascade_eval` のサブコマンドを足す．
- `tests/test_churn_cascade_eval.py` を足す．

**二段の方式の離脱下の規則**（事前登録）

1. 1 段目は multi_centroid（C = 32）の得点で，見えている受信箱だけを採点する．centroid_probe は見えている受信箱の上位 K 個を候補にする．device_probe は見えている受信箱の得点をデバイスごとに最大値でまとめ，上位 D 台に載る全ての受信箱を候補にする．
2. 候補の載るデバイスへ probe を送る．
3. 返事のあった（実際に稼働中の）デバイスの候補の中から，2 段目の密ベクトルの得点で上位 m = 2 個を選ぶ．
4. 返事の無かったデバイスの分は補わない（実機の churn の「返事のあった分で続ける」に合わせる）．
5. 問い合わせたノードは probe したデバイスとし，そのうち離脱していたノードを無駄な問い合わせとして数える．
6. 同点の扱いは `device_probe_eval` と同じ規則にする．

**条件**: EQ7a と同じ．稼働率 a ∈ {1.0, 0.9, 0.7, 0.5}，更新間隔 R ∈ {1, 10, 100, 1000}，時刻表の種 5 個，`experiment.seed` = 12，配置は `results/20261009_eq5_b1/placement.json`，問は test の 2,940 問．評価する構成は centroid_probe の K = 75・30 と device_probe の D = 24・12 で，対照として flood_score と multi_centroid を同じ表に出す．

**追加の集計**: hit を失った問を (i) 正解のノードが離脱している，(ii) 正解のノードは稼働中だがメンバー表で見えていない，(iii) 見えていて稼働中だが選ばれない，(iv) 1 段の方式で離脱済みの受信箱が枠を占めた，の 4 つに分ける．

**退行ゲート**（1 つでも通らなければ判定に進まず，原因を調べて記録する）

- G1: a = 1 の hit@2 が，4 構成とも `results/20261015_iter7_device_probe_eval/metrics.json` の test の値と 5e-4 以内で一致する．
- G2: flood_score・multi_centroid の (a, R, 種) ごとの hit・contacted・wasted が，`results/20261012_eq7a_churn/metrics.json` の `runs` と 1/2940 以内で一致する．
- G3: device_probe の D = 30（全台）と centroid_probe の K = 150 が，全ての実行で flood_score と同じ値になる．
- G4: 分解の (i)〜(iv) と hit の和が，全ての実行で問の数に等しい．

**判定**

- H-C2（主）: a = 0.7 で R = 1 → 1000 としたときの hit@2 の相対的な低下（1 − hit(R=1000) / hit(R=1)）が，device_probe（D = 12）で multi_centroid より 5 個の種のすべてで小さければ「支持」，そうでなければ「支持されない」．
- H-C3（記録）: D = 24，K = 75・30 の相対的な低下と flood_score との差を種ごとに出す．1 問あたりの問い合わせたノードの数と，無駄な問い合わせの数も出す．
- E-1（EQ7a の推測の検証）: flood_score の a = 0.7 で，正解が稼働中の問に限った hit@2 の R = 1 → 1000 の低下のうち，(ii) の増分で説明される割合が 0.8 以上なら「表の更新の後に参加したノードの見えなさが主因」と確かめたとする．

**成功条件**: G1〜G4 を通過し，H-C2 と E-1 を機械的に判定して記録すること．評価のためのレバーなので，支持・不支持のどちらでも成果物として採用する．計算は決定的で，揺れは時刻表の種の間だけにある．EQ7a の種の間の相対的な低下の幅（約 ±0.05）より小さい差は，差として読まない．

**手順と所要時間**: 実装とテストに約 2〜3 時間．事前登録（この節）を実行の前に push し，制御点のコンテナで 1 回だけ実行する（10 分未満の見込み．EQ7a は 50 秒）．出力は `results/<日付>_iter15_churn_cascade/`（`metrics.json`，`analysis_report.md`）．実機は使わない（EQ7b で flood_score・multi_centroid のオフラインの規則と実機の hit@2 が全 22 回で小数 4 桁まで一致したため）．

**限界**

- 実機の質問者の部分的な失敗を許す処理（`src/atrium/requester.py` の `_tolerant`．357 行付近）が，centroid_probe・device_probe の probe の失敗にも効くかは確かめていない．効かない場合，H-C2 の結果は「返事のあった分で続ける」と仮定した上限になる．
- オフラインと実機の一致を確かめたのは flood_score・multi_centroid だけで，二段の方式の離脱下の実機での再生は行わない（次の候補）．
- EQ7a と同じく，メールの時間的な到着・削除は再現しない．回答の正答率と待ち時間は測らない．
- 要レビューは backlog B40．

### 事前登録（2026-10-16．実装の後，実行の前に commit・push する．結果を見て変えない．実装は commit `01774a2`）

調査・計画の節の規則を，実行の前にそのまま固定する．計画からの変更と補足は backlog B41・B42 の決定に基づく．

**評価**: `atrium churn-cascade-eval`（`src/atrium/churn_cascade_eval.py`）を制御点のコンテナで 1 回だけ流す．出力名は `20261016_iter15_churn_cascade_eval` とする（計画の `<日付>_iter15_churn_cascade` から変更．B42）．

```bash
ssh wafl-ctrl5 'pgrep -af chain.sh || echo NO_CHAIN'   # 連続実行が動いていないことを確かめる
bash -c 'source scripts/tasks/lib.sh && sync_to_control && open_registry_tunnel && publish_images'
bash scripts/tasks/remote.sh churn_cascade_eval 20261016_iter15_churn_cascade_eval 20261009_eq5_b1 20261015_iter7_device_probe_eval 20261012_eq7a_churn
rsync -az wafl-ctrl5:<REMOTE_DIR>/results/20261016_iter15_churn_cascade_eval/ results/20261016_iter15_churn_cascade_eval/
```

**条件**: 調査・計画の「条件」のとおり（a ∈ {1.0, 0.9, 0.7, 0.5}，R ∈ {1, 10, 100, 1000}，種 5 個，`experiment.seed` = 12，m = 2，C = 32，test 2,940 問）．評価する構成は `centroid_probe_k75`・`centroid_probe_k30`・`device_probe_d24`・`device_probe_d12` で，対照は `multi_centroid`・`flood_score` である．G3 のために `centroid_probe_k150`・`device_probe_d30` も流す（K と D は配置の受信箱の数とデバイスの数から決める）．

**規則の実装上の補足**（調査・計画の 1〜6 を具体化したもの）
- 同点の扱い: centroid_probe は受信箱の番号の小さい方を先にする（stable な並べ替え．`cascade_eval` と同じ）．device_probe はデバイスの番号の小さい方を先にする．デバイスの番号は受信箱の名前の中で初めて現れた順で，実機の `top_devices` と同じ規則である．2 段目の順位は，正解と同点の受信箱を正解より上に数える（`route_under_churn` と同じ）．
- デバイスの番号（初出順）とノードの番号（`placement.nodes` の順）は対応表で結ぶ．
- `contacted` は probe を送ったノードの数，`wasted` はそのうち離脱していたノードの数とする．本照会は数えない．

**退行ゲート**（1 つでも通らなければ H-C2・E-1 を判定せず，原因を調べて記録する）
- G1: a = 1 の 4 構成の hit@2 が，全ての (R, 種) で Iteration 7 の test の値（`device_probe_d24` 0.783673，`device_probe_d12` 0.682993，`centroid_probe_k75` 0.761224，`centroid_probe_k30` 0.690476）と 5e-4 以内で一致する．
- G2: multi_centroid・flood_score の (a, R, 種) ごとの hit・contacted・wasted の**すべて**が，EQ7a の `runs` と 1/2940 以内で一致する．160 件のすべてを照合する（B42）．
- G3: `centroid_probe_k150`・`device_probe_d30` が，全ての実行で flood_score と `n_hit`・`contacted`・`wasted` において完全に一致する．
- G4: 全ての実行で，`n_hit` と (i)〜(iv) の件数の和が問の数に等しい．また，二段の方式の (iii) の内訳 2 区分の和が (iii) に等しい．

**判定**
- H-C2: 調査・計画の規則のとおりとする．相対的な低下は `churn_eval.judge_hc1` と同じ式（1 − hit(R=1000) / hit(R=1)）で求める．
- E-1: 件数で求める．種ごとの割合は「(ii) の件数の R = 1 → 1000 の増加 ÷ hit の件数の R = 1 → 1000 の減少」とする．時刻表は R に依らないので，正解が稼働中の問の数は R で変わらない．このため，この比は計画の「正解が稼働中の問に限った hit@2 の低下のうち (ii) の増分で説明される割合」に等しい（出力の `gold_online_same` で確かめる）．5 個の種の**すべて**で 0.8 以上なら「確かめた」とする．減少が 0 以下の種は不成立とする．種の和の比（Σ 増加 ÷ Σ 減少）は記録として出すだけで，判定には使わない（B41）．
- 記録（判定に使わない）: 二段の方式の (iii) を「候補に入らない」と「候補に入ったが上位 m 個に入らない」に分けた件数（B41），H-C3 の値．

**実装の検査**（commit `01774a2`）
- `tests/test_churn_cascade_eval.py` の 19 件は通った．全体の pytest は 377 件が通り，1 件が失敗した．ruff と mypy は通った．
- 失敗した `tests/test_node_workers.py::test_serve_workers_answers_from_every_process_and_stops_on_sigterm` は，プロセスの起動と SIGTERM を扱うテストで，今回の変更の対象外である．全体と単独の実行を合わせると 6 回中 2 回失敗しており，結果が不安定である．`4608ca5` でも同じかは確かめていない．

**限界の補足**（B40 (a) を読んだ結果．実装は変えていない）
- `config.py` の `CHURN_ROUTINGS` には centroid_probe・device_probe が入っていない．このため，今の `experiment.churn` では二段の方式を実機で再生できない．
- `requester.py` の `_probe` は `_gather_requests` を通るので，churn の設定を二段の方式に許せば，probe の失敗は構造上許される．
- 返事のあった候補が m 個より少ない問では，`select_among` が離脱した候補にも本照会を送る．hit には影響しない．

### 実装・実験（2026-10-16．research-cycle の phase 2．数値の規則の機械的な出力のみ．解釈・判定は phase 3）

- phase 2 の委託は 2 回中断した．1 回目は `Unknown tool: Bash` で Bash が使えずに止まった．2 回目は近接コードを読んだ後，実装の前で止まった．どちらもコードの変更・commit・実験は行っていない．
- 実装：commit `01774a2`（`src/atrium/churn_cascade_eval.py`，`tests/test_churn_cascade_eval.py`，`scripts/remote/churn_cascade_eval.sh`，`cli.py` の `churn-cascade-eval`，README・d0001・d0003・d0004）．事前登録：commit `ad986d6`．結果：commit `6a7cbd8`（`results/20261016_iter15_churn_cascade_eval/`．`metrics.json`・`analysis_report.md`・`run.log`）．
- 検査：`tests/test_churn_cascade_eval.py` の 19 件は通過した．全体の pytest は 377 件が通過し，1 件が失敗した．ruff・mypy は通過した．失敗した `tests/test_node_workers.py::test_serve_workers_answers_from_every_process_and_stops_on_sigterm` は今回の変更の対象外で，6 回中 2 回失敗する不安定なテストである（`4608ca5` での挙動は未確認）．
- 実行：制御点で連続実行が動いていないこと（`NO_CHAIN`）を確かめてから publish した（243 秒．イメージの版は `ad986d6a2ac3-dirty`．dirty は `.claude/` の未コミットの変更と未追跡のファイルによる）．`remote.sh churn_cascade_eval` は終了コード 0，pull を含めて 302 秒，評価の本体は 14.6 秒である．`run.log` の警告は faiss の k-means の「学習点が少ない」の警告で，EQ7a と同じ関数による（G2 は完全に一致した）．
- 退行ゲート：全て通過した．
  - G1：4 構成の差の最大は全て 0.0（許容 5e-4）．
  - G2：160 件を照合し，欠けは 0 件．hit・contacted・wasted の差の最大は全て 0.0（許容 1/2940 = 0.00034）．
  - G3：`centroid_probe_k150`・`device_probe_d30` の 160 件で，flood_score との不一致は 0 件．
  - G4：違反は 0 件．
- H-C2（a = 0.7，R = 1 → 1000 の hit@2 の相対的な低下）：機械的な判定は「支持」．

| 種 | device_probe_d12 | multi_centroid | 差 |
|---|---|---|---|
| 0 | 0.2972 | 0.3145 | −0.0172 |
| 1 | 0.2957 | 0.3211 | −0.0254 |
| 2 | 0.2461 | 0.2622 | −0.0161 |
| 3 | 0.2346 | 0.2546 | −0.0199 |
| 4 | 0.2661 | 0.2784 | −0.0123 |

- H-C3（記録）：flood_score は 0.2980，0.3099，0.2398，0.2134，0.2548．centroid_probe_k75 は 0.2924，0.3061，0.2428，0.2246，0.2567．centroid_probe_k30 は 0.3020，0.3093，0.2360，0.2277，0.2643．device_probe_d24 は 0.2972，0.3099，0.2389，0.2170，0.2548．
- E-1（flood_score，a = 0.7，R = 1 → 1000）：機械的な判定は「確かめた」．種の和の比は 1.2993（記録）．全ての種で `gold_online_same` は真である．割合は全ての種で 1 を超えている．

| 種 | hit の減少（問） | (ii) の増加（問） | 割合 |
|---|---|---|---|
| 0 | 514 | 653 | 1.2704 |
| 1 | 528 | 689 | 1.3049 |
| 2 | 410 | 513 | 1.2512 |
| 3 | 364 | 497 | 1.3654 |
| 4 | 429 | 565 | 1.3170 |

- hit を失った問の分解（a = 0.7，種の和，14,700 問．順に hit，(i)，(ii)，(iii)〔候補外／上位 m 外〕，(iv)）
  - R = 1：multi_centroid 4911，4398，0，5391，0．flood_score 8529，4398，0，1773，0．centroid_probe_k75 8326，4398，0，1976〔430／1546〕，0．centroid_probe_k30 7571，4398，0，2731〔1850／881〕，0．device_probe_d24 8524，4398，0，1778〔9／1769〕，0．device_probe_d12 7769，4398，0，2533〔1348／1185〕，0．
  - R = 1000：multi_centroid 3505，4398，2917，3635，245．flood_score 6284，4398，2917，1101，0．centroid_probe_k75 6123，4398，2917，1262〔318／944〕，0．centroid_probe_k30 5542，4398，2917，1843〔1322／521〕，0．device_probe_d24 6277，4398，2917，1108〔18／1090〕，0．device_probe_d12 5688，4398，2917，1697〔991／706〕，0．
- 1 問あたりの問い合わせたノード／うち離脱していたノード（a = 0.7，種の平均）：R = 1000 で multi_centroid 1.94／0.55，flood_score 20.84／5.77，centroid_probe_k75 20.77／5.75，centroid_probe_k30 16.90／4.68，device_probe_d24 20.63／5.70，device_probe_d12 12.00／3.33．

### Iteration 15 実行済み：分析・考察（2026-10-16．research-cycle の phase 3．判定：採用）

- 注記: rc-evaluator は分析を終えたが，ツールの呼び出しが失敗してファイルへ書き込めなかった．この節は，オーケストレータが rc-evaluator の戻り値を書き写したものである．rc-evaluator が未確認とした 2 点（E-1 の遷移の論法の前提，(iv) の反実仮想）は，オーケストレータがコードで確かめて反映した．

**変更**：新しいオフラインの CLI `atrium churn-cascade-eval` を足した（commit `01774a2`）．事前登録は `ad986d6`，結果は `6a7cbd8`（`results/20261016_iter15_churn_cascade_eval/`）．config.yaml・データ・シャード・既存の routing の挙動は変えていない．事前登録の規則・閾値は，結果を見て変えていない．

**正しさの確認**：G1〜G4 は全て通過した．G1・G2 の差の最大は全て 0.0（G2 は 160 件），G3 の不一致は 0 件，G4 の違反は 0 件である．

**結果と判定**
- H-C2（主）：機械的な判定は「支持」．ただし，差は成功条件で「差として読まない」とした大きさである（事実 1）．
- E-1：機械的な判定は「確かめた」．ただし，比は「割合」としては読めない（事実 4）．主因であることは，問ごとの遷移の形で別に確かめた（事実 5）．
- **このイテレーションの結論：採用**．成功条件（G1〜G4 を通過し，H-C2・E-1 を機械的に判定して記録する）を満たした．評価のためのレバーなので，支持・不支持によらず採用とする規則である．

**分析**

事実（記録とコードから確かめたもの）
1. **H-C2 の差は，向きは 5 種でそろうが，種の間の揺れより小さい**．種ごとの差（dp12 − multi_centroid）は −0.0172・−0.0254・−0.0161・−0.0199・−0.0123（平均 −0.0182）である．種の間の相対的な低下の幅（最大 − 最小）は，multi_centroid 0.067，dp12 0.063，flood_score 0.097 で，差の 3〜5 倍ある．成功条件の「EQ7a の種の間の幅（約 ±0.05）より小さい差は差として読まない」に当たる．このため，支持は「向きが 5 種でそろった」という意味に限る（EQ7a の H-C1 と同じ読み方）．
2. **二段の方式の低下は flood_score と同じ程度である**．種の和の相対的な低下（1 − Σhit(R=1000) ÷ Σhit(R=1)）は次のとおり．flood_score 0.2632，device_probe_d24 0.2636，centroid_probe_k75 0.2646，device_probe_d12 0.2679，centroid_probe_k30 0.2680，multi_centroid 0.2863．二段の方式は全て flood_score との差が 0.005 以内である．dp12 − flood_score は種ごとに −0.014〜+0.021 で，符号がそろわない．
3. **仮説の仕組み（離脱済みの受信箱に枠を取られない）は働いているが，その効果は小さい**．二段の方式の (iv) は，全ての実行で 0 件である．multi_centroid の (iv) は，R = 1 で 0 件，R = 1000 で 245 件だった．`single_stage_breakdown` の (iv) は「見えていて稼働中の受信箱の中で，正解の順位が m 以内」の問である．したがって，離脱済みの受信箱を候補から除けば，(iv) は定義により全て hit になる．このときの multi_centroid の低下は 1 − (3505 + 245) ÷ 4911 = 0.2364 で，0.2863 から 0.050 下がり，dp12 の 0.2679 を下回る．multi_centroid と二段の方式の差（約 0.02）は，(iv) で全て説明できる大きさである．
4. **E-1 の比が全ての種で 1 を超えたのは，比の定義による**．flood_score では，(i) は R によらず 4398 件，(iv) は 0 件である．このため，「(ii) の増加 ＝ hit の減少 ＋ (iii) の減少」が恒等的に成り立つ（種の和で 2917 ＝ 2245 ＋ 672）．比の 1 を超える分 0.2993 は「(iii) の減少 ÷ hit の減少」である．R = 1 で (iii) だった問が R = 1000 で (ii) に移ると，hit が減らなくても分子が増える．判定は書き換えない．
5. **問ごとの遷移で数えると，R = 1 の hit の損失は全て (ii) による**（コードで確かめた）．根拠は次の 3 点である．
   - `stale_view` は R = 1 では各問の時点の状態をそのまま返す．このため，R = 1 の見えている受信箱は，稼働中の受信箱と一致する．
   - flood_score の候補は「見えていて稼働中」の受信箱である（`route_under_churn`）．時刻表は R によらないので，R = 1000 の候補は R = 1 の候補の部分集合になる．候補が減るので，正解の順位の数字は大きくならない．
   - このため，「R = 1 で hit → R = 1000 で (iii)」の移りは起きない．(i) の問も R で変わらない．
   
   問の数を次のように置く．x は hit → (ii)，y は (iii) → (ii)，z は (iii) → hit である．このとき x − z = 2245，x + y = 2917，y + z = 672 となり，x は 2245〜2917（z は 0〜672）である．EQ7a の推測（表の更新の後に参加したノードが見えないことが原因）は，flood_score について確かめられた．
6. **稼働中の正解が見えない割合は，全ての方式の低下とほぼ同じ大きさである**．正解が稼働中の問は 14,700 − 4,398 = 10,302 問で，そのうち R = 1000 で見えない問の割合は 2917 ÷ 10302 = 0.283 である．これは，全ての方式の相対的な低下（0.263〜0.286）とほぼ同じ大きさである．
7. **問い合わせたノードのうち，離脱していたノードの割合は，どの方式も約 0.28 である**（R = 1000．multi_centroid 0.55 ÷ 1.94，flood_score 5.77 ÷ 20.84，dp12 3.33 ÷ 12.00）．二段の方式が減らすのは，問い合わせる数そのもの（dp12 は flood_score の約 0.58 倍）であって，無駄な問い合わせの割合は減らさない．

推測（上の事実と矛盾しないが，未確認のもの）
- hit の低下の大部分は，方式によらない「稼働中の正解が見えない確率」で決まると読める．方式の差は，その上の小さな加減に当たる．事実 6 は全体の数の一致で，見えなさと各方式の hit が独立かどうかは確かめていない．

**想定外の挙動**：E-1 の比が全ての種で 1 を超えた（事実 4．比の定義による）．判定には影響しなかった．言語崩れ・発散・OOM は該当しない（オフラインの評価のため）．

**学び**
- メンバー表が古いときの hit の低下は，どの方式でもほぼ「稼働中の正解が見えない確率」で決まる（a = 0.7，R = 1000 で 0.283）．二段の方式は枠を取られない（(iv) = 0）が，その差は種の間の揺れより小さい．頑健さを上げるには，選び方よりも見え方（参加の伝わり方）を変える必要がある．
- 「(ii) の増加 ÷ hit の純減」の形の比は，ほかの区分から (ii) への移りを含むので，1 を超えうる．損失の原因の割合を事前登録するときは，R = 1 の hit に限った問ごとの遷移で数える規則にする．

**限界**
- 実機の `_tolerant` が二段の方式の probe の失敗にも効くかは，確かめていない．`CHURN_ROUTINGS` に centroid_probe・device_probe が無く，今の設定の検査では併用できない．
- 実機の `select_among` は，返事のあった候補が m 個より少ない問では，離脱した候補にも本照会を送る．今回の wasted は probe だけを数えたので，これを含まない（事前登録の規則どおり）．
- 二段の方式の離脱下の実機での再生は行っていない．
- 事実 5 の x は，件数の連立から範囲で求めた値である．問ごとの遷移は出力していない．
- 判定は a = 0.7 の 1 点による．
- 不安定なテスト（`tests/test_node_workers.py::test_serve_workers_answers_from_every_process_and_stops_on_sigterm`．6 回中 2 回失敗）は，今回の変更の対象外として別件にした（backlog B44）．

**次の一手**（backlog B43 [auto-decided]）：参加を通知する形のメンバー表の変種を，オフラインで評価する（B40 の A5）．レバーの名前と，遅れ L などの規則は，次のセッションの rc-researcher が決める．

## Iteration 14: 質問者の検索要求の本文を問ごとに 1 回だけ符号化したときの処理量

### 調査・計画（2026-10-16．research-cycle の phase 1）

**レバーの由来**：backlog B37 [auto-decided]（Iteration 13 は採用）．config.yml の levers 末尾の `requester.retrieve_body: [pre_encoded]`（仮称）を，**config.yaml の新しいキー `experiment.retrieve_body`（`per_request`〔既定．今の挙動〕/ `pre_encoded`）**として確定した（backlog B38）．
依存（uv.lock・イメージの版）・ノードの API・ノードが受け取る本文（バイト単位）・方式の選択・データ・シャード・`cluster`・`node_workers` は変えない．

**事前の測定の方法**（B37 の指示．判定に使わない．スクリプトと出力は `results/20261016_iter14_retrieve_body_summary/prestudy/`）
- Iteration 13 の `prestudy/run_ctrl.sh` と同じ手順：制御点 wafl-ctrl5 の `atrium-full:latest`（2026-10-15 23:48 の build．`apply_pool_assign` を含む）のコンテナ（`--network host`，`/data` は読み取りだけ）で，本物の `atrium node` 30 個（シャードは `/tmp/iter13_prestudy/shards` を読み取りだけで使い回した）と本物の `atrium run`（質問者 1 プロセス）を流した．
  条件は Iteration 13 の事前の測定に **`pool_assign: lean`** を足したもの（600 問，parallel 30，`per_node`・`pre_encoded`・`blocked`，fs と dp12）．作業場所は制御点の `/tmp/iter14_prestudy/`（75 MB．データディレクトリではない）．
- 変種（`run_one.py` の monkeypatch．本番のコードは変えていない）：**cur**（今の最良の構成），**rbody**（retrieve の本文の埋め込みの JSON を配列ごとに 1 回だけ作り，`shard_id`・`k`・`query_id` を差し替えた bytes を `content=` で送る），**rshared**（rbody に加えて probe の pre_encoded の本文と同じ埋め込みの JSON を共有する．問ごとの埋め込みの符号化は 1 回）．
  rbody・rshared は最初の 200 本の本文を `RetrieveRequest(...).model_dump()` の json= の本文とバイト単位で比べ（違えば止める），全て一致した．600 問の `selected_sources`・`top_doc_ids` も cur と 600/600 一致した（`compare_selected.py`）．
- 各変種 3 回（同じ回の中で cur → rbody → rshared を fs・dp12 の順に交互），その後に cur・rshared の py-spy（250 Hz，raw）を 1 回ずつ取った．項目の割り当ては Iteration 13 の `analyze_spy.py` に「retrieve の本文の組み立て」「probe の本文の組み立て」の項目を足したもの（`ctrl5/spy_summary.txt`）．

**事前の測定で分かったこと**（事実）

| 変種（3 回．600 問．失敗 0） | fs の 1 要求の CPU（ms） | 中央値 | fs の問/秒の中央値 | dp12 の 1 要求の CPU（ms） | 中央値 | dp12 の問/秒の中央値 |
|---|---|---|---|---|---|---|
| cur（lean の上の今の最良） | 1.347・1.323・1.325 | 1.325 | 23.10 | 1.490・1.479・1.478 | 1.479 | 47.65 |
| rbody（retrieve だけ使い回す） | 1.312・1.307・1.320 | 1.312 | 23.33 | 1.491・1.437・1.442 | 1.442 | 48.82 |
| **rshared（probe と共有）** | 1.306・1.289・1.330 | **1.306** | **23.53** | 1.398・1.446・1.393 | **1.398** | **50.29** |

- rshared の節約は **dp12 で 0.081 ms（−5.5%．問/秒の比 1.055）**，fs で 0.019 ms（−1.4%．比 1.019）．同じ回の組の比（rshared ÷ cur の問/秒）は dp12 で 1.064・1.011・1.061，fs で 1.035・1.028・0.999 だった．fs の範囲は cur と重なる．rbody は rshared の約半分〜7 割の節約である（probe と共有しない分，問ごとに 1 回多く符号化する）．
- py-spy の主スレッドの標本（cur）で，retrieve の本文の組み立て（`RetrieveRequest` の検証・`tolist`・`model_dump`・httpx の `json=`）は **dp12 7.6%・fs 4.3%**，rshared で dp12 1.5%・fs 0.7% に下がった．probe の本文の組み立ては両方とも 0.7〜0.9% で変わらない．
- lean の上の cur の他の項目（dp12 / fs）：httpx の要求・応答の組み立て 33.0% / 36.5%（大半は `handle_async_request` の下の httpcore・h11・anyio の送受信），anyio 15.5% / 20.8%，h11 9.3% / 11.1%，割り当て（lean）9.3% / 12.3%，**routing（1 段目の `multi_centroid_score`）8.3%** / 0.3%，記録ほか 7.6% / 7.7%，logging 3.1% / 3.4%．
  httpx の `build_request` の下の URL の解析（`_merge_url`・`urlparse`）は dp12 で約 4%．
- **設定キーやコードの差し替えで挙動を変えずに除ける項目の中で，fs・dp12 の両方に効くのは retrieve の本文が最大**（dp12 では routing の 1 段目 8.3% と同じ程度で，routing は dp12 にしか効かない）．routing の 1 段目のベクトル化は浮動小数の和の順が変わり，選択の同一性をバイト単位では保証できない．B37 の選択を変えない．

**調査で分かったこと**（tavily-search）
- 同じ本文を複数の宛先へ送るときに符号化を 1 回にまとめる作りは，gRPC の Go の実装に `PreparedMsg`（v1.21.0 で追加，EXPERIMENTAL．「Marshalled and Compressed object」を作って複数のストリームへ送る）としてある（https://pkg.go.dev/google.golang.org/grpc ．2026-10-16 に確認）．Iteration 11 の `probe_body` と同じ考え方である．
- orjson は json.dumps より速いが，戻り値が bytes で，浮動小数の表記（例：`1e-05` と `1e-5`）が標準の json と違いうる（https://github.com/ijl/orjson ，α-Lyrae「Beware of Performance Pitfalls in Third-Party Python JSON Libraries」https://chr.fan/en/python-json ）．**ノードが受け取る本文をバイト単位で同じに保つ条件と両立しない**ので使わない（表記の差の実例は確かめていない．推測）．

**問い**：(1) retrieve の本文を問ごとに 1 回だけ（probe と共有して）符号化すると，lean の上で実機の dp12 × N = 1 の処理量は見込み（約 1.04 倍）どおり伸びるか．(2) 3 回の範囲の規則では検出できない大きさの効果を，交互に並べた組の比で検出できるか．

**検出の見込み（B37 (a)）**
- 見込み：実機への縮小の率（dp12 は 2 回続けて約 0.6，fs は約 0.8．Iteration 13 の学び）を掛けると，dp12 は 0.081 × 0.6 ≈ 0.049 ms の節約で 1 要求 約 1.18 → 1.13 ms，**処理量の比 約 1.04**．fs は 0.019 × 0.8 ≈ 0.015 ms で **比 約 1.015**．
- Iteration 13 の 3 回の範囲は，dp12 × N = 1 で sk が中央値の −3.2%〜+0.4%，ln が −2.9%〜+2.4%（幅 4〜5%）で，**比 1.04 の差は「範囲が重ならない」規則では検出できない見込み**である．
- 一方で，同じ回の中で隣り合う 2 実行の比（組の比）は Iteration 13 の dp12 × N = 1 で 1.090・1.111・1.093（中央値からの −0.3%〜+1.9%）と揃っていた（連続実行の中の時間の揺れが両方に掛かるため）．fs × N = 1 は 1.161・1.230・1.147（sk の r2 が低い）だった．
- そこで **判定は組の比で行い，主の対象を dp12 × N = 1 に，N = 1 の回数を 5 回に増やす**．5 組の全てで比 > 1 となる確率は，差が無ければ 1/32（片側の符号検定 p = 0.031）．fs × N = 1 は見込みが組の比の揺れ（±1〜4%）より小さいので主にしない．

**仮説**
- **H-R1（主）**：dp12 × N = 1 で，有効な組の全てで pe ÷ pr の処理量の比が 1 を超え，かつ組の比の中央値が 1.02 以上．仕組み：N = 1 は質問者のプロセスが 1 コアに張り付いて律速（Iteration 11〜13 の事実 1）なので，1 要求の質問者の CPU の比の逆数だけ処理量が伸びる．
- **H-R2**：fs × N = 1 で H-R1 と同じ規則が成り立つ（見込み 1.015 なので，成り立たない見込み）．
- **H-R3（記録）**：fs・dp12 × N = 8 の組の比（3 組）．

**単一レバー**：config.yaml の **`experiment.retrieve_body` を `per_request` → `pre_encoded`** と変える．それ以外（方式・D・N・parallel・問・`http_pool: per_node`・`probe_body: pre_encoded`・`sniffio_lookup: blocked`・`pool_assign: lean`・W = 1・依存）は両方の値で同じにする．
- `per_request`（既定）は今の挙動（`_retrieve` がシャードごとに `embedding.tolist()` → `RetrieveRequest` → `model_dump()` → httpx の `json=`）．probe の pre_encoded の埋め込みの JSON の作り方も今のまま．
- `pre_encoded` は，問ごと・検索器ごとに埋め込みの JSON を 1 回だけ作り（`probe_body: pre_encoded` のときは probe の本文と同じ bytes を共有する．事前の測定の rshared），faiss のシャードの retrieve の本文を `{"shard_id":…,"k":…,"embedding":<共有の bytes>,"query_id":…}` の連結で作って `content=` で送る．ノードが受け取る本文は `per_request` とバイト単位で同じ．faiss 以外（埋め込みを送らないシャード）は今の挙動のまま．
- **実装**（phase 2 で行う．事前登録の commit に含める）
  - `src/atrium/config.py`：`ExperimentConfig.retrieve_body: Literal["per_request", "pre_encoded"] = "per_request"`．`config.yaml` に `retrieve_body: per_request` とコメントを足す．
  - `src/atrium/requester.py`：問の処理（`_routing` の前後で `embeddings` を得た直後）で，`probe_body` か `retrieve_body` が `pre_encoded` のときだけ検索器ごとの埋め込みの JSON（`encode_json_like_httpx(embeddings[encoder].tolist())`）を 1 回だけ作る小さな表を作り，`_probe`（今の `encoded_embeddings` の作成をこの表に置き換える）と `_snippets` → `_retrieve` へ渡す．
    `retrieve_body: pre_encoded` かつ faiss のシャードなら，本文を bytes の連結で作り `post_with_retry` に bytes で渡す．`per_request` の経路は今のコードのまま（`retrieve_body: per_request` かつ `probe_body: pre_encoded` のとき，probe の埋め込みの符号化は今と同じ 1 回）．
  - `src/atrium/experiment.py`：`run_meta.json` に `retrieve_body` を残す．
  - テスト（`tests/test_retrieve_body.py`）：既定値が `per_request` であること．**本文のバイト単位の一致**：faiss のシャードで，`shard_id`（記号・非 ASCII を含む文字列）・`k`・`query_id`（文字列と None）・埋め込み（float32 の値，負の値，非常に小さい値〔指数表記になる値〕）を変えて，pre_encoded の bytes が `encode_json_like_httpx(RetrieveRequest(...).model_dump())` と一致すること．
    **全体**：localhost で動かした本物のノード（`create_app` を uvicorn で 1 つ）へ per_request と pre_encoded で retrieve を送り，応答（`docs`）が一致すること．probe と共有したとき（`probe_body: pre_encoded`）にも probe の本文が今と同じ bytes であること．faiss 以外のシャードでは本文が今と同じであること．
  - 文書：`docs/d0002_configuration.md`（`retrieve_body`），`docs/d0004_metrics.md`（`run_meta.json` の `retrieve_body`）．
  - 連続実行：`results/20261016_iter14_retrieve_body_summary/` に `iter14_chain.sh`（`iter13_chain.sh` を写し，`retrieve_body` を `experiment` の直下のキーとして渡す）・`iter14_specs.template.txt`・`iter14_smoke_specs.template.txt`・集計 `iter14_summary.py`（下の規則を機械的に出す．合成の結果で動作を確かめる）．

**固定する構成**：`dataset: enronqa`，`answer_mode: retrieval_only`，m = 2，`http_pool: per_node`，**`probe_body: pre_encoded`**，**`sniffio_lookup: blocked`**，**`pool_assign: lean`**（Iteration 11〜13 の採用の構成），parallel 30（全プロセスの合計），test の全 2,940 問（`question_limit: null`），**`node_workers: 1`**，T4 以来の 30 台 × 5 受信箱の配置，各回の前に deploy し直す．
連続実行の間は制御点で他のコンテナ（事前の測定の `iter14-prestudy` を含む．削除済み）を動かさず commit もしない．依存は変えない．

### 事前登録（2026-10-16．実装の後，実行の前に commit・push する．結果を見て変えない）

**手順 0：実機の動作確認**（連続実行の前に 1 回．判定に使わない）
1. docker の権限の確認：`docker info > /dev/null 2>&1 && echo ok`．ok でなければ 1 回も流さずに止め，backlog に `[needs-human]` を記録する．制御点に `iter14-prestudy` のコンテナが残っていないことを確かめる．
2. `<date>_iter14_smoke_dp12_pe_n1`（`dataset=enronqa answer_mode=retrieval_only question_limit=2 http_pool=per_node probe_body=pre_encoded sniffio_lookup=blocked pool_assign=lean retrieve_body=pre_encoded routing=device_probe routing.probe_d.enronqa=12 parallel=30 requester_procs=1`）を deploy → start → analyze で 1 回流す．続けて同じ条件で `requester_procs=8` を 1 回流す．
3. 次を全て満たすことを確かめる．満たさなければ連続実行を流さず，原因を調べて記録する：失敗 0 問，300 問の `selected_sources` と `top_doc_ids` が Iteration 13 の `dp12_n1_ln_r1` の同じ問と全て一致，`run_meta.json` の `retrieve_body` = pre_encoded・`pool_assign` = lean・`probe_body` = pre_encoded・`sniffio_lookup` = blocked・`http_pool` = per_node・`requester_procs` が仕様どおり，`expert_cpu_util` に 30 台が揃い，`control_cpu_busy` が null でない．
   N = 1 の 1 要求あたりの質問者の CPU が Iteration 13 の dp12 × N = 1 × ln（中央値 1.178 ms）以下か（記録．300 問なので判定に使わない）．

**手順 1：実機の連続実行**（`iter14_specs.template.txt` の `<date>` を実行日にした `iter14_specs.txt` を `iter14_chain.sh` に**絶対パス**で渡す）
1. 環境の揺れの確認（前）：flood_score × N = 1 × parallel 30 × 300 問（`question_limit=2`）× `probe_body: per_request` × `sniffio_lookup: search` × `pool_assign: stock` × `retrieve_body: per_request` を 1 回（anchor_pre．Iteration 7〜13 の anchor と同じ条件）．
2. 主の系列：全て `probe_body: pre_encoded`・`sniffio_lookup: blocked`・`pool_assign: lean`，2,940 問．`retrieve_body` ∈ {per_request（pr），pre_encoded（pe）}．
   - 回 r = 1〜3：fs_n1 → fs_n8 → dp12_n1 → dp12_n8 の順に流す．
   - 回 r = 4〜5：fs_n1 → dp12_n1 だけを流す（N = 1 の組を 5 組にするため）．
   - 各組（同じ回・同じ方式・同じ N の pr と pe）は奇数の回で pr → pe，偶数の回で pe → pr の順にする．
3. 環境の揺れの確認（後）：1 と同じ（anchor_post）．
- 計 34 実行（手順 0 を除く．N = 1 が 20，N = 8 が 12，anchor が 2）．所要は約 3 時間の見込み．deploy の失敗の扱い・失敗率の打ち切りは Iteration 13 と同じ（`iter14_chain.sh`）．

**指標**（Iteration 13 と同じ．`docs/d0004_metrics.md`）：処理量（成功した問の数 ÷（`finished_at` − `started_at`）），e2e_s・probe_s の p50・p95，失敗率，再試行の数（例外の型ごと），1 秒あたりの HTTP 要求の数，`requester_cpu_util`・`requester_cpu_util_per_proc` の中央値，`expert_cpu_util_max`（と最も忙しいノード），`control_cpu_busy`，2,940 問の hit@2，1 要求あたりの質問者の CPU（ms），`requester_tcp`，遅れの問の数（N = 8 だけ `probe_s` ≥ 0.9 秒，全ての実行で相対の閾値〔中央値の 5 倍〕）．
**主の量**：各組の **組の比 q = pe の処理量 ÷ pr の処理量**．

**正しさの確認**（満たさない実行は判定に使わず「欠け」とし，原因を調べて記録する）
- G1：失敗率が 1% 以下．
- G2（方式ごと）：その方式の全ての実行（pr・pe・N = 1・8）で，失敗の無い問の `selected_sources` と `top_doc_ids` が問ごとに 100% 一致する．成り立たなければその方式の判定に進まない（ノードが受け取る本文は同じなので変わらないはず）．
- G3：`run_meta.json` の `retrieve_body`・`pool_assign` = lean・`httpcore_version` = 1.0.9・`sniffio_lookup` = blocked・`sniffio_installed` = false・`probe_body` = pre_encoded・`requester_procs`・`http_pool` = per_node・routing・D・`n_questions` が仕様と一致する．
- G4（記録）：2,940 問の hit@2 が Iteration 8・11〜13 の値（fs 0.8041，dp12 0.6830）と一致するか．
- G5（律速の読みだけに効く）：`expert_cpu_util` に 30 台が揃い，`control_cpu_busy` が null でない．
- **G6（N = 1 の組の有効性）**：N = 1 の組は，pr・pe の両方が G1・G3 を満たし，かつ両方の `requester_cpu_util_per_proc` の中央値が 0.95 以上のときだけ有効とする（N = 1 の比が 1 要求の CPU の比の逆数になるのは質問者が張り付いているときだけ．Iteration 13 の dp12 × N = 8 × ln の r1 は遅れで 0.673 だった）．無効な組は数えて記録する．

**判定の規則**
- **伸びた**（ある方式・N で pr → pe）：有効な組が 4 組以上あり，**有効な組の全てで q > 1.000**，かつ **q の中央値が 1.02 以上**．
- **H-R1（主）**：dp12 × N = 1 が「伸びた」．
- **H-R2**：fs × N = 1 が「伸びた」．
- **H-R3（記録）**：fs × N = 8・dp12 × N = 8 の各 3 組の q（全て > 1 か，中央値）．N = 8 の組は G6 を当てず，遅れの問の数を併記する．
- **このイテレーションの結論**：
  - **棄却（測定不成立）**：G2 が dp12 で成り立たないか，G3 が 1 つでも不成立か，dp12 × N = 1 の有効な組が 4 組未満．原因を調べて記録する．
  - **採用**（以後の負荷の実験は `retrieve_body: pre_encoded` を明示して流す．既定の値は `per_request` のまま）：上が当てはまらず，H-R1 が成り立つ．
  - **部分的に支持**：H-R1 が成り立たないが，dp12 × N = 1 の有効な組の全てで q > 1.000（中央値 < 1.02），または dp12 × N = 1 の有効な組の全てで 1 要求の質問者の CPU が pe で小さい，または H-R2 が成り立つ．
  - **棄却（伸びない）**：どれでもない．
- 記録（判定に使わない）：**Iteration 13 と同じ範囲の規則**（3 回〔N = 1 は 5 回〕の範囲が重ならず中央値の比 ≥ 1.10．効果の大きさから成り立たない見込み）の出力，方式・N ごとの 1 要求あたりの質問者の CPU の pr と pe の差（事前の測定の dp12 0.081・fs 0.019 ms と，縮小の見込み dp12 約 0.049・fs 約 0.015 ms と比べる），組ごとの CPU の比，N = 8 の E(8)，`requester_cpu_util_per_proc`，新しい接続の数，`requester_tcp`．
  律速の移りの読み（Iteration 12・13 と同じ）：dp12 × N = 8 × pe で `requester_cpu_util_per_proc` の中央値が 0.9 未満かつ最も忙しいノードの `expert_cpu_util` が 1.58 コア以上なら「律速が専門家ノードへ移った」と記録する．遅れの問の数が 10 問以上の実行はこの読みに使わない．

**環境の揺れの規則**（記録のため）：anchor_pre・anchor_post の処理量が [11.127, 14.247] 問/秒，e2e p95 が [3.053, 4.067] 秒（Iteration 7〜13 と同じ範囲）に入るかを記録する．pr の主の系列の中央値が Iteration 13 の ln の同じ条件の範囲（fs N = 1：30.091〜30.714，fs N = 8：171.171〜171.672，dp12 N = 1：59.378〜62.591，dp12 N = 8：198.503〜307.596〔遅れの無い r2・r3 は 305.855〜307.596〕問/秒）から ±5% を超えて外れたら「環境が変わった」と記録する．比べる相手は同じ回の pr なので，判定の基準は変えない．

**ノイズの見積もりと閾値の根拠**：組の比の揺れは Iteration 13 の dp12 × N = 1 で中央値から −0.3%〜+1.9%，fs × N = 1 で −1.2%〜+5.9%，事前の測定の dp12 で 1.011〜1.064 だった．閾値 1.02 は dp12 の見込み（約 1.04）の約半分で，dp12 の組の比の揺れの幅（約 2%）と同じ程度である．
「全ての組で q > 1」は差が無いときに 5 組で 1/32，4 組で 1/16 の確率で起きる（片側の符号検定）．中央値の閾値と併せて，揺れだけで「伸びた」となる見込みは小さい．Iteration 13 までの「範囲が重ならず比 ≥ 1.10」より緩いので，**採用の判定は「質問者の CPU を削る系列の小さな効果の検出」に限った規則**として読む．

**期待効果**（推測．判定に使わない）：dp12 × N = 1 は 1 要求 約 1.18 → 約 1.13 ms，処理量 約 61 → 約 63.5 問/秒（比 約 1.04）．fs × N = 1 は 約 1.03 → 約 1.02 ms，比 約 1.015．N = 8 は N = 1 の比より小さい見込み（Iteration 12・13 の事実 3）．律速は質問者のまま（dp12 × N = 8 の最も忙しいノードは 約 1.4 コアで閾値 1.58 に届かない見込み）．

**記録に足さないもの**（B37 (c)）：dp12 × N = 8 の約 1 秒の遅れと SYN の再送の時刻の突き合わせ（1 秒ごとの `nstat`・専門家ノードの `ListenOverflows`）は，ノードのコードか連続実行の仕組みの変更が要り，このレバーと独立なので今回は足さない．`requester_tcp` は今のまま記録する．

**限界**：有線 LAN・検索だけ・閉じた系・制御点 1 台の質問者．事前の測定はノードを同じ 12 コアで動かし，ループバックで測ったもので，縮小の率（dp12 約 0.6）も 2 回の観測からの推定である．判定の規則を組の比に変えたので，Iteration 11〜13 の判定と規則の強さが違う．

**次の候補**：採用でも棄却でも，lean・pre_encoded の上の残りで挙動を変えずに除ける項目は dp12 の routing の 1 段目（約 8%．選択の同一性の確かめが要る）と httpx の URL の解析（約 4%）程度で，どれも単独では Iteration 14 と同じ程度以下の効果の見込みである．
B37 (b) のとおり，その先は (i) HTTP クライアントの置き換え，(ii) 質問者を複数のデバイスに置く（B25 (a)．人間の判断），(iii) 負荷の系列を止めて RQ の研究へ戻る，のいずれかで，どれを選ぶかは人間の確認を求める．

### 実装・実験（2026-10-16．research-cycle の phase 2．数値の規則の機械的な出力のみ．解釈・判定は phase 3）

**実装**（commit c20aa0a．push 済み）：`experiment.retrieve_body`（`per_request` 既定／`pre_encoded`）を `config.py`・`config.yaml`・`requester.py`（`_encode_embeddings` を新設し，問ごとに 1 回作った埋め込みの JSON を `_probe` と `_retrieve` で共有．faiss のシャードだけ bytes の連結で本文を作り `content=` で送る）・`experiment.py`（`run_meta.json` の `retrieve_body`）・`docs/d0002_configuration.md`・`docs/d0004_metrics.md` に追加．テスト `tests/test_retrieve_body.py`（22 件）．pytest 359 件 passed，ruff・mypy 通過．
テストの「本物のノード」は，uvicorn ではなく既存のテストと同じ ASGI アプリ（`create_app`）の直接呼び出しで行った（`tests/test_requester.py` の構成）．

**手順 0（動作確認．判定に使わない）**：docker ok，`iter14-prestudy` のコンテナ無し．`smoke_dp12_pe_n1`・`smoke_dp12_pe_n8`（300 問）：失敗 0，300 問の `selected_sources`・`top_doc_ids` が Iteration 13 の `dp12_n1_ln_r1` と 300/300 一致，`run_meta.json` の項目は仕様どおり，`expert_cpu_util` 30 台，`control_cpu_busy` あり．N = 1 の 1 要求あたりの質問者の CPU は 1.134 ms（Iteration 13 の dp12 × N = 1 × ln の中央値 1.178 ms 以下）．

**連続実行**：34 実行を `iter14_chain.sh` で完了（2026-10-16 02:32〜04:59．deploy の失敗・再試行・失敗率による飛ばし無し）．ログ・集計は `results/20261016_iter14_retrieve_body_summary/`（`iter14_chain.log`・`iter14_summary.out`）．各実行は `results/20261016_iter14_*`．

**機械的な出力の要点**（全文は `iter14_summary.out`）
- G1：全 34 実行で失敗率 0．G2：fs・dp12 とも全 16 実行で `selected_sources`・`top_doc_ids` が 100% 一致．G3：不成立・欠け 0 件．G4：fs 0.8041・dp12 0.6830 で一致．G5：全実行で 30 台・`control_cpu_busy` あり．
- G6：N = 1 の組は fs・dp12 とも 5／5 が有効（per_proc は全て 0.975 以上）．
- 環境：anchor_pre 13.126 問/秒・p95 3.451 秒，anchor_post 12.332 問/秒・p95 3.944 秒（どちらも範囲内）．pr の中央値は Iteration 13 の ln の範囲の ±5% 内（4 条件とも）．
- 組の比 q（pe ÷ pr の処理量）：
  - fs × N = 1：1.049・1.043・1.022・1.071・1.037（中央値 1.043．全て > 1.000）．pr 中央値 30.429，pe 中央値 31.455 問/秒．
  - dp12 × N = 1：1.118・1.078・1.096・1.032・1.080（中央値 1.080．全て > 1.000）．pr 中央値 61.631，pe 中央値 67.047 問/秒．
  - fs × N = 8（記録）：1.013・1.050・0.911（pe の r3 は遅れの問 24，per_proc 0.848）．中央値 1.013．
  - dp12 × N = 8（記録）：1.049・1.196・0.800（pr の r2 は遅れの問 9，per_proc 0.883．pe の r3 は遅れの問 4，per_proc 0.762）．中央値 1.049．
- 1 要求あたりの質問者の CPU の差 pr − pe（中央値の差）：fs × N = 1 0.036 ms，dp12 × N = 1 0.093 ms，fs × N = 8 0.062 ms，dp12 × N = 8 0.148 ms（事前の測定 fs 0.019・dp12 0.081，縮めた見込み fs 約 0.015・dp12 約 0.049）．
- 規則の機械的な適用：H-R1（dp12 × N = 1）True，H-R2（fs × N = 1）True．結論の欄の出力は「採用」．Iteration 13 と同じ範囲の規則（記録）は，fs × N = 1 で範囲は pe が上・中央値の比 1.034，dp12 × N = 1 で範囲は pe が上・比 1.088（どちらも 1.10 未満）．
- 律速の移りの読み（dp12 × N = 8 × pe）：r1 per_proc 0.994・expert_max 1.497，r2 0.990・1.491，r3 0.762・1.154．いずれも「移った」は False．
- 記録：TCP の再送の大きな値（`TCPTimeouts` 224〜801）が pr・pe の両方の複数の実行で出ている（例：fs_n1_pe_r3，fs_n1_pr_r4，dp12_n8_pe_r3）．再試行は 0〜9 件．

**異常**：なし（連続実行は中断・欠け無し）．N = 8 の一部の実行に遅れの問（最大 24 問）と per_proc の低下があり，q の範囲が広い（0.800〜1.196）．

### Iteration 14 実行済み：分析・考察（2026-10-16．research-cycle の phase 3．判定：採用）

**変更**：config.yaml の `experiment.retrieve_body` を `per_request`（pr）→ `pre_encoded`（pe）と変え，`probe_body: pre_encoded`・`sniffio_lookup: blocked`・`pool_assign: lean` を固定して，fs・dp12 × N = 1 × 5 組，N = 8 × 3 組（2,940 問，per_node，parallel 30，W = 1，検索だけ）を pr と pe を組ごとに交互に並べて流した（前後の anchor を含めて 34 実行．欠け 0）．事前登録の規則・閾値は結果を見て変えていない．

**正しさの確認と環境の揺れ**：G1（34 実行とも失敗 0）・G2（fs・dp12 とも 16 実行の `selected_sources`・`top_doc_ids` が全問一致）・G3（不成立 0 件）・G5 は成立し，G4（hit@2）は fs 0.8041・dp12 0.6830 で Iteration 8・11〜13 と同じ．G6 は N = 1 の 10 組の全てで有効（per_proc は全て 0.975 以上）．
前後の anchor は 13.126・12.332 問/秒（e2e p95 3.451・3.944 秒）で事前登録の範囲の内．pr の中央値は 4 条件とも Iteration 13 の ln の範囲の ±5% の内（「環境が変わった」は無し）．

**結果と判定**（組の比 q = pe ÷ pr の処理量．処理量は問/秒の最小〜中央値〜最大）

| 条件 | 組の比 q（r1〜r5） | q の中央値 | pr | pe | 1 要求の質問者の CPU（ms．pr → pe．中央値） | 組ごとの CPU の比 pr ÷ pe |
|---|---|---|---|---|---|---|
| dp12 N = 1（主） | 1.118・1.078・1.096・1.032・1.080 | **1.080** | 60.276〜61.631〜62.216 | 63.665〜67.047〜67.555 | 1.168 → 1.074（−0.093．−8.0%） | 1.118・1.075・1.096・1.070・1.079 |
| fs N = 1 | 1.049・1.043・1.022・1.071・1.037 | **1.043** | 29.365〜30.429〜30.500 | 31.086〜31.455〜31.940 | 1.031 → 0.995（−0.036．−3.5%） | 1.048・1.044・1.034・1.068・1.041 |
| dp12 N = 8（記録） | 1.049・1.196・0.800 | 1.049 | 270.179〜310.376〜311.156 | 248.338〜323.115〜326.336 | 1.787 → 1.639（−0.148．−8.3%） | 1.086・1.084・1.093 |
| fs N = 8（記録） | 1.013・1.050・0.911 | 1.013 | 167.960〜171.323〜173.660 | 153.037〜175.940〜179.828 | 1.399 → 1.337（−0.062．−4.4%） | 1.049・1.045・1.051 |

- 規則の機械的な出力：H-R1（dp12 × N = 1．有効な 5 組の全てで q > 1.000，中央値 1.080 ≥ 1.02）成立，H-R2（fs × N = 1．全て > 1.000，中央値 1.043）成立，H-R3（記録）は fs・dp12 × N = 8 とも「全て > 1」が不成立（各 1 組が遅れを伴う．下の事実 4）．
- **このイテレーションの結論：採用**（G2 dp12 成立，G3 の不成立 0 件，dp12 × N = 1 の有効な組 5，H-R1 成立）．以後の負荷の実験は `retrieve_body: pre_encoded` を `probe_body: pre_encoded`・`sniffio_lookup: blocked`・`pool_assign: lean` と併せて明示して流す．既定の値は `per_request` のまま．
- **ノイズか信号か**：組の比の揺れの見積もり（事前登録．Iteration 13 の dp12 × N = 1 で中央値から −0.3%〜+1.9%）に対して，dp12 × N = 1 の q の最小 1.032 も 1 を 3.2% 上回り，5 組とも同じ向きである（差が無いときに 5 組とも > 1 となる確率は 1/32）．
  加えて，記録の「Iteration 13 と同じ範囲の規則」でも dp12 × N = 1・fs × N = 1 は pe の 5 回の範囲が pr より上で重ならない（隙間 +2.3%・+1.9%）．比が 1.10 に届かない（1.088・1.034）だけで，向きと分離は 3 回の範囲の規則でも見えている．N = 1 の 2 条件の伸びはノイズでは説明できない．
  N = 8 の q（0.800〜1.196）の広さは，遅れの問を伴う 3 実行（事実 4）による．

**分析**

事実（記録から計算したもの）
1. **N = 1 の処理量の比は，組ごとに 1 要求あたりの質問者の CPU の比の逆数と一致する**（Iteration 11〜13 に続いて 4 回目．今回は組ごとに確かめた）．dp12 × N = 1 の 5 組のうち 4 組は q と CPU の比の差が 0.003 以下（1.118 対 1.118，1.078 対 1.075，1.096 対 1.096，1.080 対 1.079）で，残る r4 だけが q 1.032 対 CPU の比 1.070 と離れた（pe の per_proc 0.975．事実 4）．
   fs × N = 1 も 5 組のうち 4 組で差が 0.004 以下，r3 だけが q 1.022 対 1.034（pe の `TCPTimeouts` 757）．per_proc は全ての N = 1 の実行で 0.975〜1.012 で，律速は質問者のプロセスのままである．
2. **1 要求の CPU の比は，N = 8 を含む 16 組の全てで pe が小さい**（比 1.034〜1.118）．処理量が遅れで乱れた組でも，CPU の比は 1.05〜1.09 にそろっている．処理量の q よりも CPU の比の方が揺れに強い指標である．
3. **実機の節約は事前の測定より大きく，Iteration 13 で学んだ「縮小の率」（dp12 約 0.6・fs 約 0.8）は今回は当てはまらなかった**．1 要求の節約は dp12 で 0.093 ms（事前の測定 0.081 ms の 1.15 倍．縮めた見込み 約 0.049 ms の約 1.9 倍），fs で 0.036 ms（同 0.019 ms の 1.9 倍．見込み 約 0.015 ms の約 2.4 倍）．
   処理量の比も見込み（dp12 約 1.04・fs 約 1.015）の約 2 倍の伸び（1.080・1.043）だった．期待効果の処理量（dp12 × N = 1 約 63.5 問/秒）に対して実測の pe の中央値は 67.0 問/秒である．
4. **N = 8 の外れ値と TCP の再送の多い実行は，連続実行の後半の約 1 時間に集まっている**．`requester_tcp` の `TCPTimeouts` が 200 以上の実行は 34 実行のうち 7 実行で，全て 03:45〜04:50 頃に始まった実行（dp12_n8_pr_r2 549，fs_n1_pe_r3 757，fs_n8_pe_r3 704，dp12_n8_pe_r3 801，fs_n1_pr_r4 329，dp12_n1_pe_r4 342，fs_n1_pe_r5 225）である．それより前の 17 実行（r1・r2 の大半）と，最後の 3 実行（dp12_n1_pr_r5・pe_r5・anchor_post）は 97 以下だった．
   N = 8 で q を外した 3 実行（fs_n8_pe_r3：遅れの問 24・per_proc 0.848・q 0.911，dp12_n8_pr_r2：9・0.883・q 1.196，dp12_n8_pe_r3：4〔相対の閾値で 140〕・0.762・q 0.800）は全てこの 7 実行に入り，N = 8 で `TCPTimeouts` が 97 以下の 9 実行には遅れ（絶対の閾値で 2 問以下）も per_proc の低下（0.990 以上）も無い．
   N = 1 でも，q が各方式で最も小さい組（dp12 r4 の 1.032，fs r3 の 1.022）と fs で最も大きい組（r4 の 1.071．pr の側が 329）は，片方の実行がこの 7 実行に入る組だった．
5. **再送の多い実行は pr・pe の両方に出ている**（pr 2・pe 5 実行）．同じ時間帯の中で，r3 は pr → pe の順で pe が後，r4 は pe → pr の順で両方に出ており，時間帯で決まっていると読める．新しい接続の数は pr・pe で同じ程度（fs × N = 1 で pr 740〜1,037・pe 727〜1,137，dp12 × N = 1 で pr 416〜455・pe 397〜465），再試行は 0〜9 回（`ReadError` が大半，`RemoteProtocolError` が fs_n8_pr_r1 に 2 回・fs_n1_pe_r3 に 6 回）で，pe が接続の作り方を変えた形跡は無い．
6. **事後の感度の確かめ（判定に使わない．規則は変えていない）**：`TCPTimeouts` が 200 以上の実行を含む組を除くと，dp12 × N = 1 は 4 組で q 1.078〜1.118（中央値 1.088），fs × N = 1 は 2 組で 1.043・1.049，N = 8 は fs 2 組で 1.013・1.050，dp12 1 組で 1.049 で，全て > 1 である．判定の結論はこの除外の有無で変わらない．
7. **律速は質問者のままで，dp12 × N = 8 は専門家ノードの頭打ちに近づいた**．遅れの無い dp12 × N = 8 × pe（r1・r2）は 326.3・323.1 問/秒（約 4,550 要求/秒）で，per_proc 0.994・0.990，最も忙しいノードの `expert_cpu_util` 1.497・1.491 コア（閾値 1.58 の約 95%，W = 1 の頭打ち約 1.86 コアの約 80%）．E(8) は fs 0.704 → 0.699，dp12 0.630 → 0.602 と pe でわずかに下がった（遅れの実行を含む中央値からの値）．
8. 制御点 1 台の質問者（N = 8．遅れの無い回）の処理量は Iteration 8 → 14 で dp12 186.2 → 約 325 問/秒（約 1.75 倍），fs 82.4 → 約 178 問/秒（約 2.2 倍）になった．N = 1 は dp12 32.2（Iteration 11 の pr）→ 67.0，fs 13.4 → 31.5 問/秒．

推測（上の事実と矛盾しないが，未確認のもの）
- 事実 3 で実機の節約が事前の測定より大きいのは，pe が 1 問ごとに 768 個の Python の float の list（`tolist`）と `RetrieveRequest` の検証・`model_dump` の中間の object を 2 回分作らなくなり，割り当てと GC の費用も減るためと読める．py-spy の項目の割り当てでは GC の時間は本文の組み立ての項目に入らない．
  事前の測定の 600 問と実機の 2,940 問ではプロセスが持つ object の数が違い，GC の 1 回の費用も違いうる．また，事前の測定の fs の差（0.019 ms）は cur と rshared の 3 回の範囲が重なる大きさで，事前の測定の揺れ（約 ±0.02 ms）と同じ程度だった．どちらの寄与が大きいかは確かめていない．
- 事実 4 の時間帯の再送は，Iteration 11・13 の N = 8 の約 1 秒の遅れと同じ形（遅れた問の `probe_node_s_max` は 0.5 秒未満，再試行 0）で，質問者の外（ネットワーク・専門家ノードの受け入れ）で起きる一時的な事象と読める．時間帯に集まる理由（他の利用者の通信，スイッチ，専門家ノードの側の何か）は区別していない．

**B38 (a)（判定の規則が緩い点）への見解**：今回の採用は，規則の閾値（中央値 1.02，符号検定 1/32）だけでなく次の 3 点で支えられており，誤って採用した見込みは小さい．(1) 主の dp12 × N = 1 の q の中央値 1.080 は閾値 1.02 の約 4 倍の差で，最小の組でも 1.032．(2) 3 回の範囲の規則でも範囲が重ならない（比 1.088 が 1.10 に届かないだけ）．(3) 仕組みの確かめ（組ごとの CPU の比の逆数との一致，16 組の全てで CPU の比 > 1）が独立に成り立つ．
ただし効果の大きさは dp12 で +8%・fs で +4% と，Iteration 11〜13 の採用（fs × N = 1 で +33%・+49%・+16%）より小さい．組の比の規則は「小さな効果の有無」の検出の規則であり，採用の重みを大きさで読み分けるため，以後の報告では採用の判定と並べて q の中央値（効果の大きさ）を必ず書く．
同じ緩い規則で小さなレバーを続けて試すと，偶然の採用（1 回あたり 1/32〜1/16）が積み重なるので，組の比の規則を使うときは CPU の比の一致（仕組みの確かめ）を判定の条件に加えることを次の事前登録で勧める．

**想定外の挙動**：事実 3（効果が見込みの約 2 倍）と事実 4（再送の多い実行が後半の約 1 時間に集まる）．判定には影響しなかった．言語崩れ・発散・OOM は該当なし．

**学び**
- 「N = 1 の処理量の比 ≈ 1 要求の質問者の CPU の比の逆数」は組ごとに見ても成り立つ（10 組のうち 8 組で差 0.004 以下）．外れる組は TCP の再送の多い実行を含む組だけだった．小さな効果は，交互に並べた組の比と組ごとの CPU の比を併せて見ると，5 組で検出できる．
- 事前の測定から実機の効果を見積もる「縮小の率」は，項目によって 0.6 倍にも 1.9 倍にもなる．事前の測定の節約が 0.02〜0.1 ms の小さな項目では，事前の測定の揺れ（約 ±0.02 ms）と GC などの項目に入らない費用のために，見込みの精度は約 2 倍の幅しか無い．
- TCP の再送の多い実行は，ある時間帯に集まって pr・pe の両方に出る．交互に並べた組の比はその時間帯の影響を打ち消しきれない（片方の実行だけが当たる）．組の比の判定には `requester_tcp` を併記し，事後の感度の確かめを記録に残すとよい．
- 質問者の CPU を削る系列の効果は，dp12 × N = 1 の比で Iteration 11 → 14 に 1.30 → 1.19 → 1.09 → 1.08，fs × N = 1 で 1.33 → 1.49 → 1.16 → 1.04 となった．設定キーで挙動を変えずに除ける大きな項目は，これで残っていない（残りは dp12 の routing の 1 段目 約 8%，httpx の URL の解析 約 4%，ログ 約 3%．いずれも Iteration 14 の事前の測定の py-spy の値）．

**限界**
- 判定は組の比の規則（Iteration 11〜13 の「範囲が重ならず比 ≥ 1.10」より緩い）による．効果の大きさは dp12 +8%・fs +4% である．
- 事実 4 の再送の時間帯の原因と，遅れと再送の因果は確かめていない（B37 (c) の 1 秒ごとの記録は足していない）．
- 事実 3 の GC の寄与は推測である．
- 有線 LAN・検索だけ・閉じた系・制御点 1 台の質問者である．

**次の一手**（backlog B39 [needs-human]）：設定キーで除ける大きな項目は残っていない（B37 (b)・B38 (c)）．次の方向は (i) HTTP クライアントの置き換え，(ii) 質問者を複数のデバイスに置く（B25 (a)），(iii) 負荷の系列を止めて RQ の研究へ戻る，のいずれかで，研究の方向の選択と cluster の形式の変更を含むので人間の判断を仰ぐ．推奨は (iii)（理由は B39）．

## Iteration 13: 質問者の httpcore の接続の池の割り当ての走査を軽くしたときの処理量

### 調査・計画（2026-10-15．research-cycle の phase 1）

**レバーの由来**：backlog B35 [auto-decided]（Iteration 12 は採用．質問者 1 プロセスの処理量は 1 要求あたりの質問者の CPU でほぼ決まる）．config.yml の levers 末尾の `requester.next_cpu_item: [reduce]`（仮称）を，事前の測定で最大の項目と分かった
**httpcore の接続の池の割り当て（`AsyncConnectionPool._assign_requests_to_connections`）の費用**を除く **config.yaml の新しいキー `experiment.pool_assign`（`stock`〔既定．今の挙動〕/ `lean`）**として確定した（backlog B36）．HTTP クライアントの置き換えはしない（B35 (b)）．依存（uv.lock・イメージの版）・ノードの API・要求の本文・方式の選択・データ・シャード・`cluster`・`node_workers` は変えない．

**事前の測定の方法**（B35 の指示．判定に使わない．スクリプトと出力は `results/20261015_iter13_requester_cpu_summary/prestudy/`）
- 制御点 wafl-ctrl5 の `atrium-full` のイメージ（`dc58854`）のコンテナ（`--network host`）の中で，**本物の `atrium node` を 30 個**（127.0.0.1:18100〜18129．実機の placement の 5 シャードずつ．シャードは `/home/denjo/atrium-data/enronqa/shards` の実体を `/tmp/iter13_prestudy/shards` へ写したもの．データディレクトリは読み取りだけ）と，**本物の `atrium run`（質問者 1 プロセス）**を流した．
  Iteration 11・12 の `bench.py`（偽のノード・probe だけ）と違い，retrieve（m = 2）・to_thread・記録・routing を含む実際の経路である．条件は `dataset: enronqa`・`retrieval_only`・`question_limit: 4`（600 問）・parallel 30・`per_node`・`probe_body: pre_encoded`・`sniffio_lookup: blocked`，方式は fs と dp12（`probe_d = 12`）．
- 内訳は py-spy 0.4.2（250 Hz，raw）と cProfile で取った．変種の効果は差し替え（`run_one.py` の monkeypatch．本番のコードは変えていない）を当てた 3 回の 1 要求あたりの質問者の CPU（`requester_cpu_s` ÷ HTTP 要求の数）で比べた．ノードが同じ 12 コアとループバックを使うので，1 要求の CPU は実機（fs 1.189・dp12 1.340 ms）より約 25〜30% 大きい．

**事前の測定で分かったこと**（事実）
- py-spy の主スレッドの標本（問の処理の区間）で，`_assign_requests_to_connections` を含む標本は **fs で 24.7%，dp12 で 15.8%** で，単一の関数（とその下）として最大である．そのうち待機中の接続の生存の確かめ（`has_expired` → `get_extra_info("is_readable")` → anyio の `extra_attributes` の辞書の組み立てと `getpeername`・`poll`）が fs 16.4%・dp12 10.9% を占める．
  ほかの項目は，h11 の組み立てと解析（fs 9.9%・dp12 8.4%），JSON の符号化（fs 5.0%・dp12 10.4%．主に `/v1/retrieve` の `json=` の本文．pre_encoded の本文も含む），routing の 1 段目（dp12 8.6%），httpx の INFO のログ（3.1%），pydantic の検証（0.6〜2.0%），`current_async_library`（blocked の上で 0.9%）だった．
- cProfile の 1 要求あたりの呼び出しの数（同期の関数だけ数えられる）：`has_expired` fs 31.7・dp12 18.5 回，`is_idle` fs 237・dp12 118 回（掃除の段の二重の走査による），`current_async_library`（httpcore）fs 8.6・dp12 6.5 回．
  **B35 (d) の推測（dp12 では `current_async_library` の呼び出しが少ない）は数の上では支持される**（比 0.75．Iteration 12 の節約の比 0.62 より大きいので，それだけで説明し切れるかは分からない）．
- 原因（コードから確かめたこと．`.venv` の httpcore 1.0.9）：`_assign_requests_to_connections` は要求の開始と終了のたびに（1 要求あたり数回）呼ばれ，池の全ての接続を走査する．待機中の接続ごとに `has_expired` がソケットの読み取り可否を確かめ，その中で anyio が属性の辞書を毎回作り `getpeername` を呼ぶ．
  さらに掃除の段の `len([connection.is_idle() for connection in self._connections]) > self._max_keepalive_connections` は待機中の接続ごとに全接続のリストを作る（接続の数の 2 乗）．`per_node` の池には parallel 30 で 1 ノードあたり約 30 本の接続があり，fs は 1 問で全 30 台へ送るので走査が長い．
  `per_node` は `httpx.Limits(max_connections=64)` で `max_keepalive_connections` を省くので，httpcore の中では上限が `sys.maxsize` になり，この条件は常に偽である（費用だけがかかる）．

| 変種（3 回．600 問） | fs の 1 要求の CPU（ms） | 中央値 | fs の問/秒の中央値 | dp12 の 1 要求の CPU（ms） | 中央値 | dp12 の問/秒の中央値 |
|---|---|---|---|---|---|---|
| cur（今の最良の構成） | 1.551・1.569・1.555 | 1.555 | 19.82 | 1.664・1.657・1.629 | 1.657 | 42.66 |
| fastread（生存の確かめを生のソケットへ直接 poll） | 1.373・1.378・1.369 | 1.373 | 22.38 | 1.522・1.531・1.507 | 1.522 | 46.35 |
| linearonly（掃除の段を 1 回の走査に） | 1.506・1.490・1.506 | 1.506 | 20.46 | 1.627・1.618・1.631 | 1.627 | 43.39 |
| **lean（= linear．上の 2 つを併せる）** | 1.329・1.340・1.332 | **1.332** | **23.02** | 1.478・1.479・1.484 | **1.479** | **47.59** |
| cap8（per_node の上限 64 → 8．別の回） | 1.497・1.499・1.495 | 1.497 | 20.59 | 1.607・1.593・1.587 | 1.593 | 44.29 |
| quiet（httpx の INFO のログを止める．別の回） | 1.476・1.518・1.511 | 1.511 | 20.42 | 1.603・1.591・1.589 | 1.591 | 44.38 |

- lean の節約は fs 0.223 ms（−14.3%．問/秒の比 1.161），dp12 0.178 ms（−10.7%．比 1.116）で，測った変種のうち最大である．節約の約 8 割は fastread の部分による．3 回の幅は各変種で中央値の ±1.5% 以内で，cur と lean の範囲は fs・dp12 とも重ならない．失敗は全ての回で 0，再試行は 0〜1 回．
- cap8・cap16（per_node の上限を下げて走査を短くする．httpx の公開の設定の範囲）は round 2 の cur（fs 1.539，dp12 1.643 ms 前後）に比べて 0〜−0.05 ms しか減らず，ログを止めるのも −0.03〜−0.05 ms だった．httpx の設定だけでは最大の項目を除けない．
- lean を当てた後の py-spy では，置き換えた割り当ての関数（`poll` を含む）が fs 13.7%・dp12 8.7% に残り，次に大きいのは h11 の送受信，`/v1/retrieve` の本文の `json.dumps`（fs 5.6%・dp12 10.7%），dp12 の routing の 1 段目（7.6%）である．
- `cur` の r1 は直前の動作確認の出力ディレクトリが残っていて再開扱い（0 問）になったので捨て，round 2 では同じ条件の直前の動作確認の値（fs 1.539・dp12 1.643 ms）を代わりに見た．表の cur は round 3 の 3 回（同じ回の中で cur・fastread・linearonly・lean を交互）である．

**調査で分かったこと**（tavily-search・tavily-extract．今回は Web 検索が通った）
- httpcore の上流に，同じ関数の書き直しの PR がある：VictorPrins, "Fix 2 bugs and improve performance from O(N²+NxM) to O(N+M) in _assign_requests_to_connections"（encode/httpcore PR #1035，2025-09-14 作成，**未マージ**．https://github.com/encode/httpcore/pull/1035 ）．
  PR の説明では，(Bug 1) `len([connection.is_idle() ...])` が待機中の数ではなく全接続の数を返し `max_keepalive_connections` を守らない（PR #1000 も同じ修正で，承認済み・未マージと書かれている），(Bug 2) 待ち行列の複数の要求が同じ HTTP/1.1 の接続へ割り当てられうる，(性能) 要求の開始と終了の 2 回ずつ呼ばれる hot path で，作者のアプリでは全標本の 59% → 4%・CPU 使用率が半分になった，とある（作者の報告で，独立の確認ではない）．
- PyPI の httpcore の最新は 1.0.9（2025-04-24）で，上の修正を含む版は出ていない（2026-10-15 に PyPI の JSON で確認）．**依存の版を上げて解決する道は今は無い**．
- httpx の同時の要求での CPU の重さ（encode/httpx #3215 → pydantic/httpx2 #827．Iteration 11 に記録）は，今回の割り当ての走査と同じ層の話である．aiohttp への置き換えは B35 (b) のとおり扱わない．

**形の判断**：httpx の `AsyncHTTPTransport` は httpcore の `network_backend` を受け取らず，公開の設定（上限・keepalive）では効かない（上の cap8・cap16）．そこで Iteration 12 の `sniffio_lookup` と同じく，**質問者のプロセスの始めに httpcore の 2 か所を差し替える設定キー**にする．
(1) 同じイメージで stock と lean を交互に流せる．(2) 質問者のプロセスだけに効き，専門家ノード・node-bench の負荷生成は変わらない．(3) 依存の版は変えない．
差し替えは httpcore 1.0.9・anyio 4.15.1 の内部（`AsyncConnectionPool._assign_requests_to_connections`，`httpcore._backends.anyio.AnyIOStream.get_extra_info`，anyio の `SocketStream._raw_socket`）に依存するので，版が違えば lean を拒んで止める（黙って stock に戻さない）．

**差し替えの中身**（挙動を変えないことを条件にする）
- **掃除の段を 1 回の走査に**：元の掃除の段（閉じた接続を除き，期限切れの接続を閉じ，`len(今の接続のリスト) > max_keepalive` なら待機中の接続を閉じる）を，各時点のリストの長さを数で持って 1 回の走査で同じ結果にする．**Bug 1 の挙動（全接続の数で比べる）も含めて元と同じにする**（PR #1035 の修正は取り込まない．`per_node` の下では条件は常に偽で差は出ない）．
  割り当ての段（使える接続 → 新しい接続 → 待機中の接続を閉じて作り直す）は元と同じ順・同じ選び方にする（Bug 2 も元のまま）．
- **生存の確かめを生のソケットへ直接**：`get_extra_info("is_readable")` だけを，anyio の属性の辞書を通らずに同じ `httpcore._utils.is_socket_readable(生のソケット)` で答える．anyio の `raw_socket` の属性は同じソケットを返すので，判定の値は同じ．他の `get_extra_info` は元のまま．

**問い**：(1) 池の割り当ての走査を軽くすると，`pre_encoded`・`blocked` の上で実機の質問者 1 プロセスの処理量は事前の測定と同じ程度（fs 約 1.15 倍）伸びるか．(2) dp12 でも伸びるか．(3) N = 8 で律速が専門家ノードへ移るか．

**仮説**
- **H-P1（主）**：flood_score × N = 1 で，lean の 3 回の処理量の範囲が stock の範囲より上にあり重ならず，かつ中央値の比が 1.10 以上．仕組み：N = 1 は質問者のプロセスが 1 コアに張り付いて律速（Iteration 11・12 の事実 1）なので，1 要求の CPU の比の逆数だけ処理量が伸びる．
- **H-P2**：device_probe（D = 12）× N = 1 で H-P1 と同じ規則が成り立つ（事前の測定の比は 1.116 で，余裕は小さい）．
- **H-P3（記録）**：N = 8 で fs・dp12 のそれぞれ H-P1 と同じ規則が成り立つ．

**単一レバー**：config.yaml の **`experiment.pool_assign` を `stock` → `lean`** と変える．それ以外（方式・D・N・parallel・問・`http_pool: per_node`・`probe_body: pre_encoded`・`sniffio_lookup: blocked`・ノードの W = 1・依存）は両方の値で同じにする．
2 つの差し替えは同じ 1 つの項目（`_assign_requests_to_connections` とその下の生存の確かめ）の費用を除くためのもので，1 つのキーで同時に切り替える．片方ずつの効果は上の事前の測定の値を記録として使い，実機では分けない．
- **実装**（phase 2 で行う．事前登録の commit に含める）
  - `src/atrium/config.py`：`ExperimentConfig.pool_assign: Literal["stock", "lean"] = "stock"`．`config.yaml` に `pool_assign: stock` とコメントを足す．
  - `src/atrium/requester.py`（`apply_sniffio_lookup` の近く）：`apply_pool_assign(mode: str) -> str`（httpcore の版を返す）．`lean` なら httpcore 1.0.9 であること・`AnyIOStream` と anyio の `SocketStream` に必要な属性があることを確かめてから 2 か所を差し替え，違えば `RuntimeError` で止める．同じプロセスで 2 回呼んでも 1 回だけ当てる．当てたら INFO のログを 1 行出す（spawn の子で当たったことを requester.log で確かめるため．Iteration 12 の事実 9）．差し替えの理由（上の事実と PR #1035）をコメントに書く．
    `run_experiment`（`apply_sniffio_lookup` の直後，client を作る前）と `requester_procs._worker_main`（同じく `apply_sniffio_lookup` の直後）の 2 か所から呼ぶ．
  - `src/atrium/experiment.py`：`run_meta.json` に `pool_assign` と `httpcore_version` を残す．
  - **記録の指標の修正（B35 (a)．判定に使わない．記録だけの変更）**：(i) `post_with_retry` の warning に例外の型名を足す（`retrying %s (%d/%d): %s`）．
    (ii) `run_experiment` が問の処理の区間の前後で**自分のネットワークの名前空間**の `/proc/net/snmp` の `Tcp: RetransSegs` と `/proc/net/netstat` の `TcpExt: TCPSynRetrans`・`TCPTimeouts` を読み，差分を `run_meta.json` の `requester_tcp`（読めなければ null）に残す（N ≥ 2 の spawn の子も同じコンテナの名前空間なので，親の前後で全体を数えられる）．`iter12_chain.sh` のホストの `nstat` は使わない．
  - テスト（`tests/test_pool_assign.py`）：既定値が `stock` であること．`stock` では httpcore を差し替えないこと．
    **掃除と割り当ての同値**：閉じた・期限切れ・待機中・使用中の接続と待ち行列の要求を持つ偽の接続・要求（`is_closed`・`has_expired`・`is_idle`・`is_available`・`can_handle_request` を持つ小さなクラス）を種を変えて多数作り，`max_keepalive_connections` を `sys.maxsize` と小さい値（1・3）・`max_connections` を余裕ありと上限ちょうどにして，元の関数と lean の関数が返す閉じる接続の列・残る接続の列（順を含む）・各要求の割り当て先が一致すること．
    **生存の確かめの同値**：localhost の本物の TCP の接続で，相手が何も送っていないとき・相手が閉じた後のそれぞれで，元の `get_extra_info("is_readable")` と lean の値が一致すること．
    **全体**：localhost で動かした本物のノード（`create_app` を uvicorn で 1 つ）へ lean で probe と retrieve を同時に複数送り，応答が stock と一致すること．版が違うときに lean が `RuntimeError` になること（`monkeypatch` で版の文字列を変える）．テストの後に差し替えを元に戻す（fixture）．
  - 文書：`docs/d0002_configuration.md`（`pool_assign`），`docs/d0004_metrics.md`（`run_meta.json` の `pool_assign`・`httpcore_version`・`requester_tcp`，遅れの問の数え方）．
  - 連続実行：`results/20261015_iter13_requester_cpu_summary/` に `iter13_chain.sh`（`iter12_chain.sh` を写し，`pool_assign` を `experiment` の直下のキーとして渡す．ホストの `nstat` の記録は除く）・`iter13_specs.template.txt`・`iter13_smoke_specs.template.txt`・集計 `iter13_summary.py`（下の規則を機械的に出す．合成の結果で動作を確かめる）．

**固定する構成**：`dataset: enronqa`，`answer_mode: retrieval_only`，m = 2，`http_pool: per_node`，**`probe_body: pre_encoded`**，**`sniffio_lookup: blocked`**（B35 (c)．Iteration 11・12 の採用の構成），parallel 30（全プロセスの合計），test の全 2,940 問（`question_limit: null`），**`node_workers: 1`**，T4 以来の 30 台 × 5 受信箱の配置，各回の前に deploy し直す（Iteration 8・11・12 と同じ）．
連続実行の間は制御点で他のコンテナを動かさず commit もしない．依存は変えない．

### 事前登録（2026-10-15．実装の後，実行の前に commit・push する．結果を見て変えない）

**手順 0：実機の動作確認**（連続実行の前に 1 回．判定に使わない）
1. docker の権限の確認：`docker info > /dev/null 2>&1 && echo ok`．ok でなければ 1 回も流さずに止め，backlog に `[needs-human]` を記録する．制御点に事前の測定のコンテナ（`iter13-prestudy`）が残っていないことを確かめる．
2. `<date>_iter13_smoke_fs_ln_n1`（`dataset=enronqa answer_mode=retrieval_only question_limit=2 http_pool=per_node probe_body=pre_encoded sniffio_lookup=blocked pool_assign=lean routing=flood_score parallel=30 requester_procs=1`）を deploy → start → analyze で 1 回流す．続けて同じ条件で `requester_procs=8` を 1 回流す．
3. 次を全て満たすことを確かめる．満たさなければ連続実行を流さず，原因を調べて記録する：失敗 0 問，300 問の `selected_sources` が `results/20261015_iter8_anchor_fs_n1_p30_post/results.jsonl` と 300/300 一致，`run_meta.json` の `pool_assign` = lean・`httpcore_version` = 1.0.9・`sniffio_lookup` = blocked・`probe_body` = pre_encoded・`http_pool` = per_node・`requester_procs` が仕様どおり，`requester_tcp` が null でない，`expert_cpu_util` に 30 台が揃い，`control_cpu_busy` が null でない，
   N = 1 の 1 要求あたりの質問者の CPU が Iteration 12 の fs × N = 1 × bk（1.189 ms）より小さい（記録．効いていることの粗い確かめ），N = 8 の requester.log に spawn の子が lean を当てた記録（`apply_pool_assign` の INFO の 1 行を子ごとに出す）が 8 件ある．

**手順 1：実機の連続実行**（`iter13_specs.template.txt` の `<date>` を実行日にした `iter13_specs.txt` を `iter13_chain.sh` に**絶対パス**で渡す）
1. 環境の揺れの確認（前）：flood_score × N = 1 × parallel 30 × 300 問（`question_limit=2`）× `probe_body: per_request` × `sniffio_lookup: search` × `pool_assign: stock` を 1 回（anchor_pre．Iteration 7〜12 の anchor と同じ条件）．
2. 主の系列：方式 {fs，dp12（`routing=device_probe routing.probe_d.enronqa=12`）} × N ∈ {1, 8} × `pool_assign` ∈ {stock（sk），lean（ln）} × 3 回，2,940 問，全て `probe_body: pre_encoded`・`sniffio_lookup: blocked`．
   各回の中は fs_n1 → fs_n8 → dp12_n1 → dp12_n8 の順に流し，各組で r1・r3 は sk → ln，r2 は ln → sk の順にする（時間の揺れを両方の値に均等に掛けるため）．
3. 環境の揺れの確認（後）：1 と同じ（anchor_post）．
- 計 26 実行（手順 0 を除く）．所要は約 2〜2.5 時間の見込み（Iteration 11・12 と同じ形）．deploy の失敗の扱い・失敗率の打ち切りは Iteration 12 と同じ（`iter13_chain.sh`）．

**指標**（Iteration 12 と同じ．`docs/d0004_metrics.md`）：処理量（成功した問の数 ÷（`finished_at` − `started_at`）），e2e_s・probe_s の p50・p95，失敗率，再試行の数，1 秒あたりの HTTP 要求の数，`requester_cpu_util`・`requester_cpu_util_per_proc` の中央値，`expert_cpu_util_max`（と最も忙しいノード），`control_cpu_busy`，2,940 問の hit@2，1 要求あたりの質問者の CPU（ms）．主の量は各条件の 3 回の処理量（最小〜中央値〜最大）．
**記録の指標**（B35 (a)．判定に使わない）：
- **遅れの問の数は N = 8 の実行だけで数える**：`probe_s` ≥ 0.9 秒の問の数と，そのうち `probe_node_s_max` < 0.5 秒の数．N = 1 では数えない（Iteration 12 の事実 3．質問者の CPU の待ち行列で probe_s の中央値が 0.7〜1 秒になる）．併せて全ての実行で「`probe_s` がその実行の `probe_s` の中央値の 5 倍以上の問の数」（相対の閾値）を出す．
- **質問者の TCP の再送**：`run_meta.json` の `requester_tcp`（質問者のコンテナのネットワークの名前空間の差分）．
- **再試行の例外の型ごとの数**：requester.log の `retrying ... : <型名>` を数える．
- **遅れの無い実行だけの中央値**（N = 8 のみ．遅れの問の数が 0 の実行の処理量の中央値．参考値）．

**正しさの確認**（満たさない実行は判定に使わず「欠け」とし，原因を調べて記録する）
- G1：失敗率が 1% 以下．
- G2（方式ごと）：その方式の全ての実行（sk・ln・N = 1・8）で，失敗の無い問の `selected_sources` が問ごとに 100% 一致する．成り立たなければその方式の判定に進まない（要求も本文も同じなので選択は変わらないはず）．
- G3：`run_meta.json` の `pool_assign`・`httpcore_version` = 1.0.9・`sniffio_lookup` = blocked・`sniffio_installed` = false・`probe_body` = pre_encoded・`requester_procs`・`http_pool` = per_node・routing・D・`n_questions` が仕様と一致する．
- G4（記録）：2,940 問の hit@2 が Iteration 8・11・12 の値（fs 0.8041，dp12 0.6830）と一致するか．
- G5（律速の読みだけに効く）：`expert_cpu_util` に 30 台が揃い，`control_cpu_busy` が null でない．

**環境の揺れの規則**（記録のため）：anchor_pre・anchor_post の処理量が [11.127, 14.247] 問/秒，e2e p95 が [3.053, 4.067] 秒（Iteration 7〜12 と同じ範囲）に入るかを記録する．stock の主の系列の値が Iteration 12 の bk の同じ条件の範囲（fs N = 1：24.850〜26.617，fs N = 8：138.133〜161.288，dp12 N = 1：44.376〜54.251，dp12 N = 8：276.325〜294.681 問/秒）から ±5% を超えて外れたら「環境が変わった」と記録する．
比べる相手は同じ連続実行の中の stock なので，判定の基準は変えない．

**判定の規則**（比べる 2 条件の 3 回の範囲が重ならないときだけ「差がある」）
- **伸びた**（ある方式・N で sk → ln）：ln の 3 回の処理量の範囲が sk の範囲より上にあり重ならず，かつ中央値の比 ln ÷ sk が 1.10 以上．
- **H-P1（主）**：fs × N = 1 が「伸びた」．
- **H-P2**：dp12 × N = 1 が「伸びた」．
- **H-P3（記録）**：fs × N = 8・dp12 × N = 8 のそれぞれが「伸びた」（遅れの問の数を併記する）．
- **このイテレーションの結論**：
  - **棄却（測定不成立）**：G2 が fs で成り立たないか，G3 が 1 つでも不成立か，fs × N = 1 の sk・ln のいずれかで有効な実行が 2 回未満．原因を調べて記録する．
  - **採用**（以後の負荷の実験は `pool_assign: lean` を明示して流す．既定の値は `stock` のまま）：上が当てはまらず，H-P1 が成り立つ．
  - **部分的に支持**：H-P1 が成り立たないが，fs × N = 1 の ln の範囲が sk の範囲より上にある（比 < 1.10），または H-P2 が成り立つ．
  - **棄却（伸びない）**：どれでもない（事前の測定の節約が実機では効かない．実機の質問者を py-spy で取り直す）．
- 記録（判定に使わない）：方式・N ごとの比，1 要求あたりの質問者の CPU の sk と ln の差（事前の測定の fs 0.223・dp12 0.178 ms と，実機の大きさへ縮めた見込み fs 約 0.17・dp12 約 0.14 ms と比べる），N = 8 の E(8) の変化，`requester_cpu_util_per_proc` が 1 に張り付いたままか，e2e p95 の変化，新しい接続の数．
  **律速の移りの読み**（Iteration 12 と同じ）：dp12 × N = 8 × ln で `requester_cpu_util_per_proc` の中央値が 0.9 未満かつ最も忙しいノードの `expert_cpu_util` が 1.58 コア以上なら「律速が専門家ノードへ移った」と記録する．遅れの問の数が 10 問以上の実行はこの読みに使わない．

**ノイズの見積もり**：Iteration 12 の 3 回の処理量の幅は，N = 1 で中央値の −0.9%〜+0.3%（fs sr）・−1.0%〜+0.8%（fs bk の r1 を除く）・−11.7%〜+7.9%（dp12 bk．遅れと再試行による），N = 8 で −5.7%〜+12.1%（fs）・−5.2%〜+1.1%（dp12 bk）だった．事前の測定の 3 回の幅は ±1.5% 以内．
閾値 1.10 は fs × N = 1 の幅の約 10 倍で，範囲が重ならない規則を併用する．dp12 × N = 1 は事前の測定の比が 1.116 と閾値に近く，Iteration 12 のような遅れが 1 回でも出れば範囲が重なりうるので，主の仮説にしない（H-P2）．

**期待効果**（推測．判定に使わない）：事前の測定の節約（fs 0.223 ms，dp12 0.178 ms）を実機と事前の測定の 1 要求の CPU の比（fs 1.189 ÷ 1.555 = 0.76，dp12 1.340 ÷ 1.657 = 0.81）で縮めると，fs × N = 1 は 1.189 → 約 1.02 ms，処理量は 26.4 → 約 30.8 問/秒（比 約 1.17）．
dp12 × N = 1 は 1.340 → 約 1.20 ms，50.3 → 約 56 問/秒（比 約 1.12）．N = 8 は Iteration 11・12 のとおり N = 1 の比からは見積もれない．dp12 × N = 8 で最も忙しいノードは約 1.3 → 1.45 コアの見込みで，閾値 1.58 には届かない見込み．

**限界**：有線 LAN・検索だけ・閉じた系・制御点 1 台の質問者．lean は httpcore 1.0.9・anyio 4.15.1 の内部に依存する実験のための差し替えで，依存の版を上げれば作り直しが要る．上流の PR #1035 の Bug 1・Bug 2 の修正は取り込まない（挙動を変えないため）．待機中の接続ごとの `poll` は残る（lean の後も fs で約 14%）．
事前の測定はノードを同じ 12 コアで動かし，ループバックで測ったものなので，実機の節約の大きさは前後しうる．

**次の候補**：採用なら，lean の上の残り（h11 の送受信，`/v1/retrieve` の本文の `json.dumps`〔dp12 で約 11%〕，dp12 の routing の 1 段目〔約 8%〕）を同じ方法（本物のノード 30 個と本物の `atrium run` の事前の測定）で取り直し，最大の項目を 1 つ除く．dp12 × N = 8 で律速が専門家ノードへ移ったと読めたら，負荷の実験の `node_workers` の扱い（B31 (a)）を人間に確かめる．棄却なら，実機の質問者を py-spy で取り直す．

### 実装・実験（2026-10-15〜16．research-cycle の phase 2）

- 実装 commit `13e004b`（push 済み．事前登録・実装・テスト・docs・chain/specs/summary を含む）．pytest 337 件・ruff 通過．mypy は触っていないファイルの既存の 16 件のみ．手順 0（smoke．N = 1・8）は全条件を満たした（selected_sources 300/300 一致，N = 1 の 1 要求の質問者 CPU 1.140 ms < 1.189 ms，N = 8 の spawn の子 8 個で lean の適用ログを確認）．
- 手順 1 の 26 実行を事前登録どおり完走（2026-10-16 01:45 終了）．失敗率は全て 0，deploy の失敗・skip なし．G1〜G5 成立（selected_sources 一致率 1.0000，hit@2 は fs 0.8041・dp12 0.683）．anchor は前 12.503・後 13.185 問/秒で範囲内．
- 処理量の中央値（問/秒．stock → lean，比）: fs N=1 25.996 → 30.188（1.161．範囲は重ならない），fs N=8 159.299 → 171.520（1.077．重ならない），dp12 N=1 56.118 → 61.143（1.090．重ならない），dp12 N=8 292.395 → 305.855（1.046．lean の r1 が 198.5 で範囲が重なる）．
- 1 要求の質問者 CPU の中央値（ms．stock → lean）: fs N=1 1.208 → 1.033，fs N=8 1.492 → 1.397，dp12 N=1 1.284 → 1.178，dp12 N=8 1.878 → 1.781．
- 規則の機械的な出力: H-P1 成立，H-P2 不成立（比 1.090），H-P3 は fs N=8・dp12 N=8 とも不成立．結論は「採用」（`iter13_summary.out`）．解釈は評価フェーズ．
- 記録: dp12 N=8 lean の r1 は遅れの問が 32（相対 245），TCP の Timeouts 903・SynRetrans 213 を伴う．遅れの無い r2・r3 では per_proc 1.000・expert_max 1.37 で律速は質問者のまま．`requester_tcp` は host ネットワークのコンテナではホスト全体の値になる（d0004 に明記）．結果ディレクトリ 28 個・summary・chain ログ・state.json は未 commit．

### Iteration 13 実行済み：分析・考察（2026-10-16．research-cycle の phase 3．判定：採用）

**変更**：config.yaml の `experiment.pool_assign` を `stock`（sk）→ `lean`（ln）と変え，`probe_body: pre_encoded`・`sniffio_lookup: blocked` を固定して fs・dp12 × N ∈ {1, 8} × 3 回（2,940 問，per_node，parallel 30，W = 1，検索だけ）を sk と ln を組ごとに交互に並べて流した（前後の anchor を含めて 26 実行．欠け 0）．事前登録の規則・閾値は結果を見て変えていない．

**正しさの確認と環境の揺れ**：G1（26 実行とも失敗 0）・G2（fs・dp12 とも 12 実行の `selected_sources` が全問一致）・G3（`pool_assign`・`httpcore_version` 1.0.9・`sniffio_installed` false ほか全て仕様どおり）・G5 は成立し，G4（hit@2）は fs 0.8041・dp12 0.6830 で Iteration 8・11・12 と同じ．
前後の anchor は 12.503・13.185 問/秒（e2e p95 3.491・3.670 秒）で事前登録の範囲の内．sk の中央値は 4 条件とも Iteration 12 の bk の範囲の ±5% の内（「環境が変わった」は無し）．

**結果と判定**（処理量．問/秒．3 回の最小〜中央値〜最大）

| 条件 | sk | ln | 比（中央値） | ln の最小 ÷ sk の最大 | 1 要求の質問者の CPU（ms．sk → ln） | 遅れの問（N = 8 のみ．sk / ln） |
|---|---|---|---|---|---|---|
| fs N = 1 | 24.974〜25.996〜26.239 | 30.091〜30.188〜30.714 | **1.161** | 1.147 | 1.208 → 1.033 | 数えない |
| fs N = 8 | 158.194〜159.299〜159.912 | 171.171〜171.520〜171.672 | 1.077 | 1.070 | 1.492 → 1.397 | 2・0・0 / 0・2・1 |
| dp12 N = 1 | 54.326〜56.118〜56.329 | 59.378〜61.143〜62.591 | 1.090 | 1.054 | 1.284 → 1.178 | 数えない |
| dp12 N = 8 | 290.195〜292.395〜294.949 | 198.503〜305.855〜307.596 | 1.046 | 0.673（r1 を除くと 1.037） | 1.878 → 1.781 | 0・0・0 / 32・0・0 |

- 規則の機械的な出力：H-P1（fs × N = 1）成立，H-P2（dp12 × N = 1）不成立（範囲は重ならないが比 1.090 < 1.10），H-P3（記録）は fs × N = 8（比 1.077）・dp12 × N = 8（範囲が重なる）とも不成立．
- **このイテレーションの結論：採用**（G2・G3 成立，fs × N = 1 の有効な実行は sk・ln とも 3 回，H-P1 成立）．以後の負荷の実験は `pool_assign: lean` を `probe_body: pre_encoded`・`sniffio_lookup: blocked` と併せて明示して流す．既定の値は `stock` のまま．
- **ノイズか信号か**：fs × N = 1 の sk の 3 回の幅は中央値の −3.9%〜+0.9%（r2 が低い），ln は −0.3%〜+1.7% で，ln の最小と sk の最大の隙間は +14.7% ある．幅の約 4 倍で，ノイズでは説明できない．
  dp12 × N = 1・fs × N = 8 も範囲は重ならず（隙間 +5.4%・+7.0%），向きは 4 条件とも同じだが，規則の閾値 1.10 に届かないので「伸びた」とは言わない．dp12 × N = 8 は ln の r1 の遅れ（事実 4）で範囲が重なり，遅れの無い r2・r3 だけでも sk の最大より +3.7〜4.3% 上にとどまる．

**分析**

事実（記録から計算したもの）
1. **N = 1 の処理量の比は，今回も 1 要求あたりの質問者の CPU の比の逆数と一致する**（Iteration 11・12 に続いて 3 回目）．fs × N = 1 は 1.208 ÷ 1.033 = 1.169 に対して処理量の比 1.161，dp12 × N = 1 は 1.284 ÷ 1.178 = 1.090 に対して 1.090．`requester_cpu_util_per_proc` は sk・ln とも 0.999〜1.011 で，律速は質問者のプロセスのままである．
2. **事前の測定に対する実機の節約の大きさは，fs で約 8 割，dp12 で約 6 割だった**．1 要求の節約は fs 0.176 ms（事前の測定 0.223 ms，実機の大きさへ縮めた見込み 約 0.17 ms），dp12 0.107 ms（同 0.178 ms・約 0.14 ms）．処理量の比も fs は事前の測定の 1.161 と同じ，dp12 は 1.116 に対して 1.090 だった．
   Iteration 12 でも dp12 の実機の節約は事前の測定の約 6 割（0.355 対 0.54〜0.63 ms）で，**2 回続けて dp12 の効果を事前の測定が約 1.6 倍に見積もっている**．
3. **N = 8 の節約は N = 1 の約半分〜9 割で，E(8) は両方の方式で下がった**（Iteration 12 と同じ向き）．1 要求の節約は fs で N = 1 の 0.176 → N = 8 の 0.095 ms，dp12 で 0.107 → 0.097 ms．E(8) は fs 0.766 → 0.710，dp12 0.651 → 0.625．N = 8 の比（1.077・1.046〜1.049）は CPU の比の逆数（1.068・1.054）とほぼ一致する．
4. **dp12 × N = 8 × ln の r1 だけで，処理量が他の回より約 35% 低かった**（198.5 問/秒）．遅れの問（probe_s ≥ 0.9 秒）が 32 問（全て `probe_node_s_max` < 0.5 秒．相対の閾値で 245 問），per_proc 0.673，最も忙しいノード 0.910 コア，`control_cpu_busy` 0.451（他の N = 8 は 0.68〜0.69）で，質問者が CPU を使い切らずに待っていた．再試行は 0．
   質問者のコンテナの名前空間の TCP の計数（`requester_tcp`．質問者は既定のブリッジのネットワークで動くので質問者自身のソケットの値）は `TCPSynRetrans` 213・`TCPTimeouts` 903 で，他の N = 8 の実行（SynRetrans 41〜85，Timeouts 41〜85）より大きい．同じ組の直前の sk r1・同じ ln の r2・r3 には遅れが無い．
5. **TCP の計数は遅れの有無と一対一には対応しない**．fs × N = 1 × sk の r2（RetransSegs 11,639・Timeouts 815）と fs × N = 1 × ln の r1（7,848・979）は大きいが処理量の低下は −3.9%・+0% にとどまる（遅れの問の相対の閾値で 2・0 問）．dp12 × N = 1 は 6 回のうち 5 回で 0 だった．N = 8 の SynRetrans は sk・ln とも毎回 40〜85 ある（子のプロセスの起動の区間を含む）．
6. **lean は接続の作り方と再試行を変えていない**．新しい接続の数は fs × N = 1 で sk 804〜1,076・ln 780〜958，dp12 × N = 1 で sk 430〜461・ln 407〜447，N = 8 も同じ程度で，再試行は 0〜7 回（例外の型は `ReadError` が大半，`RemoteProtocolError` 1 回）で sk・ln の差は無い．
7. **dp12 × N = 8 × ln（遅れの無い r2・r3）でも律速は専門家ノードへ移っていない**．per_proc 1.000・1.001，最も忙しいノードの `expert_cpu_util` 1.375・1.372 コア（閾値 1.58 未満．W = 1 の頭打ち約 1.86 コアの約 74%）．処理量 306〜308 問/秒（約 4,290 要求/秒）は Iteration 12 の bk の 291.6 の約 1.05 倍．
8. **期待効果との比較**：fs × N = 1 は約 30.8 の見込みに対して 30.19（ほぼ合う），dp12 × N = 1 は約 56 の見込みに対して 61.14（基準の sk が Iteration 12 の bk〔50.3．遅れを含む〕より高い 56.1 だったため．比は見込みの 1.12 に対して 1.09），dp12 × N = 8 の最も忙しいノードは約 1.45 コアの見込みに対して 1.37．

推測（上の事実と矛盾しないが，未確認のもの）
- 事実 4 の約 1 秒の遅れは，新しい接続の SYN の再送（Linux の初回の再送の待ちは 1 秒）と読める．`TCPSynRetrans` が他の回の約 3 倍で，遅れの問はノードの計算によらない．Iteration 11 の dp12 × N = 8 と Iteration 12 の dp12 × N = 1 × bk の遅れも同じ形だった可能性があるが，当時は質問者の名前空間の計数が無かった．SYN が落ちた場所（専門家ノードの listen の待ち行列，docker のブリッジの conntrack，スイッチ）は区別していない．lean が接続の生成の時機に関わるかは，lean は割り当ての結果を変えない（tests/test_pool_assign.py）ことと sk でも同じ形の遅れが過去に出ていることから，関わらないと読む．
- 事実 2 の dp12 の過大な見積もりは，事前の測定（ノードを同じ 12 コアのループバックで動かす）では dp12 の方が質問者以外の CPU の取り合いの影響を強く受けるためと読めるが，確かめていない．
- 事実 3 で N = 8 の節約が小さくなるのは，物理 6 コアを超える 8 プロセスでは 1 要求の CPU の多くが同じ物理コアの取り合い・カーネルの通信処理に移り，Python の層で減らせる割合が小さくなるためと読める（Iteration 12 の推測と同じ）．

**想定外の挙動**：事実 4（dp12 × N = 8 × ln の r1 の遅れ）．判定には H-P3（記録）でだけ影響した．言語崩れ・発散・OOM は該当なし．

**学び**
- 「N = 1 の処理量の比 ≈ 1 要求の質問者の CPU の比の逆数」は Iteration 11・12・13 の 3 回とも fs・dp12 の両方で成り立った．N = 1 の効果の見込みは「事前の測定の節約 × 実機への縮小の率」で出せるが，**縮小の率は fs で約 0.8，dp12 で約 0.6**（2 回続けて）と方式で違う．次の事前登録では dp12 の見込みにこの率を掛けてから閾値を決める．
- 質問者の CPU を削るレバーの効果は，Iteration 11 → 12 → 13 で fs × N = 1 の比 1.33 → 1.49 → 1.16，dp12 × N = 1 で 1.30 → 1.19 → 1.09 と小さくなっている．lean の後の残りで大きいのは h11 の送受信（HTTP クライアントの置き換えが要る）と待機中の接続ごとの `poll`（挙動を変えずには除けない）で，設定キーで除ける項目は `/v1/retrieve` の本文の符号化（dp12 で約 11%，fs で約 6%）と dp12 の routing の 1 段目（約 8%）が残る程度である．
- 質問者のコンテナの名前空間の TCP の計数（`requester_tcp`）は，N = 8 の約 1 秒の遅れと `TCPSynRetrans` の増加が同じ実行で起きることを初めて示した．1 回だけの観測で，因果は確かめていない．
- 制御点 1 台の質問者（N = 8）の処理量は Iteration 8 → 11 → 12 → 13 で dp12 186.2 → 242.6（遅れの無い回）→ 291.6 → 306.7（遅れの無い回の中央値）問/秒，fs 82.4 → 125.5 → 161.3 → 171.5 問/秒になった．

**限界**
- lean は httpcore 1.0.9・anyio 4.15.1 の非公開の内部への差し替えで，版を上げれば作り直しが要る（B36 (a)）．2 つの差し替え（掃除の段・生存の確かめ）の実機での個別の効果は分けて測っていない（事前の測定では節約の約 8 割が生存の確かめの近道）．
- dp12 × N = 8 の遅れの原因は記録が 1 回分しかなく推測である．
- 有線 LAN・検索だけ・閉じた系・制御点 1 台の質問者である．

**次の一手**（backlog B37 [auto-decided]）：lean の上で設定キーで除ける残りの最大の項目，`/v1/retrieve` の本文（768 次元の埋め込みの JSON．1 問に m = 2 回）を問ごとに 1 回だけ符号化する構成（Iteration 11 の `probe_body` と同じ形）．phase 1 で本物のノード 30 個の事前の測定（`prestudy/run_ctrl.sh`）を lean の上で取り直し，最大の除ける項目を確かめてから事前登録する．

## Iteration 12: 質問者の要求ごとの sniffio の import の失敗を除いたときの処理量

### 調査・計画（2026-10-15．research-cycle の phase 1）

**レバーの由来**：backlog B33 [auto-decided]（Iteration 11 は採用．質問者 1 プロセスの処理量は 1 要求あたりの質問者の CPU でほぼ決まり，事前の測定の節約が実機で再現した）．
config.yml の levers 末尾の `requester.sniffio_lookup: [skip]`（仮称）を，**config.yaml の新しいキー `experiment.sniffio_lookup`（`search`〔既定．今の挙動〕/ `blocked`）**として確定した（backlog B34）．依存（uv.lock・イメージ）は変えない．ノードの API・要求の本文・方式の選択・データ・シャード・`cluster`・`node_workers` は変えない．

**コードから確かめたこと**（事実．`.venv` の httpcore 1.0.9）
- `httpcore/_synchronization.py` の `current_async_library()` は，呼ばれるたびに `try: import sniffio except ImportError: environment = "asyncio"` を行う．質問者の環境（uv.lock，制御点の `atrium-full` のイメージ）には sniffio が無いので，失敗した import は `sys.modules` に残らず，毎回 `sys.path` の探索が走る（Iteration 11 の cProfile で 1 要求あたり約 9.5 回）．
- Python の import は，`sys.modules[name]` が `None` のとき探索をせずに `ModuleNotFoundError`（`ImportError` の子）を送出する．したがって質問者のプロセスの始めに `sys.modules["sniffio"] = None` を置けば，httpcore は同じ `except ImportError` の枝に入って `"asyncio"` を返し，挙動（返す値・例外の型）は今と同じで探索だけが省かれる．sniffio が実際に入っている環境では置かない（本物のモジュールを隠さない）．
- 質問者のプロセスは 2 通りの入口で動く：N = 1 は `atrium run` のプロセス（`src/atrium/experiment.py` の `run_experiment`），N ≥ 2 は spawn の子（`src/atrium/requester_procs.py` の `_worker_main`）．spawn の子は親の `sys.modules` を引き継がないので，両方の入口で置く必要がある．

**事前の測定**（gpu2．Iteration 11 の `bench.py`〔localhost の偽のノード 30 個，per_node の httpx，parallel 30，1 問 30 probe〕を 300 問 × 3 回．偽のノードは同じ CPU を使う．スクリプトと出力は `results/20261015_iter12_sniffio_summary/prestudy/`．判定に使わない）

| `current_async_library()` 1 回（20 万回の平均） | µs |
|---|---|
| 今の挙動（search．`sys.path` の探索） | 44.03 |
| `sys.modules["sniffio"] = None`（blocked） | 1.09 |
| sniffio を入れる（installed．uv のキャッシュの sniffio 1.3.1） | 0.41 |

| 質問者 1 プロセスの変種 | probe の要求/秒（3 回） | 中央値 | 1 要求の時間（ms） | search との比 |
|---|---|---|---|---|
| base（本文は per_request）× search | 473.1・470.5・465.1 | 470.5 | 2.125 | 1.00 |
| base × blocked | 666.3・670.5・657.4 | 666.3 | 1.501 | 1.42 |
| base × installed | 664.1・669.5・663.8 | 664.1 | 1.506 | 1.41 |
| pre（pre_encoded）× search | 595.0・574.0・597.2 | 595.0 | 1.681 | 1.00 |
| pre × blocked | 877.7・878.2・887.6 | 878.2 | 1.139 | 1.48 |
| pre × installed | 909.4・863.1（3 回目は httpx.ReadError で中断） | 886.3 | 1.128 | 1.49 |

- blocked と installed の差は 1 要求あたり 0.01 ms 以下（`current_async_library` 1 回の差 0.7 µs × 約 9.5 回）で，3 回の幅の内である．**探索を省く設定キー（blocked）で，依存を足すのと同じ節約が得られる**．
- pre の上での節約は gpu2 で 0.54 ms（1.681 → 1.139）．Iteration 11 の制御点の事前の測定（base の上で 0.63 ms）と同じ程度である．
- pre × installed の 3 回目で `httpx.ReadError` が 1 回出た（`bench.py` の pre の経路は再試行をしない）．Iteration 11 の制御点の事前の測定でも 1 回出ており，偽のノード（同じ CPU の 30 個の uvicorn）の側の接続の切断と読める（推測．sniffio の扱いとの関係を示す根拠は無い）．

**調査で分かったこと**
- tavily-search による Web 検索（httpcore の上流でこの費用が報告・修正されているか）は，この環境の権限の判定で拒否されたので行っていない．以下は手元のコードと測定だけによる．上流の httpcore の新しい版で `current_async_library` の結果をキャッシュする等の修正があるかは未確認である．
- Iteration 11 の journal に記録した外部の知見（httpx の同時の要求での CPU の重さ．encode/httpx #3215，現在は pydantic/httpx2 #827．T. Christie のコメント 2024-06-06）は，今回の費用（httpcore の同期の部品の生成ごとの非同期の環境の判定）と同じ層の話である．

**形の判断（B33 (a)）**：`uv add sniffio` ではなく設定キーにする．根拠：(1) 節約の大きさは同じ（上の表）．(2) 同じイメージで search と blocked を交互に流せ，Iteration 11 と同じ設計（組ごとの交互・前後の anchor）で時間の揺れを打ち消せる．依存の追加は前後の 2 つのかたまりの比較になり，連続実行の間に commit・イメージの作り直しが要る．
(3) 依存の追加は専門家ノード・node-bench の負荷生成（同じ httpx・httpcore）にも効き，質問者だけを変える単一レバーにならない．設定キーは質問者のプロセスだけに効く．`uv add sniffio` を既定の解決にするか（専門家ノードにも効く）は人間の判断に残す（B34 (a)）．

**問い**：(1) sniffio の探索を省くと，`pre_encoded` の上で実機の質問者 1 プロセスの処理量は事前の測定と同じ程度（約 1.4〜1.5 倍）伸びるか．(2) device_probe（D = 12）でも伸びるか．(3) N = 8 で律速が質問者から専門家ノード（W = 1）へ移るか，約 1 秒・3 秒の probe の遅れがどれだけ出るか．

**仮説**
- **H-S1（主）**：flood_score × N = 1 で，blocked の 3 回の処理量の範囲が search の範囲より上にあり重ならず，かつ中央値の比が 1.10 以上．仕組み：N = 1 は質問者のプロセスが 1 コアに張り付いて律速（Iteration 11 の per_proc 1.00）なので，1 要求あたりの CPU を約 0.55〜0.63 ms 減らせば，その分だけ処理量が伸びる．
- **H-S2**：device_probe（D = 12）× N = 1 で H-S1 と同じ規則が成り立つ．
- **H-S3（記録）**：N = 8 で fs・dp12 のそれぞれ H-S1 と同じ規則が成り立つ．

**単一レバー**：config.yaml の **`experiment.sniffio_lookup` を `search` → `blocked`** と変える．それ以外（方式・D・N・parallel・問・`http_pool: per_node`・`probe_body: pre_encoded`・ノードの W = 1・依存）は両方の値で同じにする．
- **実装**（phase 2 で行う．事前登録の commit に含める）
  - `src/atrium/config.py`：`ExperimentConfig.sniffio_lookup: Literal["search", "blocked"] = "search"`．`config.yaml` に `sniffio_lookup: search` を足す．
  - `src/atrium/requester.py`（または近い場所）に，`blocked` のとき `importlib.util.find_spec("sniffio") is None` かつ `"sniffio" not in sys.modules` の場合だけ `sys.modules["sniffio"] = None` を置く関数を 1 つ置き，`run_experiment` の質問者の client を作る前と，`requester_procs._worker_main` の始め（`asyncio.run` の前）で呼ぶ．理由のコメント（httpcore 1.0.9 の `current_async_library` が要求ごとに import を試みること）を付ける．
  - `src/atrium/experiment.py`：`run_meta.json` に `sniffio_lookup` と `sniffio_installed`（置く前の `find_spec` の結果．真なら探索の費用は元から無い）を残す．
  - テスト（`tests/test_sniffio_lookup.py` 等．`monkeypatch` で `sys.modules` を戻す）：既定値が `search` であること，`search` では `sys.modules` を変えないこと，`blocked` で sniffio が無いとき `current_async_library()` が `"asyncio"` を返し `sys.meta_path` の探索器が `sniffio` について呼ばれないこと（数える探索器を `sys.meta_path` の先頭に置いて確かめる），sniffio が `sys.modules` に既にあるときは置き換えないこと，実際のノードの ASGI アプリへ blocked で送った probe の応答が search と一致すること．
  - 文書：`docs/d0002_configuration.md`（`sniffio_lookup`），`docs/d0004_metrics.md`（`run_meta.json` の `sniffio_lookup`・`sniffio_installed`，下の遅れの指標・TCP の再送の差分）．
  - 連続実行：`results/20261015_iter12_sniffio_summary/` に `iter12_chain.sh`（`iter11_chain.sh` を写し，`sniffio_lookup` を `experiment` の直下のキーとして渡す．各実行の start の前後で制御点のホストの `nstat -asz TcpRetransSegs TcpExtTCPSynRetrans TcpExtTCPTimeouts` を記録する）・`iter12_specs.template.txt`・`iter12_smoke_specs.template.txt`・集計 `iter12_summary.py`（下の規則を機械的に出す．合成の結果で動作を確かめる）．

**固定する構成**：`dataset: enronqa`，`answer_mode: retrieval_only`，m = 2，`http_pool: per_node`，**`probe_body: pre_encoded`**（B33 (d)．Iteration 11 の採用の構成），parallel 30（全プロセスの合計），test の全 2,940 問（`question_limit: null`），**`node_workers: 1`**（B33 (c)．W を変えると単一レバーが崩れる），T4 以来の 30 台 × 5 受信箱の配置，各回の前に deploy し直す（Iteration 8・11 と同じ）．
連続実行の間は制御点で他のコンテナを動かさず commit もしない．依存は変えない（sniffio は入れない）．

### 事前登録（2026-10-15．実装の後，実行の前に commit・push する．結果を見て変えない）

**手順 0：実機の動作確認**（連続実行の前に 1 回．判定に使わない）
1. docker の権限の確認：`docker info > /dev/null 2>&1 && echo ok`．ok でなければ 1 回も流さずに止め，backlog に `[needs-human]` を記録する．
2. `<date>_iter12_smoke_fs_bk`（`dataset=enronqa answer_mode=retrieval_only question_limit=2 http_pool=per_node probe_body=pre_encoded routing=flood_score parallel=30 requester_procs=1 sniffio_lookup=blocked`）を deploy → start → analyze で 1 回流す．続けて同じ条件で `requester_procs=8` を 1 回流す（spawn の子で置かれることの確認）．
3. 次を全て満たすことを確かめる．満たさなければ連続実行を流さず，原因を調べて記録する：失敗 0 問，300 問の `selected_sources` が `results/20261015_iter8_anchor_fs_n1_p30_post/results.jsonl` と 300/300 一致，`run_meta.json` の `sniffio_lookup` = blocked・`sniffio_installed` = false・`probe_body` = pre_encoded・`http_pool` = per_node・`requester_procs` が仕様どおり，`expert_cpu_util` に 30 台が揃い，`control_cpu_busy` が null でない，1 要求あたりの質問者の CPU が Iteration 11 の fs × N = 1 × pe（1.761 ms）より小さい（記録．効いていることの粗い確認）．

**手順 1：実機の連続実行**（`iter12_specs.template.txt` の `<date>` を実行日にした `iter12_specs.txt` を `iter12_chain.sh` に**絶対パス**で渡す）
1. 環境の揺れの確認（前）：flood_score × N = 1 × parallel 30 × 300 問（`question_limit=2`）× `probe_body: per_request` × `sniffio_lookup: search` を 1 回（anchor_pre．Iteration 7〜11 の anchor と同じ条件）．
2. 主の系列：方式 {fs，dp12（`routing=device_probe routing.probe_d.enronqa=12`）} × N ∈ {1, 8} × `sniffio_lookup` ∈ {search（sr），blocked（bk）} × 3 回，2,940 問，全て `probe_body: pre_encoded`．
   各回の中は fs_n1 → fs_n8 → dp12_n1 → dp12_n8 の順に流し，各組で r1・r3 は sr → bk，r2 は bk → sr の順にする（時間の揺れを両方の値に均等に掛けるため）．
3. 環境の揺れの確認（後）：1 と同じ（anchor_post）．
- 計 26 実行（手順 0 を除く）．所要は約 2〜2.5 時間の見込み（Iteration 11 と同じ形）．deploy の失敗の扱い・失敗率の打ち切りは Iteration 11 と同じ（`iter12_chain.sh`）．

**指標**（Iteration 11 と同じ．`docs/d0004_metrics.md`）：処理量（成功した問の数 ÷（`finished_at` − `started_at`）），e2e_s・probe_s の p50・p95，失敗率，再試行の数，1 秒あたりの HTTP 要求の数，`requester_cpu_util`・`requester_cpu_util_per_proc` の中央値，`expert_cpu_util_max`（と最も忙しいノード），`control_cpu_busy`，2,940 問の hit@2，1 要求あたりの質問者の CPU（ms）．主の量は各条件の 3 回の処理量（最小〜中央値〜最大）．
**追加する記録の指標**（B33 (b)．判定に使わない）：
- **遅れの問の数**：`probe_s` ≥ 0.9 秒の問の数（全ての実行．Iteration 11 の約 1 秒・約 3 秒の遅れに当たる），そのうち `probe_node_s_max` < 0.5 秒の数（ノードの計算によらない遅れ）．
- **制御点の TCP の再送の差分**：start の前後の `TcpRetransSegs`・`TcpExtTCPSynRetrans`・`TcpExtTCPTimeouts`（ホストの名前空間で取れなければ「取れない」と記録し，判定には影響させない）．deploy の通信を含まないよう start の直前・直後に取る．
- **遅れの無い実行だけの中央値**（N = 8 のみ．遅れの問の数が 0 の実行の処理量の中央値．参考値）．

**正しさの確認**（満たさない実行は判定に使わず「欠け」とし，原因を調べて記録する）
- G1：失敗率が 1% 以下．
- G2（方式ごと）：その方式の全ての実行（sr・bk・N = 1・8）で，失敗の無い問の `selected_sources` が問ごとに 100% 一致する．成り立たなければその方式の判定に進まない（本文も要求も同じなので選択は変わらないはず）．
- G3：`run_meta.json` の `sniffio_lookup`・`probe_body` = pre_encoded・`requester_procs`・`http_pool` = per_node・routing・D・`n_questions` が仕様と一致し，`sniffio_installed` が全ての実行で false である（true なら search でも探索の費用が無く比較が成立しない）．
- G4（記録）：2,940 問の hit@2 が Iteration 8・11 の値（fs 0.8041，dp12 0.6830）と一致するか．
- G5（律速の読みだけに効く）：`expert_cpu_util` に 30 台が揃い，`control_cpu_busy` が null でない．

**環境の揺れの規則**（記録のため）：anchor_pre・anchor_post の処理量が [11.127, 14.247] 問/秒，e2e p95 が [3.053, 4.067] 秒（Iteration 7〜11 と同じ範囲）に入るかを記録する．search の主の系列の値が Iteration 11 の pe の同じ条件の範囲（fs N = 1：17.689〜17.846，fs N = 8：124.220〜126.608，dp12 N = 1：37.752〜42.559，dp12 N = 8：172.702〜242.558 問/秒）から ±5% を超えて外れたら「環境が変わった」と記録する．
比べる相手は同じ連続実行の中の search なので，判定の基準は変えない．

**判定の規則**（比べる 2 条件の 3 回の範囲が重ならないときだけ「差がある」）
- **伸びた**（ある方式・N で sr → bk）：bk の 3 回の処理量の範囲が sr の範囲より上にあり重ならず，かつ中央値の比 bk ÷ sr が 1.10 以上．
- **H-S1（主）**：fs × N = 1 が「伸びた」．
- **H-S2**：dp12 × N = 1 が「伸びた」．
- **H-S3（記録）**：fs × N = 8・dp12 × N = 8 のそれぞれが「伸びた」（遅れの問の数を併記する）．
- **このイテレーションの結論**：
  - **棄却（測定不成立）**：G2 が fs で成り立たないか，G3 が 1 つでも不成立か，fs × N = 1 の sr・bk のいずれかで有効な実行が 2 回未満．原因を調べて記録する．
  - **採用**（以後の負荷の実験は `sniffio_lookup: blocked` を明示して流す．既定の値は変えない）：上が当てはまらず，H-S1 が成り立つ．
  - **部分的に支持**：H-S1 が成り立たないが，fs × N = 1 の bk の範囲が sr の範囲より上にある（比 < 1.10），または H-S2 が成り立つ．
  - **棄却（伸びない）**：どれでもない（事前の測定の節約が実機では効かない．実機の質問者の 1 要求の時間の内訳を py-spy で取り直す）．
- 記録（判定に使わない）：方式・N ごとの比，1 要求あたりの質問者の CPU の sr と bk の差（事前の測定の 0.54〜0.63 ms と比べる），N = 8 の E(8) の変化，`requester_cpu_util_per_proc` が 1 に張り付いたままか，e2e p95 の変化．
  **律速の移りの読み**（B33 (c)）：dp12 × N = 8 × bk で `requester_cpu_util_per_proc` の中央値が 0.9 未満かつ最も忙しいノードの `expert_cpu_util` が 1.58 コア（W = 1 の頭打ち約 1.86 コアの 0.85 倍）以上なら「律速が専門家ノードへ移った」と記録する．遅れの問の数が多い実行（≥ 10 問）は per_proc が下がる別の理由があるので，この読みに使わない．

**ノイズの見積もり**：Iteration 11 の pe の 3 回の処理量の幅は，N = 1 で中央値の −0.4%〜+0.5%（fs）・−9.8%〜+1.7%（dp12．37.75 の低い回を含む），N = 8 で −1.0%〜+0.9%（fs）・−13.8%〜+21.1%（dp12．遅れを含む）だった．閾値 1.10 は fs × N = 1 の幅の 10 倍以上で，dp12 × N = 1 の幅にも範囲が重ならない規則を併用すれば取り違えにくい．dp12 × N = 8 は遅れで大きく揺れるので記録だけにする（H-S3）．

**期待効果**（推測．判定に使わない）：1 要求あたりの節約が 0.54〜0.63 ms なら，fs × N = 1 は 1.761 → 1.13〜1.22 ms，処理量は約 17.8 → 25.5〜27.5 問/秒（比 1.44〜1.56）．dp12 × N = 1 は 1.711 → 1.08〜1.17 ms，約 41.8 → 61〜66 問/秒．
N = 8 は Iteration 11 で節約が N = 1 より大きく効いた（事実 3）ので，fs は 125.5 → 180〜200 問/秒の見込み．dp12 × N = 8 は最も忙しいノード（13.102）が約 1.5〜1.6 コアに達し，W = 1 の頭打ちに近づいて比が小さくなる見込み．事前の測定は gpu2 と制御点の偽のノードによるもので，実機の節約の大きさは前後しうる．

**限界**：有線 LAN・検索だけ・閉じた系・制御点 1 台の質問者．設定キーは探索を省くだけで，sniffio を入れたときの `sniffio.current_async_library()` の費用（1 回 0.4 µs）とは 1 要求あたり 0.01 ms 以下の差がある．依存の追加は扱わない（専門家ノード・node-bench の負荷生成の側の同じ費用は残る）．上流の httpcore の新しい版での扱いは調べられていない（Web 検索が拒否された）．

**次の候補**：採用なら，質問者の 1 要求の CPU の次の内訳（httpcore の接続の池の走査・h11 の組み立てと解析・`ProbeResponse.model_validate_json`）を cProfile で取り直し，最大の項目を単一レバーにする．dp12 × N = 8 で律速が専門家ノードへ移ったと読めたら，負荷の実験の `node_workers` の扱い（B31 (a)）を人間に確かめる．棄却なら，実機の質問者を py-spy で取り直して内訳を確かめる．

### 実装・実験（2026-10-15．research-cycle の phase 2）

- 実装 commit `dc58854`（push 済み．実験中の commit なし）：`experiment.sniffio_lookup`（`search`〔既定〕/ `blocked`）．`requester.apply_sniffio_lookup` を `run_experiment` と `requester_procs._worker_main` の 2 か所から呼ぶ．`run_meta.json` に `sniffio_lookup`・`sniffio_installed`．テスト 7 件を追加（pytest 321 件通過）．リポジトリ全体の ruff・mypy には今回と無関係の既存のエラーが残る．
- 手順 0（smoke．fs × blocked × 300 問，N = 1・8）：失敗 0，`selected_sources` が iter8 の anchor と 300/300 一致，`run_meta` は仕様どおり．N = 1 の 1 要求の質問者 CPU は 1.304 ms（iter11 の 1.761 ms より小）．N = 8 の spawn の子で実際に置かれたかは直接は確かめていない．
- 連続実行：26 実行を完走（20:44〜22:42）．deploy の失敗・打ち切り・スキップなし．結果は `results/20261015_iter12_*`，集計は `results/20261015_iter12_sniffio_summary/iter12_summary.out`．
- 正しさの確認：G1（失敗率 0）・G2（fs・dp12 とも 12 実行で `selected_sources` が 100% 一致）・G3（`sniffio_installed` は全て false）・G4（hit@2 は fs 0.8041・dp12 0.6830）・G5 が成立．anchor は前 13.342・後 12.141 問/秒で範囲内．search の中央値と Iteration 11 の pe の範囲 ±5% の比較では，fs × N = 8 だけが外れた（110.977 問/秒．範囲 124.22〜126.608）．
- 処理量（問/秒．search の中央値 → blocked の中央値，比．blocked の範囲はいずれも search より上で重ならない）：fs × N = 1 は 17.721 → 26.404（1.490），fs × N = 8 は 110.977 → 145.145（1.308），dp12 × N = 1 は 42.228 → 50.277（1.191），dp12 × N = 8 は 240.912 → 291.604（1.210）．
- 規則の機械的な出力：H-S1・H-S2 成立，H-S3（記録）は両方の N = 8 で成立．結論は「採用」．
- 記録：1 要求の質問者 CPU の差（search − blocked，ms）は fs N = 1 が 0.574，fs N = 8 が 0.413，dp12 N = 1 が 0.355，dp12 N = 8 が 0.386（事前の測定は 0.54〜0.63）．fs N = 1 の質問者 CPU は 1.762 → 1.189 ms．dp12 × N = 8 × blocked は 3 回とも「律速は専門家ノードへ移っていない」（per_proc 0.941〜1.002，`expert_cpu_util_max` 1.238〜1.301）．
- 遅れの問（probe_s ≥ 0.9 秒．ほぼ全て `probe_node_s_max` < 0.5 秒）：fs × N = 1 の search は 1759〜1833 問，blocked は 438〜561 問と多い．dp12 × N = 1 の blocked は 104・2・227．N = 8 は fs の search 30・1・16，blocked 0・34・11．遅れの無い N = 8 の実行だけの中央値は fs の blocked が 161.288（1 件），dp12 の blocked が 291.604（3 件）．TCP 再送は小さい（dp12 × N = 8 × blocked の `TcpRetransSegs` 4〜14，`TcpExtTCPTimeouts` 2〜5）．再試行は多くの実行で 0〜6，dp12 × N = 1 × blocked の r1 は 22・r3 は 15．
- 注意：上流の httpcore の扱いは未確認（Web 検索が拒否された）．未追跡の `iter7_chain.log` には触れていない．結果と `iter12_*` の成果物は未 commit（フェーズ 3 で行う）．解釈は評価フェーズ．

### Iteration 12 実行済み：分析・考察（2026-10-15．research-cycle の phase 3．判定：採用）

**変更**：config.yaml の `experiment.sniffio_lookup` を `search`（sr）→ `blocked`（bk）と変え，`probe_body: pre_encoded` を固定して fs・dp12 × N ∈ {1, 8} × 3 回（2,940 問，per_node，parallel 30，W = 1，検索だけ）を sr と bk を組ごとに交互に並べて流した（前後の anchor を含めて 26 実行．欠け 0）．事前登録の規則・閾値は結果を見て変えていない．

**正しさの確認と環境の揺れ**：G1（26 実行とも失敗 0）・G2（fs・dp12 とも 12 実行の `selected_sources` が全問一致）・G3（`sniffio_installed` は全て false）・G5 は成立し，G4（hit@2）は fs 0.8041・dp12 0.6830 で Iteration 8・11 と同じ．
前後の anchor は 13.342・12.141 問/秒（e2e p95 3.617・3.772 秒）で事前登録の範囲の内．sr の中央値は fs × N = 8 だけが Iteration 11 の pe の範囲の ±5% から外れた（110.977．下の事実 5 で扱う）．

**結果と判定**（処理量．問/秒．3 回の最小〜中央値〜最大）

| 条件 | sr | bk | 比（中央値） | bk の最小 ÷ sr の最大 | 1 要求の質問者の CPU（ms．sr → bk） | 遅れの問（sr / bk．probe_s ≥ 0.9 秒） |
|---|---|---|---|---|---|---|
| fs N = 1 | 17.554〜17.721〜17.780 | 24.850〜26.404〜26.617 | 1.490 | 1.398 | 1.762 → 1.189 | 1759・1833・1797 / 478・561・438（待ち行列．事実 3） |
| fs N = 8 | 104.700〜110.977〜124.356 | 138.133〜145.145〜161.288 | 1.308 | 1.111 | 1.900 → 1.487 | 30・1・16 / 0・34・11 |
| dp12 N = 1 | 42.068〜42.228〜43.072 | 44.376〜50.277〜54.251 | 1.191 | 1.030 | 1.695 → 1.340 | 13・20・13 / 104・2・227 |
| dp12 N = 8 | 205.206〜240.912〜247.831 | 276.325〜291.604〜294.681 | 1.210 | 1.115 | 2.268 → 1.882 | 2・1・1 / 0・0・0 |

- 規則の機械的な出力：H-S1（fs × N = 1）成立，H-S2（dp12 × N = 1）成立，H-S3（記録）は fs・dp12 × N = 8 とも成立．
- **このイテレーションの結論：採用**（G2・G3 成立，fs × N = 1 の有効な実行は sr・bk とも 3 回，H-S1 成立）．以後の負荷の実験は `sniffio_lookup: blocked` を `probe_body: pre_encoded` と併せて明示して流す．既定の値は `search` のまま．
- **ノイズか信号か**：fs × N = 1 の sr の 3 回の幅は中央値の −0.9%〜+0.3%（Iteration 11 の pe の −0.4%〜+0.5% と同じ程度）で，bk の最小と sr の最大の隙間は +39.8% ある．幅の 30 倍以上で，ノイズでは説明できない．
  dp12 × N = 1 は規則を満たすが，隙間は +3.0% しかなく，bk の幅（−11.7%〜+7.9%）は下の事実 4 の遅れによる．H-S2 の成立は「規則の上では成立，余裕は小さい」と読む．

**分析**

事実（記録から計算したもの）
1. **N = 1 の処理量の比は，1 要求あたりの質問者の CPU の比の逆数とほぼ一致する**（Iteration 11 の事実 1 と同じ）．fs × N = 1 は 1.762 ÷ 1.189 = 1.482 に対して処理量の比 1.490．`requester_cpu_util_per_proc` は sr・bk とも 0.99〜1.01 で，律速は質問者のプロセスのままである．dp12 × N = 1 の遅れの少ない r2（遅れ 2 問）だけで比べると，CPU の比 1.695 ÷ 1.328 = 1.276 に対して処理量の比 54.251 ÷ 42.228 = 1.285 で同じく一致する．
2. **実機の節約の大きさは fs では事前の測定と合い，dp12 では小さい**．fs × N = 1 の 1 要求あたりの節約は 0.574 ms（事前の測定：gpu2 の pre の上で 0.54 ms，Iteration 11 の制御点の base の上で 0.63 ms）．dp12 × N = 1 は 0.355 ms（r2 だけで 0.367 ms）で約 6 割である．
   sniffio の探索は probe・retrieve のどちらの要求でも起きるので，Iteration 11 のように「変えたのは probe だけ」という説明は使えない．節約の差の理由は未確認である（推測は下）．
3. **fs × N = 1 の「遅れの問」の数（sr 約 1,800 問，bk 約 500 問）は，TCP の遅れではなく質問者の CPU の待ち行列による**．fs × N = 1 の probe_s の中央値は sr 0.998〜1.037 秒，bk 0.667〜0.698 秒，p95 は sr 1.64〜1.68 秒・bk 1.04〜1.17 秒で，0.9 秒の閾値は分布の本体にかかっている（anchor も 300 問のうち 254・255 問）．
   質問者が 1 コアに張り付いた N = 1 で 30 問を同時に流すと，1 問の probe の 30 要求が他の 29 問の要求と CPU を取り合うので，probe_s は 1 問の CPU の約 30 倍になる．bk で数が減ったのは，1 要求の CPU が減って待ち行列が短くなったためで，遅れの原因が減ったのではない．
   **この指標（probe_s ≥ 0.9 秒）は probe_s の中央値が 0.1 秒前後の N = 8 でだけ意味がある**．N = 1 の値は判定・解釈に使わない（事前登録はこの区別をしていなかった）．
4. **dp12 × N = 1 × bk の r1・r3 は，本当の遅れと再試行で処理量が下がった**．probe_s の中央値が 0.28〜0.33 秒の中で 0.9 秒以上の問が 104・227 問あり，再試行が 22・15 回（他の N = 1 の実行は 0〜6 回），新しい接続の数が 652・736（r2 は 453，sr は 460〜507）と多く，`requester_cpu_util_per_proc` が 0.946・0.894 に下がった．再試行は `httpx.ReadError`・`RemoteProtocolError`・`ConnectError` のどれかで起きる（`post_with_retry`）が，requester.log に例外の型が残らないので区別できない．
   同じ bk でも fs × N = 1 の再試行は 1〜3 回（sr 4〜6 回）で，bk に結び付ける根拠は無い．
5. **fs × N = 8 の sr が「環境が変わった」と出たのは，遅れの問を含む回による**．sr の 3 回のうち遅れが 1 問だけの r2（124.356，per_proc 1.000）は Iteration 11 の pe の範囲（124.22〜126.608）の内にあり，遅れの 30・16 問の r1・r3（104.7・111.0，per_proc 0.819・0.908）が中央値を下げた．基準の水準そのものが変わった根拠は無い．
   遅れの少ない回どうし（sr r2 124.356 対 bk r1 161.288．bk r1 は遅れ 0 問）で比べると比は 1.297 で，CPU の比 1.900 ÷ 1.487 = 1.278 と合う．
6. **N = 8 の節約は N = 1 より小さく，E(8) は fs で下がった**（Iteration 11 と逆）．1 要求の CPU の N = 1 → 8 の増え方は，fs で sr +7.8%（1.762 → 1.900）・bk +25%（1.189 → 1.487），dp12 で sr +34%・bk +40%．遅れの少ない回で計算した fs の E(8) は sr 0.877 → bk 0.764 で，bk の N = 8 の伸びは N = 1 の伸び（1.490）より小さい（1.30）．
7. **dp12 × N = 8 × bk でも律速は専門家ノードへ移っていない**．bk の 3 回は遅れ 0 問・per_proc 0.941〜1.002・最も忙しいノードの `expert_cpu_util` 1.238〜1.301 コア（閾値 1.58 未満．W = 1 の頭打ち約 1.86 コアの約 7 割）．処理量 291.6 問/秒は Iteration 8 の N = 8（186.2）の 1.57 倍，Iteration 11 の pe の遅れの無い回（242.6）の 1.20 倍で，全体で約 4,080 要求/秒になった．
8. **期待効果との比較**：fs × N = 1 は 25.5〜27.5 の見込みに対して 26.40（内），dp12 × N = 1 は 61〜66 に対して 50.28（下．事実 2・4），fs × N = 8 は 180〜200 に対して 145.1（遅れの無い回で 161.3．下．事実 6），dp12 × N = 8 は「律速が専門家ノードへ移って比が小さくなる」見込みに対して，移らずに 1.21（事実 7）．
9. **N = 8 の spawn の子で `sys.modules["sniffio"] = None` が置かれたことは，間接にだけ確かめた**．N = 8 の要求は全て spawn の子が送り，bk の 1 要求の CPU は fs で 0.413 ms，dp12 で 0.386 ms 低く，処理量の範囲も sr と重ならない．子で置かれていなければ sr と bk は同じ経路になり，この差は出ない．子の中で直接確かめた記録（ログ等）は無い．
10. **制御点の TCP の再送の差分は，質問者の通信を測れていない可能性が高い**．`docker/compose.requester.yml` に `network_mode` の指定が無く，質問者のコンテナは既定のブリッジのネットワーク（ホストと別のネットワークの名前空間）で動く．Linux の TCP の統計（`nstat` が読む `/proc/net/snmp`・`netstat`）はネットワークの名前空間ごとなので，`iter12_chain.sh` がホストで取った値には質問者のソケットの再送が入らない．
    実際に，遅れの問の数と再送の数は対応しない（dp12 × N = 8 × bk は遅れ 0 問で `TcpExtTCPTimeouts` 2〜5，fs_n8_bk_r2 は遅れ 34 問で 1，fs_n1_sr_r1 は遅れ 1,759 問〔待ち行列〕で 0）．B33 (b) の「TCP の再送」の仮説はこの記録では確かめも否定もできていない．

推測（上の事実と矛盾しないが，未確認のもの）
- 事実 2（dp12 の節約が fs の約 6 割）は，httpcore が 1 要求のうちに `current_async_library()` を呼ぶ回数（同期の部品〔Lock・Event・Semaphore〕を作る回数）が，接続の池の状態によって変わるためと読める．fs は 1 問で全 30 台へ一斉に送るので池の待ちが起きやすく，dp12 は宛先が分散して待ちの部品を作る回数が少ない，という形である．回数は数えていない．
- 事実 6 は，N = 8（物理 6 コアを超える）で処理量が上がるほど，同じ物理コアの取り合いやカーネルの通信処理（制御点の `control_cpu_busy` は bk で 0.59〜0.69）の割合が増え，1 要求の CPU が増えると読める．sniffio の探索（`stat` のシステムコール）を除いた残りが物理コアの取り合いに敏感な処理で占められる，という読みもありうるが区別していない．
- 事実 4 の再試行は，ノードが keep-alive の接続を閉じた直後に質問者が同じ接続で送った競合（`RemoteProtocolError`・`ReadError`）と読める（新しい接続の数が多いことと合う）．bk で 1 要求が速くなり，接続の再利用の間隔が変わったことが関わるかは分からない．

**想定外の挙動**：上の事実 3（N = 1 で遅れの指標が待ち行列を数えていた）と事実 10（TCP の再送の記録が質問者の名前空間を見ていない）は，事前登録の記録の指標の設計の誤りで，判定には影響しない．言語崩れ・発散・OOM は該当なし．

**学び**
- 質問者の 1 要求の CPU を減らすレバーは，N = 1 では「処理量の比 ≈ 1 要求の CPU の比の逆数」が 2 回続けて成り立った（Iteration 11・12）．以後も N = 1 の効果は事前の測定（偽のノード 30 個）で見積もれる．ただし同じ費用でも方式によって 1 要求あたりの節約が違いうる（fs 0.574 対 dp12 0.355 ms）ので，事前の測定は fs と dp12 の両方の要求の形で取る．
- N = 8 の効果は N = 1 の比からは見積もれない．Iteration 11 は N = 8 の方が大きく効き（1.53 対 1.33），今回は小さく効いた（1.31 対 1.49）．N = 8 の値は実機で測るしかない．
- 「遅れの問」の指標は probe_s の中央値に比べて閾値が十分に大きい条件（N = 8）でだけ使う．N = 1 では待ち行列で probe_s が 1 秒前後になるので，閾値を相対（例えばその実行の probe_s の中央値の 5 倍）にするか，N = 8 だけで数える．
- 質問者は既定のブリッジのネットワークで動くので，TCP の再送はホストではなく質問者のコンテナのネットワークの名前空間（`docker exec <requester> cat /proc/net/netstat` 等，または `nsenter -t <pid> -n nstat`）で取る必要がある．
- 制御点 1 台の質問者（N = 8）の処理量は Iteration 8 → 11 → 12 で dp12 186.2 → 242.6（遅れの無い回）→ 291.6 問/秒，fs 82.4 → 125.5 → 161.3（遅れの無い回）問/秒になった．最も忙しい専門家ノードは dp12 で約 1.3 コアで，W = 1 の頭打ち（約 1.86 コア）までまだ約 1.4 倍の余裕がある．

**限界**
- 設定キーは質問者のプロセスの探索を省くだけで，専門家ノード・node-bench の負荷生成の側の同じ費用は残る．`uv add sniffio` を既定にするか（B34 (a)）は人間の判断に残したまま．上流の httpcore の新しい版での扱いは，Web 検索が権限で拒否されたので確かめていない．
- 再試行の例外の型・遅れの原因は記録が無く，dp12 × N = 1 × bk の幅の理由は推測である．
- 有線 LAN・検索だけ・閉じた系・制御点 1 台の質問者である．

**次の一手**（backlog B35 [auto-decided]）：Iteration 11 の cProfile で sniffio の次に上位だった費用（httpcore の接続の池の走査 `_assign_requests_to_connections`，h11 の組み立てと解析，anyio，`ProbeResponse.model_validate_json`）を，pre_encoded × blocked の上で制御点の事前の測定（fs と dp12 の両方の要求の形）で取り直し，最大の項目を 1 つ除く単一レバーにする．同時に，遅れの指標を N = 8 だけに限り，TCP の再送を質問者のコンテナの名前空間で取るよう記録の指標を直す．

## Iteration 11: 質問者の probe の本文を問ごとに 1 回だけ符号化したときの処理量

### 調査・計画（2026-10-15．research-cycle の phase 1）

**レバーの由来**：backlog B31 [auto-decided]（Iteration 10 は採用．専門家ノードの余裕は W = 1 でも制御点 1 台の質問者の約 3.8 倍あり，システム全体の律速は質問者の 1 要求あたりの CPU）．
config.yml の levers 末尾の `requester.probe_body: [pre_encoded]`（仮称）を，**config.yaml の新しいキー `experiment.probe_body`（`per_request`〔既定．今の挙動〕/ `pre_encoded`）**として確定した（backlog B32）．ノードの API・要求の意味・方式の選択・データ・シャード・`cluster` は変えない．質問者を複数のデバイスに置く形（B25 (a)）は扱わない．

**コードから確かめたこと**（事実）
- `src/atrium/requester.py` の `Requester._probe` の `ask` は，宛先のノードごとに `ProbeRequest(shard_ids=..., embedding=embeddings[encoder].tolist())` を作り，`post_with_retry` が `client.post(url, json=req.model_dump())` で送る．1 問の flood_score では同じ 768 次元の埋め込みを 30 回 `tolist` → pydantic の検証 → `model_dump` → JSON にしている．
- httpx 0.28.1 の `json=` は `json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")` で本文を作る（`.venv/.../httpx/_content.py` の `encode_json`）．同じ区切り・同じキーの順（`shard_ids`，`embedding`）で bytes を組めば，ノードが受け取る本文は**バイト単位で今と同じ**になる．
- `retrieval_only` の 1 問は probe（fs で 30 台，dp12 で約 12 台）と `/v1/retrieve`（m = 2）からなる．今回は probe だけを変える（retrieve の 2 要求は変えない）．
- 質問者の環境（uv.lock・制御点の `atrium-full` のイメージ）には `sniffio` が入っていない．httpcore 1.0.9 の `current_async_library`（`httpcore/_synchronization.py`）は呼ばれるたびに `import sniffio` を試み，失敗した import は `sys.modules` に残らないので，毎回 `sys.path` の探索（`find_spec`・`stat`）が走る．anyio 4.15.1 は sniffio に依存しない．

**事前の測定**（B31 の指示．制御点 wafl-ctrl5 の `atrium-full` のコンテナで，localhost の偽のノード 30 個〔受け取った `ProbeRequest` を検証して固定の得点を返す FastAPI〕へ，質問者と同じ `per_node` の httpx と `post_with_retry`・`ProbeResponse.model_validate_json` で，parallel 30・1 問 30 probe を 300 問×3 回．偽のノードは同じ 12 コアを使う．
スクリプトと出力は `results/20261015_iter11_probe_body_summary/prestudy/`．判定に使わない）

| 質問者 1 プロセスの変種 | probe の要求/秒（3 回） | 中央値 | 1 要求の時間（ms） | 比 |
|---|---|---|---|---|
| 今の挙動（base） | 376.4・381.8・384.2 | 381.8 | 2.62 | 1.00 |
| 本文を問ごとに 1 回だけ符号化（pre） | 471.4・484.5・497.4 | 484.5 | 2.06 | 1.27 |
| httpx の INFO のログを止める（base_quiet） | 385.7・387.9・388.6 | 387.9 | 2.58 | 1.02 |
| sniffio を入れる（base + sniffio．記録） | 497.1・501.9・504.6 | 501.9 | 1.99 | 1.31 |
| pre + sniffio（記録．2 つのレバー） | 687.5・703.9・704.5 | 703.9 | 1.42 | 1.84 |

- 1 要求あたりの内訳（今の挙動 2.62 ms に対して）：本文の符号化 約 0.55 ms（21%），sniffio の import の失敗 約 0.63 ms（24%），httpx の INFO のログ 約 0.04 ms（2%）．2 つの節約はほぼ足し算で効く（2.62 − 0.55 − 0.63 = 1.44 ms の予測に対して pre + sniffio は 1.42 ms）．
- 操作端末 gpu2（論理 64 CPU）でも同じ順位だった（base 457〜476，pre 567〜582，sniffio 648〜656，pre + sniffio 875〜887 要求/秒）．cProfile では `json/encoder.py` の `iterencode` が tottime の 1 位，`_find_and_load`（`current_async_library` から 1 要求あたり約 9.5 回）・httpcore の `_assign_requests_to_connections`（接続の池の走査）が続く．
- **レバーの選び直しの判断**：B31 は「本文の符号化の割合が小さければ最大の項目に選び直してよい」とした．本文の符号化は 21% で小さくないので，**レバーは予定どおり本文の符号化**とする．sniffio の欠落（24%．1 位だが差は 3 ポイント）は次の候補として backlog B32 に記録する．ログの水準は 2% で候補から外す．
- 制御点の最初の試行では，6 回の測定のどこかで `httpx.ReadError` が 1 回出た（出力が切れており，どの変種かは不明．偽のノードの起動を 20 秒しか待っていないことによる可能性．推測）．2 回目の試行（表の値）は失敗 0．

**調査で分かったこと**（tavily-search・tavily-extract．事実と推測を分けて書く）
- httpx の `AsyncClient` は同時の要求が多いと aiohttp より大幅に遅いことが報告されており（20 並列で 10 倍以上の差．localhost の小さな GET．M. Sintonen, encode/httpx issue #3215, 2024．現在は pydantic/httpx2 issue #827 に移されている．https://github.com/pydantic/httpx2/issues/827 ），
  保守者は原因の候補に h11 による HTTP の組み立てと解析の CPU，anyio を介した非同期の層の CPU を挙げている（T. Christie の同 issue のコメント，2024-06-06）．今回の cProfile で httpcore の接続の池の走査と anyio の `extra_attributes` が上位に出たことと矛盾しない．HTTP クライアントの置き換え（aiohttp 等）は 1 要求の CPU をさらに下げうる候補だが，接続の池・再試行・`per_node` の作り直しを伴うので今回は扱わない．
- 標準の `json` は他の実装より遅く，twitter.json の直列化で orjson 0.11 ms に対して json 1.36 ms という比較がある（ijl/orjson の README．https://github.com/ijl/orjson ）．orjson は numpy の配列を直接直列化できる．ただし float の文字列の表現が標準の `json` と一致する保証はなく，ノードが受け取る数値が変わりうる（推測．確かめていない）ので，今回は**標準の `json` のまま回数だけを減らし**，本文をバイト単位で今と同じに保つ．
- 1 回の符号化の結果を宛先ごとに使い回すのは，埋め込みが問ごとに 1 つで宛先によって変わらないので，結果を変えない置き換えである（Iteration 6 の重心の前計算と同じ型）．

**問い**：(1) 本文の符号化を問ごと（検索器ごと）に 1 回にすると，実機（30 台・2,940 問）の質問者 1 プロセスの処理量は事前の測定と同じ程度（約 1.2〜1.3 倍）伸びるか．(2) 1 問あたりの probe の数が少ない device_probe（D = 12）でも伸びるか．(3) N = 8（物理コアを超える）でも同じ比で伸びるか．

**仮説**
- **H-B1（主）**：flood_score × N = 1 で，`pre_encoded` の 3 回の処理量の範囲が `per_request` の範囲より上にあり重ならず，かつ中央値の比が 1.10 以上．仕組み：N = 1 は質問者のプロセスが 1 コアに張り付いて律速（Iteration 8 の per_proc 1.00）なので，1 要求あたりの CPU を約 0.55 ms 減らせば，その分だけ処理量が伸びる．
- **H-B2**：device_probe（D = 12）× N = 1 で H-B1 と同じ規則が成り立つ．
- **H-B3（記録）**：N = 8 で fs・dp12 のそれぞれ H-B1 と同じ規則が成り立つ．

**単一レバー**：config.yaml の **`experiment.probe_body` を `per_request` → `pre_encoded`** と変える．それ以外（方式・D・N・parallel・問・`http_pool`・ノードの W）は両方の値で同じにする．
- **キーを設定キーにした理由**：Iteration 6（重心の前計算）はコードの置き換えにしたが，今回は事前の測定のとおり sniffio の欠落という別の費用が同じ経路にあり，次のイテレーションで同じ基準（`per_request`）と比べ直す可能性が高い．設定キーなら同じイメージで両方を流せ，連続実行の中で交互に並べて時間の揺れを打ち消せる．
- **実装**（phase 2 で行う．事前登録の commit に含める）
  - `src/atrium/config.py`：`ExperimentConfig.probe_body: Literal["per_request", "pre_encoded"] = "per_request"`．`config.yaml` に `probe_body: per_request` を足す．
  - `src/atrium/requester.py`：`_probe` の始めに，`pre_encoded` なら宛先のノードが使う検索器ごとに `json.dumps(embeddings[encoder].tolist(), ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()` を 1 回だけ作り，`ask` の中ではノードの `shard_ids` の JSON（同じ区切り）と連結して `b'{"shard_ids":' + … + b',"embedding":' + … + b'}'` を作る．
    `post_with_retry` は本文に `dict` のほかに `bytes` を受け取れるようにし，`bytes` なら `content=` と `Content-Type: application/json` で送る（再試行の挙動は同じ）．`per_request` の経路は変えない．`/v1/retrieve` と `/v1/answer` は変えない．
  - `src/atrium/experiment.py`：`run_meta.json` に `probe_body` を残す．
  - テスト（`tests/test_probe_body.py` 等）：同じ埋め込み・`shard_ids` で，`pre_encoded` の本文が `httpx` の `json=req.model_dump()` が作る本文と**バイト単位で一致**すること（複数の `shard_ids`・空でない 768 次元・負の値・非常に小さい値を含む），NaN を含む埋め込みは両方の経路で例外になること，既定値が `per_request` であること，
    実際のノードの ASGI アプリへ `pre_encoded` で送った probe の得点が `per_request` と一致すること．
  - 文書：`docs/d0002_configuration.md`（`probe_body`），`docs/d0004_metrics.md`（`run_meta.json` の `probe_body`）．
  - 連続実行：`results/20261015_iter11_probe_body_summary/` に `iter11_chain.sh`（`iter8_chain.sh` を写し，`probe_body` を `experiment` の直下のキーとして渡す）・`iter11_specs.template.txt`・`iter11_smoke_specs.template.txt`・集計 `iter11_summary.py`（下の規則を機械的に出す．合成の結果で動作を確かめる）．

**固定する構成**：`dataset: enronqa`，`answer_mode: retrieval_only`，m = 2，`http_pool: per_node`，parallel 30（全プロセスの合計），test の全 2,940 問（`question_limit: null`），`node_workers: 1`（deploy の既定），T4 以来の 30 台 × 5 受信箱の配置，各回の前に deploy し直す（Iteration 8 と同じ）．
連続実行の間は制御点で他のコンテナを動かさず commit もしない．sniffio は入れない（今の環境のまま）．

### 事前登録（2026-10-15．実装の後，実行の前に commit・push する．結果を見て変えない）

**手順 0：実機の動作確認**（連続実行の前に 1 回．判定に使わない）
1. docker の権限の確認：`docker info > /dev/null 2>&1 && echo ok`．ok でなければ 1 回も流さずに止め，backlog に `[needs-human]` を記録する．
2. `<date>_iter11_smoke_fs_pe`（`dataset=enronqa answer_mode=retrieval_only question_limit=2 http_pool=per_node routing=flood_score parallel=30 requester_procs=1 probe_body=pre_encoded`）を deploy → start → analyze で 1 回流す．
3. 次を全て満たすことを確かめる．満たさなければ連続実行を流さず，原因を調べて記録する：失敗 0 問，300 問の `selected_sources` が `results/20261015_iter8_anchor_fs_n1_p30_post/results.jsonl` と 300/300 一致，`run_meta.json` の `probe_body` = pre_encoded・`http_pool` = per_node・`requester_procs` = 1，`expert_cpu_util` に 30 台が揃い，`control_cpu_busy` が null でない．

**手順 1：実機の連続実行**（`iter11_specs.template.txt` の `<date>` を実行日にした `iter11_specs.txt` を `iter11_chain.sh` に**絶対パス**で渡す）
1. 環境の揺れの確認（前）：flood_score × N = 1 × parallel 30 × 300 問（`question_limit=2`）× `per_request` を 1 回（anchor_pre）．
2. 主の系列：方式 {fs，dp12（`routing=device_probe routing.probe_d.enronqa=12`）} × N ∈ {1, 8} × `probe_body` ∈ {per_request（pr），pre_encoded（pe）} × 3 回，2,940 問．
   各回の中は fs_n1 → fs_n8 → dp12_n1 → dp12_n8 の順に流し，各組で r1・r3 は pr → pe，r2 は pe → pr の順にする（時間の揺れを両方の値に均等に掛けるため）．
3. 環境の揺れの確認（後）：1 と同じ（anchor_post）．
- 計 26 実行（手順 0 を除く）．所要は約 2〜2.5 時間の見込み（Iteration 8 の 1 実行あたりの deploy などの約 3.8 分 × 26 と，流す時間の合計約 30 分）．deploy の失敗の扱い・失敗率の打ち切りは Iteration 8 と同じ（`iter11_chain.sh`）．

**指標**（Iteration 8 と同じ．`docs/d0004_metrics.md`）：処理量（成功した問の数 ÷（`finished_at` − `started_at`）），e2e_s・probe_s の p50・p95，失敗率，再試行の数，1 秒あたりの HTTP 要求の数，`requester_cpu_util`・`requester_cpu_util_per_proc` の中央値，`expert_cpu_util_max`，`control_cpu_busy`，2,940 問の hit@2．
加えて **1 要求あたりの質問者の CPU**（`requester_cpu_s` ÷ HTTP 要求の数．ms）を記録する．主の量は各条件の 3 回の処理量（最小〜中央値〜最大）．

**正しさの確認**（満たさない実行は判定に使わず「欠け」とし，原因を調べて記録する）
- G1：失敗率が 1% 以下．
- G2（方式ごと）：その方式の全ての実行（pr・pe・N = 1・8）で，失敗の無い問の `selected_sources` が問ごとに 100% 一致する．成り立たなければその方式の判定に進まない（本文がバイト単位で同じなら選択は変わらないはず）．
- G3：`run_meta.json` の `probe_body`・`requester_procs`・`http_pool` = per_node・routing・D・`n_questions` が仕様と一致する．
- G4（記録）：2,940 問の hit@2 が Iteration 8 の値（fs 0.8041，dp12 0.6830）と一致するか．
- G5（律速の読みだけに効く）：`expert_cpu_util` に 30 台が揃い，`control_cpu_busy` が null でない．

**環境の揺れの規則**（記録のため）：anchor_pre・anchor_post の処理量が [11.127, 14.247] 問/秒，e2e p95 が [3.053, 4.067] 秒（Iteration 7〜10 と同じ範囲）に入るかを記録する．`per_request` の主の系列の値が Iteration 8 の同じ条件の範囲（fs N = 1：13.286〜13.574，fs N = 8：78.11〜84.95，dp12 N = 1：32.22〜32.82，dp12 N = 8：178.3〜186.7 問/秒）から ±5% を超えて外れたら「環境が変わった」と記録する．
比べる相手は同じ連続実行の中の `per_request` なので，判定の基準は変えない．

**判定の規則**（比べる 2 条件の 3 回の範囲が重ならないときだけ「差がある」）
- **伸びた**（ある方式・N で pr → pe）：pe の 3 回の処理量の範囲が pr の範囲より上にあり重ならず，かつ中央値の比 pe ÷ pr が 1.10 以上．
- **H-B1（主）**：fs × N = 1 が「伸びた」．
- **H-B2**：dp12 × N = 1 が「伸びた」．
- **H-B3（記録）**：fs × N = 8・dp12 × N = 8 のそれぞれが「伸びた」．
- **このイテレーションの結論**：
  - **棄却（測定不成立）**：G2 が fs で成り立たないか，G3 が 1 つでも不成立か，fs × N = 1 の pr・pe のいずれかで有効な実行が 2 回未満．原因を調べて記録する．
  - **採用**（以後の負荷の実験は `probe_body: pre_encoded` を明示して流す．既定の値は変えない）：上が当てはまらず，H-B1 が成り立つ．
  - **部分的に支持**：H-B1 が成り立たないが，fs × N = 1 の pe の範囲が pr の範囲より上にある（比 < 1.10），または H-B2 が成り立つ．
  - **棄却（伸びない）**：どれでもない（事前の測定の節約が実機では効かない．実機の質問者の 1 要求の時間の内訳を py-spy で取り直す）．
- 記録（判定に使わない）：方式・N ごとの比，1 要求あたりの質問者の CPU の pr と pe の差（事前の測定の約 0.55 ms と比べる），N = 8 の E(8) の変化，`requester_cpu_util_per_proc` が 1 に張り付いたままか（律速が質問者のままか），e2e p95 の変化，`expert_cpu_util_max`．

**ノイズの見積もり**：Iteration 8 の 3 回の処理量の幅は，N = 1 で中央値の −1.4%〜+0.7%（fs）・−1.2%〜+0.6%（dp12），N = 8 で −5.1%〜+3.2%（fs）・−4.2%〜+0.3%（dp12）だった．閾値 1.10 は N = 1 の幅の約 5 倍で，N = 8 の幅でも範囲が重ならない規則を併用すれば取り違えにくい．

**期待効果**（推測．判定に使わない）：事前の測定の 1 要求あたり約 0.55 ms の節約が実機でも同じなら，fs × N = 1 は 1 問 約 74.2 ms のうち probe 30 要求分の 16.5 ms が減り，約 13.5 → 17.0〜17.5 問/秒（比 1.25〜1.30）．dp12 × N = 1 は probe 約 12 要求分の 6.6 ms が減り，約 32.6 → 40〜42 問/秒（比 1.23〜1.28）．
N = 8 は物理 6 コアを超えるので比は同じか少し小さい見込み（fs 95〜105，dp12 210〜235 問/秒）．事前の測定は偽のノードが同じ 12 コアを使い，ループバックで測ったものなので，実機の節約の大きさは前後しうる．

**限界**：有線 LAN・検索だけ・閉じた系．変えるのは probe の本文だけで，`/v1/retrieve`（1 問 2 要求）の本文は今の作り方のままである．標準の `json` のまま回数を減らすだけで，直列化の速い実装（orjson）・HTTP クライアントの置き換え・sniffio の欠落は扱わない．専門家ノードの側の JSON の解析の費用は変わらない．

**次の候補**：採用なら，事前の測定で次に大きい sniffio の欠落（約 24%）を単一レバーにする（B32）．その後も質問者が律速なら，httpcore の接続の池の走査・h11 の CPU を減らす HTTP クライアントの置き換えを調べる．棄却なら，実機の質問者を py-spy で取り直して内訳を確かめる．

### 実験の実行（2026-10-15．research-cycle の phase 2）

全 26 実行が完了した（chain は 20:09:30 に ALL DONE）．26 実行すべてで start・inner・analyze の終了コードが 0，failure_rate 0.0，再試行の行なし．実験後の config.yaml に差分なし．
結果は `results/20261015_iter11_probe_body_summary/iter11_summary.out`．なお `atrium metrics --json` は最新の results である iter9_smoke_anchor を返すため，iter11 の値は iter11_summary.py の出力を使う．

事前登録の規則の機械的な出力（3 回の中央値，問/秒）：G1・G3・G5 は 26 実行すべてで成立，G2（selected_sources の一致率）は fs・dp12 とも最小 1.0000，G4（hit@2）は fs 0.8041・dp12 0.683 で Iteration 8 と 5e-4 以内．前後の anchor は 13.223・12.827 で Iteration 8 の範囲内．

| 条件 | pr | pe | 比 | pe の範囲は pr と |
|---|---|---|---|---|
| fs N=1 | 13.387 | 17.756 | 1.326 | 重ならない（H-B1 成立） |
| fs N=8 | 81.835 | 125.510 | 1.534 | 重ならない |
| dp12 N=1 | 32.181 | 41.844 | 1.300 | 重ならない（H-B2 成立） |
| dp12 N=8 | 185.561 | 200.262 | 1.079 | 重なる（H-B3 のうち不成立） |

機械的な結論は「採用」．記録：1 要求あたりの質問者 CPU（ms，pr → pe）は fs N=1 で 2.335 → 1.761，dp12 N=1 で 2.193 → 1.711．dp12 N=8 の pe は 172.7・200.3・242.6 とばらつき，expert_cpu_util_max が 1.037 に達した回がある．

### Iteration 11 実行済み（2026-10-15．research-cycle の phase 3．判定：採用）

**変更**：config.yaml の `experiment.probe_body` を `per_request`（pr）→ `pre_encoded`（pe）と変え，fs・dp12 × N ∈ {1, 8} × 3 回（2,940 問，per_node，parallel 30，検索だけ）を pr と pe を組ごとに交互に並べて流した（前後の anchor を含めて 26 実行）．事前登録の規則・閾値は結果を見て変えていない．

**正しさの確認と環境の揺れ**：G1（26 実行とも失敗 0）・G2（fs・dp12 とも 12 実行の `selected_sources` が全問一致）・G3・G5 は成立し，G4（hit@2）は fs 0.8041・dp12 0.6830 で Iteration 8 と同じ．
前後の anchor は 13.223・12.827 問/秒（e2e p95 3.826・3.520 秒）で事前登録の範囲の内．pr の主の系列の中央値は 4 条件とも Iteration 8 の同じ条件の範囲の ±5% の内で，環境は変わっていない．

**結果と判定**（処理量．問/秒．3 回の最小〜中央値〜最大）

| 条件 | pr | pe | 比（中央値） | 範囲 | 1 要求の質問者の CPU（ms．pr → pe） | E(8)（pr → pe） |
|---|---|---|---|---|---|---|
| fs N = 1 | 13.272〜13.387〜13.422 | 17.689〜17.756〜17.846 | 1.326 | 重ならない | 2.335 → 1.761 | |
| fs N = 8 | 70.389〜81.835〜84.737 | 124.220〜125.510〜126.608 | 1.534 | 重ならない | 2.861 → 1.923 | 0.764 → 0.884 |
| dp12 N = 1 | 31.142〜32.181〜32.874 | 37.752〜41.844〜42.559 | 1.300 | 重ならない | 2.193 → 1.711 | |
| dp12 N = 8 | 184.555〜185.561〜187.577 | 172.702〜200.262〜242.558 | 1.079 | 重なる | 3.002 → 2.265 | 0.721 → 0.598 |

- 規則の機械的な出力：H-B1（fs × N = 1）成立，H-B2（dp12 × N = 1）成立，H-B3 は fs × N = 8 で成立・dp12 × N = 8 で不成立（記録）．
- **このイテレーションの結論：採用**（G2・G3 成立，fs × N = 1 の有効な実行は pr・pe とも 3 回，H-B1 成立）．以後の負荷の実験は `probe_body: pre_encoded` を明示して流す．既定の値は `per_request` のまま（B32 (b)）．
- **ノイズか信号か**：fs × N = 1 の pr の 3 回の幅は中央値の −0.9%〜+0.3%（Iteration 8 の −1.4%〜+0.7% と同じ程度）で，pe の最小と pr の最大の隙間は +31.8% ある．dp12 × N = 1 でも隙間は +14.8%（pe の r3 が 37.75 と低い回を含めて）で，幅の 10 倍以上である．N = 1 の 2 条件の伸びはノイズでは説明できない．
  dp12 × N = 8 の pe の幅（−13.8%〜+21.1%）は Iteration 8 の N = 8 の幅（−4.2%〜+0.3%）より大きく，下の「想定外の挙動」の遅れによる．

**分析**

事実（記録から計算したもの）
1. **N = 1 の処理量の比は，1 要求あたりの質問者の CPU の比の逆数とほぼ一致する**．fs × N = 1 は 2.335 ÷ 1.761 = 1.326 で処理量の比 1.326 と同じ，dp12 × N = 1 は 1.282 に対して 1.300．`requester_cpu_util_per_proc` は pr・pe とも 1.00 に張り付いたままで，律速は質問者のプロセスのままである．
2. **実機の節約の大きさは事前の測定と合う**．fs × N = 1 の 1 要求あたりの節約は 0.574 ms（事前の測定 0.55 ms）．dp12 は 1 問 14 要求のうち probe が 12 要求なので，全要求で均した 0.482 ms は probe 1 要求あたり約 0.56 ms にあたる．retrieve の 2 要求は変えていないので，節約は probe の本文の分だけで説明できる．
3. **N = 8 では節約が N = 1 より大きい**（fs：0.938 ms 対 0.574 ms）．pr の 1 要求の CPU は N = 1 → 8 で 23% 増える（2.335 → 2.861）が，pe では 9% しか増えない（1.761 → 1.923）．その結果 fs の E(8) は 0.764 → 0.884 に上がり，比 1.534 は N = 1 の 1.326 より大きい．fs × N = 8 の pr の r2（70.389）は下の遅れを含む回だが，それを除いた 2 回（81.8・84.7）と比べても比は 1.48 以上である．
4. **dp12 × N = 8 の pe の 3 回のうち，遅れの無い r3（242.6）だけが N = 1 と同じ程度の比（1.31）になった**．r1（200.3）・r2（172.7）では `requester_cpu_util_per_proc` が 0.84・0.71 に下がり，質問者のプロセスが待っていた．最も忙しいノードは 3 回とも 192.168.13.102（0.875・0.765・1.037 コア）で，Iteration 9・10 の 1 プロセスの頭打ち（約 1.86 コア）にはまだ届いていない．
5. **期待効果との比較**：fs × N = 1 は 17.0〜17.5 の見込みに対して 17.76（わずかに上），dp12 × N = 1 は 40〜42 に対して 41.84（内），fs × N = 8 は 95〜105 に対して 125.5（大きく上．事実 3），dp12 × N = 8 は 210〜235 に対して 200.3（下．事実 4）．
6. 全体の処理量は fs × N = 8 で約 4,016 要求/秒（Iteration 8 の制御点の約 2,600 要求/秒の約 1.5 倍）になった．最も忙しいノードの CPU は fs × N = 8 で 0.70〜0.74 コア（pr 0.43〜0.47）に上がった．

推測（上の事実と矛盾しないが，未確認のもの）
- 事実 3 は，JSON の符号化（文字列の組み立て）が物理コアの取り合い（N = 8 は物理 6 コアを超える）やキャッシュ・メモリ帯域の取り合いに敏感な処理で，それを減らすと N = 8 のときの 1 要求の CPU の増え方も小さくなる，と読める．ハイパースレッディングとキャッシュのどちらが効いているかは測っていない．
- 事実 4 の遅れは，専門家の CPU の頭打ちではなく，接続の確立かパケットの再送によると読める（下の「想定外の挙動」）．dp12 は 12 台のうち最も遅いノードを待つので，1 本の要求の遅れがそのまま問の遅れになる．

**想定外の挙動**：N = 8 の 12 実行のうち fs_n8_pr_r2（93 問）・fs_n8_pr_r3（15 問）・dp12_n8_pe_r1（16 問）・dp12_n8_pe_r2（22 問）で，ふだん 0.1 秒前後の probe_s が**約 1.0〜1.2 秒または約 3.2 秒**になった問があった（pr の dp12 の 3 回と pe の r3 は 0 問）．
これらの問の `probe_node_s_max` は全て 0.5 秒未満で，ノードの計算は遅れておらず，質問者の再試行も 0 回である．遅れの値が約 1 秒・約 3 秒にそろうことは，Linux の TCP の最初の再送の待ち（1 秒，その次は 2 秒を足して計 3 秒）と一致する（推測．SYN の再送か，データの再送かは区別していない．`nstat` 等の再送の数は取っていない）．
新しい接続の数は pr と pe で同じ程度（dp12 × N = 8 で 812〜883）で，遅れの出方を pe に結び付ける根拠は無い（fs では pr の側に出た）．言語崩れ・発散・OOM は該当なし．

**学び**
- 質問者 1 プロセスの処理量は「1 ÷（1 要求あたりの質問者の CPU × 1 問の要求の数）」でほぼ決まり，事前の測定（制御点のコンテナ・偽のノード 30 個・cProfile）で見積もった 1 要求あたりの節約は実機でもそのまま再現した（0.55 対 0.574 ms）．以後の質問者の CPU を減らすレバーは，この事前の測定で効果の大きさを先に見積もれる．
- N = 8（物理コアを超える）では，質問者の CPU を減らす節約は N = 1 より大きく効く（fs の E(8) 0.76 → 0.88）．N = 1 の比から N = 8 の値を見積もると小さめに外れる．
- N = 8 の処理量は，約 1 秒・約 3 秒の probe の遅れが出た回だけ大きく下がる（fs pr r2 は −14%，dp12 pe r2 は −14%）．Iteration 8 の N = 8 の幅（−5.1%）もこれを含んでいた可能性がある．N = 8 の比較は，遅れの問の数（probe_s が 0.9 秒以上の問）を併せて記録しないと読み違える．
- pe の後，dp12 × N = 8 の最も忙しいノード（13.102）は 1.04 コアまで来た．質問者の 1 要求の CPU をさらに 3 割ほど減らすと，dp12 × N = 8 では W = 1 のノードの頭打ち（約 1.86 コア）に近づき，律速が質問者から専門家ノードへ移りうる（推測．見積もり 1.04 × 1.5 ≈ 1.6 コア）．

**限界**
- 変えたのは probe の本文だけで，`/v1/retrieve` の 2 要求の本文は今の作り方のままである．標準の `json` のまま回数を減らしただけで，直列化の速い実装・HTTP クライアントの置き換えは扱っていない．
- 遅れの原因（再送か接続の確立か）は推測で，TCP の再送の数・待ち受けの溢れの数は測っていない．dp12 × N = 8 の pe の値は遅れの有無で大きく変わるので，3 回の中央値の 200.3 を pe の能力の値として使わない（遅れの無い r3 の 242.6 が上限の目安）．
- 有線 LAN・検索だけ・閉じた系・制御点 1 台の質問者である．

**次の一手**（backlog B33 [auto-decided]）：事前の測定で次に大きい費用である，httpcore が要求ごとに `import sniffio` に失敗して `sys.path` を探す費用（1 要求の約 24%．B32 (a)）を除く．`probe_body: pre_encoded` を固定した上で，fs・dp12 × N ∈ {1, 8} を同じ形で流し，選択が全問で一致したまま処理量が伸びるかを測る．

## Iteration 10: 専門家ノードのプロセスの数によるノード 1 台の処理量の頭打ちの確認

### 調査・計画（2026-10-15．research-cycle の phase 1）

**レバーの由来**：backlog B29 [auto-decided]（Iteration 9 は採用．192.168.13.102 の X_sat 354.3 要求/秒，192.168.15.103 は 473.3．両対象ともノードのプロセスの CPU 約 1.9 コアで頭打ちで，デバイスの CPU は 2〜3 割．律速の分類は「未特定」）．
config.yml の levers 末尾の `node.workers: [1, 2, 4]`（仮称）を，**config.yaml の新しいキー `experiment.node_workers`（既定 1 ＝今の挙動）**として確定した（backlog B30）．`cluster` の形式とデバイスの役割，方式の選択，データ・ラベル・シャードは変えない．質問者を複数のデバイスに置く形（B25 (a)）は扱わない．

**コードと既存の結果から確かめたこと**（事実）
- `src/atrium/node.py` の `main` は `uvicorn.run(app, ...)` にアプリの実体を渡しており，1 プロセスで動く．uvicorn 0.54 の `--workers`（`uvicorn/supervisors/multiprocess.py`）は親が 1 つのソケットを開いて spawn の子に共有させ，子はアプリを import の文字列から作り直す（アプリの実体は子へ渡せない）．
- ノードのコンテナの中の `atrium` は compose の exec 形式の command で PID 1 になる（Dockerfile に ENTRYPOINT が無い）．192.168.13.102 は cgroup v2（`cgroup2fs`，Docker の Cgroup Version 2，cgroupns）で，空きメモリは約 14.6 GB（`free -m`）．13.102 のシャードは 5 受信箱 計 3,304 通で，W 倍にしても数十 MB の見込み．
- `/v1/admin/availability`（EQ7b の離脱）の状態はプロセスの中の dict なので，複数のプロセスでは全体を切り替えられない．`*.offsets.npy`（行の先頭位置のキャッシュ）はシャードの読み込みのときに書かれ，W 個のプロセスが同時に書くと読みかけを読みうる．
- `/healthz` の `process_cpu_s` は答えたプロセスの値なので，複数のプロセスでは前後の読み取りが別のプロセスになりうる（B29 (a)）．`atrium run` の `expert_cpu_util`（`read_node_cpu_seconds`）も同じ値を使っていた．

**調査で分かったこと**（tavily-search．事実と推測を分けて書く）
- 複数のプロセスが 1 つの待ち受けのソケットを共有して accept を取り合う形では，起こされるプロセスが公平でなく，接続が少数のプロセスに偏る．Google では accept の数が最多と最少のスレッドで約 3 倍の差が出たと報告され，SO_REUSEPORT（Linux 3.9〜）で各プロセスが自分のソケットを持つとカーネルが接続を均等に振り分ける（M. Kerrisk, "The SO_REUSEPORT socket option", LWN.net, 2013．https://lwn.net/Articles/542629 ）．
  Cloudflare も epoll の起こし方（LIFO）で NGINX の 1 つの worker に負荷が集まることを報告し，回避策に SO_REUSEPORT を挙げた（M. Majkowski, "Perfect locality and three epic SystemTap scripts", Cloudflare Blog, 2017．https://blog.cloudflare.com/perfect-locality-and-three-epic-systemtap-scripts ）．Envoy でも同じ偏りが報告され，TCP の待ち受けには SO_REUSEPORT が望ましいとされた（envoyproxy/envoy issue #16213, 2021．https://github.com/envoyproxy/envoy/issues/16213 ）．
  node-bench は水準の始めに C 本の接続を一斉に張り，以後は使い回すので，共有のソケットでは偏りがそのまま区間の全体に残りうる（推測）．一方 SO_REUSEPORT は接続の 4 つ組のハッシュで振り分けるので，接続が少ない（C = 4 で W = 4 など）と確率的に偏る（推測．頂点は C の最大で取るので，接続の多い水準で均される）．
- cgroup v2 の `cpu.stat` の `usage_usec` は cgroup の全てのプロセスの CPU 時間を数える（Linux kernel documentation, "Control Group v2"．https://docs.kernel.org/admin-guide/cgroup-v2.html ）．コンテナの cgroup の値を区間の前後で読めば，W 個のプロセスと親の合計の CPU を 1 回の読み取りで得られる．
- CPU を使う Python の要求の処理を複数のコアに広げるには，GIL を共有しない複数のプロセス（uvicorn の worker 等）にするのが一般的な手とされる（例：N. Naidu, "Ruminating on FastAPI's Speed and how to scale it with multiple Uvicorn workers", 2025．https://www.narendranaidu.com/2025/07/ruminating-on-fastapis-speed-and-how-to.html ．解説記事であり実測の根拠ではない）．
  1 プロセスの中の直列の部分には GIL だけでなく，HTTP の受け取りと応答を 1 本のイベントループのスレッドで扱う部分も含まれる．W を増やす実験は両者をまとめて W 倍にするので，どちらが律速かは区別できない（限界に書く）．

**問い**：(1) 専門家ノード 1 台（i5-8350U）の約 1.9 コア・354 要求/秒の頭打ちは，ノードを 2・4 個のプロセスに分けると外れるか（頂点の処理量が W にほぼ比例して伸びるか）．(2) 伸びが止まるとき，デバイスの CPU（論理 8・物理 4）と，プロセスごとの CPU のどちらが張り付くか．(3) i7-8700（論理 12・物理 6）では同じか．

**仮説**
- **H-W1（主）**：192.168.13.102 で，W = 1 → 2 で頂点の処理量 P が「伸び」，中央値の比が 1.5 以上になる．仕組み：Iteration 9 の頭打ちは 1 プロセスの中の直列（GIL・イベントループ）によるもので，デバイスの CPU は 7〜8 割空いているので，プロセスを 2 個にすれば各プロセスがそれぞれ約 1.9 コアまで使える．
- **H-W2（記録）**：13.102 で W = 2 → 4 でも伸びる．ただし W = 4 は約 7.6 コア分を要し，物理 4 コア（論理 8）を超えるので，伸びは 2 倍より小さく，頂点で host busy が高くなる見込み．
- **H-W3（記録）**：192.168.15.103 でも H-W1 と同じことが成り立つ．

**単一レバー**：config.yaml の **`experiment.node_workers`（W）を 1 → 2 → 4** と変える（W ごとに deploy し直し，全 30 台が W 個のプロセスで起動する）．負荷は Iteration 9 と同じ `atrium node-bench`（主 192.168.13.102，記録 192.168.15.103，C ∈ {1, 2, 4, 8, 16, 32, 64}，各 W × 各対象 3 回）．それ以外は全ての W で固定する．
- **プロセスの分け方を SO_REUSEPORT にした理由**：uvicorn の `--workers` は 1 つのソケットの共有で接続が偏りうり（上の調査），アプリを import の文字列から作る必要がある（ノード名・シャードは compose の command の引数で渡しており，環境変数は使わない方針）．各プロセスが自分のソケットを `SO_REUSEPORT` で開く形なら，引数をそのまま spawn の子へ渡せる．
- **実装**（済み．下の commit）
  - `src/atrium/config.py`：`experiment.node_workers: int = 1`（≥ 1）．`churn` は `node_workers = 1` のときだけ使える（離脱の状態がプロセスごとのため）．`config.yaml` に `node_workers: 1` を足した．
  - `src/atrium/node.py`：W = 1 は従来どおり `uvicorn.run(app)`．W ≥ 2 は親がシャードを 1 回読み込んで（検証と `*.offsets.npy` を 1 回だけ書くため）手放し，`serve_workers` が spawn で W 個の子を起こす．各子（`serve_one_worker`）はシャードを読み込み，`open_reuseport_socket`（SO_REUSEADDR・SO_REUSEPORT，backlog 2048）で同じポートを開いて `uvicorn.Server.run(sockets=[sock])` で待ち受ける．
    親は要求を受けず，子のどれかが終われば全てを止めて終了コード 1 で終わる（compose の `restart: unless-stopped` で起き直す）．SIGTERM・SIGINT では子を止めて正常に終わる．`/healthz` に `cgroup_cpu_s`（コンテナの cgroup v2 の `usage_usec`．v2 でなければ null）・`pid`・`workers` を足した（追加だけ）．
  - `src/atrium/cpu_stat.py`：`read_cgroup_cpu_s`（`/proc/self/cgroup` の `0::<path>` から `/sys/fs/cgroup/<path>/cpu.stat` を読む）．
  - `src/atrium/node_bench.py`：水準ごとに `node_cgroup_util`（cgroup の CPU の差 ÷ 区間）と `node_workers` を出す．`node_proc_util` は前後の `/healthz` の `pid` が同じときだけ求める（別のプロセスが答えたら null）．
  - `src/atrium/requester_procs.py`：`read_node_cpu_seconds`（`atrium run` の `expert_cpu_util`）は，`workers` ≥ 2 のノードでは `cgroup_cpu_s` を使う（W = 1 は従来どおり `process_cpu_s`）．
  - `scripts/remote/node_bench.sh`：5 番目の引数で負荷生成のプロセスの数の上限（`--max-procs`．省略時 4）を渡せるようにした．
  - `tests/test_node_workers.py`（12 件．既定値・0 の拒否・churn との併用の拒否，cgroup の `cpu.stat` の読み方，`summarize_level` の cgroup の CPU と pid の違うときの扱い，`/healthz` の項目，`read_node_cpu_seconds` の W ごとの読み分け，**実際に uvicorn を 2 個のプロセスで立てて，新しい接続ごとに 2 つの pid が答え，SIGTERM で終了コード 0 で全ての子が止まること**）．pytest 307 件・`ruff check src tests`・`ruff format --check src tests`・`mypy src` は通過．
  - 連続実行：`results/20261015_iter10_node_workers_summary/iter10_chain.sh`（`iter9_chain.sh` に bench の `max_procs` の列を足したもの．anchor の行は `iter8_chain.sh` に渡し，`node_workers=W` で deploy する）と仕様の雛形 `iter10_specs.template.txt`・`iter10_smoke_specs.template.txt`．集計：同じ場所の `iter10_summary.py`（下の規則を機械的に出す．合成の結果で動作を確かめた）．
  - 文書：`docs/d0001_architecture.md`（`/healthz`），`docs/d0002_configuration.md`（`node_workers`），`docs/d0003_experiment_workflow.md`（`node_bench` の `max_procs`），`docs/d0004_metrics.md`（`node_cgroup_util`・`node_workers`，`expert_cpu_util` の読み方）．

**固定する構成**：Iteration 9 と同じ要求（flood_score の probe，対象のノードの全 5 シャード，k = 1，EnronQA の cached の埋め込み 2,940 問を順に巡回），慣らし 5 秒，区間 30 秒，打ち切り 30 秒，水準の間の休み 2 秒．
**負荷生成のプロセスの数の上限は全ての W で 8**（Iteration 9 の 4 から変える．W = 4 で 1,000 要求/秒を超えうるので，負荷生成の CPU の余裕を取る．W = 1 も同じ 8 で測り直し，比べる基準にする．Iteration 9 の値は記録として並べるだけ）．
ノードは各 W の anchor の `mise run deploy` で起動したもので，bench の間は deploy し直さない．負荷生成は制御点 wafl-ctrl5 のコンテナ．連続実行の間は制御点で他のコンテナを動かさず commit もしない．

### 事前登録（2026-10-15．実装の後，実行の前に commit・push する．結果を見て変えない）

**手順 0：実機の動作確認**（連続実行の前に 1 回．判定に使わない）
1. docker の権限の確認：`docker info > /dev/null 2>&1 && echo ok`．ok でなければ 1 回も流さずに止め，backlog に `[needs-human]` を記録する．
2. `iter10_smoke_specs.template.txt` の `<date>` を実行日にしたものを `iter10_chain.sh` に絶対パスで渡す（W = 4 で deploy し，192.168.13.102 へ C = 1・16，max_procs 8）．
3. 流し終えた直後（W = 4 のまま）に，制御点から `for i in $(seq 40); do curl -s http://192.168.13.102:8100/healthz; echo; done` を流し，答えた `pid` の種類の数を数える．
4. 次を全て満たすことを確かめる．満たさなければ連続実行を流さず，原因を調べて記録する：anchor の失敗 0 問・`expert_cpu_util` に 30 台が揃う，bench の 2 水準とも `n_errors` = 0・`node_workers` = 4・`node_cgroup_util` と `node_host_busy` が null でない・負荷生成の CPU の最大 ≤ 0.80・`little_ratio` ≥ 0.90，`cross_level_score_mismatches` = 0，手順 3 の pid が 4 種類．

**手順 1：実機の連続実行**（`iter10_specs.template.txt` の `<date>` を実行日にした `iter10_specs.txt` を `iter10_chain.sh` に絶対パスで渡す）
1. W = 1：anchor（`node_workers=1` の deploy ＋ flood_score × per_node × N = 1 × parallel 30 × 300 問）→ bench 6 回（t13102・t15103 を交互に，r1 は C を昇順，r2 は降順，r3 は 2,8,32,1,64,4,16 の順．B29 (c)）．
2. W = 2：同じ（anchor は `node_workers=2`）．
3. W = 4：同じ（anchor は `node_workers=4`）．
4. W = 1 へ戻す：anchor ＋ t13102 の r4（昇順）を 1 回（時間による変化の記録．判定に使わない）．
- 計 23 実行（anchor 4・bench 19）．所要は約 2 時間の見込み（anchor 各約 5 分，bench 各約 5 分）．bench が失敗したら 60 秒おいて 1 回だけやり直す（`iter10_chain.sh`）．

**指標**（水準ごと．`docs/d0004_metrics.md`）：Iteration 9 の全ての指標に加え，`node_cgroup_util`（コンテナの全プロセスの CPU．コアの数の単位）と `node_workers`．**主の量は実行ごとの頂点の処理量 P**（その実行の欠けでない水準の処理量の最大．その水準の C を C_peak とする）で，W ごとに 3 個の P を最小〜中央値〜最大で比べる．
頂点の水準の CPU（cgroup・host busy）は 3 回の中央値．記録として Iteration 9 と同じ X_sat（水準ごとの中央値の最大）と，1 要求あたりの cgroup の CPU（ms）を出す．集計は `iter10_summary.py`．
- P を主の量にした理由：W を増やすと飽和する C が大きい方へ動きうり，水準ごとの中央値の比較では C の格子と実行の中の位置の揺れ（B29 (c)．13.102 の 5 番目の水準の約 16〜19% の低下）が混ざる．実行ごとの最大なら，1 つの水準が下がっても他の水準が頂点を担う．

**正しさの確認**（G1・G3・G5 を満たさない水準は「欠け」とし，頂点から除く）
- G1：区間の内の失敗率が 1% 以下．
- G2（対象ごと）：その対象の全ての W・全ての実行で，同じ問の probe の得点が完全に一致する（実行の内・水準の間・実行の間．プロセスの数で検索の結果は変わらないはず）．成り立たなければその対象の判定に進まない．
- G3（負荷生成が律速でない）：負荷生成のプロセスごとの CPU の最大が 0.80 以下で，かつ `little_ratio` が 0.90 以上．
- G4（律速の分類だけに効く）：`node_cgroup_util` と `node_host_busy` が null でない．
- G5（構成の確認）：水準の `node_workers` がその W と一致する．
- G6（記録）：W = 1 の頂点の水準で `node_cgroup_util ÷ node_proc_util` が 0.9〜1.2（cgroup の測り方が Iteration 9 のプロセスの CPU と整合するか）．外れたら律速の分類を慎重に読む．

**環境の揺れの規則**（記録のため）：4 回の anchor の処理量が [11.127, 14.247] 問/秒，e2e p95 が [3.053, 4.067] 秒（Iteration 7〜9 と同じ範囲）に入るかを記録する．W = 2・4 の anchor は 30 台に負荷を散らしており質問者が律速なので，W によらず同じ範囲に入る見込み（推測）．r4（W = 1 へ戻した後）の頂点は記録だけ．

**判定の規則**（対象ごと．3 回の範囲が重ならないときだけ「差がある」）
- **伸びた**（W → 2W）：2W の 3 個の P の範囲が W の範囲より上にあり重ならず，かつ中央値の比 P(2W) ÷ P(W) が 1.10 以上．
- **スケールの効率** E(W) = P(W) の中央値 ÷ (W × P(1) の中央値)（記録）．
- **律速の分類**（各 W の頂点の水準の中央値で．上から順に最初に当てはまるもの．Iteration 9 の学びで「プロセスの数 × 約 1.9 コア」の欄を足した）：
  1. `node_host_busy` ≥ 0.90 → **ノードのデバイスの CPU 全体が律速**．
  2. G4 が欠け → **測定欠け**．
  3. W ≥ 2 で `node_cgroup_util` ≥ 0.85 × W × （W = 1 の頂点の `node_cgroup_util`）→ **各プロセスが W = 1 と同じ上限で止まる（プロセスの中の直列が律速）**．
  4. どれでもない → **未特定（プロセスの外：ネットワーク・カーネル・物理コアの取り合いなど）**．
- **H-W1（主）**：192.168.13.102 で W = 1 → 2 が「伸びた」で，かつ中央値の比 ≥ 1.5．
- **H-W2（記録）**：13.102 で W = 2 → 4 が「伸びた」．
- **H-W3（記録）**：192.168.15.103 で W = 1 → 2 が「伸びた」で，かつ中央値の比 ≥ 1.5．
- **このイテレーションの結論**（192.168.13.102 で決める）：
  - **棄却（測定不成立）**：G2 が成り立たないか，G5 が 1 つでも不成立か，いずれかの W で欠けの水準が 2 つ以上か，いずれかの W で有効な実行が無い．原因を調べて記録する．
  - **採用**（約 1.9 コアの頭打ちは 1 プロセスの中の直列によると判断し，以後のノード 1 台の能力は最も P の高い W の値を使う）：上が当てはまらず，H-W1 が成り立つ．
  - **部分的に支持**（プロセスの数で一部は外れるが，プロセスの外にも律速がある）：W = 1 → 2 が「伸びた」が，比が 1.5 未満．
  - **棄却（W を増やしても伸びない）**：W = 1 → 2 が「伸びた」にならない（約 1.9 コアの頭打ちはプロセスの中の直列ではなく，ネットワーク・カーネル・ノードの外にある）．
- 記録（判定に使わない）：W ごとの処理量と p95 の曲線，C_peak の W による動き，1 要求あたりの cgroup の CPU（W で増えればコアの取り合いの費用），30 台の全体の上限の見積もり（最も P の高い W の P × Iteration 8 の比．fs 0.89〜0.92，dp12 1.14〜1.19．目安），`atrium run` の anchor の `expert_cpu_util`（W ≥ 2 は cgroup の値）．

**ノイズの見積もり**：Iteration 9 の 15.103 は全水準で 3 回の幅が中央値の ±3% 以内，13.102 は正常な回が ±3% 以内で，実行の中の位置に結び付いた約 16〜19% の低下が 21 回・水準のうち 3 つあった．実行ごとの頂点 P はこの低下を 1 つの水準なら受け流すので，3 個の P の幅は ±3% 程度と見込む（推測）．「伸びた」の閾値 1.10 はこの幅の約 3 倍で，範囲が重ならない規則を併用する．H-W1 の 1.5 は「W 倍に比例する」の 2.0 から，カーネルのネットワーク処理・ハイパースレッディングの取り合いの分の余裕を見た値である．

**期待効果**（推測．判定に使わない）：13.102 の P は W = 1 で約 350，W = 2 で 600〜700（比 1.7〜1.9．host busy 約 0.45），W = 4 で 750〜1,000（物理 4 コアを超えるので比は 1.1〜1.4，host busy 0.7〜0.95）．15.103 は W = 1 で約 470，W = 2 で 850〜930，W = 4 で 1,300〜1,700．
W = 4 で 13.102 が 900 要求/秒に届けば，30 台の flood_score の上限の見積もりは約 800 問/秒になり，制御点 1 台の質問者（N = 8 で約 82 問/秒）の約 10 倍になる．

**限界**：有線 LAN・閉じた系・probe だけ（`/v1/retrieve` を含まない）・1 台ずつの値である．W を増やす実験は GIL とイベントループの 1 本のスレッドをまとめて W 倍にするので，どちらが 1 プロセスの中の律速かは区別しない（区別には py-spy 等の計測が要る）．SO_REUSEPORT の振り分けは接続のハッシュなので，接続の少ない水準（C ≤ W）では偏りうる（頂点は接続の多い水準で取る）．
W ≥ 2 のノードは各プロセスがシャードを読み込むので，メモリはシャードの約 W 倍になる（EnronQA では数十 MB．MedRAG の PubMed のシャードでは使えない）．`atrium run` の 30 台で W を上げるか（deploy の既定を変えるか）は，結果を見て決める（B29 (b)）．

**次の候補**：採用で W = 4 の分類が「デバイスの CPU」なら，ノード 1 台の能力は W ≈ 物理コアの数で決まると読み，30 台の全体の限界の実測（質問者を複数のデバイスに置く形．B25 (a)．人間の判断）か，1 要求あたりの CPU を減らす実装（probe の JSON の解析・応答の組み立て）へ進む．棄却なら，py-spy でノードの 1 プロセスの中の時間の内訳を取るか，ネットワーク（softirq・NIC の割り込みの CPU）を調べる．

### 実装・実験（2026-10-15．research-cycle の phase 2．事実のみ．解釈・判定は評価フェーズ）

実行は制御点 wafl-ctrl5（docker 権限 ok）から，gpu2 の `iter10_chain.sh` で行った．コードは変更していない（commit 5ca205f．bench の `git_head` は作業ツリーの state.json の変更で `-dirty`）．連続実行の間は commit していない．実験後に `mise run stop` を実行した（clean・データの削除なし）．
結果：`results/20261015_iter10_*`（anchor 4・bench 19），ログ `results/20261015_iter10_node_workers_summary/iter10_chain.log`，集計 `iter10_summary.out`（`uv run python .../iter10_summary.py 20261015`）．

**手順 0（smoke．W = 4．13.102 へ C = 1・16）**：通過．anchor 失敗率 0・`expert_cpu_util` 30 台，bench 2 水準とも n_errors 0・node_workers 4・node_cgroup_util（0.484，6.324）と node_host_busy（0.076，0.823）あり，負荷生成の CPU 最大 0.178，little_ratio 0.9995・0.9996，cross_level_score_mismatches 0，curl 40 回の pid は 4 種類（22〜25）．healthz の記録：`results/20261015_iter10_smoke_healthz.txt`．

**手順 1**：anchor 4 回（w1_pre・w2・w4・w1_post）と bench 19 回，全て成功（bench のやり直し・失敗 0．`failed` の行 0）．
- anchor（処理量 問/秒，e2e p95 秒，失敗率）：w1_pre 12.321・3.931・0；w2 12.095・3.702・0；w4 13.050・3.469・0；w1_post 13.078・3.504・0．全て [11.127, 14.247]・[3.053, 4.067] の内．
- 頂点の処理量 P（13.102．3 回の昇順，中央値）：W = 1 [343.4, 352.0, 354.0] 352.0；W = 2 [558.8, 594.6, 599.7] 594.6；W = 4 [666.3, 764.5, 766.7] 764.5．E(W) = 1.000・0.845・0.543．比 1→2 は 1.689，2→4 は 1.286．両方とも範囲は重ならず「伸びた」．
- 頂点の P（15.103）：W = 1 [456.5, 475.8, 476.0] 475.8；W = 2 [786.7, 792.8, 797.9] 792.8；W = 4 [1197.8, 1246.5, 1283.5] 1246.5．E(W) = 1.000・0.833・0.655．比 1→2 は 1.666，2→4 は 1.572．
- 頂点の水準の CPU の中央値（cgroup コア / host busy）：13.102 W1 1.862 / 0.245，W2 3.719 / 0.487，W4 6.454 / 0.837．15.103 W1 1.858 / 0.155，W2 3.607 / 0.433，W4 6.968 / 0.694．
- 規則の機械的な適用（iter10_summary.out）：G1 欠けの水準 0（失敗 0），G2 両対象で成立（不一致 0 問／2,940 問），G3 負荷生成の CPU 最大 13.102 で 0.187・15.103 で 0.283（≤ 0.80），Little 最小 0.998，G4 成立，G5 成立，G6 W = 1 の cgroup ÷ proc = 1.000（両対象）．H-W1 成立（比 1.689 ≥ 1.5），H-W2 成立，H-W3 成立．律速の分類の出力は，W = 2・4 とも両対象で「各プロセスが W = 1 と同じ上限で止まる（プロセスの中の直列が律速）」．スクリプトの結論は「採用」．
- 記録（判定に使わない）：W = 1 へ戻した後の 13.102 の r4 の頂点 355.9．

**異常・未確認**：W = 4 の一部の水準（13.102 の C = 1・8・16，15.103 の C = 1〜32 の多く）と W = 2 の C = 2 で `node_proc_util` が null または約 0.001（前後の healthz の pid が違う，または別のプロセスが答えた）．cgroup の値は全水準で得られた．W = 4 の 13.102 の C = 32 の頂点の host busy は 0.795〜0.837，C = 64 は 0.844．P の範囲の幅は W = 2・4 で W = 1 より広い（13.102 W = 4 で 666.3〜766.7）．失敗・欠けは無し．集計スクリプトの規則は結果を見て変えていない．

### Iteration 10 実行済み（2026-10-15．research-cycle の phase 3．判定：採用）

**変更**：config.yaml の `experiment.node_workers`（W）を 1 → 2 → 4 と変え，W ごとに deploy し直して `atrium node-bench`（主 192.168.13.102，記録 192.168.15.103，C ∈ {1, …, 64}，負荷生成の上限 8 プロセス，各 3 回）を流した．事前登録の規則・閾値は結果を見て変えていない．
（記録の修復：phase 2 の追記で `## Iteration 9:` の見出しの行が壊れていた〔行頭の `## Iteration 9:` が消えていた〕ので，この節の直後に元の見出しを戻した．）

**正しさの確認と環境の揺れ**：G1（失敗 0．欠けの水準 0）・G2（両対象とも全ての W・回で 2,940 問の得点が完全に一致）・G3（負荷生成の CPU 最大 0.283，Little の比の最小 0.998）・G4・G5（全水準で `node_workers` = W）は成立し，G6（W = 1 の cgroup ÷ proc）は両対象で 1.000．
4 回の anchor（w1_pre 12.321，w2 12.095，w4 13.050，w1_post 13.078 問/秒．e2e p95 3.469〜3.931 秒）は全て事前登録の範囲の内．W = 1 へ戻した後の 13.102 の r4 の頂点は 355.9 で，W = 1 の 3 回（343.4〜354.0）とほぼ同じ（時間による変化は見えない）．

**結果と判定**（実行ごとの頂点の処理量 P．要求/秒．3 回の最小〜中央値〜最大）

| 対象 | W = 1 | W = 2 | W = 4 | 比 1→2 | 比 2→4 | E(2) | E(4) |
|---|---|---|---|---|---|---|---|
| 13.102（i5-8350U．物理 4・論理 8） | 343.4〜352.0〜354.0 | 558.8〜594.6〜599.7 | 666.3〜764.5〜766.7 | 1.689 | 1.286 | 0.845 | 0.543 |
| 15.103（i7-8700．物理 6・論理 12） | 456.5〜475.8〜476.0 | 786.7〜792.8〜797.9 | 1197.8〜1246.5〜1283.5 | 1.666 | 1.572 | 0.833 | 0.655 |

| 対象・W | 頂点の cgroup CPU（コア） | 1 プロセスあたり | host busy | 1 要求の cgroup CPU（ms．3 回の中央値） | 頂点の C |
|---|---|---|---|---|---|
| 13.102 W = 1 / 2 / 4 | 1.862 / 3.719 / 6.454 | 1.86 / 1.86 / 1.61 | 0.245 / 0.487 / 0.837 | 5.28 / 6.33 / 8.44 | 4,16,4 / 16,64,8 / 64,32,32 |
| 15.103 W = 1 / 2 / 4 | 1.858 / 3.607 / 6.968 | 1.86 / 1.80 / 1.74 | 0.155 / 0.433 / 0.694 | 3.90 / 4.55 / 5.52 | 4,4,8 / 8,16,8 / 16,64,64 |

- 規則の機械的な出力：13.102 は W = 1 → 2・2 → 4 とも「伸びた」，H-W1 成立（比 1.689 ≥ 1.5），H-W2 成立．15.103 も両方「伸びた」で H-W3 成立．律速の分類は両対象・W = 2・4 とも 3 番「各プロセスが W = 1 と同じ上限で止まる」（13.102 の W = 4 は閾値 0.85 × 4 × 1.862 = 6.33 に対して 6.454）．
- **このイテレーションの結論：採用**（G2・G5 成立，欠け 0，H-W1 成立）．約 1.9 コアの頭打ちは 1 プロセスの中の直列によると判断し，以後のノード 1 台の能力は最も P の高い W = 4 の値（i5 764.5，i7 1246.5 要求/秒）を使う．
- **ノイズか信号か**：W = 1 の 3 個の P は中央値の −2.4%〜+0.6%（Iteration 9 と同じ幅）．W ≥ 2 では幅が広がった（13.102 の W = 4 は −12.8%〜+0.3%，W = 2 は −6.0%〜+0.9%）が，隣の W どうしの範囲の隙間は 13.102 で 558.8 対 354.0（+58%），666.3 対 599.7（+11%）で，最も狭い W = 2 → 4 でも広がった幅より大きい．判定はこの揺れでは変わらない．
  W = 4 の中央値の比 1.286 は，13.102 の W = 4 の 3 回のうち r1 の頂点（666.3．C = 64．実行の最後の水準）が他の 2 回（764.5・766.7）より低いことを含む．2 回の値で見ても比は約 1.29 で同じ．

**分析**

事実（記録から計算したもの）
1. **W = 2 では各プロセスが W = 1 と同じ約 1.86 コアを使い，処理量は約 1.67〜1.69 倍になった**．プロセスの数を増やすだけで約 1.9 コアの頭打ちが外れたので，Iteration 9 の頭打ちはデバイスやネットワークではなく 1 プロセスの中にある．
2. **1 要求あたりの CPU は W とともに増える**（13.102：5.28 → 6.33 → 8.44 ms，15.103：3.90 → 4.55 → 5.52 ms）．W = 2 でもデバイスの CPU は半分以下（host busy 0.43〜0.49）だが，1 要求の CPU は 15〜20% 増えた．E(W) が 1 を下回る分は，ほぼこの増え方で説明できる（13.102 の W = 2 で 1.86 × 2 ÷ 6.33 ms = 588 要求/秒の予測に対して実測 594.6）．
3. **13.102 の W = 4 はデバイスの CPU の限界に近い**．論理 8 CPU のうち 6.45 CPU 分（host busy 0.84．C = 64 の水準は 0.84〜0.86）を使い，1 プロセスあたりは 1.61 コアに下がった．分類の規則（3 番）は 6.454 対閾値 6.33 の 2% の差で成り立ったもので，1 番（host busy ≥ 0.90）までは 0.06 の差しかない．15.103 の W = 4（論理 12 CPU のうち 8.3 CPU 分，host busy 0.69）は余裕が残る．
4. **W ≥ 2 の小さな C では，cgroup の CPU が W × 1.86 に届かない**（15.103 の W = 2 の C = 4 で 2.71〜2.96 コア，W = 4 の C = 4 で 2.71 コア）．`node_proc_util` が null・約 0.001 になったのは，前後の `/healthz` に別のプロセスが答えたため（設計どおり．cgroup の値は全水準で得られた）．
5. **13.102 の実行の中の位置に結び付いた低下は W = 1 でも続いている**（r2 の 4 番目の C = 8 が 276.4，r3 の 4 番目の C = 1 が 130.2，r4 の 2 番目の C = 2 が 215.4．どれも同じ C の他の回より 20〜30% 低い）．15.103 の W = 1 には無い．
6. **`atrium run` の処理量は W によらない**（anchor：W = 1 12.321・13.078，W = 2 12.095，W = 4 13.050 問/秒．全て Iteration 7〜9 の範囲の内）．30 台に負荷を散らす実行では質問者（制御点 1 台）が律速のままである．
7. **30 台の全体の上限の見積もり**（記録．事前登録の式 P × Iteration 8 の比．fs 0.89〜0.92，dp12 1.14〜1.19）：W = 1 は fs 313〜324・dp12 401〜419 問/秒，W = 2 は fs 529〜547・dp12 678〜708，**W = 4 は fs 680〜703・dp12 872〜910 問/秒**．制御点 1 台の質問者（N = 8：fs 82.35，dp12 186.21）の約 8.3〜8.5 倍・4.7〜4.9 倍である．fs で 690 問/秒を出すには質問者が約 22,000 要求/秒（32 要求/問）を送る必要があり，制御点 1 台（約 2,600 要求/秒）の約 8.5 台分にあたる．

推測（上の事実と矛盾しないが，未確認のもの）
- **1 プロセスの上限が約 1.86 コアである理由**：GIL を持つ部分が約 1 コアで直列になり，GIL を外す部分（FAISS の検索・カーネルの送受信）が残りを足す，という Iteration 9 の読みと矛盾しない．GIL とイベントループの 1 本のスレッドのどちらが律速かは，W を増やす実験では区別できない（事前登録の限界のとおり）．
- **1 要求の CPU が W とともに増える理由**：13.102 の W = 4 は物理 4 コアの 2 つの論理 CPU を同時に使う（ハイパースレッディングの取り合い）ことで説明しやすい．ただし物理コアを使い切っていない W = 2 でも 15〜20% 増えているので，動くコアが増えたときのターボの周波数の低下（i5-8350U は 15 W のノート向け）や，L3 キャッシュ・メモリ帯域の共有も効いている見込みである．
- 事実 4 は，SO_REUSEPORT が接続の 4 つ組のハッシュで振り分けるので，接続の数が少ないと一部のプロセスに接続が偏ることで説明できる（事前登録の限界のとおり）．W ≥ 2 の P の幅が広がったのも，水準の始めに張った接続の偏りが区間の全体に残ることと，事実 5 の位置による低下が重なったためと読める．
- **プロセスの数の上限の目安**：1 プロセスが約 1.9 論理 CPU を使うので，W × 1.9 ≈ 論理 CPU の数（≈ 物理コアの数 × 2）で W の伸びは止まる．i5 は W = 4（物理 4）で既に host busy 0.84 で，W = 8 にしても伸びはわずかと見込む．i7 は W = 6 まで伸びる余地がある．効率（E ≥ 0.8）を保てるのは W × 1.9 が物理コアの数以下（i5 で W = 2，i7 で W = 3）の範囲である．

**想定外の挙動**：13.102 の W = 4 の r1 の頂点（666.3）が他の 2 回より約 13% 低い（r1 は C の昇順で，C = 32・64 が実行の最後の 2 水準．1 要求の CPU が 9.76 ms と他の 2 回の 8.0〜8.4 ms より高い）．長く負荷をかけた後の熱・電力による周波数の低下の可能性がある（推測．周波数は測っていない）．言語崩れ・発散・OOM は該当なし．

**30 台の deploy の既定（B29 (b)）の扱い**：`node_workers` の既定は 1 のまま変えない．理由は (1) 30 台に散らす実行では質問者が律速で，W = 1 でもノードには制御点 1 台の約 3.8 倍の余裕がある（anchor の処理量は W によらない），(2) W ≥ 2 は `churn` と併用できず，メモリがシャードの約 W 倍で MedRAG の PubMed のシャードでは使えない，(3) 既定の値の変更は public な設定の変更で人間の判断に当たる．質問者を複数のデバイスに置いて 30 台の全体の限界を測るときに，i5 は W = 2〜4，i7 は W = 4〜6 を明示して使う（backlog B31）．

**学び**
- 専門家ノードの約 1.9 コアの頭打ちはプロセスの数で外れる．ノード 1 台の能力は「プロセスの数 × 約 1.9 コア ÷ 1 要求の CPU」で決まり，プロセスの数を物理コアの数に近づけると 1 要求の CPU が増えて効率が落ちる（i5 で E(4) = 0.54）．
- 律速の分類の規則は「W × W = 1 の上限の 0.85 倍」で 3 番を出すが，そのときデバイスの CPU が 0.84 まで来ていても 1 番には届かない．物理コアの数を超える W では，1 要求の CPU の増え方を併せて読む必要がある（今回の 13.102 の W = 4 は実質的に「デバイスの CPU に近い」）．
- 複数のプロセスのノードでは `process_cpu_s` は使えず，コンテナの cgroup の値が W = 1 の値と 1.000 で一致した．以後のノードの CPU は cgroup の値で測る．
- システム全体の律速は，Iteration 8〜10 を通して質問者（制御点 1 台）のままで，専門家ノードの余裕は W = 4 で約 8 倍に広がった．質問者を 1 台のまま処理量を上げるには，質問者の 1 要求あたりの CPU を減らすしかない．操作端末での小さな測定で，質問者が probe の本文を作る費用（`ProbeRequest` の組み立て・`model_dump`・httpx の JSON 化．768 次元）は 1 要求あたり約 0.39 ms で，制御点の質問者 1 プロセスの 1 要求あたりの時間（約 2.3 ms ＝ 1 ÷ 約 430 要求/秒）の約 17% にあたる（同じ埋め込みを 1 問で 30 台分 JSON にしている．ノードの側の JSON の解析は約 0.03 ms）．

**限界**
- probe だけ（`/v1/retrieve` を含まない）・有線 LAN・閉じた系・1 台ずつの値で，30 台の全体の上限は Iteration 8 の要求の集まり方の比を掛けた目安である．30 台に同時に負荷がかかるときのネットワークの混み方は含まない．
- 周波数・温度は測っておらず，1 要求の CPU の増え方の内訳（ハイパースレッディング・ターボ・キャッシュ）は推測である．GIL とイベントループのどちらが 1 プロセスの中の律速かも区別していない．
- W は 1・2・4 だけで，i7 の W = 6，i5 の W = 8 は測っていない．対象は各型 1 台である．
- bench の `git_head` の `-dirty` は作業ツリーの state.json の変更によるもので，コードの差分ではない（`git status` で確認）．

**次の一手**（backlog B31 [auto-decided]）：質問者の 1 要求あたりの CPU を減らす．まず probe の本文の符号化を問ごとに 1 回にする（埋め込みの JSON を 1 回だけ作り，ノードごとに shard_ids だけを差し替えて同じ bytes を送る）．flood_score・device_probe（D = 12）を per_node・2,940 問で N = 1・8 に流し，選択と得点が全問で一致したまま処理量が伸びるかを測る．

## Iteration 9: 専門家ノード 1 台への集中負荷による処理能力の飽和点の測定

### 調査・計画（2026-10-15．research-cycle の phase 1）

**レバーの由来**：backlog B27 [auto-decided]（Iteration 8 は採用．N = 8 でも律速は制御点 1 台の質問者のプロセスで，専門家の `expert_cpu_util_max` は最大 0.78．専門家 1 台の能力は「約 190〜210 要求/秒（1 コアで飽和すると仮定した推測）」「実測の下限 157〜164 要求/秒」にとどまる）．
config.yml の levers 末尾の `node_bench.concurrency: [1, 2, 4, 8, 16, 32, 64]`（仮称）を，下のとおり **新しい負荷試験の CLI `atrium node-bench` の同時の要求の数 C** として確定した（backlog B28）．config.yaml のキーは足さない（ノードの配置・方式の選択・`cluster` の形式とデバイスの役割は変えない）．
質問者を複数のデバイスに置く形（B25 (a)）は扱わない．データ準備・ラベル・シャード・公開情報は作り直さない．

**コードと既存の結果から確かめたこと**（事実）
- 専門家は 2 種類のハードウェアである．192.168.13.100〜109・14.100〜109 の 20 台は i5-8350U（物理 4 コア・論理 8 CPU），EnronQA の配置に入っている 192.168.15.100〜109（wafl500〜509）の 10 台は i7-8700（物理 6 コア・論理 12 CPU）である（`lscpu`．13.102・14.100・15.103 で確認）．
- Iteration 8 の dp12 × N = 8 の r1 で最も忙しかったノードは 192.168.13.102（16.5 秒に probe 2,274・retrieve 308．約 157 要求/秒．`expert_cpu_util` 0.751．`logs/192.168.13.102.log`）である．このノードのシャードは brawner-s・dickson-s・maggi-m・shackleton-s・townsend-j（41・44・47・3,120・52 通．計 3,304 通）．15.x で最も忙しかったのは 192.168.15.103（heard-m ほか 5 受信箱．計 2,094 通）．
- ノードの `/v1/probe` は同期の関数（FastAPI のスレッドプール．anyio の既定は 40 トークン）で，シャードごとに `FaissShardStore.search` を順に呼ぶ．`search` はシャードごとのロックの中で FAISS の `IndexScalarQuantizer`（fp16）を検索し，k = 1 でも上位の断片の本文を 1 行ファイルから読む（`src/atrium/store.py`）．1 回の probe は 5 シャードの検索と 5 回のファイルの読み出しと，768 次元の埋め込みの JSON の解析を含む．
- Iteration 8 の `fs_n2_p30_r1` の 11 台の `/healthz` の読み取りの失敗は，`read_node_cpu_seconds` に再試行が無いことによる（B27 (d)）．質問者の検索・probe には `post_with_retry` の再試行（2 回）がある．

**調査で分かったこと**（tavily-search・tavily-extract．事実と推測を分けて書く）
- 閉じた系の負荷を上げると，処理量は飽和点まで伸びた後に頭打ちになり（あるいは下がり），応答時間は同時の要求の数にほぼ比例して伸びる．この形を直列の部分（競合 α）と整合の費用（β）で表すのが Gunther の Universal Scalability Law である（N. J. Gunther, "Guerrilla Capacity Planning", Springer, 2007．https://link.springer.com/book/10.1007/978-3-540-31010-5 ）．
  WSO2 の実測の例では，同時の要求を 100 → 200 → 500 → 1,000 にすると処理量は 17,588 → 19,509 → 19,941 → 19,764 要求/秒で頭打ちになり，平均の待ち時間は 5.6 → 10.2 → 24.9 → 50.5 ms とほぼ比例して伸びる（WSO2, "Measuring Software Scalability using Universal Scalability Law"．https://wso2.com/blog/research/measuring-software-scalability-using-universal-scalability-law ）．
  今回は USL の当てはめはせず（7 水準・3 回では α・β の推定が不安定になりうる．推測），「C を倍にしても処理量が 10% 以上伸びない最小の C」を飽和点とする単純な規則を事前登録する．USL の当てはめは記録として評価フェーズに残す．
- 閉じた系では Little の法則から「処理量 × 平均の往復の時間 ＝ 同時の要求の数」が成り立つ（Iteration 8 の調査の Schroeder ら NSDI 2006 と同じ前提）．負荷生成の側が送れずに待つと左辺が C を下回るので，その比（`little_ratio`）を負荷生成が律速でないことの確認に使う．
- Starlette・FastAPI は同期の関数を `anyio.to_thread.run_sync` で動かし，既定のスレッドプールは 40 トークンで，同時に 40 個までしか動かない（Starlette documentation, "Thread Pool"．https://starlette.dev/threadpool ．FastAPI Discussion #8690．https://github.com/fastapi/fastapi/discussions/8690 ）．C = 64 ではノードの中で 24 個以上が待つことになる（推測．待ち時間の伸びとして見えるが，処理量の上限は CPU が先に決める見込み）．
- FAISS は Python からの呼び出しで GIL を解放し，単一のクエリの検索は呼び出したスレッドで行われるので，Python のスレッドから並列に呼ぶと複数のコアを使える．一方で，クエリの数がスレッドの数より少ないときは内部の OpenMP がデータベースのベクトルを複数のスレッドに分ける，とも書かれている（FAISS wiki, "Threads and asynchronous calls"．https://github.com/facebookresearch/faiss/wiki/Threads-and-asynchronous-calls ．M. Douze et al., "The Faiss Library", arXiv:2401.08281, 2024 は「単一のベクトルの検索では複数のスレッドを起こさない」と書く）．
  OpenMP の待機中のスレッドは既定で回り続けて CPU を使うことがある（OpenMP 5.0 仕様の `OMP_WAIT_POLICY`．https://www.openmp.org/spec-html/5.0/openmpse55.html ）．
  操作端末（論理 64 CPU）で実際の uvicorn のノードに小さな索引を載せて `node-bench` を試したところ，C = 1 でノードのプロセスの CPU 使用率が約 62 コア分，デバイス全体の忙しさが 0.997 になった（C = 2・6 では 3.8・5.7 コア分）．小さな索引の 1 件の検索でも OpenMP のスレッドが CPU を使っている可能性がある（推測．実機のノードの論理 8・12 CPU で同じことが起きるかは今回の測定で分かる）．

**問い**：(1) 専門家ノード 1 台（i5-8350U）は，flood_score と同じ probe を閉じた系で受けたとき，同時の要求の数 C をいくつにすると処理量が頭打ちになり，そのときの処理量（要求/秒）と待ち時間はいくらか．(2) 頭打ちのとき，ノードのプロセスとデバイスの CPU のどちらが張り付くか．(3) i7-8700 のノードとの差はどの程度か．

**仮説**
- **H-N1（主．飽和する）**：192.168.13.102 は C ≤ 64 の範囲で処理量が頭打ちになる（下の飽和の規則で飽和の C が定まる）．仕組み：ノードは 1 プロセスで，probe の処理のうち Python の部分（JSON の解析・pydantic・ファイルの読み出し）は GIL で直列になり，FAISS の部分もシャードごとのロックで直列になる．
- **H-N2（Iteration 8 の見積もりの確認）**：192.168.13.102 の飽和の処理量（処理量の中央値の最大）は 190 要求/秒以上である（Iteration 8 の「最も忙しいノードの要求/秒 ÷ CPU 使用率」の見積もり 190〜210 が過大でない）．
- **H-N3（記録）**：192.168.15.103（i7-8700）の飽和の処理量は 192.168.13.102 より高い．
- **H-N4（記録）**：ノードのプロセスの CPU 使用率は飽和の手前で 1 コアを超えうる（FAISS が GIL を解放し，OpenMP のスレッドも CPU を使うため）．

**単一レバー**：新しい CLI `atrium node-bench` の**同時の要求の数 C** を，1 台のノードに対して **1 → 2 → 4 → 8 → 16 → 32 → 64** と変える（1 回の実行で 7 水準を流す）．それ以外（要求の本文・対象のノード・測定の区間・負荷生成のプロセスの数の上限）は全ての水準で固定する．
- **実装の形を CLI にした理由**：既存の質問者の経路（`atrium run`）は 1 問で 30 台に probe を送るので，1 台に負荷を集めるには `cluster` の形式か配置を変える必要がある（運用ルール 2・3 に触れる）．新しい CLI は deploy 済みのノードのうち 1 台にだけ要求を送り，配置・シャード・方式の選択を変えない．Iteration 7 の `device-probe-eval` と同じく制御点の full イメージのコンテナで流す．
- **実装**（済み．下の commit）
  - `src/atrium/node_bench.py`（新規）：要求の本文は，flood_score がそのノードへ送るのと同じ `/v1/probe`（EnronQA の全 2,940 問の cached の埋め込みを `atrium run` と同じ種で並べ，そのノードの全シャードの `shard_ids`）を前もって JSON にしたもの．C を高々 4 個の負荷生成のプロセス（spawn）へ `split_parallel` で割り，各プロセスの各流れは「前の要求が返ったら次を送る」閉じた系で送る．
    全プロセスが同じ時刻 t0 から送り始め，[t0 + 5 秒, t0 + 35 秒) を測定の区間とし，区間の内に返った要求だけを集計する．親は区間の始まりと終わりに対象のノードの `/healthz`（プロセスとデバイスの CPU 時間）と制御点の `/proc/stat` を読む．応答のノード名・シャードが対象と違えば失敗として数える．同じ問の probe の得点が違えば数える．
    対象のノードは配置（`placement.json`）の host で指定し，`/v1/profile` のシャードが配置と一致することと，検索器が 1 種類であることを確かめてから流す．出力は `node_bench.json`（水準ごとの集計）と `scores.json`（qid → シャードごとの得点）．
  - `src/atrium/cli.py`：`atrium node-bench --data-dir --placement --target-host --concurrency 1,2,... --out-dir [--max-procs 4] [--warmup-s 5] [--measure-s 30]`．`scripts/remote/node_bench.sh`（新規）：制御点の full イメージのコンテナで流す（`bash scripts/tasks/remote.sh node_bench <out> <placement_run> <target> <concurrency>`）．
  - `src/atrium/node.py`：`/healthz` に `host_cpu`（デバイス全体の `/proc/stat` の累計 `busy`・`total`・`softirq` と `n_cpu`）を足した（追加だけ．既存の項目は変えない）．`/proc/stat` の読み方は `src/atrium/cpu_stat.py`（新規）に移し，`requester_procs`・`experiment`・`node`・`node_bench` が共有する（関数の中身は変えていない）．
  - **B27 (d) の対処**：`src/atrium/requester_procs.py` に `fetch_healthz` を足し，`/healthz` の GET が `ReadError`・`RemoteProtocolError`・`ConnectError` で落ちたら 1 回だけ送り直す（`HEALTH_RETRIES = 1`）．`read_node_cpu_seconds`（`atrium run` の専門家の CPU）と `node-bench` の両方が使う．処理量の区間の外の読み取りなので，`atrium run` の処理量の定義は変わらない．
  - `tests/test_node_bench.py`（15 件．区間の内の要求だけを数えること，失敗の種類，Little の比，CPU の使用率の求め方，`atrium run` と同じ問の順，本文の埋め込みの行，実際のノードの ASGI アプリへの閉じた系の送り方と区間の終わりで止まること，別のノードの応答を失敗にすること，対象の確かめ方，`/healthz` の読み取りの再試行）．pytest 295 件・`ruff check src tests`・`ruff format --check src tests`・`mypy src` は通過．
    加えて，操作端末の localhost に実際の uvicorn のノードを 1 台立て，`run_bench` を C = 1・6・2（spawn の負荷生成 1・4・2 個）で流し，失敗 0・得点の不一致 0・`little_ratio` 0.996〜0.999 を確かめた（スクリプトは `/tmp` に置き，commit しない）．
  - 連続実行：`results/20261015_iter9_node_bench_summary/iter9_chain.sh`（anchor の行は `iter8_chain.sh` に渡して deploy → start → analyze，bench の行は `node_bench.sh` を流して結果を取得する）と仕様の雛形 `iter9_specs.template.txt`．集計：同じ場所の `iter9_summary.py`（下の判定の規則を機械的に出す．事前に合成の結果で動作を確かめた）．
  - 文書：`docs/d0001_architecture.md`（`/healthz`・モジュール），`docs/d0003_experiment_workflow.md`（`node_bench` の流し方），`docs/d0004_metrics.md`（`node_bench.json` の項目）．

**固定する構成**：要求は flood_score の probe（そのノードの全 5 シャード，k = 1，EnronQA の cached の埋め込み 2,940 問を順に巡回），慣らし 5 秒，測定の区間 30 秒，負荷生成のプロセスの数は min(C, 4)（C = 64 で 16 × 4），要求の打ち切り 30 秒，水準の間の休み 2 秒．
ノードは直前の anchor の `mise run deploy`（T4 以来の 30 台 × 5 受信箱，`dataset: enronqa`）で起動したもので，bench の間は deploy し直さない（他のノードには要求を送らない）．負荷生成は制御点 wafl-ctrl5 のコンテナ（質問者のコンテナと同じデバイス）．連続実行の間は制御点で他のコンテナを動かさず commit もしない．
**主の対象は 192.168.13.102**（i5-8350U．Iteration 8 の dp12 で最も忙しかったノード．全 30 台の 20 台と同じハードウェア），**記録の対象は 192.168.15.103**（i7-8700）．

### 事前登録（2026-10-15．実装の後，実行の前に commit・push する．結果を見て変えない）

**手順 0：実機の動作確認**（連続実行の前に 1 回．判定に使わない）
1. docker の権限の確認：`docker info > /dev/null 2>&1 && echo ok`．ok でなければ 1 回も流さずに止め，backlog に `[needs-human]` を記録する．
2. 次の 2 行の仕様（`<date>` は実行日）を `iter9_chain.sh` に絶対パスで渡して流す：
   `anchor <date>_iter9_smoke_anchor dataset=enronqa answer_mode=retrieval_only http_pool=per_node question_limit=2 routing=flood_score parallel=30 requester_procs=1` と
   `bench <date>_iter9_smoke_nb <date>_iter9_smoke_anchor 192.168.13.102 1,8`．
3. 次を全て満たすことを確かめる．満たさなければ連続実行を流さず，原因を調べて記録する：anchor の失敗 0 問・`expert_cpu_util` に 30 台が揃う（B27 (d) の対処の確認），`node_bench.json` の `target.host` = 192.168.13.102・`target.shard_ids` が配置と一致，
   2 水準とも `n_errors` = 0・`node_proc_util` と `node_host_busy` が null でない・`node_n_cpu` = 8・`generator_cpu_util_per_proc` の最大 ≤ 0.80・`little_ratio` ≥ 0.90，`cross_level_score_mismatches` = 0．

**手順 1：実機の連続実行**（`iter9_specs.template.txt` の `<date>` を実行日に置き換えた `iter9_specs.txt` を，`iter9_chain.sh` に絶対パスで渡す）
1. 環境の揺れの確認（前）＋ ノードの起動：flood_score × per_node × N = 1 × parallel 30 × 300 問（`question_limit=2`）を 1 回（anchor_pre）．
2. 主・記録の系列：192.168.13.102（t13102）と 192.168.15.103（t15103）× C ∈ {1, 2, 4, 8, 16, 32, 64} × 3 回．1 回の実行で 7 水準を流し，r1・r3 は C を昇順，r2 は降順にし，対象を交互にする（t13102_r1 → t15103_r1 → t13102_r2 → …）．配置は anchor_pre の `placement.json`．
3. 環境の揺れの確認（後）：1 と同じ（anchor_post）．
- 計 8 実行（手順 0 を除く）．所要は約 45〜55 分の見込み（anchor 2 回で各約 4 分，bench 6 回で各約 5 分〔7 水準 × (起動 約 3 秒 ＋ 慣らし 5 秒 ＋ 区間 30 秒 ＋ 休み 2 秒 ＋ 送信中の要求の待ち)〕，deploy の push などの余裕）．手順 0 は約 7 分．
- bench が失敗したら 60 秒おいて 1 回だけやり直し，それでも失敗すれば記録して次へ進む（`iter9_chain.sh` の実装のとおり）．

**指標**（水準ごと．`docs/d0004_metrics.md` の「専門家ノード 1 台への負荷試験」）：処理量（区間の内に成功した要求の数 ÷ 30 秒），往復の時間の p50・p95・p99・平均，ノードの中の probe の時間の p50・p95・p99，`little_ratio`，`node_proc_util`（コアの数の単位），`node_host_busy`・`node_host_softirq`，負荷生成のプロセスごとの CPU 使用率，`control_cpu_busy`，失敗の数と種類，得点の不一致．
3 回の集計は，処理量は最小〜中央値〜最大，その他は中央値（`iter9_summary.py`）．

**正しさの確認**（水準ごと．G1・G3 を満たさない水準は「欠け」とし，飽和の規則から除いて原因を記録する）
- G1：区間の内の失敗率が 1% 以下．
- G2（対象ごと）：同じ対象の全実行で，実行の内・水準の間・実行の間の同じ問の probe の得点が完全に一致する（`score_mismatches` = 0，`cross_level_score_mismatches` = 0，`scores.json` の共通の問で不一致 0）．成り立たなければその対象の判定に進まない．
- G3（負荷生成が律速でない）：負荷生成のプロセスごとの CPU 使用率の最大が 0.80 以下で，かつ `little_ratio` が 0.90 以上．
- G4（律速の分類だけに効く）：`node_proc_util` と `node_host_busy` が null でない．欠けたら律速の分類を「測定欠け」とする．
- hit@2 は今回の測定に無いので比べない．anchor（300 問）は処理量・e2e p95 だけを Iteration 8 の範囲と比べ，2,940 問の値と同じ欄に並べない（B27 (e)）．

**環境の揺れの規則**（記録のため）：前後の anchor の処理量が [11.127, 14.247] 問/秒，e2e p95 が [3.053, 4.067] 秒（Iteration 7・8 と同じ範囲）に入るかを記録する．外れたら「環境が変わった」と記録する．bench は同じ時間帯の 3 回で比べるので，判定の基準は変えない．

**判定の規則**（対象ごと．3 回の範囲が重ならないときだけ「差がある」）
- **伸びた**（C/2 → C）：C の 3 回の処理量の範囲が C/2 の範囲より上にあり重ならず，かつ中央値の比（C ÷ C/2）が 1.10 以上．
- **飽和の C**：C ∈ {2, 4, 8, 16, 32, 64} を小さい順に見て，「伸びた」が初めて成り立たない C（C と C/2 の両方が欠けでないものだけを見る）．全て成り立てば「C = 64 まで飽和なし」．
- **飽和の処理量 X_sat**：欠けでない水準の処理量の中央値の最大．その C を C_best とする．
- **律速の分類**（C_best の中央値で．上から順に最初に当てはまるもの）：
  1. `node_host_busy` ≥ 0.90 → **ノードのデバイスの CPU 全体が律速**．
  2. 0.85 ≤ `node_proc_util` < 1.5 → **ノードの 1 プロセスの直列の処理（GIL 等）が律速の候補**．
  3. G4 が欠け → **測定欠け**．
  4. どれでもない → **未特定**（ロック・スレッドプール・ネットワークなど）．
- **H-N1（主）**：192.168.13.102 で飽和の C が定まり（C ≤ 64），G2 が成り立つ．
- **H-N2**：192.168.13.102 の X_sat が 190 要求/秒以上．
- **H-N3（記録）**：192.168.15.103 の X_sat の C_best の 3 回の範囲が，192.168.13.102 の C_best の範囲より上にあり重ならない．
- **このイテレーションの結論**（192.168.13.102 で決める）：
  - **採用**（専門家 1 台の飽和の処理量 X_sat と飽和の C を，以後の負荷の主張と 30 台の全体の限界の見積もりに使う）：G2 が成り立ち，欠けの水準が 1 つ以下で，H-N1 が成り立つ．
  - **部分的に支持**（C = 64 の処理量を専門家 1 台の能力の下限として使う）：G2 が成り立ち，欠けの水準が 1 つ以下だが，C = 64 まで飽和しない．
  - **棄却（測定不成立）**：G2 が成り立たないか，欠けの水準が 2 つ以上（負荷生成の側の限界か，ノードの誤り）．原因を調べて記録する．
- 記録（判定に使わない）：USL の当てはめ（α・β と予測の最大），処理量の曲線と p95 の曲線，ノードの中の時間と往復の時間の差（待ち行列），30 台の全体の限界の見積もり（方式ごとに X_sat × 〔Iteration 8 の N = 8 の 問/秒 ÷ 最も忙しいノードの要求/秒〕．fs 0.89〜0.92，dp12 1.14〜1.19．probe と retrieve の混ざり方が bench と違うので目安），H-N4（`node_proc_util` が 1 を超える水準）．

**ノイズの見積もり**：Iteration 8 の 2,940 問の N = 1 の 3 回の幅は中央値の ±2% 以内だった．bench の 1 水準は 30 秒に数千要求を数えるので，同じ程度か小さい揺れを見込む（推測）．「伸びた」の閾値 1.10 はこの幅の約 2.5 倍で，範囲が重ならない規則を併用する．

**期待効果**（推測．判定に使わない）：192.168.13.102 の処理量は C = 1 で 100〜300 要求/秒（ノードの中の probe 数 ms ＋ 往復 1 ms 未満），C = 4〜16 で 150〜400 要求/秒に頭打ちになり，その先は p95 だけが C に比例して伸びる．`node_proc_util` は 1〜2 コア，`node_host_busy` は 0.2〜0.5 で，分類は「1 プロセスの直列の処理」か「未特定」を見込む．
X_sat が 190 要求/秒を大きく超えれば，Iteration 8 の 1 コアの仮定は控えめで，30 台の fs の限界は制御点 1 台の能力（約 82 問/秒）より高いことになる．

**限界**：有線 LAN・閉じた系・probe だけ（`/v1/retrieve` を含まない）の処理量である．負荷生成は制御点のコンテナ（docker のブリッジの NAT を通る）で，`atrium run` の質問者とは HTTP クライアントの使い方が違う（本文を前もって JSON にする）．ノードは 1 台ずつ測り，他の 29 台は空いている（30 台に同時に負荷がかかるときのネットワークの混み方は含まない）．
対象は 2 台で，同じハードウェアの他のノードとの差は測らない．bench の間は deploy し直さないので，前の水準・前の実行の状態（ページキャッシュなど）が残る（C の順を r2 で逆にして偏りを打ち消す）．

**次の候補**：採用で律速が「1 プロセスの直列の処理」なら，ノードの uvicorn の worker の数（プロセスの数）を変える構成．「デバイスの CPU 全体」なら，FAISS の OpenMP のスレッドの数（`OMP_NUM_THREADS`）の固定を先に確かめる（H-N4 で 1 コアを大きく超えるとき）．部分的に支持なら，負荷生成の C を 128 以上に広げる．

### Iteration 9 実行済み（2026-10-15．research-cycle の phase 3．判定：採用）

**実行の記録**（phase 2 の「実装・実験」の節は journal に書かれていなかったので，ここに要点を残す）：手順 0（`20261015_iter9_smoke_anchor`・`20261015_iter9_smoke_nb`）は全て満たした（anchor の失敗 0・`expert_cpu_util` 30 台，bench は C = 1・8 で失敗 0・`node_n_cpu` 8・負荷生成の CPU 最大 0.104・`little_ratio` ≥ 0.997・水準の間の不一致 0）．
手順 1 の 8 実行を 14:18〜14:56（JST）に流し，bench の失敗・やり直しは 0 件（`results/20261015_iter9_node_bench_summary/iter9_chain.log`）．コードは変えていない（HEAD `34b0333`）．`node_bench.json` の `git_head` が `-dirty` なのは，実験の前からある作業ツリーの `state.json` の変更と untracked の `iter7_chain.log` による（コードの差分ではない）．集計は `iter9_summary.out`．実験の後に `mise run stop` で全ノードのコンテナを止めた（削除はしていない）．

**変更**：新しい CLI `atrium node-bench` の同時の要求の数 C を 1 → 64 と変えた（主 192.168.13.102，記録 192.168.15.103．各 3 回）．事前登録の規則・閾値は結果を見て変えていない．

**正しさの確認と環境の揺れ**：G1（失敗 0）・G2（両対象とも実行の内・水準の間・実行の間で 2,940 問の得点が完全に一致）・G3（負荷生成の CPU 最大 0.28，`little_ratio` 0.998〜1.000）・G4 は全ての水準で成立し，欠けの水準は 0．前後の anchor は 12.609・12.808 問/秒，e2e p95 3.892・3.599 秒で，事前登録の範囲の内（Iteration 8 の前後 12.887・12.951 と同じ水準）．

**結果と判定**（要求/秒．3 回の最小〜中央値〜最大）

| C | 13.102（i5-8350U）処理量 | proc CPU | host busy | RTT p95（秒） | 15.103（i7-8700）処理量 | proc CPU |
|---|---|---|---|---|---|---|
| 1 | 181.0〜185.4〜187.1 | 0.78 | 0.106 | 0.0060 | 274.2〜281.4〜281.9 | 0.91 |
| 2 | 294.3〜297.2〜297.5 | 1.40 | 0.187 | 0.0076 | 413.0〜415.8〜418.3 | 1.49 |
| 4 | 299.3〜354.3〜356.4 | 1.86 | 0.244 | 0.0138 | 473.0〜473.3〜475.4 | 1.85 |
| 8 | 346.4〜346.8〜347.0 | 1.92 | 0.249 | 0.0288 | 454.6〜455.4〜457.1 | 1.87 |
| 16 | 280.2〜282.3〜344.4 | 1.57 | 0.210 | 0.0761 | 454.3〜455.3〜456.3 | 1.88 |
| 32 | 341.1〜342.0〜342.1 | 1.89 | 0.245 | 0.1033 | 445.9〜447.4〜448.8 | 1.88 |
| 64 | 333.7〜334.4〜334.8 | 1.86 | 0.242 | 0.2031 | 434.1〜434.7〜435.9 | 1.87 |

- 規則の機械的な出力（13.102）：C = 1 → 2（比 1.603）と 2 → 4（比 1.192）は「伸びた」，4 → 8 は伸びない → **飽和の C = 8**，**X_sat = 354.3 要求/秒（C_best = 4）**，律速の分類は「未特定」（proc 1.862 は 1.5 以上，host 0.244 は 0.90 未満）．H-N1 成立，H-N2 成立（354.3 ≥ 190）．
- 15.103：飽和の C = 8，X_sat = 473.3（C_best = 4），分類は「未特定」（proc 1.854，host 0.158）．H-N3 成立（C = 4 の範囲 473.0〜475.4 は 13.102 の 299.3〜356.4 より上で重ならない．中央値の比 1.34）．
- **このイテレーションの結論：採用**（G2 成立，欠け 0，H-N1 成立）．以後，専門家 1 台（i5-8350U）の飽和の処理量は 354 要求/秒（probe だけ），i7-8700 は 473 要求/秒として負荷の見積もりに使う．
- **ノイズか信号か**：15.103 は全水準で 3 回の幅が中央値の ±3% 以内（C ≥ 2 では ±1% 以内）．13.102 も 21 回・水準のうち 18 は同じ C の正常な回の ±3% 以内だが，**3 つの回・水準だけが同じ C の正常な回より約 16〜19% 低い**（r1 の C = 16：280.2，r2 の C = 4：299.3，r3 の C = 16：282.3．正常な回は C = 4 で 354〜356，C = 16 で 344.4）．このため C = 16 の中央値 282.3 は外れの回の値である．C = 1 → 2 → 4 の伸び（1.60 倍・1.19 倍）はこの揺れより大きい信号で，C ≥ 4 での頭打ちは両対象で一致する．
  判定への影響：C = 2 → 4 の「伸びた」は，C = 4 の最小 299.3 が C = 2 の最大 297.5 をわずか 0.6% 上回ったことで成り立った．この外れの回がもう少し低ければ飽和の C は 4 になっていたが，X_sat（中央値の最大 354.3）と採用の結論は変わらない．**「膝」は両対象とも C = 4 で，飽和の C = 8 は「倍にしても伸びない最初の C」という規則の定義による値**として読む．
- **期待との一致**：C = 1 の 185 要求/秒（予測 100〜300）と，C = 4〜16 での頭打ち（予測 150〜400）は当たった．H-N4（proc CPU が 1 コアを超える）は C ≥ 2 で成り立った（1.40〜1.92）．host busy は予測 0.2〜0.5 の下端（0.24）．
  Iteration 8 の見積もり 190〜210 要求/秒（1 コアで飽和すると仮定）は実測の約 0.55 倍で，1 コアの仮定が外れていた（proc CPU は約 1.9 コアで頭打ち）．1 要求あたりのノードのプロセスの CPU は飽和点で 5.3 ms（13.102．1.862 ÷ 354.3）で，Iteration 8 の dp12 の最も忙しいノード（0.75 ÷ 157 = 4.8 ms．retrieve を含む）と同じ程度である．
- USL の当てはめ（記録．中央値に最小二乗）：13.102 は λ 219，α 0.60，β 1.2e−3，予測の最大 343（RMSE 32 要求/秒），15.103 は λ 312，α 0.60，β 2.1e−3，最大 475（RMSE 23）．λ が C = 1 の実測（185・281）を大きく上回り，C = 4 の鋭い膝を表せないので，α・β を性質の推定には使わない．

**分析**

事実（記録から計算したもの）
1. **頭打ちは両対象とも「ノードのプロセスの CPU 約 1.86〜1.92 コア」で起き，デバイスの CPU は大きく余る**．13.102（論理 8 CPU）は host busy 0.24（約 1.96 CPU 分），15.103（論理 12 CPU）は 0.16（約 1.9 CPU 分）で，デバイス全体の 2〜3 割しか使っていない．ハードウェアが違っても同じ約 1.9 コアで止まり，処理量の差（1.34 倍）は 1 要求あたりの CPU の差（13.102 5.3 ms 対 15.103 3.9 ms．比 1.34）でそのまま説明できる．
2. **C を 4 より大きくすると，処理量はわずかに下がり，待ち時間は C に比例して伸びる**（13.102：354 → 334，15.103：473 → 435．RTT p95 は C = 8 → 64 で約 7 倍）．C = 64 では RTT の p50（0.19 秒）がノードの中の時間の p50（0.11 秒）より大きく，ノードの中のスレッドプール（40）に入る前の待ちが見える（事前登録の調査のとおり）．
3. **13.102 の 3 つの低い水準は，C ではなく実行の中の位置で決まっている**．3 回とも各実行の 5 番目の水準（開始から約 3 分後．r2 は降順なので C = 4 が 5 番目）で起き，C = 16 の同じ水準でも r2（3 番目）は 344.4 と正常だった．測定の区間は 14:25:20〜50，14:34:58〜14:35:28，14:44:39〜14:45:09（JST）で約 9.7 分おきである．
   この 3 区間では proc CPU（1.56〜1.58）と host busy（0.208〜0.212）がともに下がり，1 CPU 秒あたりの要求の数（約 180〜190）は正常な水準と同じだった．つまりノードは計算を遅くしたのではなく，区間の約 16% の間 要求を受け取っていなかった．C = 16 の 2 回は RTT の p99 が 0.32 秒でノードの中の p99（0.047 秒）より約 0.28 秒長い．15.103 の 21 回・水準には同じ形が無い．
   13.102 には pcp（pmcd・pmlogger・pmie）と，cron の出力のメールの配送に失敗し続ける postfix が動いている（15.103 には無い．journalctl で確認）が，postfix の大量の再送（14:21〜14:23）や pmlogger_check（14:25:07）・anacron（14:35:06）の時刻は 3 区間と一致しきらない．
4. **30 台の全体の処理量の上限の見積もり**（記録．事前登録の式 X_sat × Iteration 8 の N = 8 の「問/秒 ÷ 最も忙しいノードの要求/秒」）：flood_score は 354.3 × 0.89〜0.92 = **約 315〜326 問/秒**，device_probe（D = 12．最も忙しいノードは 13.102 自身）は 354.3 × 1.14〜1.19 = **約 404〜422 問/秒**．
   Iteration 8 の制御点 1 台の N = 8（fs 82.35，dp12 186.21 問/秒）の約 3.8〜4.0 倍・2.2〜2.3 倍で，専門家の側にはそれだけの余裕が残っている．fs で 315 問/秒を出すには質問者が約 10,100 要求/秒（32 要求/問）を送る必要があり，制御点 1 台の約 2,600 要求/秒の約 4 台分にあたる．

推測（上の事実と矛盾しないが，未確認のもの）
- **約 1.9 コアで頭打ちになる理由**：ノードは 1 プロセスの uvicorn で，HTTP の受け取り・JSON の解析・応答の組み立て（イベントループのスレッド）と，probe の本体（スレッドプールのスレッド．pydantic・ファイルの読み出し・FAISS の呼び出し）が同じ GIL を取り合う．
  GIL を持つ部分の合計が約 1 コアで直列になり，GIL を外す部分（FAISS の検索・カーネルの送受信の処理）が残りの約 0.9 コアを足す，という形と読める．ハードウェアによらず同じコアの数で止まることは，デバイスの資源ではなくプロセスの中の直列の部分が律速であることと整合する．事前登録の分類の 2 番（0.85 ≤ proc < 1.5）は「GIL を持つ部分だけで 1 コア強」を想定しており，GIL を外す部分の大きさを見込んでいなかったので「未特定」になった．
  確かめるには，プロセスの数（uvicorn の worker の数）を変えて処理量がそれに比例して伸びるかを見るか，py-spy で GIL の保持の割合を測る必要がある．
- 事実 3 の低い区間は，RTT の長い裾（約 0.28 秒．TCP の最小の再送の時間 200 ms に近い）と合わせると，13.102 の側の一時的なパケットの取りこぼし・ネットワークの止まりで要求が届かない時間があったと読める．13.x のネットワーク（スイッチ）または 13.102 の常駐の処理によるものかは分からない．30 台の全体の負荷では最も遅いノードがそのまま全体を引き下げるので，ノード 1 台の能力は「正常な区間の中央値」と「約 16% 下がる区間がある」の両方で扱う．

**想定外の挙動**：上の事実 3（13.102 の実行の中の 5 番目の水準だけの約 16〜19% の低下）．手順 0 の C = 1（102 要求/秒）が本番の C = 1（181〜187）より大きく低いのは，deploy の直後の最初の水準（ページキャッシュ・接続が冷えている）であったためと読める（推測．判定に使わない）．言語崩れ・発散・OOM は該当なし．

**学び**
- 専門家ノード 1 台は「1 コアで飽和する」のではなく，ハードウェアによらず**プロセスの CPU 約 1.9 コアで頭打ちになり，デバイスの CPU の 7〜8 割は空いたまま**である．1 台の能力を上げる手は CPU の速さよりもプロセスの中の直列の部分を外すこと（プロセスの数を増やす等）にある見込みで，Iteration 8 の「要求/秒 ÷ CPU 使用率」の外挿は使わない．
- 閉じた系の負荷試験の「膝」は C = 4 で，それより大きな C は待ち時間を増やすだけで処理量を下げる．ノードあたりの同時の要求を 4 前後に保つのが 1 台の処理量にとって最も良い（30 台の負荷を設計するときの目安）．
- 同じ順で水準を流すと，「実行の開始からの時刻」に結び付いた揺れが特定の水準に乗る．r2 を降順にしたことで，揺れが C ではなく位置で決まると切り分けられた．揺れの原因を調べるときは，区間の時刻とノードの journalctl を突き合わせる．
- 事前登録の律速の分類に「proc が 1.5〜2 コアで host が低い」の欄が無く「未特定」になった．次にプロセスの中の直列を扱うときは，proc がコアの整数倍の近くで止まるか（プロセスの数 × 約 1.9）を分類に入れる．

**限界**
- probe だけ（`/v1/retrieve` を含まない）・有線 LAN・閉じた系・他の 29 台は空いた状態の 1 台ずつの値である．30 台の全体の見積もり（約 315〜422 問/秒）は Iteration 8 の要求の集まり方の比を掛けた目安で，実測していない．30 台の全体の限界を実測するには質問者の側が約 4 台分の能力を要し，質問者を複数のデバイスに置く形（B25 (a)．人間の判断）が要る．
- 約 1.9 コアで止まる理由（GIL の取り合い）は推測で，プロファイルもプロセスの数を変える実験もしていない．
- 13.102 の約 16〜19% の低下の原因は未特定である．各 i5 のノードに同じことが起きるかは測っていない．対象は 2 台で，同じハードウェアの他のノードとの差は測っていない．
- 負荷生成は制御点のコンテナ（docker のブリッジの NAT）で，`atrium run` の質問者と HTTP クライアントの使い方が違う．

**次の一手**（backlog B29 [auto-decided]）：ノードの uvicorn の worker の数（ノードのプロセスの数）を 1 → 2 → 4 と変え，同じ `node-bench`（13.102，C の格子は同じ）で X_sat がプロセスの数に比例して伸びるかを測る．伸びれば約 1.9 コアの頭打ちはプロセスの中の直列が原因と確かめられ，ノード 1 台の能力（と 30 台の全体の上限の見積もり）を上げられる．

## Iteration 8: 複数の質問者のプロセスによる専門家の側の処理量の限界の測定

### 調査・計画（2026-10-15．research-cycle の phase 1）

**レバーの由来**：backlog B25 [auto-decided]（Iteration 7 は採用．Iteration 4〜7 の負荷の比較は全て質問者 1 プロセス（1 コアに張り付き，R ≈ 390〜440 要求/秒）の能力の比較で，専門家の側の限界は測れていない）．config.yml の levers 末尾の `experiment.requester_procs: [2, 4, 8]`（仮称）を，下のとおり **`experiment.requester_procs`（追加だけの設定キー．既定 1 ＝今の挙動）** として確定した（backlog B26）．
質問者を複数のデバイスに置く形（B25 (a)）は扱わない．データ準備・ラベル・シャード・公開情報は作り直さない．方式の選択の挙動は変えない．

**コードと既存の結果から確かめたこと**（事実）
- 制御点 wafl-ctrl5 は Intel Core i7-8700（**物理 6 コア・論理 12 CPU**．`lscpu`），メモリ 62 GB．専門家は i5-8350U（論理 8 CPU）．質問者は制御点の docker のコンテナ（`docker/compose.requester.yml`．CPU の上限の指定なし）で，専門家のノードは uvicorn の 1 プロセス（`atrium.node.main`．`/v1/probe`・`/v1/retrieve` は同期の関数で FastAPI のスレッドプールで動く）．
- 質問者の `run_questions` は 1 つのイベントループの上で `asyncio.Semaphore(parallel)` で問を流す．Iteration 7 の parallel 30 で `requester_cpu_util` は 0.965〜1.002 であり，処理量は「1 ÷（route_s ＋ 要求の数 ÷ R）」の予測と 0.977〜1.054 で一致した（journal の Iteration 7）．
- 同じ時期の parallel 30 の `probe_node_s_max` の p95（ノードの中の probe の計算時間の最大）は 0.0035〜0.032 秒で，flood_score の 1 ノードあたりの要求は約 14 要求/秒（≈ 420 ÷ 30）にとどまる（`results/20261015_iter7_load_summary/iter7_summary.out`）．専門家は今の負荷では空いていると読める（推測．専門家の CPU 使用率は記録していなかった）．
- 質問者のログは全ての HTTP 要求を INFO で 1 行ずつ書いている（`results/20261015_iter7_dp12_pn_p30_r1/requester.log` の 4,236 行のうち 4,230 行が `httpx: HTTP Request`）．これは 1 要求あたりの質問者の費用に含まれており，今回も変えない（変えると 2 つ目のレバーになる）．
- EnronQA の test は 2,940 問（`benchmark/questions.jsonl`）で，`device-probe-eval` の test の hit@2（flood_score 0.8041，D = 24 0.7837，D = 12 0.6830）と同じ集合である（`metrics.json` の `n_test` = 2940）．`live_selected_sources` は 300 問（`question_limit: 2`）の分だけ．

**調査で分かったこと**（tavily-search・tavily-extract．事実と推測を分けて書く）
- Python の負荷生成器は 1 プロセスで 1 コアしか使えない（GIL）ので，コアの数だけ worker のプロセスを立てる．Locust の文書は「Python は 1 プロセスで 1 コアより多くを使えないので，プロセッサのコアごとに 1 つの worker を動かす必要があるかもしれない」と書き，`--processes` で 1 台の上に複数の worker を立てる形を用意している
  （Locust documentation, "Distributed load generation"．https://docs.locust.io/en/stable/running-distributed.html ）．本研究の質問者は Iteration 4〜7 でまさにこの状態（1 コアに張り付き）にあり，同じ対処（同じデバイスの上でプロセスを分ける）が素直に当てはまる．
- 負荷試験の結果は負荷生成器の側の設計で大きく変わり，先行研究の負荷生成器の不正確さが実証されている（Y. Zhang, D. Meisner, J. Mars, L. Tang, "Treadmill: Attributing the Source of Tail Latency through Precise Load Testing and Statistical Inference", ISCA 2016, pp. 456–468．https://research.facebook.com/publications/treadmill-attributing-the-source-of-tail-latency-through-precise-load-testing-and-statistical-inference ）．
  Lancet は，クライアントの基盤のために遅れの分布を正しく測れない状況を統計的な検定で自動的に見つける設計をとる（M. Kogias, S. Mallon, E. Bugnion, "Lancet: A self-correcting Latency Measuring Tool", USENIX ATC 2019, pp. 881–896．https://www.usenix.org/conference/atc19/presentation/kogias-lancet ）．
  本研究の「処理量」は，これまで負荷生成器（質問者）の側の限界を測っていたことになる．今回は質問者のプロセスごとの CPU と，専門家・制御点の CPU を同じ区間で記録し，どこが張り付いたかで律速を判定する（Lancet のような統計的な自己補正は行わない）．
- 本研究の質問者は「前の問が終わったら次の問を出す」閉じた系（closed loop．同時の問の数 parallel を固定）である．閉じた系と開いた系（到着が完了と独立）は，同じ負荷でも応答時間などの振る舞いが大きく違いうる（B. Schroeder, A. Wierman, M. Harchol-Balter, "Open Versus Closed: A Cautionary Tale", NSDI 2006．https://www.usenix.org/legacy/event/nsdi06/tech/full_papers/schroeder/schroeder.pdf ）．
  閉じた系では「処理量 ≤ 同時の問の数 ÷ 1 問の時間」（Little の法則）で上限が決まるので，parallel の合計を固定してプロセスを増やすと，ある所で同時の問の数そのものが律速になりうる（推測）．このため，parallel を増やした記録の系列（N = 8 で合計 240）を別に置く．今回の結論は閉じた系の処理量についてのもので，開いた系の遅れの主張には使わない．

**問い**：(1) 同じ制御点の上で質問者を N 個のプロセスに分けると（parallel の合計は 30 のまま），処理量は N に比例して伸びるか．(2) 伸びが止まるとき，張り付くのは質問者のプロセス・専門家・制御点のどれか．(3) そのときの 1 ノードあたりの要求の数と専門家の CPU 使用率から，専門家の側の限界はどの程度と見積もれるか．

**仮説**
- **H-P1（主．質問者の律速を外すと処理量が伸びる）**：flood_score の parallel 30 で，N = 2 の処理量は N = 1 より高い．仕組み：Iteration 4〜7 の処理量は質問者 1 プロセスが 1 秒に扱える要求の数（R）で決まっており，プロセスを 2 個にすると R の合計が約 2 倍になる．
- **H-P2（device_probe でも同じ）**：device_probe（D = 24・12）でも N = 2 の処理量は N = 1 より高い．
- **H-P3（記録．伸び方と律速）**：N = 4 までは N にほぼ比例して伸び，N = 8 では制御点の物理 6 コアを超えるので伸びが鈍る．専門家の CPU 使用率は N = 8 でも 1 コアに届かない（推測）．

**単一レバー**：`config.yaml` の `experiment.requester_procs` を **1（今の挙動）から 2・4・8 へ**変える．`parallel`（全プロセスの合計の同時の問の数）は 30 のまま固定し，各プロセスへほぼ均等に割る（N = 4 で 8・8・7・7，N = 8 で 4・4・4・4・4・4・3・3）．
- **parallel を合計で固定する理由**：同時の問の数を Iteration 5〜7 と同じにすれば，変わるのは「同時の問を何個のプロセス（コア）で扱うか」だけになり，単一レバーになる．プロセスごとに 30 にすると同時の問の数も N 倍になり，2 つの要因が混ざる．後者は記録の系列（N = 8・合計 240）として別に流す．
- **実装**（済み．下の commit）
  - `src/atrium/config.py`：`ExperimentConfig.requester_procs`（既定 1，`parallel` ≥ `requester_procs`，`churn` とは併用しない）．`config.yaml`：`experiment.requester_procs: 1`．
  - `src/atrium/requester_procs.py`（新規）：問を順番に配る `split_questions`（i 番目の問を i mod N 番目へ．並べ替えの種は既存の `experiment.seed`），`split_parallel`，`spawn` で起動する子のプロセス（各自で `build_http_client`・`build_requester` を作る），全員の準備が済んでから一斉に流す合図（`multiprocessing.Event`），子の異常終了の検出，プロセスごとの結果（`results.part{i}.jsonl`）を `results.jsonl` にまとめる処理（失敗時・再開時も）．
    専門家の CPU 時間（`/healthz` の `process_cpu_s`）と制御点全体の CPU（`/proc/stat`）を測定の区間の前後で読む関数．
  - `src/atrium/experiment.py`：質問者の組み立てを `build_requester` に切り出し（親と子で共有），`requester_procs` ≥ 2 で `run_questions_in_processes` を呼ぶ．`started_at`〜`finished_at` は「一斉に流し始めた時刻〜最後のプロセスが終えた時刻」（子の準備の時間を含めない）．
    1 プロセスの経路は従来どおりで，区間のすぐ外側で専門家・制御点の CPU を読む処理だけを足した（区間の外の 30 件の GET が 2 回．処理量の分母には入らない）．
  - `src/atrium/node.py`：`/healthz` に `process_cpu_s`（`time.process_time()`）を足した（追加だけ）．
  - 新しい `run_meta.json` の項目：`requester_procs`，`requester_cpu_util`（全プロセスの合計．コアの数の単位），`requester_cpu_util_per_proc`，`requester_parallel_per_proc`，`requester_wall_s_per_proc`，`expert_cpu_util`（ホストごと）・`_max`・`_median`，`control_cpu_busy`・`control_cpu_softirq`（`docs/d0004_metrics.md`）．
  - `tests/test_requester_procs.py`（17 件．設定の検証，parallel と問の割り方，結果のまとめ方，`/proc/stat` の読み方，ノードの CPU 時間の読み方と読めないノードの扱い）．pytest 280 件・`ruff check src tests`・`ruff format --check src tests`・`mypy src` は通過．
    加えて，操作端末の localhost に実際の uvicorn のノードを 4 台立てた使い捨ての確認で，N = 3（spawn の子 3 個）と N = 1 の 40 問の `top_doc_ids` が全問一致し，`results.part*.jsonl` が残らないことを確かめた（スクリプトは `/tmp` に置き，commit しない）．
  - 連続実行：`results/20261015_iter8_load_summary/iter8_chain.sh`（`iter7_chain.sh` の失敗率の打ち切りの単位に N を足したもの）と仕様の雛形 `iter8_specs.template.txt`（43 実行）．
  - 文書：`docs/d0001_architecture.md`（`/healthz`・モジュール），`docs/d0002_configuration.md`（`requester_procs`），`docs/d0004_metrics.md`（質問者・専門家の CPU）．

**固定する構成**（Iteration 7 と同じ）：`dataset: enronqa`，`answer_mode: retrieval_only`，m = 2，`merge: score`，`query_embedding.enronqa: cached`，`seed` は既存の値（問の並べ替えも同じ），**`http_pool: per_node`（全実行で明示．池はプロセスごと）**，前計算した 1 段目，`parallel: 30`（合計），質問者のログの水準（INFO．全要求を 1 行ずつ），
配置は T4 以来の 30 台 × 5 受信箱，各回の前に `mise run deploy`，失敗した問は流し直さない，連続実行の間は制御点で他のコンテナを動かさず commit もしない．専門家 30 台・質問者（制御点）の構成は T4 と同じ（運用ルール 8 のフルスペックの実機実験）．
問の数は主の系列で **test の全 2,940 問**（`question_limit: null`）とする．Iteration 6・7 で 300 問の高い処理量の条件は約 1 秒の一斉の待ち 1 回で 5〜30% 揺れた（B23 (b)）．N = 8 で数十問/秒を超えると 300 問は数秒で終わるので，問を 10 倍にする．

### 事前登録（2026-10-15．実装の後，実行の前に commit・push する．結果を見て変えない）

**手順 0：実機の動作確認**（連続実行の前に 1 回．判定に使わない）
1. docker の権限の確認：`docker info > /dev/null 2>&1 && echo ok`．ok でなければ 1 回も流さずに止め，backlog に `[needs-human]` を記録する．
2. `<date>_iter8_smoke_dp24_n2_p30`（`dataset=enronqa answer_mode=retrieval_only question_limit=2 http_pool=per_node routing=device_probe routing.probe_d.enronqa=24 parallel=30 requester_procs=2`）を deploy → start → analyze で 1 回流す．
3. 次を全て満たすことを確かめる．満たさなければ連続実行を流さず，原因を調べて記録する：失敗 0 問，300 問の `selected_sources` が `results/20261015_iter7_device_probe_eval/metrics.json` の `live_selected_sources["24"]` と 100% 一致，`run_meta.json` の `requester_procs` = 2・`requester_parallel_per_proc` = [15, 15]・`http_pool` = per_node，`expert_cpu_util` に 30 台が揃い，`control_cpu_busy` が null でない，`results.part*.jsonl` が残っていない，`requester.log` に `[w0]`・`[w1]` の両方の行がある．

**手順 1：実機の連続実行**（`iter8_specs.template.txt` の `<date>` を実行日に置き換えた `iter8_specs.txt` を，`iter8_chain.sh` に**絶対パス**で渡す）
1. 環境の揺れの確認（前）：flood_score × per_node × N = 1 の parallel 30 を 300 問（`question_limit=2`）で 1 回．
2. 主の系列：flood_score（fs）・device_probe D = 24（dp24）・D = 12（dp12）の 3 方式 × N ∈ {1, 2, 4, 8} × 3 回，2,940 問・parallel 30（合計）．時間の偏りを打ち消すため，回ごとに方式を fs → dp24 → dp12 の順に回し，N は r1・r3 で昇順，r2 で降順に流す．
3. 記録の系列（判定に使わない）：N = 8・合計 parallel 240（各プロセス 30）を fs で 3 回，dp24・dp12 で 1 回ずつ．
4. 環境の揺れの確認（後）：1 と同じ．
- 計 43 実行（手順 0 を除く）．所要は約 3.5〜4 時間の見込み（Iteration 7 の deploy などの 1 実行あたり約 3.8 分 × 43 と，2,940 問の流す時間の合計約 50 分）．deploy の失敗の扱い・失敗率の打ち切り（routing・D・N ごと）は Iteration 4〜7 と同じ（`iter8_chain.sh` の実装のとおり）．

**指標**：処理量（成功した問の数 ÷（`finished_at` − `started_at`）），e2e_s の p50・p95，probe_s・retrieve_s・route_s の p50・p95，`probe_node_s_max` の p95，失敗率とエラーの種類，再試行の数，新しい接続の数，1 秒あたりの HTTP 要求の数（ノードの access log），1 ノードあたりの 1 秒の要求の数（平均と最大），
`requester_cpu_util`（合計）と `requester_cpu_util_per_proc` の中央値，`expert_cpu_util_max`・`_median`，`control_cpu_busy`・`control_cpu_softirq`，2,940 問の hit@2．効率 E(N) = 処理量の中央値(N) ÷（N × 処理量の中央値(1)）．

**正しさの確認**（満たさない実行は判定に使わず「欠け」とし，原因を調べて記録する）
- G1：失敗率が 1% 以下．
- G2：同じ方式の 2,940 問の全実行（主・記録の系列）で，失敗の無い問の `selected_sources` が問ごとに 100% 一致する（N と parallel で選択が変わらない）．一致しなければ，その方式の判定に進まない．
- G3：`run_meta.json` の `requester_procs`・`requester_parallel_per_proc`（長さ N，合計が parallel）・`http_pool` = per_node・routing・D・`n_questions` が仕様と一致する．
- G4（記録）：2,940 問の hit@2 が `device-probe-eval` の test の値（fs 0.8041，dp24 0.7837，dp12 0.6830）と 5e-4 以内で一致するか．外れても G2 が成り立てば判定は行い，差の原因（問の集合・hit の定義）を記録する．
- G5（律速の分類だけに効く）：`expert_cpu_util` に 30 台が揃い，`control_cpu_busy` が null でない．欠けた実行は律速の分類を「測定欠け」とする．

**環境の揺れの規則**（記録のため）：前後 2 回の flood_score × N = 1 × 300 問の p30 の処理量が [11.127, 14.247] 問/秒，e2e p95 が [3.053, 4.067] 秒（Iteration 7 と同じ範囲）に入るかを記録する．外れたら「環境が変わった」と記録する．比べる相手は同じ時間帯の N = 1 なので，判定の基準は変えない．

**判定の規則**（比べる 2 条件の 3 回の範囲が重ならないときだけ「差がある」．全て parallel 30 の主の系列）
- **H-P1（主）**：fs の N = 2 の 3 回の処理量の範囲が N = 1 の範囲より上にあり重ならず，かつ中央値の比（N = 2 ÷ N = 1）が 1.5 以上．
- **H-P2**：dp24・dp12 のそれぞれで，H-P1 と同じ規則が成り立つか（方式ごとに記録）．
- **頭打ちの N**（方式ごと）：N ∈ {2, 4, 8} を小さい順に見て，「N の範囲が N/2 の範囲より上にあり重ならず，かつ中央値の比が 1.2 以上」が初めて成り立たない N を頭打ちの N とする．全て成り立てば「N = 8 まで頭打ちなし」．
- **律速の分類**（方式ごと．主の系列の N = 8 と，記録の系列の N = 8・parallel 240 で．3 回あれば中央値）．上から順に最初に当てはまるもの：
  1. `requester_cpu_util_per_proc` の中央値 ≥ 0.90 → **質問者のプロセスが律速**（N = 8 は物理 6 コアを超えるので，その旨を添える）．
  2. `expert_cpu_util_max` ≥ 0.90 → **専門家の側が律速の候補**（ノードの Python の処理は 1 プロセスなので，1 コア付近を飽和の目安とする．FAISS のスレッドで 1 を超えうる点は記録する）．
  3. `control_cpu_busy` ≥ 0.50 → **制御点の CPU が律速の候補**（論理 12 CPU の半分 ＝ 物理 6 コア相当）．
  4. どれでもない → **未特定**（同時の問の数〔Little の法則〕・ネットワーク・ノードの待ちなど）．
- **このイテレーションの結論**：
  - **採用**（以後の負荷の主張は，質問者を律速から外した構成〔頭打ちの N の手前で最も処理量の高い N〕の値で行う）：H-P1 が成り立つ．
  - **部分的に支持**：H-P1 が成り立たないが，fs の N = 2 の範囲が N = 1 より上にある（比 < 1.5），または H-P2 がどちらかの方式で成り立つ．
  - **棄却**：3 方式とも N = 2 の範囲が N = 1 の範囲より上にない（N = 1 で既に質問者以外が律速だったことになり，Iteration 4〜7 の解釈を見直す）．
- 記録（判定に使わない）：E(N) の曲線，N = 8・parallel 240 の処理量と律速の分類，1 ノードあたりの要求の数 ÷ `expert_cpu_util_max` による専門家 1 台の要求の処理能力の見積もり（ノードが 1 コアで飽和すると仮定した推測），方式間の処理量の比と 1 問あたりの要求の数の比，e2e p95 の N による変化．

**ノイズの見積もり**：Iteration 5〜7 の parallel 30 の 3 回の処理量の幅は中央値の ±5% 以内で，flood_score × N = 1 × 300 問は 5 回で 12.28〜12.86 問/秒だった．H-P1 の倍率 1.5 と頭打ちの 1.2 は，この幅の 10 倍・4 倍に当たる．2,940 問にしたので，1 秒の一斉の待ちの影響は 300 問のときの約 1/10 になる見込みである（推測）．
プロセスを増やすと揺れが増えうるので，範囲が重ならない規則を併用する．

**期待効果**（推測．判定に使わない）：fs の処理量は N = 1 で約 12.5，N = 2 で 22〜25，N = 4 で 40〜48，N = 8 で 55〜75 問/秒（物理 6 コアで頭打ち）．N = 8 の fs で全体 1,800〜2,400 要求/秒，1 ノードあたり 60〜80 要求/秒になり，`expert_cpu_util_max` は 0.2〜0.5 程度で専門家はまだ飽和しない見込みである．
その場合の結論は「同じ制御点の上のプロセスの分割では専門家の限界に届かず，専門家 1 台は少なくとも X 要求/秒を扱える（下限）」になり，それより上を測るには質問者を複数のデバイスに置く形（B25 (a)．人間の判断）が要る．dp12 は 1 問あたりの要求が少ないので，N = 8 で 150 問/秒を超えうる．

**限界**：有線 LAN・検索だけ・閉じた系（同時の問の数を固定）の処理量である．質問者は同じ制御点の上のプロセスで，制御点の NIC・カーネル・物理コアが共通の律速になりうる（B25 (b)．その場合は「制御点 1 台の限界」と呼び，専門家の限界とは呼ばない）．専門家の CPU はノードのプロセスの CPU 時間で，docker・カーネルのネットワーク処理は含まない．
配置は話題と無関係な 30 台 × 5 受信箱の 1 通り．

**次の候補**：採用で専門家が飽和しなければ，質問者を複数のデバイスに置く構成（B25 (a)．人間の判断を要する）を backlog に上げ，それまでは「同じ制御点の上の N プロセスでの値」を負荷の主張に使う．専門家が飽和すれば，ノードの側の処理（uvicorn の worker の数など）が次の候補．棄却なら，N = 1 での律速（未特定）の切り分け．

### 実装・実験（2026-10-15．research-cycle の phase 2．解釈は評価フェーズに委ねる）

**実行**：手順 0 の動作確認 1 回（`20261015_iter8_smoke_dp24_n2_p30`）→ 手順 1 の 43 実行（`iter8_specs.txt`．事前登録の `iter8_specs.template.txt` の `<date>` を 20261015 にしただけ）．全 44 実行を 10:12〜13:33 に流し，deploy の失敗・start の異常終了・失敗率の打ち切り・再試行の遅延は 0 件（`iter8_chain.log` に FAILED・SKIPPED なし）．コードは変えていない（HEAD 68308d8）．集計は `results/20261015_iter8_load_summary/iter8_summary.py`（出力 `iter8_summary.out`，連続実行のログ `iter8_chain.log*`・`smoke8.log*` も同じ場所）．

**手順 0（判定に使わない）**：docker ok．失敗 0 問，300 問の `selected_sources` が iter7 の `live_selected_sources["24"]` と 300/300 一致，`requester_procs` = 2・`requester_parallel_per_proc` = [15, 15]・`http_pool` = per_node，`expert_cpu_util` 30 台，`control_cpu_busy` 0.177，`results.part*` なし，`requester.log` に `[w0]`・`[w1]` の両方．全て満たして連続実行へ進んだ．

**正しさの確認**
- G1：43 実行すべて失敗率 0（失敗 0 問）．
- G2：fs（anchor を含む 17 実行）・dp24（13）・dp12（13）とも，N・parallel・300/2,940 問によらず `selected_sources` が共通の問で 100% 一致．
- G3：全 43 実行で `requester_procs`・`requester_parallel_per_proc`（長さ N，合計 30 または 240）・`http_pool` = per_node・routing・D・`n_questions` = 2,940 が仕様と一致．
- G4（記録）：hit@2 は fs 0.8041・dp24 0.7837・dp12 0.6830 で `device-probe-eval` の test の値と 5e-4 以内で一致（fs の表に 0.92 が出るのは 300 問の anchor 2 回の値で，2,940 問ではない）．
- G5：42 実行は `expert_cpu_util` 30 台・`control_cpu_busy` あり．**`fs_n2_p30_r1` だけ専門家 11 台の `/healthz` が読めず（`requester.log` に WARNING 11 行．"Server disconnected without sending a response"．13.100・13.101・13.103・13.104・13.108 ほか）19 台**．この実行の `expert_cpu_util_max`（0.139）は下限であり，G5 は未達．G5 は律速の分類（N = 8 のみ）にだけ効くので，判定には影響しない．
- 環境の揺れ：前 12.887 問/秒・e2e p95 3.384 秒，後 12.951 問/秒・3.431 秒．どちらも事前登録の範囲 [11.127, 14.247]・[3.053, 4.067] の内．

**処理量（問/秒．parallel 30 合計．3 回の最小〜中央値〜最大）**
| 方式 | N=1 | N=2 | N=4 | N=8 |
|---|---|---|---|---|
| fs | 13.29〜13.48〜13.57 | 26.00〜27.06〜27.90 | 53.30〜53.55〜57.81 | 78.11〜82.35〜84.95 |
| dp24 | 16.11〜16.41〜16.51 | 33.57〜33.79〜34.71 | 63.82〜64.73〜65.89 | 98.53〜100.91〜101.35 |
| dp12 | 32.22〜32.62〜32.81 | 64.38〜64.59〜67.50 | 103.29〜121.47〜121.83 | 178.31〜186.21〜186.68 |

E(N)（効率）：fs 1.000/1.004/0.993/0.764，dp24 1.000/1.030/0.986/0.769，dp12 1.000/0.990/0.931/0.714（N = 1/2/4/8）．e2e p95 の中央値（秒）：fs 3.152→1.493→0.708→0.526，dp24 2.550→1.153→0.587→0.399，dp12 1.320→0.589→0.314→0.218．

**判定の規則の機械的な出力**
- H-P1（fs，N = 2 対 N = 1）：N = 2 の範囲は N = 1 より上で重ならず，中央値の比 2.008（1.5 以上）→ 成り立つ．
- H-P2：dp24 は比 2.059，dp12 は比 1.980．どちらも成り立つ．
- 頭打ちの N：fs・dp24・dp12 とも「N = 8 まで頭打ちなし」（各 N の範囲が N/2 の範囲より上で，比 1.2 以上）．
- 律速の分類（N = 8）：主（p30，3 回）も記録（p240）も，6 組全てが「質問者のプロセスが律速」（`requester_cpu_util_per_proc` の中央値 fs 0.983・dp24 1.001・dp12 1.002，p240 は 1.001）．事前登録に従い，N = 8 は物理 6 コアを超える点を添える．
- このイテレーションの結論（規則の機械的な適用）：**採用**．処理量の中央値が最大の N は 3 方式とも N = 8（fs 82.35，dp24 100.91，dp12 186.21 問/秒）．

**事前登録の予測との差（記録）**：fs の N = 8 は予測 55〜75 問/秒に対し 82.35 問/秒で，予測の上限を超えた．HTTP 要求は N = 8 の fs で 2,500〜2,718 要求/秒（予測 1,800〜2,400），1 ノードあたりの平均 86.9〜90.6 要求/秒，最大のノード 89.5〜92.3 要求/秒．`expert_cpu_util_max` は fs 0.443〜0.507，dp24 0.495〜0.507，dp12 0.751〜0.783（予測の 0.2〜0.5 に対し dp12 は 0.75 超）．dp12 の N = 8 は予測 150 問/秒を超え 186 問/秒．

**記録の系列（N = 8，各プロセス 30．合計 parallel 240）**：fs 60.83/61.49/61.17 問/秒（p30 の N = 8 の 82.35 より低い），e2e p95 5.6〜5.7 秒，HTTP 要求/秒 1,947〜1,968，`expert_cpu_util_max` 0.353〜0.372，`control_cpu_busy` 0.658〜0.667，再試行 8〜46，新しい接続 6,285〜6,772．dp24 76.29，e2e p95 4.649 秒．dp12 156.48，e2e p95 2.258 秒，`expert_cpu_util_max` 0.659．失敗は全て 0．

**制御点の CPU（記録）**：`control_cpu_busy`（論理 12 CPU 全体に対する割合）は N = 1 で 0.090，N = 2 で 0.170〜0.180，N = 4 で 0.294〜0.351，N = 8 で 0.634〜0.684．`control_cpu_softirq` は N = 8 で 0.025〜0.027．N = 8 では事前登録の 3 番（0.50 以上）にも当たるが，分類は 1 番（質問者のプロセスが律速）が先に当たる．

**専門家 1 台の要求の処理能力の見積もり（記録．平均要求/秒 ÷ `expert_cpu_util_max`．ノードが 1 コアで飽和すると仮定した推測）**：N = 8 の p30 で fs 189・dp24 173・dp12 111 要求/秒，p240 で 184・170・111 要求/秒．方式間でそろわず，`expert_cpu_util_max` は最も忙しいノードの値で平均の要求数とは分母の対象が違うので，下限として読む．

**方式間の処理量の比（中央値）**：dp24/fs は N = 1/2/4/8 で 1.218/1.249/1.209/1.225，dp12/fs は 2.421/2.387/2.268/2.261．1 問あたりの要求の数は fs 32.0・dp24 26.0・dp12 14.0（比 0.81・0.44）．

**注意点**
- 結果は未 commit（phase 3 で行う）．`results/20261015_iter8_*` と `iter8_specs.txt`・`iter8_summary.py`・`.out` は untracked．
- `fs_n2_p30_r1` の専門家 CPU が 19 台のみ（上記 G5）．連続実行の最初の N = 2 の実行で，ノード側のコンテナが start 直後の `/healthz` 読み取りを切断した可能性があるが，原因は調べていない（推測）．
- N = 8 の p30 でも `requester_cpu_util_per_proc` が 0.98〜1.0 のため，専門家の側（`expert_cpu_util_max` 最大 0.78）はまだ飽和していない．専門家の限界は今回の構成（制御点 1 台）では測れていない．

### Iteration 8 実行済み（2026-10-15．research-cycle の phase 3．判定：採用）

**変更**：`experiment.requester_procs` を 1 から 2・4・8 へ変えた（`parallel` は合計 30 で固定．`68308d8`．44 実行は全て同じ HEAD）．事前登録の規則・閾値は結果を見て変えていない．

**正しさの確認と環境の揺れ**：G1〜G3 は全 43 実行で成立（失敗 0 問，`selected_sources` は方式ごとに N・parallel・問の数によらず 100% 一致）．G4 は 2,940 問の hit@2 が 3 方式とも `device-probe-eval` の test の値と一致した（出力の fs の False は 300 問の anchor の 0.92 を同じ欄に入れた集計の表示上の誤りで，2,940 問の fs は 0.8041）．
G5 は `fs_n2_p30_r1` だけ未達（専門家 19 台）．G5 は N = 8 の律速の分類にだけ効くので，判定には影響しない．前後の flood_score × N = 1 × 300 問の p30（12.887・12.951 問/秒，e2e p95 3.384・3.431 秒）は規則の範囲の内で，Iteration 7 の前後（12.860・12.278）と同じ水準である．

**結果と判定**（parallel 30 合計．3 回の範囲．規則は「範囲が重ならないときだけ差」）

| 方式 | N=2 対 N=1（中央値の比．最も不利な組の比） | 頭打ちの N | N = 8 の処理量（中央値） | E(8) | N = 8 の律速の分類 | 規則の結論 |
|---|---|---|---|---|---|---|
| fs（主） | 2.008（26.00 ÷ 13.57 = 1.92） | なし（N = 8 まで） | 82.35 | 0.764 | 質問者のプロセス（per_proc 0.983） | H-P1 成立 |
| dp24 | 2.059（33.57 ÷ 16.51 = 2.03） | なし | 100.91 | 0.769 | 質問者のプロセス（1.001） | H-P2 成立 |
| dp12 | 1.980（64.38 ÷ 32.81 = 1.96） | なし | 186.21 | 0.714 | 質問者のプロセス（1.002） | H-P2 成立 |

- **このイテレーションの結論：採用**（H-P1 が成立）．以後の負荷の主張は，事前登録のとおり頭打ちの手前で最も処理量の高い N = 8（parallel 30 合計）の値で行う．ただし N = 8 でも質問者のプロセスが律速で，専門家の側の限界は測れていない（下の限界）．
- **ノイズか信号か**：N = 1 の 3 回の幅は中央値に対して fs −1.4%〜+0.7%，dp24 −1.8%〜+0.6%，dp12 −1.2%〜+0.6% で，Iteration 5〜7 の ±5% より狭い（2,940 問にした効果と読める）．N = 2 対 N = 1 は最も不利な組でも 1.92〜2.03 倍で，揺れより 2 桁大きい（信号）．
  N = 8 対 N = 4 も最も不利な組で 1.35（fs）〜1.50（dp24）倍で，頭打ちの閾値 1.2 を上回る．揺れが大きかったのは dp12 の N = 4 の r1（103.29．中央値 121.47 の −15%）と fs の N = 4 の r2（57.81．+8%）である．dp12 の N = 4 の r1 は 4 プロセスのうち 1 つだけ壁時計の時間が 28.45 秒（他の 3 つは 21.9〜22.5 秒），CPU 使用率 0.906 で，約 6 秒止まっていた．
  処理量は最後のプロセスが終えた時刻で決まるので，1 プロセスの一斉の待ち（B23 (b) と同じ形）が全体の値をそのまま下げる．中央値の判定はこの 1 回に左右されていない．
- **期待との一致**：H-P1・H-P2 は予測どおり．H-P3 の「N = 4 まではほぼ比例」は当たった（E(4) 0.93〜0.99）．「N = 8 で伸びが鈍る」も当たったが，事前の予測 55〜75 問/秒（fs）は外れ，82.35 問/秒だった．
  E(8) 0.71〜0.77 は 6 ÷ 8 = 0.75 とほぼ同じで，N = 8 の処理量は「物理 6 コア × N = 1 の処理量」（fs で 6 × 13.48 = 80.9）と読める．予測は 1 プロセスあたりの値を 12.5 問/秒（300 問の値）とし，6 コアの手前で頭打ちになる余裕を見ていたので低く出た．
  専門家の CPU が 1 コアに届かない予測は当たった（`expert_cpu_util_max` は fs 0.44〜0.51，dp24 0.50〜0.51）．dp12 だけは 0.75〜0.78 で予測（0.2〜0.5）を超えた．

**分析**

事実（記録から計算したもの）
1. **N = 8 の頭打ちは制御点の物理コアの数で説明できる**．fs の N = 8 の HTTP 要求は 2,500〜2,718 要求/秒で，質問者の CPU の合計（7.19〜7.79 CPU）で割ると 1 CPU 秒あたり 348〜349 要求で，N = 1（431 要求/CPU 秒）の約 0.8 倍である．物理 6 コアで割ると 417〜453 要求/秒で，N = 1 の 1 プロセスの値と同じ水準になる．
   8 プロセスは論理 CPU を 8 個使っていても，ハイパースレッディングで物理コアを分け合うので，仕事の量は物理 6 コア分にとどまる．`control_cpu_busy` は 0.63〜0.68（論理 12 CPU のうち約 8 個）で，softirq は 0.025〜0.027 と小さく，NIC・カーネルのネットワーク処理は律速の候補にならない．
2. **N = 8 でも専門家は飽和していない**．1 ノードあたりの要求は fs で平均 83〜91 要求/秒，最大のノードで 85〜92 要求/秒，`expert_cpu_util_max` は 0.44〜0.51 である．dp12 は最も忙しいノードに 157〜164 要求/秒が集まり（平均 83〜87 の約 1.9 倍），`expert_cpu_util_max` は 0.75〜0.78 である．
   device_probe は人気のあるデバイスに要求を集めるので，全体の要求の数が同じでも，専門家の側の飽和は fs より先に最も忙しいノードで起きる見込みである．最も忙しいノードの要求の数 ÷ `expert_cpu_util_max`（分母と分子の対象が同じノード）は fs 192・dp24 211・dp12 209 要求/秒で，ノードが 1 コアで飽和すると仮定すると専門家 1 台は約 190〜210 要求/秒を扱える（推測．1 コアで飽和するかは未確認）．
3. **parallel を合計 240 にすると，N = 8 の処理量は下がる**（fs 82.35 → 61.17，dp24 100.91 → 76.29，dp12 186.21 → 156.48）．質問者のプロセスの CPU は 1.0 に張り付いたままで，HTTP 要求は fs で 2,636 → 1,958 要求/秒に減り，新しい接続は約 1,200 → 6,300〜6,800，再試行は 0〜8 → 8〜46 に増える．
   同時の要求が多いほど 1 要求あたりの質問者の費用が増える形で，Iteration 5〜7（dp12 の parallel 16 が parallel 30 より速い）と同じ向きである．p240 の e2e p50（fs 3.5〜3.6 秒）と処理量の積は 213〜220 で parallel 240 に近く，閉じた系の Little の法則と整合する．
4. **方式間の処理量の比は N によらずほぼ一定である**（dp24/fs 1.21〜1.25，dp12/fs 2.26〜2.42）．1 問あたりの要求の数の比の逆数（32 ÷ 26 = 1.23，32 ÷ 14 = 2.29）と一致し，質問者が律速の間は「処理量 ∝ 1 ÷ 1 問あたりの要求の数」という Iteration 6・7 の式が N = 8 でも成り立つ．
5. **2,940 問の N = 1 の処理量（fs 13.48）は，同じ日の 300 問の anchor（12.89・12.95）より約 4% 高い**．300 問では始まりと終わりの同時の問の少ない区間の割合が大きいためと読める（推測）．300 問の Iteration 5〜7 の値と 2,940 問の値を直接比べない．

推測（上の事実と矛盾しないが，未確認のもの）
- N を 12（論理 CPU の数）に上げても，事実 1 のとおり物理 6 コアの仕事の量で頭打ちになり，処理量はほぼ伸びない．同じ制御点の上の質問者のプロセスの分割は N = 8 で使い切った．
- `fs_n2_p30_r1` の 11 台の `/healthz` の切断（"Server disconnected without sending a response"）は，per_node の池の古い keep-alive の接続を区間の前の GET が使い，ノードの側が既に閉じていたためと読める（質問者の `_post_with_retry` には再試行があるが，`/healthz` の読み取りには無い）．原因は調べていない．

**想定外の挙動**：上の dp12 の N = 4 の r1 の 1 プロセスの約 6 秒の停止と，`fs_n2_p30_r1` の G5 の欠け．集計の G4 の表示上の誤り（fs の欄に 300 問の anchor の値が混ざる．判定・結論には影響しない）．言語崩れ・発散・OOM は該当なし．

**学び**
- 1 台の制御点の上で質問者のプロセスを増やすと，処理量は物理コアの数まではほぼ比例して伸び，その先はハイパースレッディングの分しか伸びない（N = 8 で約 6 倍）．論理 CPU の使用率（プロセスごとに 1.0）だけを見ると「CPU に余裕がある」と誤読するので，効率 E(N) を 物理コアの数 ÷ N と比べて読む．
- 複数プロセスの処理量は最後のプロセスの終わりで決まるので，1 プロセスの数秒の停止が全体を 15% 下げる．プロセスごとの壁時計の時間（`requester_wall_s_per_proc`）を必ず見て，外れた回の原因をプロセスの単位で調べる．
- device_probe は専門家の側の負荷を最も人気のあるデバイスに集める（dp12 で平均の約 1.9 倍）．専門家の限界を論じるときは平均ではなく最も忙しいノードの要求の数と CPU で見る．
- 2,940 問にすると N = 1 の 3 回の揺れは ±2% 以内になった．処理量の高い条件では問の数を増やす方が，回数を増やすより安く揺れを抑えられる．

**限界**
- 専門家の側の限界はまだ測れていない．N = 8 でも律速は質問者のプロセス（物理 6 コアの制御点）で，`expert_cpu_util_max` は最大 0.78 である．約 190〜210 要求/秒という専門家 1 台の見積もりは，1 コアで飽和するという仮定に基づく推測であり，「専門家 1 台は少なくとも 157〜164 要求/秒を失敗なしで扱った（dp12 の最も忙しいノード）」が実測の下限である．
- N = 8 は物理 6 コアを超えており，`control_cpu_busy` も 0.63〜0.68 と事前登録の 3 番（0.50 以上）に当たる．質問者の律速は「制御点 1 台の限界」と言い換えられ，専門家の限界とは呼ばない．
- parallel を合計 30 に固定したので，N を増やすとプロセスあたりの同時の問の数は 30 → 4 程度に減る．N による伸びには，プロセスあたりの同時の要求が減って 1 要求あたりの費用が下がる効果（事実 3 の逆向き）が混ざっている可能性がある．E(2) が 0.99〜1.03 と 1 を下回らないのはこの効果と矛盾しない（推測）．
- G5 の欠け（`fs_n2_p30_r1`）は律速の分類には効かないが，原因は未調査である．
- 有線 LAN・検索だけ・閉じた系の処理量で，配置は話題と無関係な 30 台 × 5 受信箱の 1 通りである．専門家の CPU はノードのプロセスの CPU 時間で，docker・カーネルのネットワーク処理を含まない．

**次の一手**（backlog B27 [auto-decided]）：同じ制御点の上の質問者の分割は N = 8 で使い切った．専門家 1 台の飽和点は，30 台の全体に負荷を散らすのではなく，**少数の専門家ノードに質問者の全プロセスの負荷を集めて**測る（質問者の律速 約 2,600 要求/秒は，見積もりの専門家 1 台 約 200 要求/秒の 10 倍以上ある）．
`cluster` の形式とデバイスの役割は変えない．質問者を複数のデバイスに置く形（B25 (a)）は，30 台の全体の限界を測るときにだけ要るので，今回は人間の判断を求めない．

## Iteration 7: デバイスを単位に上位を選ぶ二段の方式の再現率と処理量

### 調査・計画（2026-10-15．research-cycle の phase 1）

**レバーの由来**：backlog B23 [auto-decided]（Iteration 6 は採用．前計算の後も処理量は「1 問の時間 = route_s ＋ 要求の数 ÷ R」，R ≈ 420 要求/秒で決まり，K = 75 は probe が 29.1 台に届くので flood_score と同じ程度にしかならない）．config.yml の levers 末尾の `experiment.routing: [device_probe]`（仮称）を，下のとおり **`experiment.routing: device_probe` と新しいキー `routing.probe_d.enronqa`（D）** として確定した（backlog B24）．
データ準備・ラベル・シャード・公開情報は作り直さない．既存の routing の値の挙動は変えない．

**コードと既存の結果から確かめたこと**（事実）
- 配置は 30 台 × 5 受信箱で，T4 から Iteration 6 まで同じ（`results/20261014_t4_flood_score_p1_r1/placement.json` と `results/20261015_iter6_cp75_pn_p30_r1/placement.json` はバイト単位で同じ）．
- 受信箱を単位に上位 K 個を選ぶ centroid_probe の届くデバイスの数（`results/20261014_iter4_probe_reach/`．test 2,940 問の平均）は K = 4 で 3.8，15 で 12.1，30 で 19.9，50 で 26.0，75 で 29.1 台であり，K を半分にしても届く台数はほとんど減らない．test の hit@2 は K = 30 で 0.6905，K = 75 で 0.7612，flood_score で 0.8041（Iteration 1 の dev は K = 30 で 0.6906，K = 75 で 0.7649）．
- Iteration 6 の per_node・前計算の下の parallel 30 の処理量は，K = 75 が 13.099〜13.444 問/秒（e2e p95 3.436〜3.558 秒），K = 30 が 18.709〜19.698 問/秒（2.311〜2.741 秒）である．R は K = 75 で 415〜426，K = 30 で 421〜444 要求/秒．
- 質問者の 2 段目（`Requester._route_by_candidate_probe`・`_probe`）は「候補のデータ源の名前」を受け取り，そのシャードを持つノードにだけ，候補のシャードの `shard_ids` で probe を送る．したがってデバイスを単位に選ぶ方式は，候補を「上位 D 台に載る全ての受信箱」にすれば同じ経路で流せる．

**調査で分かったこと**（tavily-search・tavily-extract．事実と推測を分けて書く）
- selective search の負荷の研究では，資源選択はシャード（本研究の受信箱）を単位に行い，シャードを機械へ割り当てる方針（Random と，学習の問の記録から負荷を均す Log-based）を別に扱う．機械の数が増えると Random の割り当てでは負荷が偏り，Log-based の割り当てで処理量が上がったと報告している
  （Y. Kim, J. Callan, J. S. Culpepper, A. Moffat, "Load-balancing in distributed selective search", SIGIR 2016, pp. 905–908．https://www.cs.cmu.edu/~callan/Papers/sigir16-yubink.pdf ）．同じ著者らの IRJ 2017（https://people.eng.unimelb.edu.au/ammoffat/abstracts/kccm17irj.pdf ）も，資源選択の後に「選ばれたシャードを持つ機械へ」問を送る構成を測っている．
  これらは「シャードを選び，その結果として届く機械が決まる」形で，**機械を単位に上位を選ぶ資源選択は，今回の検索では見つからなかった**（無いとは言えない）．本研究のように 1 台の質問者が要求の数で律速され，ノードの計算が無視できる（Iteration 4 の事実 1）条件では，届く機械の数を直接選ぶ方が式の上で効く（推測）．
- 分散のベクトル検索でも，パーティションの中心で問の行き先を選ぶ階層の設計が普通で，問ごとに触るノードの数が処理量を決める．SPire は，DSPANN が 1 問あたり全パーティションの 20〜80% を読むために処理量が伸びないこと，全ノードに問う Milvus+ は処理量が低いことを報告し，近い中心のパーティションを同じノードに集める配置は偏り（hot spot）で処理量を下げると述べている
  （"Scalable Distributed Vector Search via Accuracy Preserving Index Construction", arXiv:2512.17264, 2025．https://arxiv.org/abs/2512.17264 ．著者は今回の取得では確かめていない）．本研究の配置は受信箱の話題と無関係に散らばっているので，デバイスを単位に選んでも特定の台に問が集まりにくい一方，1 台に正解に近い受信箱が集まる効果も期待できない（推測）．
- 受信箱の得点のデバイスごとのまとめ方について：sample-based の資源選択（ReDDE・Rank-S など）は，標本の文書の得点を「票」として親のシャードに足し合わせる（Rank-S は順位で指数的に減らした得点の和．Kim ほか IRJ 2017 の §2 の説明）．和は「関連の文書を多く持つシャード」を上げる規則であり，CORI と ReDDE は大きさの正規化の向きが違うと整理されている
  （A. Kulkarni, "Efficient and Effective Large-scale Search", CMU 博士論文, 2013．https://www.lti.cs.cmu.edu/people/alumni/alumni-thesis/kulkarni_anagha-thesis.pdf ）．本研究の問は正解の受信箱が 1 個で，デバイスの 5 受信箱は話題と無関係に置かれているので，和は「正解を持つか」ではなく「似た受信箱が多いか」を測ってしまう（推測）．このため主のまとめ方は最大値とし，和はオフラインの参考に留める（下の事前登録）．

**問い**：(1) 受信箱の得点をデバイスごとに最大値でまとめた上位 D 台に probe を送ると，centroid_probe（K = 75・30）と同じ hit@2 を，より少ないデバイス（＝要求）で得られるか．(2) 得られるなら，実機の parallel 30 の処理量は要求の数の比のとおりに上がるか．

**B23 の要レビューへの対応**
- (a) 複数の質問者のプロセス・デバイスの構成は，この比較の後の候補のまま残す（どの方式の処理量も質問者 1 プロセスの能力の比較である点は限界に書く）．
- (b) 処理量の高い条件の揺れ（約 1 秒の一斉の待ち）への対策として，比べる centroid_probe（同じ K）を**同じ時間帯に device_probe と交互に 3 回ずつ流し**，Iteration 6 の値ではなく同じ時間帯の値と比べる．問の数は，オフラインの選択と実機の選択を照合するため 300 問のままとする（device_probe の想定の処理量 15〜23 問/秒では 1 回 13〜20 秒で，1 秒の待ちは 5〜8% に当たる．判定は 3 回の範囲が重ならないことを要るので，1 回の待ちで差を作り出すことはない）．
- (c) `experiment.http_pool` の既定値は `shared` のまま．全実行の仕様に `http_pool=per_node` を明示する．

**仮説**
- **H-D1（再現率．オフライン）**：最大値でまとめた device_probe は，同じ hit@2 を centroid_probe より少ないデバイスの数で得る．dev で K の hit@2 以上になる最小の D（D_K）が，K の届くデバイスの数より 1 割以上少ない要求の数になり，test の hit@2 が K の hit@2 − 0.01 以上である．
  根拠：最大値でまとめたデバイスの順位は「そのデバイスの受信箱が受信箱の順位に最初に現れる位置」の順なので，上位 D 台は，届くデバイスが D 台以下の上位 K 個を全て含む（包含．コードの確認項目にした）．さらに各台の残りの受信箱も probe されるので，同じ台数で再現率は centroid_probe 以上になる見込みである（推測）．
- **H-D2（処理量）**：parallel 30 で，device_probe（D_K）の処理量は同じ時間帯の centroid_probe（K）より高い．仕組み：1 問あたりの要求の数が（K の届くデバイス ＋ 2）から（D_K ＋ 2）に減る．
- **H-D3（待ち時間）**：parallel 30 で，device_probe（D_K）の e2e p95 は同じ時間帯の centroid_probe（K）より小さい．

**単一レバー**：`config.yaml` の `experiment.routing` を，Iteration 6 の `centroid_probe` から **`device_probe`** へ変える．D は新しいキー `routing.probe_d.enronqa`（既定は全 30 台の仮置き．評価の後に事前登録の規則の値を連続実行が書き換える）．1 段目（前計算した multi_centroid の採点）・2 段目（`/v1/probe`）・本照会は centroid_probe と同じで，**候補の単位（上位 K 個の受信箱 → 上位 D 台のデバイスの全ての受信箱）だけ**が違う．
- **まとめ方（事前登録）：最大値**（上の調査と包含の性質）．和はオフラインの評価に参考として並べ，判定に使わない．同点はデバイスが受信箱の並びに最初に現れた順の先を採る（`top_m` と同じ考え方）．
- **実装**（済み．下の commit）
  - `src/atrium/routing/advert.py`：`top_devices`（データ源の得点をデバイスごとに最大値でまとめ，上位 d 台に載るデータ源を返す）と `DeviceProbeRouter`（`candidates(query, sources, device_of_source)`・`select_among`．`select` はデバイスの対応を持たないので `ValueError`）．
  - `src/atrium/routing/__init__.py`：`make_router` に `device_probe` を登録（`routing.top_m` と `routing.probe_d` が要る）．`src/atrium/config.py`：`RoutingName` に `device_probe`，`RoutingConfig.probe_d` を追加．`config.yaml`：`routing.probe_d.enronqa: 30`（仮置き）．
  - `src/atrium/requester.py`：起動時にデータ源 → ノードの URL の表（1 データ源 1 シャードのものだけ）を作り，`DeviceProbeRouter` のときは `_route_by_candidate_probe` で候補を求める（複数のシャードのデータ源があればその問を失敗として記録する）．centroid_probe・flood_score などの経路は変えていない．
  - `src/atrium/device_probe_eval.py`・`atrium device-probe-eval`・`scripts/remote/device_probe_eval.sh`：下の事前登録の手順をコードに固定したオフラインの評価．
  - `tests/test_device_probe.py`（15 件．最大値と和の違い，同点の規則，包含の性質，オフラインの選択と実機のルーターの一致，D の選択と見込みの規則）と `tests/test_requester.py`（2 件．候補のデバイスにだけ候補のシャードで probe を送ること，複数台に分かれたデータ源で問が失敗すること）．pytest 263 件・`ruff check src tests`・`ruff format --check src tests`・`mypy src` は通過．
  - 連続実行：`results/20261015_iter7_load_summary/iter7_chain.sh`（`iter5_chain.sh` に `routing.probe_d.enronqa` を足したもの）と，仕様の雛形 `iter7_specs.template.txt`．
  - 文書：`docs/d0001_architecture.md`（方式の表），`docs/d0002_configuration.md`（`routing` の値と `probe_d.enronqa`），`docs/d0003_experiment_workflow.md`（コマンド），`docs/d0004_metrics.md`（出力の項目）．

**固定する構成**（Iteration 6 の per_node と同じ）：`dataset: enronqa`，`answer_mode: retrieval_only`，`question_limit: 2`（300 問），m = 2，`merge: score`，`query_embedding.enronqa: cached`，`seed` は既存の値，**`http_pool: per_node`（全実行で明示）**，前計算した 1 段目（`d510a21` 以降の実装），1 段目の採点はイベントループの上で同期，
公開情報はシャードにある既存のヘッダー込みの multi_centroid（C = 32），配置は T4 以来の 30 台 × 5 受信箱，各回の前に `mise run deploy`，失敗した問は流し直さない，連続実行の間は制御点で他のコンテナを動かさず commit もしない．専門家 30 台・質問者（制御点）の構成は T4 と同じ（運用ルール 8 のフルスペックの実機実験）．

### 事前登録（2026-10-15．実装の後，実行の前に commit・push する．結果を見て変えない）

**手順 1：オフラインの評価**（イメージを publish した後，実機の実行の前に 1 回．`bash scripts/tasks/remote.sh device_probe_eval 20261015_iter7_device_probe_eval 20261014_t4_flood_score_p1_r1 20261014_iter1_cascade_eval` → rsync で取得）
- D の候補：2, 4, …, 28, 30（偶数と全台）．まとめ方は最大値（主）と和（参考）．
- **D の選択（dev だけ）**：比べる K ∈ {75, 30} ごとに，最大値の device_probe の dev の hit@2 が，同じ採点の centroid_probe（K）の dev の hit@2 以上になる最小の D を D_K とする（無ければ「見込みなし」）．
- **見込みあり**：D_K ＋ 2 ≤ 0.9 ×（centroid_probe（K）の dev の届くデバイスの数の平均 ＋ 2）．1 問あたりの要求の数が 1 割以上減り，Iteration 6 の式で処理量が約 1.11 倍以上になる見込みの D だけを実機で測る（test の届くデバイスの数で見積もると，K = 75 は約 29.1 台なので D_75 ≤ 25.99，K = 30 は約 19.9 台なので D_30 ≤ 17.7，偶数の候補では 24 以下・16 以下．判定には dev の値を使う）．
- **H-D1（test での確認）**：見込みありの D_K について，test の hit@2 が centroid_probe（K）の test の hit@2 − 0.01 以上．
- **正しさの確認**（満たさなければ判定にも実機にも進まず，原因を調べて記録する）：`checks.passed`（centroid_probe の dev・test の hit@2 が Iteration 1 と 5e-4 以内で一致，flood_score の test が一致，D = 30 が flood_score と一致，包含の違反が全ての D と K で 0 問）．
- 見込みありが 1 つも無ければ，実機の実行は 0 回とし，結論は「棄却（オフラインで見込みなし）」とする．

**手順 2：実機の連続実行**（`iter7_specs.template.txt` を手順 1 の結果で展開した `iter7_specs.txt` を `iter7_chain.sh` で流す．run_id の接頭辞は実行日の `<YYYYMMDD>_iter7_`）
1. docker の権限の確認：`docker info > /dev/null 2>&1 && echo ok`．ok でなければ 1 回も流さずに止め，backlog に `[needs-human]` を記録する．
2. 環境の揺れの確認（前）：flood_score × per_node の parallel 30 を 1 回．
3. 見込みありの K ごとに（K = 75 を先）：parallel 30 を centroid_probe（K）と device_probe（D_K）で交互に 3 回ずつ（cp r1 → dp r1 → cp r2 → dp r2 → cp r3 → dp r3），続けて device_probe（D_K）の parallel 1・16 を 3 回ずつ（曲線の記録）．D_75 = D_30 なら dp の系列は 1 回だけ流し，cp は両方の K で流す．
4. 環境の揺れの確認（後）：2 と同じ．
- 最大 26 実行（1 回 1〜3 分，全体で約 1.5 時間の見込み）．deploy の失敗の扱い・失敗率の打ち切り（routing・K・D ごと）は Iteration 4〜6 と同じ（`iter7_chain.sh` の実装のとおり）．

**指標**（Iteration 6 と同じ定義）：処理量，e2e_s の p50・p95，probe_s・retrieve_s・route_s の p50・p95，`probe_node_s_max`，失敗率とエラーの種類，`requester_cpu_util`，再試行の数，新しい接続の数，1 秒あたりの HTTP 要求の数，**1 問あたりの probe を受けたデバイスの数（`probe_recipients`）と probe したシャードの数**，300 問の hit@2，parallel 30 の R（記録）．

**正しさの確認（実機）**（満たさなければ判定に進まず，原因を調べて記録する）
- device_probe の全実行で，失敗の無い問の `selected_sources` が `device-probe-eval` の `live_selected_sources`（同じ D）と **100%** 一致し，全問で `probe_recipients` = D，`probe_shards` = 5D．
- centroid_probe の全実行で，失敗の無い問の `selected_sources` が `results/20261014_iter4_probe_reach` の選択（同じ K）と 100% 一致する．
- `run_meta.json` の `http_pool` が全実行で `per_node`，routing・K・D が仕様と一致する．

**環境の揺れの規則**（記録のため．比べる相手は同じ時間帯の centroid_probe なので，判定の基準は変えない）：前後 2 回の flood_score × per_node の p30 の処理量が [11.127, 14.247] 問/秒（Iteration 5・6 の 5 回の [最小 × 0.9, 最大 × 1.1]），e2e p95 が [3.053, 4.067] 秒に入るかを記録する．外れたら「環境が変わった」と記録し，同じ時間帯の centroid_probe の値を Iteration 6 の値と並べる．

**判定の規則**（比べる K ごと．比べる 2 条件の 3 回の範囲が重ならないときだけ「差がある」）
- **H-D1**：手順 1 の test の確認が成り立つ．
- **H-D2**：parallel 30 の device_probe（D_K）の 3 回の処理量の範囲が，同じ時間帯の centroid_probe（K）の 3 回の範囲より上にあり，重ならない．
- **H-D3**：parallel 30 の device_probe（D_K）の 3 回の e2e p95 の範囲が，同じ時間帯の centroid_probe（K）の範囲より下にあり，重ならない．
- **K ごとの結論**：
  - **採用**（device_probe（D_K）は，同じ再現率で centroid_probe（K）より負荷の軽い方式として以後の候補になる）：H-D1・H-D2・H-D3 が全て成り立ち，かつ parallel 30 の処理量の 3 回の中央値の比（dp ÷ cp）が 1.10 以上．1.10 は見込みの規則（要求の数が 0.9 倍以下）から予想される最小の倍率 1.11 に合わせ，Iteration 6 の同じ条件の 3 回の幅（K = 75 で中央値の −2.3%〜+0.2%，K = 30 で −4.9%〜+0.1%）の約 2 倍とした．
  - **部分的に支持**：H-D1 が成り立ち，H-D2 か H-D3 の少なくとも一方が成り立つが，採用の条件を満たさない．
  - **棄却**：H-D1 が成り立たない，H-D2 と H-D3 がどちらも成り立たない，またはその K で見込みありの D が無い．
- **このイテレーションの結論**：主は K = 75（Iteration 1 の規則で選んだ K）の結論．K = 75 で見込みありの D が無ければ K = 30 の結論を主とする．どちらも見込みなしなら「棄却（オフラインで見込みなし）」．もう一方の K の結論は記録する．
- 記録（判定に使わない）：parallel 1・16 の device_probe の曲線，和でまとめた hit@2 の曲線，Iteration 6 の式による処理量の予測（1 ÷（route_s ＋（D ＋ 2）÷ R），R は同じ時間帯の centroid_probe の R）と実測の比，300 問の hit@2．

**ノイズの見積もり**：オフラインの hit@2 は決定的（同じ埋め込み・同じ k-means の種）で，揺れは問の標本の揺れだけである（test 2,940 問の hit@2 の 95% 区間の幅は約 ±0.015．Iteration 1）．H-D1 の許容 0.01 はこの区間より狭く，「劣らない」を緩く判定しない側に置いた．
実機の処理量の 3 回の幅は Iteration 6 で中央値の ±5% 以内（parallel 30 の K = 75・30）であり，採用の 1.10 倍と範囲が重ならない規則で区別できる．

**期待効果**（推測．判定に使わない）：D_75 は 20〜26，D_30 は 14〜20 のどこかで，どちらの K も見込みあり（D_75 ≤ 24，D_30 ≤ 16）にぎりぎり入るかどうかである．見込みありなら，parallel 30 の処理量は K = 75 の比較で約 13.4 → 15〜17 問/秒，K = 30 の比較で約 19.7 → 22〜25 問/秒（R ≈ 420 の式）．`requester_cpu_util` は 1.0 に張り付いたままの見込みで，処理量の差は要求の数の比でほぼ決まる．
和でまとめた hit@2 は最大値より低い見込み．

**限界**：有線 LAN・300 問・検索だけ・単一の質問者（1 プロセス・1 コア）であり，比べるのは質問者が扱える要求の数で，専門家の側の限界は測らない．配置は話題と無関係な 30 台 × 5 受信箱の 1 通りで，1 台の受信箱の数や話題の偏った配置では結果が変わりうる．
device_probe は 1 データ源 1 シャード（EnronQA）でしか使えない．D は dev で選び，test は H-D1 の確認にだけ使う．

**次の候補**：採用か部分的に支持なら，複数の質問者のプロセス・デバイスの構成（専門家の側の限界の測定．B23 (a)）．棄却なら，デバイスの数を減らしても再現率を保てない理由（正解の受信箱の 1 段目の順位の分布）を記録し，同じく複数の質問者の構成へ進む．

### 実行結果（2026-10-15．rc-executor．解釈・判定は phase 3）

実装は `66f43f1` のまま（コード変更なし．実験中の commit なし）．docker 権限は ok．事前登録どおり手順 1 → 手順 2 の 26 実行を完了した（失敗率は全て 0．deploy・start の再試行なし）．
連続実行の最初の起動は，仕様ファイルを相対パスで渡したため 1 実行も流さずに終了した（ログは `iter7_chain.log`（リポジトリ直下）に残る）．絶対パスで起動し直し，以降の 26 実行は 08:02〜09:48 に流れた．

**手順 1（`results/20261015_iter7_device_probe_eval/`）**：`checks.passed` = true（差の最大 0.0，包含の違反 0 問）．選択の規則の出力：

| K | dev の目標 hit@2 | dev の届くデバイス | D_K | 要求の数の比 | 見込みあり | test の cp hit@2 | test の dp hit@2 | 劣らない（−0.01） |
|---|---|---|---|---|---|---|---|---|
| 75 | 0.7649 | 29.095 | 24 | 0.836 | True | 0.7612 | 0.7837 | True |
| 30 | 0.6906 | 19.826 | 12 | 0.641 | True | 0.6905 | 0.6830 | True |

**手順 2**：結果は `results/20261015_iter7_*`，集計は `results/20261015_iter7_load_summary/iter7_summary.py` → `iter7_summary.out`，仕様は `iter7_specs.txt`（K = 75（D = 24）→ K = 30（D = 12）の順．最大 26 実行のとおり）．

parallel 30 の 3 回（最小〜最大．中央値）：

| 条件 | 処理量（問/秒） | e2e p95（秒） | 1 問あたりの要求 | probe を受けたデバイス | 300 問の hit@2 |
|---|---|---|---|---|---|
| cp75 | 12.733〜13.513（12.819） | 3.476〜3.819（3.496） | 31.1 | 29.06 | 0.8700 |
| dp24 | 14.892〜16.067（15.638） | 2.936〜3.221（3.154） | 26.0 | 24 | 0.9200 |
| cp30 | 19.128〜19.579（19.533） | 2.280〜2.417（2.364） | 21.9 | 19.87 | 0.7800 |
| dp12 | 29.434〜31.270（30.752） | 1.451〜1.733（1.478） | 14.0 | 12 | 0.7900 |

中央値の比（dp ÷ cp）：K = 75 で 1.220，K = 30 で 1.574．dp の parallel 1・16（3 回）：dp24 は 19.747〜19.917・15.594〜17.622 問/秒，dp12 は 31.927〜32.420・33.961〜34.539 問/秒（e2e p95：dp24 p1 0.052 秒，p16 1.267〜1.803 秒，dp12 p1 0.033 秒，p16 0.620〜0.663 秒）．
`requester_cpu_util`：p30 は dp24 の 0.965・1.001・1.000，dp12 の 1.002・0.999・1.002，cp は全て 1.001．dp の p1 は 0.80〜0.88．

**正しさの確認（実機）**：不一致・欠け 0 件．device_probe の全 18 実行で `selected_sources` が `live_selected_sources`（同じ D）と 100% 一致（300 問），全問で `probe_recipients` = D・`probe_shards` = 5D．centroid_probe の 6 実行で `iter4_cp{K}_p1_r1` の選択と 100% 一致．全 26 実行で `http_pool` = per_node，routing・K・D が仕様と一致．
**環境の揺れ**：前 12.860 問/秒・e2e p95 3.652 秒，後 12.278 問/秒・3.733 秒．どちらも規則の範囲（[11.127, 14.247]・[3.053, 4.067]）の内．

**事前登録の規則の機械的な出力**（解釈は phase 3）：
- K = 75（D = 24）：H-D1 True，H-D2 True（範囲が重ならず dp が上），H-D3 True（dp が下），比 1.220 ≥ 1.10 → 採用．
- K = 30（D = 12）：H-D1 True，H-D2 True，H-D3 True，比 1.574 ≥ 1.10 → 採用．
- このイテレーションの結論（主は K = 75）：採用．
- 記録：R（cp の 3 回の中央値）は K = 75 で 406.1，K = 30 で 440.3 要求/秒．Iteration 6 の式での予測に対する dp の実測の比は，K = 75 で 0.977・1.054・1.026，K = 30 で 1.042・0.982・1.025．和でまとめた hit@2 は手順 1 の曲線（D = 24 で dev 0.7754，D = 12 で 0.6530）．

**未達・注意**：事前登録の基準で未達なし．300 問の hit@2 は dp24 0.9200（cp75 0.8700．flood_score の anchor は 0.9200），dp12 0.7900（cp30 0.7800）で，オフラインの test（0.7837・0.6830）より高い（問の集合が違う）．`dp24_pn_p16_r2` の処理量（15.594）と e2e p95（1.803 秒）は他の 2 回（17.6・1.27〜1.30 秒）と離れている（原因は未調査）．

### Iteration 7 実行済み（2026-10-15．research-cycle の phase 3．判定：採用）

**変更**：`experiment.routing` を `centroid_probe` から `device_probe`（受信箱の得点をデバイスごとに最大値でまとめ，上位 D 台の全ての受信箱に probe する二段の方式．D は `routing.probe_d.enronqa`）へ変えた（`66f43f1`．26 実行は全て同じ HEAD．`run_meta.json` の `git_head` の `-dirty` は journal の未 commit の変更によるもので，Iteration 6 と同じ）．
D は事前登録の規則で dev から D_75 = 24，D_30 = 12 と決まり，どちらも見込みあり（要求の数の比 0.836・0.641）だった．事前登録の規則・基準は結果を見て変えていない．

**正しさの確認と環境の揺れ**：オフラインの `checks.passed` = true（centroid_probe・flood_score の hit@2 の差 0.0，D = 30 が flood_score と一致，包含の違反は全ての D・K で 0 問）．実機では device_probe の 18 実行の `selected_sources` がオフラインの `live_selected_sources` と 100% 一致し，全問で `probe_recipients` = D・`probe_shards` = 5D，
centroid_probe の 6 実行は Iteration 4 の選択と 100% 一致した．`http_pool` は全 26 実行で `per_node`．前後の flood_score × per_node の p30（12.860 問/秒・p95 3.652 秒，12.278 問/秒・3.733 秒）は規則の範囲の内．失敗率は全実行で 0．

**結果と判定**（parallel 30．3 回の範囲．規則は「範囲が重ならないときだけ差」）

| K（D_K） | H-D1（test hit@2．dp 対 cp） | H-D2（処理量．dp 対 cp） | H-D3（e2e p95．dp 対 cp） | 中央値の比 | 結論 |
|---|---|---|---|---|---|
| 75（24．主） | 成立（0.7837 対 0.7612） | 成立（14.89〜16.07 対 12.73〜13.51） | 成立（2.94〜3.22 秒 対 3.48〜3.82 秒） | 1.220 | 採用 |
| 30（12．記録） | 成立（0.6830 対 0.6905．許容 −0.01 の内） | 成立（29.43〜31.27 対 19.13〜19.58） | 成立（1.45〜1.73 秒 対 2.28〜2.42 秒） | 1.574 | 採用 |

- **このイテレーションの結論：採用**．device_probe（D_K）は，同じ再現率で centroid_probe（K）より負荷の軽い方式として以後の候補になる．
- **ノイズか信号か**：同じ時間帯の cp75 の 3 回（12.73〜13.51）は Iteration 6 の cp75（13.10〜13.44）と重なり，cp30（19.13〜19.58）も Iteration 6（18.71〜19.70）と重なる．比べる相手の水準は日をまたいで再現している．
  K = 75 の dp の最小（14.89）と cp の最大（13.51）の比は 1.10 で，最も不利な組み合わせでも 3 回の揺れ（中央値に対して cp75 で −0.7%〜+5.4%，dp24 で −4.8%〜+2.7%）を上回る（信号．ただし採用の倍率 1.10 に対して中央値の比 1.22 の余裕は約 2 倍で，K = 30 の 1.57 ほど大きくない）．K = 30 は最も不利な組み合わせでも 1.50 倍で，揺れより 1 桁大きい．
- **期待との一致**：事前の推測（D_75 は 20〜26，D_30 は 14〜20，処理量は K = 75 の比較で 15〜17，K = 30 の比較で 22〜25 問/秒）に対して，D_75 = 24・15.6 問/秒は範囲の内．D_30 = 12 は推測より小さく，そのぶん処理量 30.8 問/秒は推測を上回った．
  処理量は Iteration 6 の式 1 ÷（route_s ＋（D ＋ 2）÷ R）の予測と 0.977〜1.054 で一致した．「和は最大値より低い」の推測は D ≤ 22 では dev・test とも当たり，D ≥ 24 では差が小さく向きが揃わない（D = 24 の和 対 最大値は，dev で 0.7754 対 0.7734，test で 0.7755 対 0.7837）．

**分析**

事実（記録から計算したもの）
1. **同じデバイスの数で比べると，device_probe の再現率は centroid_probe より高い**．test の曲線で，D = 12（12 台）の hit@2 0.6830 は，届くデバイスが同じ約 12 台の centroid_probe（K = 15．12.05 台）の 0.6218 より 0.061 高い．D = 20（20 台）の 0.7605 は，29.1 台に届く K = 75 の 0.7612 とほぼ同じである．
   受信箱を単位に選ぶと，選んだ受信箱の載る台にある他の受信箱を probe しないが，1 問あたりの要求の数（質問者の費用）はデバイスの数で決まるので，同じ要求の数のまま probe する受信箱を 5 倍まで増やせる．これが D_K が K の届くデバイスの数より小さくなる仕組みである（包含の性質は全 D・K で違反 0）．
2. **処理量は要求の数の比のとおりに上がった**．parallel 30 の R（1 秒あたりの要求の数）は dp24 で 387〜418，dp12 で 412〜438 で，cp（396〜428）と同じ範囲にある．`requester_cpu_util` は dp の p30 で 0.965〜1.002 と 1 コアに張り付いたままで，質問者 1 プロセスが律速の構図は変わらない．
   dp12 の処理量は parallel 16（33.96〜34.54 問/秒．R 475〜484）の方が parallel 30（29.43〜31.27．R 412〜438）より高い．同時の要求が増えると 1 要求あたりの費用が増える形（Iteration 5・6 と同じ）である．
3. **300 問の hit@2 では dp24（0.92）が flood_score（0.92）と同じで，cp75（0.87）より高い**．ただし 300 問は test のオフラインと別の集合で，test 2,940 問では dp24 0.7837，flood_score 0.8041 と差が残る．test の曲線で flood_score と同じ hit@2 になるのは D = 30（全台）だけである．
4. **`dp24_pn_p16_r2` の低さ（15.59 問/秒・e2e p95 1.80 秒）は，Iteration 6 の事実 5 と同じ形の一斉の待ちと読める**．経過時間は 19.2 秒（r1 17.1 秒，r3 17.0 秒）で，e2e が 1.5 秒を超えた問は 39 問（r1 1 問，r3 5 問），最大 2.95 秒，`requester_cpu_util` は 0.944 と低い．判定に使わない parallel 16 の記録であり，結論に影響しない．

推測（上の事実と矛盾しないが，未確認のもの）
- D_75 = 24 は dev の規則で選んだ値で，test では D = 22（0.7735）でも K = 75（0.7612）を上回る．dev と test の差（約 0.01）が D の刻み 2 台の hit@2 の差と同じ大きさなので，D の最小値は 1〜2 台の幅でしか決まらない．
- test の hit@2 の dp24 と cp75 の差（+0.0225）は，独立 2 標本の 95% 区間の半幅（約 0.015）より大きいが，対応ありの検定（McNemar）は行っていない（device-probe-eval は問ごとの hit を出力しない）．「劣らない」の判定には十分で，「高い」とは主張しない．

**想定外の挙動**：上の事実 4 の一斉の待ち（言語崩れ・発散・OOM は該当なし）．連続実行の最初の起動が，仕様ファイルを相対パスで渡したため 1 実行も流さずに終わった（リポジトリ直下の未追跡の `iter7_chain.log`．中身は `ALL DONE` の 1 行で，commit に含めない）．

**学び**
- 1 問あたりの要求の数が費用を決める構成では，二段の方式の 2 段目は「何を probe するか（受信箱）」ではなく「誰に要求を送るか（デバイス）」を単位に選ぶ．要求を送るデバイスの受信箱は全て probe しても費用は増えないので，同じ要求の数で再現率が上がる．
  受信箱を単位にした selective search の資源選択の考え方を，要求の数が律速の構成へそのまま持ち込むと損をする．
- 受信箱の得点のまとめ方は，選ぶ台が少ないとき（D ≤ 22）に最大値の方が和より高く，ほぼ全台を選ぶときは差が小さい．正解が 1 個の問では最大値（そのデバイスの最良の受信箱の順位）を使う．
- 連続実行のスクリプトには仕様ファイルを絶対パスで渡す（相対パスでは 1 実行も流れずに `ALL DONE` で終わり，失敗に見えない）．

**限界**
- 質問者は 1 プロセス・1 コアのままで，比べたのは「質問者が扱える要求の数」である．専門家の側の限界は測っていない．有線 LAN・300 問・検索だけ．
- 配置は話題と無関係な 30 台 × 5 受信箱の 1 通りである．1 台の受信箱の数が違う配置や，話題の偏った配置では，D と再現率の関係が変わりうる．device_probe は 1 データ源 1 シャードの EnronQA でしか使えない．
- device_probe の hit@2 は flood_score（test 0.8041）より低い．D = 24 で −0.020，D = 12 で −0.121 である．要求の数と再現率の兼ね合いの曲線（`results/20261015_iter7_device_probe_eval/analysis_report.md` の dev・test の表）を主張し，flood_score と同じ再現率とは言わない．

**次の一手**（backlog B25 [auto-decided]）：事前登録の「次の候補」どおり，Iteration 8 は**複数の質問者のプロセスの構成**とし，専門家の側の限界を測る．方式は flood_score・device_probe（D = 24・12）を使う．
制御点 wafl-ctrl5 は 12 コアで，今の質問者は 1 コアしか使っていないので，同じ制御点の上で質問者のプロセスの数を増やす（追加だけの新しい設定キー．既定は今の 1 プロセス）．`cluster.requester` を複数のデバイスにする形は設定の形式とデバイスの役割を変えるので，人間の判断に残す．

## Iteration 6: 1 段目の採点の重心の前計算による二段の方式の処理量の測り直し

### 調査・計画（2026-10-15．research-cycle の phase 1）

**レバーの由来**：backlog B21 [auto-decided]（Iteration 5 は採用．per_node の下で multi_centroid・centroid_probe の処理量は 1 段目の採点 route_s 約 0.111 秒で決まっている）．config.yml の levers 末尾の `requester.advert_scoring: [precomputed]`（仮称）を，下の B22 のとおり**設定キーではなくコードの置き換え**として確定した．
データ準備・ラベル・シャード・公開情報は作り直さない．

**コードと既存の結果から確かめたこと**（事実）
- `MultiCentroidRouter.score`（`src/atrium/routing/advert.py`）は，問ごと・データ源ごとに `np.asarray(advert.centroids, np.float32)` で Python のリスト（`Advert.centroids: list[list[float]]`．pydantic のモデル）から行列を作っていた．質問者は 1 問で 150 受信箱を採点するので，1 問あたり 150 回の変換になる．
  `CentroidProbeRouter` の 1 段目（`candidates`）は内部の `MultiCentroidRouter(K)` を使うので，同じ費用を持つ．`SourceProfile` は質問者の起動時に `build_source_profiles` で 1 回だけ作られ，以後は変わらない．
- 質問者の `_route`・`_route_by_candidate_probe`（`src/atrium/requester.py`）は採点をイベントループの上で同期に行い，その時間を `timings.route_s` に記録する．Iteration 5 の per_node の p30 で route_s の p50 は multi_centroid 0.1113〜0.1119 秒，K = 75 は 0.113 秒で，parallel 1〜30 を通して変わらない．
- Iteration 5 の per_node の基準値（3 回の範囲．`results/20261015_iter5_load_summary/iter5_summary.out`）：multi_centroid の p30 は処理量 8.519〜8.566 問/秒，e2e p95 4.865〜5.234 秒．K = 75 の p30 は処理量 5.34〜5.39 問/秒，e2e p95 8.49〜8.52 秒．flood_score の p30 は処理量 12.534〜12.785 問/秒，e2e p95 3.392〜3.626 秒．
  per_node の multi_centroid は p30 しか測っておらず，K = 30 は per_node で測っていない．
- 実装の後の操作端末での測定（150 個の乱数の公開情報，C = 32，768 次元．実データ・制御点ではない）：1 段目の 1 問あたりの時間は，リストから変換する形で 0.105 秒，前計算した行列では m = 2・K = 75 とも 0.0010 秒だった．150 個の `SourceProfile` を作る時間（前計算込み）は 0.29 秒で，起動時に 1 回だけかかる．

**調査で分かったこと**（tavily-search・tavily-extract．事実と推測を分けて書く）
- 分散の selective search では，資源選択（どのシャードに問い合わせるかの採点）の計算の費用が処理量に効く．Kim, Callan, Culpepper, Moffat は，Rank-S（標本の索引を引く資源選択）が Taily（統計だけを見る資源選択）より正確だが，資源選択の計算の費用のために待ち時間が長く処理量が低くなりやすく，資源選択を複数の機械に複製して偏りを直す必要があったと報告している
  （Y. Kim, J. Callan, J. S. Culpepper, A. Moffat, "Efficient distributed selective search", Information Retrieval Journal 20, 221–252, 2017．https://link.springer.com/article/10.1007/s10791-016-9290-6 ，本文 https://people.eng.unimelb.edu.au/ammoffat/abstracts/kccm17irj.pdf ）．
  本研究の 1 段目（multi_centroid の採点）は資源選択に当たり，その費用が質問者 1 プロセスで直列になって処理量を決めている点は同じ構図である（対応づけは推測）．
- asyncio のイベントループの上の CPU を使う処理は，その間ループ全体を止める（Python documentation, "Event loop", "Executing code in thread or process pools"．https://docs.python.org/3/library/asyncio-eventloop.html ）．route_s が parallel によらず一定で，処理量が約 1 / route_s で頭打ちになる Iteration 4・5 の観測と合う．
  executor へ移す案もあるが，numpy の行列積は GIL を外すものの，リストからの変換（Python のオブジェクトを 1 要素ずつ読む）は GIL を持ったまま動くので，移しても 1 コアの CPU の取り合いは残る（推測．測っていない）．そこで費用そのものを除く前計算を選ぶ．
- Python のリストから numpy の配列を作るときの 1 要素ごとの費用についての一次の資料は，今回の検索では見つからなかった（検索の結果は一般の解説だけだった）．費用の大きさは上の操作端末の測定（0.105 秒 → 0.001 秒）だけを根拠にする．

**問い**：(1) route_s の 0.111 秒は重心の変換でほぼ全部が説明できるか（前計算で 0.01 秒未満になるか）．(2) 1 段目の費用を除くと，multi_centroid と centroid_probe の処理量は何で決まるか（Iteration 5 の「1 問の時間 = route_s ＋ 要求の数 ÷ R」，R ≈ 400 要求/秒の式がそのまま当てはまるか）．
(3) 1 段目の費用を除いた状態で，K = 30・75 の二段の方式は flood_score（全員に聞く方式）より処理量で上回るか（要求の数は K = 75 で約 31，K = 30 で約 22，flood_score は 32）．

**B21 の要レビューへの対応**
- (a) **1 段目の採点の費用の除去を，デバイスを単位に上位を選ぶ方式より先にする**（B21 の順序のとおり）．デバイスを単位に選ぶ方式も同じ 1 段目の採点を持つので，この費用を残すと比較が「変換の費用」の比較になる．デバイスを単位に選ぶ方式は Iteration 7 の候補として残す．
- (b) **`experiment.http_pool` の既定値は `shared` のまま変えず，全 38 実行の仕様（`iter6_specs.txt`）に `http_pool=per_node` を明示する**．既定値の変更は人間の判断に残す．
- (c) 複数の質問者のプロセス・デバイスの構成は，この比較の後の候補として残す．このイテレーションの結果で `requester_cpu_util` が 1.0 に張り付いたまま処理量が R ≈ 400 要求/秒の式で決まるなら，その時点で次の候補になる．
- (d) d0006 §6.3 の T4 の訂正は Iteration 5 で済んでいる．このイテレーションの結果で，外部レビュー R4 (b)（multi_centroid が 1 問ずつで flood_score より遅い理由）の答えを d0006 §6.3 に足す（phase 3）．

**仮説**
- **H-S1（機構）**：前計算で，multi_centroid・K = 75・K = 30 の全実行の route_s の p50 が 0.010 秒未満になる（Iteration 5 は 0.111〜0.113 秒）．
- **H-S2（multi_centroid の処理量）**：multi_centroid × per_node の parallel 30 の処理量は Iteration 5（8.519〜8.566 問/秒）より上がる．
- **H-S3（K = 75 の処理量）**：K = 75 × per_node の parallel 30 の処理量は Iteration 5（5.34〜5.39 問/秒）より上がる．
- **H-S4（待ち時間）**：multi_centroid と K = 75 の parallel 30 の e2e p95 は Iteration 5（multi_centroid 4.865〜5.234 秒，K = 75 8.49〜8.52 秒）より下がる．
- **H-S5（記録．方式の順序）**：1 段目の費用を除いた parallel 30 で，処理量の順は multi_centroid ＞ K = 30 ＞ K = 75 ≈ flood_score になる（要求の数の順．推測）．K = 30・75 と flood_score（Iteration 5 の per_node の値）の比較を「範囲が重ならない」の規則で記録する．

**単一レバー**：1 段目の採点の重心の持ち方．`MultiCentroidRouter.score` が問ごと・データ源ごとに `Advert.centroids` のリストから行列へ変換していたのを，**`SourceProfile` を作るときに 1 回だけ (C, 次元) の fp32 の行列（`SourceProfile.advert_centroids`）にして，採点はそれを使う**形に変える．他は全て Iteration 5 の per_node の構成に固定する．
- **形（事前登録）：設定キーにせず，コードを置き換える**（理由は backlog B22）．比べる相手は Iteration 5 の per_node の値（`cd42b41` のイメージ）とし，環境の揺れは採点を持たない flood_score × per_node の p30 で前後に確かめる．
- **実装**（済み．下の commit）
  - `src/atrium/routing/__init__.py`：`SourceProfile` に `advert_centroids: F32Array | None = field(init=False, repr=False, compare=False)` を足し，`__post_init__` で `np.asarray(advert.centroids, np.float32)`（advert が無ければ None）を入れる（frozen なので `object.__setattr__`）．`dataclasses.replace`（`with_card_embeddings` が使う）でも作り直される．
  - `src/atrium/routing/advert.py`：`MultiCentroidRouter.score` は `source.advert_centroids` を使う（advert が無いときの `ValueError` は今と同じ）．`CentroidProbeRouter` の 1 段目はこれを通るので自動で速くなる．`CardSimRouter` の `card_embedding` の変換（1 本 768 要素）はこのレバーの外とし，変えない．
  - `tests/test_advert_routing.py`：前計算の行列が fp32 で中心と一致すること，advert の無いデータ源は None であること，`replace` で作り直されること，採点の値がリストから変換したときと一致すること（選択を変えないことの単体の確認）の 4 件を足した．pytest 246 件・`ruff check src tests`・`ruff format --check`・`mypy src` は通過．
  - 連続実行：`results/20261015_iter5_load_summary/iter5_chain.sh` をそのまま使い（`setcfg` は `http_pool`・`routing`・`parallel`・`routing.probe_k.enronqa` を扱える），仕様は `results/20261015_iter6_load_summary/iter6_specs.txt`（38 実行．この commit に含める）．
    集計は `iter5_summary.py` を元に `iter6_summary.py` を rc-executor が作る（指標は同じ．基準値の読み込み先に Iteration 5 の per_node の実行と Iteration 4 の K = 30 の p1 r1 を足す）．

**固定する構成**（Iteration 5 の per_node と同じ）：`dataset: enronqa`，`answer_mode: retrieval_only`，`question_limit: 2`（300 問．T4 と同じ集合），m = 2，`merge: score`，`query_embedding.enronqa: cached`，`seed` は既存の値，**`http_pool: per_node`（全実行で明示）**，`MAX_CONNECTIONS_PER_NODE` = 64，
`keepalive_expiry` 5.0 秒，`RETRIEVE_RETRIES` = 2，`RETRIEVE_TIMEOUT_S` = 120，ノードの uvicorn の設定（既定），1 段目の採点はイベントループの上で同期（executor へ移さない），公開情報はシャードにある既存のヘッダー込みの multi_centroid（C = 32），各回の前に `mise run deploy`，失敗した問は流し直さない，
連続実行の間は制御点で他のコンテナを動かさず commit もしない．専門家 30 台・質問者（制御点）の構成は T4 と同じ（運用ルール 8 のフルスペックの実機実験）．

### 事前登録（2026-10-15．実装の後，実行の前に commit・push する．結果を見て変えない）

**実行の順序と回数**（計 38 実行．1 回 2〜5 分，全体で約 2.5〜3 時間の見込み．run_id の接頭辞は `20261015_iter6_`．仕様は `iter6_specs.txt` の並びのとおり）
1. docker の権限の確認：`docker info > /dev/null 2>&1 && echo ok`．ok でなければ実行を 1 回も始めずに止め，backlog に `[needs-human]` を記録する．
2. **環境の揺れの確認（前）**：flood_score × per_node の parallel 30 を 1 回（`anchor_fs_pn_p30_pre`）．flood_score は 1 段目の採点を持たないので，このレバーで変わらないはずである．
3. **multi_centroid × per_node**：parallel 1・4・16・30 × 3 回（`mc_pn_p<parallel>_r<1|2|3>`．12 実行）．
4. **centroid_probe（K = 75．判定の主）× per_node**：parallel 1・4・16・30 × 3 回（`cp75_pn_p<parallel>_r<n>`．12 実行）．
5. **centroid_probe（K = 30．記録）× per_node**：parallel 1・4・16・30 × 3 回（`cp30_pn_p<parallel>_r<n>`．12 実行）．
6. **環境の揺れの確認（後）**：2 と同じ条件を 1 回（`anchor_fs_pn_p30_post`）．
- deploy の失敗の扱い（5 分おきに 3 回まで再試行，それでも失敗した回は飛ばして後で同じ run_id で流す．失敗率に数えない）と，失敗率の打ち切り（同じ条件の 3 回とも失敗率が 10% を超えたら，その系列のより大きい parallel は飛ばして記録する）は Iteration 4・5 と同じ（`iter5_chain.sh` の実装のとおり）．

**指標**（Iteration 5 と同じ定義）：処理量（成功した問の数 ÷ `run_meta.json` の finished_at − started_at），e2e_s の p50・p95，probe_s・retrieve_s の p50・p95，**route_s の p50・p95**，`probe_node_s_max` の p50・p95，失敗率とエラーの種類，`requester_cpu_util`，再試行の数（`requester.log` の `retrying` の行の数），
新しい接続の数（access log の送信元ポートの数），1 秒あたりに扱った HTTP 要求の数（処理量 × 1 問あたりの要求の数），1 問あたりに probe を受けたデバイスの数（K = 30・75），300 問の hit@2（参考）．
加えて，Iteration 5 の式の当てはまりとして，parallel 30 の各方式で R = 1 問あたりの要求の数 ÷（1 / 処理量 − route_s の p50）を出す（記録．判定に使わない）．

**正しさの確認**（満たさなければ判定に進まず，原因を調べて記録する）
- 全ての実行で，失敗の無い問の `selected_sources` が，同じ方式・同じ K の基準の選択と **100%** 一致する（前計算は同じ fp32 の値を同じ行列積に渡すので，選択はビット単位で同じになるはずである．Iteration 5 の 99% より厳しくする）．
  基準は multi_centroid が T4 の `20261014_t4_multi_centroid_p1_r1`，K = 75 が `20261014_iter4_cp75_p1_r1`，K = 30 が `20261014_iter4_cp30_p1_r1`（multi_centroid と K = 75 は，Iteration 5 の per_node の全実行がこの基準と 100% 一致した系列である．K = 30 は per_node で流していない）．
- `run_meta.json` の `http_pool` が全実行で `per_node`，routing と K が仕様と一致する．
- 単体テストで，採点の値がリストから変換したときと一致する（上の 4 件）．

**環境の揺れの規則**：前後 2 回の flood_score × per_node の p30 の処理量と e2e p95 が，どちらも Iteration 5 の `fs_pn_p30` の 3 回の [最小 × 0.9, 最大 × 1.1]（処理量 11.281〜14.064 問/秒，e2e p95 3.053〜3.989 秒）に入れば，比べる相手は Iteration 5 の per_node の 3 回の値とする．
1 つでも外れたら「環境が変わった」と記録し，下の採用の基準の倍率 1.5 を，1.5 × max(1, Iteration 5 の fs_pn_p30 の処理量の中央値 12.721 ÷ 前後 2 回の処理量の小さい方) に引き上げる（環境が遅くなった分を差の側に有利に数えない）．範囲の規則（重ならないこと）はそのまま使う．

**判定の規則**（比べる 2 条件の回ごとの値の範囲が重ならないときだけ「差がある」．比べる相手は Iteration 5 の per_node の parallel 30 の 3 回）
- **H-S1**：multi_centroid・K = 75・K = 30 の全 36 実行で route_s の p50 が 0.010 秒未満．
- **H-S2**：multi_centroid の p30 の 3 回の処理量の範囲が 8.519〜8.566 より上にあり，重ならない．
- **H-S3**：K = 75 の p30 の 3 回の処理量の範囲が 5.34〜5.39 より上にあり，重ならない．
- **H-S4**：multi_centroid の p30 の e2e p95 の範囲が 4.865〜5.234 秒より下，かつ K = 75 の p30 の e2e p95 の範囲が 8.49〜8.52 秒より下にあり，どちらも重ならない．
- **このイテレーションの結論**：
  - **採用**（1 段目の採点の費用は重心の変換であり，以後の負荷の実験はこの実装で行う）：H-S1〜H-S4 が全て成り立ち，かつ parallel 30 の処理量の 3 回の中央値が，multi_centroid で 8.551 の 1.5 倍以上（12.83 問/秒以上），K = 75 で 5.372 の 1.5 倍以上（8.06 問/秒以上）．
    1.5 倍は Iteration 4・5 と同じ基準である（Iteration 5 の per_node の p30 の 3 回の幅は multi_centroid で中央値の −0.4%〜+0.2%，K = 75 で −0.6%〜+0.3%，flood_score で −1.5%〜+0.5% であり，1.5 倍はこの揺れの 30 倍以上）．
  - **部分的に支持**：H-S1 が成り立ち，H-S2 か H-S3 の少なくとも一方が成り立つが，採用の条件を満たさない．
  - **棄却**：H-S2 と H-S3 がどちらも成り立たない，または H-S1 が成り立たない（重心の変換が route_s の主因ではなかった）．
- **H-S5**（記録）：parallel 30 で，K = 30・K = 75・multi_centroid の各 3 回の処理量と e2e p95 を，Iteration 5 の flood_score × per_node の 3 回（12.534〜12.785 問/秒，3.392〜3.626 秒）と「範囲が重ならない」の規則で比べ，上・下・重なるのどれかを記録する．parallel 1〜30 の曲線を 4 方式で並べた表で残す．
- parallel 1・4・16 の multi_centroid と全 parallel の K = 30 は Iteration 5 の per_node の値が無いので，判定に使わず曲線として記録する（K = 30 は Iteration 4 の shared の値を参考に並べる）．

**ノイズの見積もり**：上の採用の基準の項のとおり，Iteration 5 の per_node の p30 の 3 回の幅は中央値の ±1.5% 以内（e2e p95 は multi_centroid で 4.865〜5.234 秒の ±4% 程度）．parallel 1 の幅は大きい（flood_score の p1 は 13.08〜17.35 問/秒）ので，parallel 1 は判定に使わない．

**期待効果**（推測．判定に使わない）：route_s の p50 は約 0.001〜0.003 秒（制御点の CPU と実データで操作端末と少し違う）．parallel 30 の処理量は，Iteration 5 の式（R ≈ 400 要求/秒）を当てはめると K = 75 は約 31 要求で 12〜13 問/秒（flood_score と同じ程度），K = 30 は約 22 要求で 17〜19 問/秒（flood_score の約 1.4 倍），
multi_centroid は 2 要求で式の上では約 200 問/秒だが，1 問あたりの要求に依らない質問者の費用（結果の書き出し，本照会の応答の JSON の解釈など）と，2 台に集まる本照会のノードの側の時間で，数十問/秒で頭打ちになる見込み．
したがって H-S5 は「multi_centroid ＞ K = 30 ＞ K = 75 ≈ flood_score」になる見込みである．`requester_cpu_util` は全実行で 1.0 に張り付いたままの見込み．

**限界**：有線 LAN・300 問・検索だけ．質問者は 1 プロセスのまま．比べる相手は Iteration 5（`cd42b41` のイメージ）で，同時性は前後 2 回の揺れの確認でしか担保しない（新旧を同じイメージで流す形にはしない．B22）．
`CardSimRouter` の `card_embedding` の変換は残る（このレバーの外）．K = 30 と parallel 1〜16 の multi_centroid は per_node の旧い値が無く，「変化」ではなく「水準」だけを記録する．CPU 使用率はプロセス全体の値で，内訳は分けない．

**次の候補**：採用か部分的に支持なら，per_node と前計算の下で「デバイスを単位に上位を選ぶ方式」（Iteration 7．Iteration 4 からの候補）に進む．全方式で `requester_cpu_util` が 1.0 に張り付き，処理量が R ≈ 400 要求/秒の式で決まるなら，複数の質問者のプロセスの構成をその次の候補にする．
棄却（H-S1 が成り立たない）なら，route_s の残りの内訳（py-spy のプロファイル）を取ってから次を決める．

### 実装・実験（2026-10-15．research-cycle の phase 2）

実装は `d510a21` のまま（コード変更なし）．事前登録どおり 38 実行を完了した（失敗率は全て 0．`cp75_pn_p4_r2` の deploy が 1 回失敗し，5 分後の再試行で成功．飛ばした実行なし）．実験中の commit なし．
所在: `results/20261015_iter6_*/`，ログ `results/20261015_iter6_load_summary/iter6_chain.log`，集計 `iter6_summary.py`・`iter6_summary.out`．

**正しさの確認**：全 36 実行で `selected_sources` が基準と 100% 一致（不一致 0）．`http_pool` は全実行で `per_node`．環境の揺れ：前 12.363 問/秒・p95 3.697 秒，後 12.952 問/秒・p95 3.609 秒．ともに範囲内（採用の倍率は 1.5 のまま）．

**事前登録の規則の機械的な出力**（解釈はフェーズ 3）
- H-S1 True：route_s p50 の最大 0.00157 秒（Iteration 5 は 0.111〜0.113 秒）．
- H-S2 True：multi_centroid の p30 処理量 116.97・169.51・174.31 問/秒（中央値 169.508．Iteration 5 は 8.519〜8.566）．
- H-S3 True：K = 75 の p30 処理量 13.099・13.413・13.444 問/秒（中央値 13.413．Iteration 5 は 5.340〜5.394）．
- H-S4 True：p30 の e2e p95 は multi_centroid 0.229〜0.735 秒，K = 75 3.436〜3.558 秒．
- 採用の倍率：中央値が閾値（multi_centroid 12.83，K = 75 8.06）以上．規則の結論は採用．
- H-S5（記録）：p30 の処理量は K = 30 が 18.709〜19.698（中央値 19.681．p95 2.311〜2.741 秒）．3 方式とも Iteration 5 の flood_score（12.534〜12.785）より上で範囲は重ならない．e2e p95 は K = 75 だけ flood_score（3.392〜3.626）と重なる．
- R（要求/秒，p30）：K = 75 は 415.2〜426.4，K = 30 は 421.2〜444.2，multi_centroid は 279.8・442.6・458.7．`requester_cpu_util` ≥ 0.9 は 28/36 実行．hit@2（300 問）：multi_centroid 0.4833，K = 75 0.87，K = 30 0.78．

**未達・注意**：事前登録の基準で未達なし．multi_centroid の 2 実行は処理量が低い（`mc_pn_p4_r2` 59.875 問/秒・cpu_util 0.369，`mc_pn_p30_r1` 116.966 問/秒・cpu_util 0.674．他は 169〜181）．原因は未調査．
失敗の無い問での再試行：`cp75_pn_p16_r1` 2，`cp75_pn_p16_r2` 5，`cp75_pn_p30_r2` 2，`cp30_pn_p30_r3` 1．

### Iteration 6 実行済み（2026-10-15．research-cycle の phase 3．判定：採用）

**変更**：1 段目の採点の重心の持ち方を，問ごとに `Advert.centroids` のリストから変換する形から，`SourceProfile.advert_centroids` に読み込み時に 1 回だけ前計算した fp32 の行列を使う形へ置き換えた（`d510a21`．38 実行は全て同じ HEAD）．`http_pool: per_node` を全実行で明示した．
事前登録の規則・基準は結果を見て変えていない．

**正しさの確認と環境の揺れ**：選択の一致（全 36 実行で基準と 100%）・`http_pool` の一致・単体テスト 4 件は通過．前後の flood_score × per_node の p30（12.363 問/秒・p95 3.697 秒，12.952 問/秒・3.609 秒）は Iteration 5 の [最小 × 0.9, 最大 × 1.1] の内 → 比べる相手は Iteration 5 の per_node の 3 回，採用の倍率は 1.5 のまま．

**結果と判定**（parallel 30．3 回の範囲．規則は「範囲が重ならないときだけ差」）
- **H-S1（機構）：成立**．全 36 実行で route_s の p50 は 0.00133〜0.00157 秒（Iteration 5 は 0.111〜0.113 秒．約 1/75）．
- **H-S2：成立**．multi_centroid の処理量 116.97〜174.31 問/秒は Iteration 5 の 8.519〜8.566 より上で重ならない．中央値の比 169.51 / 8.551 = **19.8 倍**（最も低い r1 でも 13.7 倍）．
- **H-S3：成立**．K = 75 の処理量 13.10〜13.44 問/秒は 5.34〜5.39 より上で重ならない．中央値の比 13.413 / 5.372 = **2.50 倍**．
- **H-S4：成立**．e2e p95 は multi_centroid 0.229〜0.735 秒（Iteration 5 は 4.865〜5.234 秒），K = 75 は 3.436〜3.558 秒（8.49〜8.52 秒）．
- **このイテレーションの結論：採用**（中央値は閾値 multi_centroid 12.83・K = 75 8.06 を大きく超える）．1 段目の採点の費用は重心の変換であり，以後の負荷の実験はこの実装で行う．
- **ノイズか信号か**：Iteration 5 の p30 の 3 回の幅は中央値の ±1.5% 以内，今回は K = 75 で −2.3%〜+0.2%，K = 30 で −4.9%〜+0.1% である．K = 75 の 2.5 倍・multi_centroid の 19.8 倍は，この揺れより 2 桁大きい（信号）．multi_centroid の幅（−31%〜+2.8%）は下の 2 実行の停止によるもので，判定には効かない（最も低い回でも閾値の 9 倍）．
- **H-S5（記録）**：parallel 30 の処理量の中央値は multi_centroid 169.5 ＞ K = 30 19.68 ＞ K = 75 13.41 ＞ flood_score（Iteration 5）12.72 の順．規則の出力は 3 方式とも flood_score より「上」で，e2e p95 は multi_centroid と K = 30 が「下」，K = 75 が「重なる」．
  ただし K = 75 と flood_score の差は，同じ日の前後の flood_score（12.36・12.95）と比べると 1.04〜1.08 倍で，前後の 2 回の間の揺れ（4.8%）と同じ大きさである．**K = 75 は処理量で flood_score とほぼ同じ**と読む（事前の推測「K = 75 ≈ flood_score」と一致）．K = 30 は flood_score の 1.55 倍・e2e p95 2.31〜2.74 秒（3.39〜3.63 秒より下）．

**分析**

事実（記録から計算したもの）
1. **R4 (b) の答え：1 問ずつで multi_centroid が flood_score より遅かったのは，重心の変換が全てだった**．parallel 1 の multi_centroid は e2e p50 0.0080〜0.0083 秒・処理量 113.6〜120.6 問/秒で，flood_score × per_node（Iteration 5 の p1．e2e p50 0.056〜0.057 秒，13.1〜17.3 問/秒）より速い．
   T4 の multi_centroid の p1（e2e p50 0.120 秒）のうち 0.111 秒が採点で，変換を除いた採点は 0.0013 秒になった（操作端末の見積もり 0.001 秒と同じ桁．制御点・実データの route_s で確かめた）．
2. **「1 問の時間 = route_s ＋ 要求の数 ÷ R」の式は，前計算の後も 4 方式に当てはまる**．parallel 30 の R は K = 75 で 415〜426，K = 30 で 421〜444，multi_centroid（停止の無い r2・r3）で 443〜459，flood_score の前後の確認で 396・414 要求/秒（Iteration 5 は 401〜409）．4 方式が 396〜459（±8%）に揃う．
   multi_centroid の 1 問 5.8 ms のうち採点は 1.4 ms，残り 4.4 ms が 2 要求（1 要求約 2.2 ms）で，1 要求あたりの費用は全員に聞く方式（1 / 420 ≈ 2.4 ms）と同じである．事前の推測「multi_centroid は 1 問あたりの固定の費用で数十問/秒で頭打ち」は外れた（要求の数に依らない大きな固定の費用は無い）．
   parallel 1・4 の R は約 520〜570 要求/秒で，同時の要求が増えると 1 要求あたりの費用が少し増える形は Iteration 5 と同じである．
3. **質問者の CPU は今も 1 コアに張り付いている**．parallel 4 以上で停止の無い実行の `requester_cpu_util` は 0.92〜1.01（大半は 1.00）である．36 実行のうち 0.9 未満は 8 実行で，parallel 1 の multi_centroid の 3 回（0.63〜0.65．1 問 8 ms のうち応答の待ちの割合が大きい）と，下の事実 5 の停止のある 5 回（`cp75_pn_p1_r3` の 0.88 を含む）である．
   したがって今回の処理量も「質問者 1 プロセスが 1 秒に約 420 の要求を扱える」ことの表れであり，方式の差は 1 問あたりの要求の数の差（2・21.9・31.1・32）でほぼ決まる．専門家の側の限界はまだ測れていない．
4. **再試行は遅さの症状という Iteration 5 の読みと合う**．multi_centroid の p30 の再試行は Iteration 5 の 15〜19 回から 0 回になった（イベントループが 0.11 秒ずつ止まらなくなった）．K = 75・30 の p16・30 の再試行（0〜5 回）は Iteration 5 の K = 75（7〜9 回）より少ない．
5. **低い 2 実行は，質問者の外での約 1 秒の一斉の待ちによる**．`mc_pn_p4_r2` は経過 5.01 秒（他の 2 回は約 1.68 秒）で，e2e が 0.5 秒を超えた問が 9 問（最大 1.04 秒．他の回は最大 0.08 秒），`mc_pn_p30_r1` は経過 2.56 秒（他は 1.72〜1.77 秒）で 33 問（最大 1.39 秒．他は 0.31 秒）．
   遅い問の本照会の宛先は 14 台・23 台に散らばり，1 台のノードに偏らない．その間の `requester_cpu_util` は 0.37・0.67 と低く，質問者は CPU を使わずに待っている．同じ形（0.5〜1.4 秒の待ち，cpu_util 0.68〜0.88）は `cp30_pn_p1_r2`・`cp30_pn_p4_r3`・`cp75_pn_p1_r3` と Iteration 5 の `fs_pn_p1_r3` にもある．
   multi_centroid の 300 問は 1.7 秒で終わるので，1 回の約 1 秒の待ちで処理量が 30〜65% 下がる．16〜25 秒かかる K = 30・75 では同じ待ちが数 % にしかならない．事前登録どおり除外せずに中央値で判定した（結論は変わらない）．

推測（上の事実と矛盾しないが，未確認のもの）
- 一斉の約 1 秒の待ちの原因は，TCP の接続の確立の再送（Linux の SYN の初期の再送の時間は 1 秒）か，ノードの側の一時的な停止（docker のネットワーク，GC）のどちらかと考えられるが，ノードの側の記録を突き合わせていないので確かめていない．待ちの長さが 0.7〜1.4 秒に集まることは前者と合う．
- 1 要求あたり約 2.4 ms の質問者の費用の内訳（JSON の組み立て・解釈，池ごとの管理，イベントループ）は分けていない（プロファイルなし）．

**期待との一致・不一致**：route_s（推測 0.001〜0.003 秒 → 0.0013〜0.0016 秒），K = 75 の処理量（推測 12〜13 → 13.4），K = 30（推測 17〜19 → 19.7），H-S5 の順序，cpu_util の張り付きは当たった．multi_centroid の頭打ち（推測 数十問/秒）は外れ，170 問/秒に達した．

**想定外の挙動**：上の事実 5 の一斉の待ち（言語崩れ・発散・OOM は該当なし．失敗は全実行で 0）．`cp75_pn_p4_r2` の deploy の 1 回の失敗は再試行で解消した．

**学び**
- 「1 問ずつ流して遅い」方式は，まず段ごとの時間（route_s など）で質問者の側の同期の計算を疑う．今回は Python のリストから numpy への変換（150 × 32 × 768 要素）だけで 1 問 0.11 秒を使い，方式の比較（T4 の「multi_centroid は 1 問ずつで flood_score より遅い」）を逆転させていた．公開情報のように起動時に決まる値は読み込み時に行列にしておく．
- 質問者 1 プロセスが律速の間は，方式の処理量は「1 問あたりの要求の数」でほぼ決まる（R ≈ 420 要求/秒，±8%）．二段の方式の利点を処理量で出すには，受信箱の数ではなく**要求の数（＝ probe を受けるデバイスの数）**を減らす必要がある．K = 75 は受信箱を半分にしても 29.1 台に probe が届き，flood_score と同じ処理量にしかならない．
- 300 問が 2 秒未満で終わる条件では，約 1 秒の一斉の待ち 1 回で処理量が大きく揺れる．処理量の高い方式の比較では，問の数を増やすか，経過時間の短い実行の揺れを前提に中央値と最小値の両方を見る．

**限界**
- 質問者は 1 プロセス・1 コアのままで，比べたのは「質問者が扱える要求の数」である．専門家の側の限界は測っていない．有線 LAN・300 問・検索だけ・単一の質問者．
- route_s は制御点・実データで確かめた（操作端末の見積もりだけではない）．ただし採点の時間の内訳（行列積と上位の選択）は分けていない．
- 比べる相手は Iteration 5（`cd42b41`）で，同時性は前後 2 回の揺れの確認でしか担保していない（B22）．K = 30 と parallel 1〜16 の multi_centroid は旧い per_node の値が無く，水準だけの記録である．
- 一斉の約 1 秒の待ちの原因は未確認．hit@2 は 300 問の値（multi_centroid 0.483，K = 30 0.78，K = 75 0.87，flood_score 0.92）で，test 2,940 問の値ではない．

**次の一手**（backlog B23 [auto-decided]）：事前登録の「次の候補」どおり，Iteration 7 は**デバイスを単位に上位を選ぶ二段の方式**（multi_centroid の採点をデバイスごとにまとめ，上位 D 台にだけ probe を送る）を，まずオフラインで hit@2 と probe を受けるデバイスの数を K = 30・75 と比べ，見込みのある D を実機の per_node で測る．
上の学びのとおり，質問者が律速の間は要求の数が処理量を決めるので，probe のデバイスの数を直接減らす方式がこの式の上で最も効く．複数の質問者のプロセスの構成はその次の候補とする．

## Iteration 5: 質問者の HTTP 接続の持ち方を変えた負荷の律速の切り分け

### 調査・計画（2026-10-15．research-cycle の phase 1）

**レバーの由来**：backlog B19 [auto-decided]（Iteration 4 は棄却．parallel 30 の待ちはノードの計算ではなく質問者の側の HTTP の扱いにあると読めた）．config.yml の levers 末尾の `requester.http_pool: [per_node]`（仮称）を，下の B20 のとおり `experiment.http_pool: [per_node, shared_unlimited]` と確定した．
docker の権限は B18 の [human-decided]（A3．恒久対応済み）で解決している．データ準備・ラベル・シャード・公開情報は作り直さない．

**コードと既存の結果から確かめたこと**（事実）
- 質問者は全ノードと自分の Ollama で 1 つの `httpx.AsyncClient(limits=httpx.Limits(max_connections=MAX_CONNECTIONS))`（`MAX_CONNECTIONS` = 512．`src/atrium/experiment.py` の `run_experiment`）を共有する．
  この指定の `httpx.Limits` は `max_keepalive_connections=None, keepalive_expiry=5.0` になる（操作端末の httpx 0.28.1 で `print(httpx.Limits(max_connections=512))` を確かめた）．したがって「待機中の接続を 20 本までしか持たない」ことによる作り直しは起きておらず，Iteration 4 の接続の作り直しは池の上限 512 に当たったときのもの（上限で待つ要求に，別のノードの待機中の接続を閉じて開き直す）と読める．
- `uv.lock` の版は httpx 0.28.1・httpcore 1.0.9・uvicorn 0.54.0 である．httpcore 1.0.9 の `AsyncConnectionPool._assign_requests_to_connections`（操作端末の `.venv` の `httpcore/_async/connection_pool.py` 270 行目〜）は，要求の追加と終了のたびに呼ばれ，
  (1) 全接続の走査の中で待機中の接続ごとに全接続の内包表記を作り直す（接続の数 N に対して O(N²)），(2) 待ち行列の要求ごとに全接続を 2 回走査する（待ちの要求の数 M に対して O(N × M)）．
- 専門家の `/v1/probe`・`/v1/retrieve` は同期の `def`（`src/atrium/node.py`．uvicorn の既定の設定で `uvicorn.run(app, host, port)`）で，uvicorn の待機中の接続の打ち切りは既定の 5 秒である．質問者の `keepalive_expiry` も 5.0 秒で同じ長さである．
- Iteration 4 の parallel 30 で，同時に処理中の要求は flood_score で約 900（30 問 × 30 台）であり，池の上限 512 を超える．parallel 1 では約 30 で，上限にも O(N × M) の費用にもほとんど当たらない．parallel 1 の flood_score は約 410 要求/秒，parallel 30 では約 80 要求/秒を扱った（journal の「Iteration 4 実行済み」の分析 3・4）．

**調査で分かったこと**（tavily-search・tavily-extract．事実と推測を分けて書く）
- httpcore の `_assign_requests_to_connections` は，接続の数 N・要求の数 M に対して O(N² + N × M) であり，要求の開始と終了の 2 回ずつ呼ばれる hot path である．プロファイルではこの関数が全標本の 59% を占め，O(N + M) に書き直すと 4% に下がり，アプリケーションの CPU 使用率が半分になったと報告されている
  （V. Prins, "Fix 2 bugs and improve performance from O(N²+NxM) to O(N+M) in _assign_requests_to_connections", encode/httpcore PR #1035, 2025-09-14．https://github.com/encode/httpcore/pull/1035 ．2026-10-15 の時点で未マージ）．
  同 PR は `max_keepalive_connections` の判定の誤り（`len([... is_idle() ...])` が全接続の数を返す）も指摘している．本研究の設定では `max_keepalive_connections` が None なのでこの誤りの影響は受けないが，O(N²) の内包表記は残る．
- NVIDIA の NeMo Gym の技術メモ（"aiohttp vs httpx", NeMo Gym documentation, 2025．https://docs.nvidia.com/nemo/gym/infrastructure/engineering-notes/aiohttp-vs-httpx ）は，同時の要求が多いと httpx（httpcore の池）が待ち行列の要求の数の 2 乗の時間を使い，16,000 の同時要求で最初の要求の処理まで 40 分止まったこと，並列を 32 程度に抑えざるを得なかったことを報告し，aiohttp に替えて解決している．
  「並列が 32 を超えると影響しうる」という同メモの目安は，本研究で parallel 4（同時の要求 約 120）から処理量が下がり始めたことと矛盾しない（推測．本研究の値は測っていない）．
- 同じ問題の利用者側の報告として，`httpx.AsyncClient` が同時の要求で aiohttp より大幅に遅いという issue（pydantic/httpx2 #827．https://github.com/pydantic/httpx2/issues/827 ）がある．httpx は `mounts` で接続先ごとに別の `AsyncHTTPTransport`（別の接続の池）を持てる（例：Bhagya Rana, "5 uvloop + httpx Clients That Actually Hit High QPS", Medium．httpx の公式の機能）．
- uvicorn の待機中の接続の打ち切りは既定で 5 秒であり（Uvicorn documentation, "Server Behavior"．https://uvicorn.dev/server-behavior ），クライアント側の待機の長さが同じか長いと，サーバーが閉じた直後の接続を再利用して接続のエラーになる競合が知られている（Kludex/uvicorn Discussion #2939．https://github.com/Kludex/uvicorn/discussions/2939 ）．
  `post_with_retry` の docstring が想定している「ノードが待機中の接続を閉じた直後の再利用」はこれに当たる．ただし Iteration 4 では再試行が parallel 16 以上で急に増えており（parallel 1〜8 で 0〜4 回），待機の 5 秒の競合だけでは増え方を説明しにくい（推測．池の上限での接続の作り直しとの関係は未確認）．

**問い**：Iteration 4 の parallel 30 の律速は，(i) 質問者の接続の池の管理の CPU（httpcore の O(N² + N × M)．全ノードの要求が 1 つの池に集まる），(ii) 池の上限 512 による接続の作り直し，(iii) それ以外（イベントループ上の JSON の組み立て・解釈，ノードの側の受け付け）のどれか．

**B19 の要レビューへの対応**
- (a) **律速の切り分けを，デバイスを単位に選ぶ方式より先にする**．理由：上の調査で，同時の要求の数とともに質問者の 1 要求あたりの費用が増える既知の仕組み（httpcore の池の 2 乗の費用）が見つかり，Iteration 4 の事実 4（parallel 1 → 4 で既に 1 要求あたりの費用が増える）をそのまま説明できる候補である．これを確かめないまま方式を比べると，どの方式も「1 つの池に入る要求の数」の比較になる．
- (b) **基準の方式も同じイテレーションで測り直す**．flood_score は per_node で parallel 1・4・8・16・30 の全曲線を 3 回ずつ測り（T4 と同じ点），multi_centroid は per_node の parallel 30 だけを対照として 3 回測る（multi_centroid は 1 問 2 要求で，律速は 1 段目の採点 0.111 秒なので，per_node で変わらないことを確かめる）．
  K = 75 の centroid_probe も per_node で測り，Iteration 4 の「K = 75 は flood_score より遅い」が池の律速の下でだけ成り立つのかを記録する．環境の揺れは，今の構成（shared）の flood_score・multi_centroid の parallel 30 を前後に流して T4 と比べる．
- (c) 律速が質問者の接続の池と確かめられた場合（採用），以後の負荷の実験は `experiment.http_pool: per_node` を明示して行い，d0006 §6.3 の T4 の記述を「1 つの接続の池を共有した質問者の値」と限定し，per_node での値を並べる．`experiment.http_pool` の既定値は `shared`（今の挙動）のまま変えない（既存の実験の再現のため）．
  複数の質問者（プロセス・デバイス）から流す構成は，per_node でも parallel 30 で質問者のプロセスの CPU 使用率が 1 コアに張り付く場合にだけ，次の候補にする．
- (d) 棄却（per_node でも処理量が変わらない）なら，次はデバイスを単位に上位を選ぶ方式（Iteration 4 の事前登録の「次の候補」）に進む．質問者の CPU 使用率の記録から (iii) の手がかりも添える．

**仮説**
- **H-H1（処理量）**：flood_score の parallel 30 の処理量は，per_node で shared（T4）より高い．仕組み：ノードごとの池では N・M がそれぞれ高々 2 × parallel（60）程度（多くの時間は parallel 程度）になり，池の管理の 1 回の費用が約 (512 × 400) から約 (30 × 30) の規模に下がる（推測．400 は上限で待つ要求の数の概算）．池の上限にも当たらないので接続の作り直しも無くなる．
- **H-H2（待ち時間）**：flood_score の parallel 30 の e2e p95 は，per_node で shared（T4）より小さい．
- **H-H3（何が律速か．記録）**：shared_unlimited（1 つの池のまま上限を外す）は (ii) だけを外し，per_node は (i) と (ii) の両方を外す．parallel 30 の flood_score の処理量の中央値で，
  shared_unlimited が T4 の中央値の ±10% 以内かつ per_node が T4 の 1.5 倍以上なら「(i) 池の管理の費用」，shared_unlimited が per_node の 0.9 倍以上かつ T4 の 1.5 倍以上なら「(ii) 池の上限による作り直し」，per_node も T4 の ±10% 以内なら「(iii) 池以外」，それ以外は「混合」とする．
  質問者のプロセスの CPU 使用率（下の記録）が shared の parallel 30 で 0.9 コア以上なら「質問者のイベントループが CPU で飽和」を支持する手がかりとして添える．
- 参考（判定に使わない）：per_node でも K = 75 の centroid_probe は 1 段目の採点（0.111 秒）を直列に行うので，処理量は約 9 問/秒を超えない．per_node で flood_score が 9 問/秒に近づけば，parallel 30 で K = 75 が flood_score より遅いという Iteration 4 の順序は変わらない（推測）．

**単一レバー**：質問者の HTTP の接続の持ち方．新しい設定キー `experiment.http_pool`（`config.yaml` の `experiment` の直下）を，今の `shared`（既定．全ノードで 1 つの池，`max_connections` = 512）から **`per_node`**（判定の主）と **`shared_unlimited`**（切り分けの副）へ変える．他は全て固定する．
- **実装**（変更するファイル）
  - `src/atrium/config.py`：`ExperimentConfig` に `http_pool: Literal["shared", "shared_unlimited", "per_node"] = "shared"` を足す（既定は今の挙動．既存の config.yaml はそのまま読める）．`config.yaml` の `experiment` に既定値 `http_pool: shared` を説明のコメント付きで書く．`docs/d0002_configuration.md` に項目を足す．
  - `src/atrium/experiment.py`：`run_experiment` の `httpx.AsyncClient` の作り方だけを `http_pool` で分ける．
    - `shared`：今と同じ `httpx.Limits(max_connections=MAX_CONNECTIONS)`（挙動を変えない）．
    - `shared_unlimited`：1 つの池のまま `httpx.Limits(max_connections=None)`（上限なし．`keepalive_expiry` は既定の 5.0 のまま）．
    - `per_node`：1 つの `httpx.AsyncClient` に，`placement` の各ノードの URL の origin ごとに別の `httpx.AsyncHTTPTransport(limits=httpx.Limits(max_connections=MAX_CONNECTIONS_PER_NODE))` を `mounts` で付ける（ノードの数だけ池ができる）．`MAX_CONNECTIONS_PER_NODE` = 64 とし，parallel ≤ 30 では 1 ノードへの同時の要求が 2 × parallel を超えない（各問はノードへ probe を 1 件送り，その後に本照会を高々 m = 2 件送る）ので上限に当たらない，と定数の近くにコメントで書く．
      質問者の Ollama など mounts に無い宛先は既定の池（`shared` と同じ上限）を使う．`Requester` の公開の挙動・要求の内容・宛先は変えない（client を 1 個渡す形のまま）．
  - **記録の追加**（3 つの持ち方の全てで同じく記録する．判定の解釈に使う）：`run_meta.json` に `http_pool` と，質問の処理の区間（`run_questions` の前後）の質問者のプロセスの CPU 時間（`resource.getrusage(RUSAGE_SELF)` の user・sys の差）と `requester_cpu_util`（CPU 時間 ÷ 経過時間．1.0 が 1 コアの飽和）を書く．
    再試行の数は Iteration 4 と同じく `requester.log` の `retrying` の行の数，新しい接続の数はノードの uvicorn の access log の送信元ポートの数で数え，集計のスクリプトで自動で出す（事後に手で数えない）．
  - `tests/`：`shared` は今と同じ上限 512 の 1 つの池であること，`per_node` はノードの origin ごとに別の transport へ振り分けられ，mounts に無い宛先は既定の池に行くこと，`shared_unlimited` は上限が None であること．httpx の `MockTransport` などで要求の宛先の振り分けを確かめる（標準の httpx の機能そのものは試さない）．
  - 連続実行のスクリプト（`results/<日付>_iter5_load_summary/iter5_chain.sh`，`iter5_specs.txt`）：`iter4_chain.sh` と同じ形．`setcfg` は `experiment` の直下のキー（`http_pool`・`routing`・`parallel`）と `routing.probe_k.enronqa` を扱える既存の形を使い，`python3` ではなく `uv run python` を使う．集計 `iter5_summary.py`（`iter4_summary.py` と `iter4_timing_breakdown.py` の指標に CPU 使用率・再試行の数・接続の数を足したもの）．

**固定する構成**（T4・Iteration 4 と同じ）：`dataset: enronqa`，`answer_mode: retrieval_only`，`question_limit: 2`（300 問．T4 と同じ集合），m = 2，`merge: score`，`query_embedding.enronqa: cached`，`seed` は既存の値，`keepalive_expiry` 5.0 秒（httpx の既定），`RETRIEVE_RETRIES` = 2，`RETRIEVE_TIMEOUT_S` = 120，ノードの uvicorn の設定（既定），1 段目の採点はイベントループの上で同期（executor へ移さない），centroid_probe の K = 75，各回の前に `mise run deploy`，失敗した問は流し直さない，連続実行の間は制御点で他のコンテナを動かさず commit もしない．専門家 30 台・質問者（制御点）の構成は T4 と同じ（運用ルール 8 のフルスペックの実機実験）．

### 事前登録（2026-10-15．実装の後，実行の前に push する．結果を見て変えない）

**実行の順序と回数**（計 43 実行．1 回約 5 分，全体で約 3.5 時間の見込み．run_id の接頭辞は `<日付>_iter5_`）
1. docker の権限の確認：`docker info > /dev/null 2>&1 && echo ok`．ok でなければ実行を 1 回も始めずに止め，backlog に `[needs-human]` を記録する（Iteration 4 と同じ）．
2. **環境の揺れの確認（前）**：`http_pool: shared` の flood_score の parallel 30 と multi_centroid の parallel 30 を各 1 回（`anchor_shared_<routing>_p30_pre`）．
3. **flood_score × per_node**：parallel 1・4・8・16・30 × 3 回（`fs_pn_p<parallel>_r<1|2|3>`．15 実行）．
4. **flood_score × shared_unlimited**：parallel 4・16・30 × 3 回（`fs_su_p<parallel>_r<n>`．9 実行．parallel 1 は同時の要求が約 30 で上限 512 に当たらず shared と同じなので測らない）．
5. **centroid_probe（K = 75）× per_node**：parallel 1・4・16・30 × 3 回（`cp75_pn_p<parallel>_r<n>`．12 実行）．
6. **multi_centroid × per_node（対照）**：parallel 30 × 3 回（`mc_pn_p30_r<n>`．3 実行）．
7. **環境の揺れの確認（後）**：2 と同じ 2 条件を各 1 回（`..._post`）．
- deploy の失敗の扱い（5 分おきに 3 回まで再試行，それでも失敗した回は飛ばして後で同じ run_id で流す．失敗率に数えない）と，失敗率の打ち切り（同じ条件の 3 回とも失敗率が 10% を超えたら，その系列のより大きい parallel は飛ばして記録する）は Iteration 4 と同じ．

**指標**（Iteration 4 と同じ定義に加えて）：処理量（成功した問の数 ÷ `run_meta.json` の finished_at − started_at），e2e_s の p50・p95，probe_s・retrieve_s の p50・p95，route_s の p50，`probe_node_s_max` の p50・p95，失敗率とエラーの種類，
`requester_cpu_util`，再試行の数（`retrying` の行の数），新しい接続の数（access log の送信元ポートの数），1 秒あたりに扱った HTTP 要求の数（処理量 × 1 問あたりの要求の数），300 問の hit@2（参考）．

**正しさの確認**（満たさなければ判定に進まず，原因を調べて記録する）
- 全ての実行で，失敗の無い問の `selected_sources` が，同じ方式の T4（flood_score・multi_centroid）または Iteration 4（K = 75）の parallel 1 の r1 の選択と 99% 以上で集合として一致する（接続の持ち方は選択を変えないはず．選択は決定的）．
- `run_meta.json` の `http_pool` が仕様（`iter5_specs.txt`）の値と一致する．
- 単体テストで，`shared` の挙動（上限 512 の 1 つの池）が変わっていないこと．
- per_node の parallel 30 で，新しい接続の数が 1 実行で 300 以下（各ノードへ高々 2 × parallel 本を開いて使い回す見込みで，30 台 × 60 本 = 1,800 が理論の上限．300 は「作り直しが起きていない」ことの目安）．超えた場合は判定に進むが，H-H3 の解釈で (ii) を外せたとはみなさない．

**環境の揺れの規則**（Iteration 4 と同じ）：前後 4 回の確認の処理量と e2e p95 が全て T4 の同じ条件の 3 回の [最小 × 0.9, 最大 × 1.1] に入れば，比べる相手は T4 の 3 回の値とする．1 つでも外れたら「環境が変わった」と記録し，比べる相手を前後の確認の値（各条件 2 回）に替える．

**判定の規則**（比べる 2 条件の回ごとの値の範囲が重ならないときだけ「差がある」）
- **H-H1**：parallel 30 で，flood_score × per_node の 3 回の処理量の範囲が，比べる相手（shared）の範囲より上にあり，重ならない．
- **H-H2**：parallel 30 で，flood_score × per_node の 3 回の e2e p95 の範囲が，比べる相手の範囲より下にあり，重ならない．
- **このイテレーションの結論**：
  - **採用**（質問者の接続の池が負荷の律速であり，以後の負荷の実験は `per_node` で行う）：H-H1 と H-H2 がどちらも成り立ち，かつ parallel 30 の処理量の 3 回の中央値が比べる相手の中央値の 1.5 倍以上（T4 なら 3.75 問/秒以上）．1.5 倍は Iteration 4 と同じ基準（3 回の揺れ ±5% の 10 倍）．
  - **部分的に支持**：H-H1 か H-H2 の少なくとも一方が成り立つが，採用の条件を満たさない．
  - **棄却**：H-H1 と H-H2 がどちらも成り立たない．
- **H-H3**（記録）：上の仮説の規則を parallel 30 の処理量の中央値に機械的に当てはめる．`requester_cpu_util` と再試行・接続の数を解釈に添える．
- **対照**：multi_centroid × per_node の parallel 30 の 3 回の処理量が，T4 の [最小 × 0.9, 最大 × 1.1] に入ること．外れた場合は，per_node が池以外の何か（例：振り分けの費用）を変えた疑いとして記録し，結論に「対照が外れた」と添える（結論の規則そのものは変えない）．
- K = 75 × per_node は判定に使わず，parallel 30 の処理量・e2e p95 を flood_score × per_node と並べて，Iteration 4 の順序（K = 75 が flood_score より遅い）が per_node でも成り立つかを同じ「範囲が重ならない」の規則で記録する．parallel 1〜30 の曲線（3 つの持ち方 × 方式）を T4・Iteration 4 と並べた表で残す．

**ノイズの見積もり**：T4・Iteration 4 の 3 回の幅は処理量で中央値の ±5% 以内，e2e p95 で ±5〜10%（Iteration 4 の K = 75 の parallel 30 の e2e p95 は 22.8〜27.5 秒で ±10% 程度）．1.5 倍の差はこの揺れと区別できる．

**期待効果**（推測．判定に使わない）：per_node の flood_score の parallel 30 の処理量は 5〜10 問/秒（T4 の 2〜4 倍），e2e p95 は 5〜10 秒，`requester_cpu_util` は shared で 0.9 以上，per_node で下がる．shared_unlimited は T4 と同じか少し遅い（池の接続の数 N が 512 を超えて増え，2 乗の費用が増えるため）．
したがって H-H3 は「(i) 池の管理の費用」になる見込み．ただし，parallel 30 の約 900 の同時の要求の JSON の組み立て・解釈（1 要求約 15 KB）も同じイベントループの上にあり，per_node でも 1 コアに張り付いて 1.5 倍に届かない可能性がある（その場合は部分的に支持か棄却になる）．

**限界**：有線 LAN・300 問・検索だけ．質問者は 1 プロセスのまま（複数の質問者は扱わない）．aiohttp など別の HTTP クライアントへの置き換えと httpcore の修正版（PR #1035．未マージ）は扱わない．`keepalive_expiry` と uvicorn の待機の打ち切りが同じ 5 秒である競合は変えない．
CPU 使用率はプロセス全体の値で，池の管理と JSON の処理などを分けない（py-spy のプロファイルは取らない）．接続の数は送信元ポートの数による下限である．比べる相手は T4（`ffe0880` のイメージ）で，揺れの確認でしか同時性を担保できない．

**次の候補**：採用なら，per_node の下で「デバイスを単位に上位を選ぶ方式」（Iteration 4 の次の候補）と，parallel 30 で `requester_cpu_util` が 1 コアに近ければ 1 段目の採点の executor への移動（multi_centroid・centroid_probe に効く）．部分的に支持で CPU が飽和していれば，質問者の JSON の処理（埋め込みを全ノードへ同じ形で 30 回組み立てている）か，複数の質問者のプロセスを候補にする．棄却なら，デバイスを単位に選ぶ方式に進む．

### 実装・実験（2026-10-15．research-cycle の phase 2．解釈は phase 3）

**実装 commit**：`cd42b41`（`experiment.http_pool`・`run_meta.json` の `http_pool` と CPU 時間・`tests/test_http_pool.py`・連続実行の一式）．pytest 242 件・ruff（変更したファイル）・mypy src は通過．
httpcore は上限なし（`max_connections=None`）を `sys.maxsize` として持つので，テストではその値で確かめた．連続実行 43 実行（`results/20261015_iter5_load_summary/iter5_chain.sh`・`iter5_specs.txt`．ログ `iter5_chain.log`）は 2026-10-15 01:42〜04:43 に全て完了した（docker 権限は ok．deploy の失敗・飛ばした回は 0）．
集計は `iter5_summary.py`（出力 `iter5_summary.out`）．以下は規則の機械的な出力で，解釈は含まない．

**正しさの確認**：全実行で失敗の無い問の `selected_sources` が基準（T4 の p1 r1，K = 75 は Iteration 4 の p1 r1）と 100%（比較 300 問）一致．`http_pool` は全実行で仕様と一致．単体テストで `shared` は上限 512 の 1 つの池のまま．
**新しい接続の数の基準（per_node の p30 で 300 以下）は満たさなかった**：flood_score × per_node の p30 は 859・548・711，centroid_probe × per_node の p30 は 797・727・793（下限．送信元ポートの異なり数）．事前登録どおり，判定には進むが H-H3 の (ii) を外せたとはみなさない．

**環境の揺れの規則**：前後 4 回が全て T4 の [最小 × 0.9, 最大 × 1.1] の内（flood_score 処理量 2.561・2.484，e2e p95 18.396・18.297，multi_centroid 処理量 8.393・8.366，e2e p95 4.789・4.997）．比べる相手は T4 の 3 回．

**flood_score，parallel 30**（3 回の最小〜最大．括弧は中央値）
| 持ち方 | 処理量（問/秒） | e2e p95（秒） | requester_cpu_util | 再試行（回） | 新しい接続（下限） | HTTP 要求/秒 |
|---|---|---|---|---|---|---|
| shared（T4） | 2.440〜2.585（2.498） | 18.88〜20.60（19.05） | 前後の確認 1.001・1.001 | 前後の確認 111（前） | 1406（前） | 81.9（前） |
| per_node | 12.534〜12.785（12.721） | 3.392〜3.626（3.615） | 1.001・1.001・1.001 | 1・1・2 | 859・548・711 | 401〜409 |
| shared_unlimited | 2.377〜2.586（2.433） | 18.06〜19.84（18.26） | 1.001・1.001・1.001 | 258・91・139 | 1615・1188・1827 | 76〜83 |

- 規則の出力：H-H1 True，H-H2 True，処理量の中央値の比（per_node / shared）5.092，**結論（規則の機械的な適用）：採用**．
- H-H3（規則の出力）：**(i) 池の管理の費用**（shared_unlimited / shared = 0.974，shared_unlimited / per_node = 0.191）．CPU の手がかり（shared の p30 で requester_cpu_util が全て 0.9 以上）：True．ただし requester_cpu_util は shared・shared_unlimited・per_node・multi_centroid の全実行（parallel 4 以上）で 1.0 に張り付いている（parallel 1 の flood_score per_node は 0.68〜0.90）．
- 対照（multi_centroid × per_node，p30）：処理量 8.519〜8.566（T4 の [最小 × 0.9, 最大 × 1.1] = 7.52〜9.23 の内）．1 実行（r1）に ReadError が 1 問（失敗率 0.0033）．

**flood_score の曲線**（処理量の中央値，問/秒．e2e p95 秒は括弧）
| parallel | shared（T4） | per_node | shared_unlimited |
|---|---|---|---|
| 1 | 12.83（0.085） | 16.90（0.060） | 測らず |
| 4 | 6.48（0.802） | 17.83（0.272） | 6.48（0.784） |
| 8 | 4.72（2.50） | 16.72（0.595） | 測らず |
| 16 | 2.95（8.10） | 14.09（1.587） | 2.93（7.97） |
| 30 | 2.50（19.05） | 12.72（3.615） | 2.43（18.26） |

per_node の flood_score の p1 は 13.08・16.90・17.35 問/秒（3 回の幅が大きい）．

**K = 75 の centroid_probe × per_node**（判定に使わない）：処理量（問/秒）p1 5.81（4.91〜5.82）・p4 5.69・p16 5.52・p30 5.37（5.34〜5.39），e2e p95 は p30 で 8.49〜8.52 秒．parallel 30 の flood_score × per_node（処理量 12.534〜12.785，e2e p95 3.392〜3.626）に対し，処理量の範囲は下，e2e p95 の範囲は上で重ならない．再試行は p30 で 9・7・7，新しい接続は 797・727・793．
multi_centroid × per_node の p30 の e2e p95 は 4.865〜5.234 秒，再試行 15〜19，新しい接続 205〜214．

### Iteration 5 実行済み（2026-10-15．research-cycle の phase 3．判定：採用）

**変更**：質問者の HTTP の接続の持ち方 `experiment.http_pool` を `shared`（全ノードで 1 つの池，上限 512．T4・Iteration 4 の構成）から `per_node`（ノードの origin ごとに別の池，上限 64．判定の主）と `shared_unlimited`（1 つの池のまま上限なし．切り分けの副）に変えた．実装 `cd42b41`，43 実行は全て同じ HEAD．
事前登録の規則・基準は結果を見て変えていない．

**正しさの確認と環境の揺れ**
- 選択の一致（全実行 1.0000）・`http_pool` の一致・単体テストの 3 項目は通過．前後 4 回の揺れの確認は全て T4 の [最小 × 0.9, 最大 × 1.1] の内 → 比べる相手は T4 の 3 回．
- **未達：per_node の parallel 30 の新しい接続の数（300 以下）**．flood_score 548〜859，K = 75 は 727〜797．事前登録どおり判定には進み，「per_node が (ii)（池の上限による作り直し）を外した」とはみなさない．

**結果と判定**（parallel 30．3 回の範囲．規則は「範囲が重ならないときだけ差」）
- **H-H1（処理量）：成立**．per_node 12.534〜12.785 問/秒は shared（T4）2.440〜2.585 より上で重ならない．中央値の比 12.721 / 2.498 = **5.09 倍**（採用の基準 1.5 倍以上）．3 回の幅は per_node で中央値の −1.5%〜+0.5%，T4 で −2.3%〜+3.5% であり，差はこの揺れの 100 倍以上である（信号）．
- **H-H2（待ち時間）：成立**．e2e p95 は per_node 3.392〜3.626 秒，T4 18.88〜20.60 秒で重ならない（中央値 19.05 → 3.615 秒，0.19 倍）．
- **このイテレーションの結論：採用**（質問者の接続の池が負荷の律速であり，以後の負荷の実験は `per_node` を明示して行う）．
- **H-H3（記録）：規則の出力は「(i) 池の管理の費用」**．shared_unlimited の処理量の中央値 2.433 は T4 の 0.974 倍（±10% 以内），per_node は 5.09 倍．上限を外すだけでは何も変わらず，池を分けると 5 倍になった．
  この結論は新しい接続の数の未達に左右されない（(ii) を単独で外した shared_unlimited が効かなかったことが根拠であり，per_node が (ii) を外せたかどうかには依らない）．
- **対照**：multi_centroid × per_node の p30 の処理量 8.519〜8.566 は T4 の [7.52, 9.23] の内（per_node は池以外を変えていない）．r1 に `ReadError` が 1 問（失敗率 0.0033）．
- **K = 75 × per_node（判定に使わない）**：p30 の処理量 5.34〜5.39 問/秒は flood_score × per_node（12.53〜12.78）より下，e2e p95 8.49〜8.52 秒は 3.39〜3.63 秒より上で，どちらも重ならない．**Iteration 4 の順序（K = 75 が flood_score より遅い）は per_node でも成り立ち，差は 0.79 倍から 0.42 倍に広がった**．

**分析**

事実（記録から計算したもの）
1. **parallel 1 でも per_node の方が速い**．flood_score の p1 は per_node 13.08〜17.35 問/秒，T4 11.91〜12.88 で範囲が重ならない（r3 の 13.08 は他の 2 回より 23% 低く，`requester_cpu_util` も 0.68 と低い．理由は未確認）．同時の要求が約 32 の段階で既に 1 つの池の管理の費用が見えている．
2. **per_node でも質問者の CPU は 1 コアに張り付いている**．flood_score × per_node の処理量は p4 の 17.83 問/秒（570 要求/秒）が最大で，p30 では 12.72 問/秒（405 要求/秒）に下がる．`requester_cpu_util` は parallel 4 以上の全実行（3 つの持ち方・全方式）で 1.00 である．したがって per_node は律速を外したのではなく，**同じ 1 コアの上で 1 要求あたりの費用を約 1/5 にした**（p30 で 80 → 405 要求/秒）．同時の要求が増えると 1 要求あたりの費用が増える形（570 → 405 要求/秒）は弱く残る．
3. **3 方式の parallel 30 の処理量は「1 問の時間 = route_s ＋ 要求の数 ÷ R」でほぼ説明できる**（R は 1 コアの質問者が扱える要求/秒）．flood_score：32 要求，route_s 0 → R = 401〜409．K = 75：1 / 5.372 = 0.186 秒のうち route_s 0.113 秒，残り 0.073 秒で 31.06 要求 → R ≈ 424．multi_centroid：1 / 8.551 = 0.117 秒のうち route_s 0.111 秒，残り 0.006 秒で 2 要求 → R ≈ 360（残りが小さく誤差が大きい）．
   R が 3 方式で ±10% の範囲に揃う．3 点の算術の整合であり，モデルの検定ではない．
4. **接続の作り直しと再試行は，池の上限ではなく遅さに付いている**．shared_unlimited（上限なし）でも p30 の再試行は 91〜258 回，新しい接続は 1,188〜1,827 で，shared（T4・前後の確認．再試行 111・177 回，接続 1,406・1,592）と同じ程度だった．per_node の p30 は再試行 1〜2 回である．
5. **per_node の新しい接続の数の基準（300）は，計画の見積もりが小さすぎた**．flood_score は各問が全 30 台へ probe を送るので，parallel 30 では 1 ノードあたり同時に最大 30 本前後の接続が要り，30 台 × 30 本 ≈ 900 が「作り直しの無い」場合の目安になる．観測の 548〜859 はこの範囲の内である（計画の「300」は 1 ノードあたり 10 本を想定した値で，根拠の計算を誤っていた）．
6. **1 段目の採点（route_s 約 0.111 秒）の主因は，重心のリストから numpy への変換と読める**．`MultiCentroidRouter.score`（`src/atrium/routing/advert.py`）は問ごと・受信箱ごとに `np.asarray(advert.centroids, np.float32)` を呼ぶ．操作端末で 150 受信箱 × 32 × 768 の乱数のリストで測ると，変換込みで 0.105 秒，変換済みの行列なら 0.0012 秒だった（実機の制御点・実データでは測っていない．768 は EnronQA の埋め込み `snowflake-arctic-embed-m-v1.5` の次元）．

推測（上の事実と矛盾しないが，未確認のもの）
- shared の 1 つの池の費用は，httpcore 1.0.9 の `_assign_requests_to_connections` の O(N² + N × M) で説明できる（事前の調査の候補どおり）．per_node は N・M を 1/30 程度に分けたので費用が下がった．プロファイル（py-spy）は取っていないので，関数の名前までは確かめていない．
- 再試行と接続の作り直しは，イベントループが遅いと 1 本の接続の要求と要求の間が uvicorn の待機の打ち切り（5 秒）を超え，ノードが閉じた接続を質問者が再利用して `ReadError` になる，という競合で説明できる（事実 4．上限を外しても減らず，速くすると消えた）．
- per_node の後の律速は，質問者 1 プロセスの CPU（JSON の組み立て・解釈，池ごとの管理，イベントループ）である．1 段目の採点を持つ方式（multi_centroid・K = 75）は，その上に重心の変換の 0.11 秒が直列に乗る．

**Iteration 4 と T4 の解釈への影響**（d0006 §6.3 を訂正した）
- T4 の「flood_score は同時に流す質問数を増やすと処理量が 12.8 → 2.5 問/秒に減り，multi_centroid（約 8.4）を大きく下回る」は，**質問者が全ノードで 1 つの接続の池を共有した構成の産物**だった．per_node では flood_score の parallel 30 は 12.72 問/秒・e2e p95 3.6 秒で，multi_centroid（8.55 問/秒・4.87 秒）を処理量・待ち時間とも上回る．
  したがって「全員に聞く方式の代償が処理量に現れる」という T4 の主張は，per_node の測定では成り立たない．全員に聞く方式の代償として残るのは，質問の露出（30 台）と，質問者の 1 問あたりの要求の数（32 対 2）である．
- Iteration 4 の「K = 75 は flood_score より遅い」は，per_node でも成り立つ（事実 3 のとおり，要求の数がほぼ減らずに 1 段目の採点が加わるため）．Iteration 4 の結論（棄却）は変わらない．

**期待との一致・不一致**：事前の推測（per_node で 5〜10 問/秒，e2e p95 5〜10 秒，H-H3 は (i)，shared_unlimited は T4 と同じか少し遅い）は，H-H3 と shared_unlimited では当たり，処理量（12.7 問/秒）・e2e p95（3.6 秒）は推測より良い側に外れた．
「per_node で `requester_cpu_util` が下がる」は外れた（下がらず，同じ 1 コアでより多くの要求を処理した）．

**想定外の挙動**：mc_pn_p30_r1 に再試行を使い切った `ReadError` が 1 問．per_node の flood_score では parallel 30 でも再試行は 1〜2 回で，失敗は 0．fs_pn_p1_r3 の処理量（13.08）が他の 2 回より低いことの理由は未確認．

**学び**
- httpx の 1 つの `AsyncClient` を多数の宛先へのファンアウトに共有すると，同時の要求が数十の段階から 1 要求あたりの費用が増え，同時 900 では 1 コアで約 80 要求/秒しか扱えない．宛先ごとに `mounts` で池を分けると，同じ 1 コアで約 400 要求/秒になる．上限（`max_connections`）を外すことは効かない．
- 負荷の実験で「方式の処理量」を比べる前に，計測器（質問者）の側の CPU 使用率と 1 秒あたりの要求の数を記録し，律速が比べたいもの（専門家の側）にあるかを確かめる必要がある．T4 は計測器の律速を測っていた．
- 再試行で吸収される `ReadError` は，イベントループの遅さの症状として現れる（上限を外しても減らない）．再試行の数は，失敗率よりも先に質問者の飽和を示す指標として使える．
- 事前登録の目安の数値（今回の「接続 300 本」）は，その根拠の計算を事前登録の本文に書くべきである．書いていれば，1 ノードあたりの同時の要求の数（parallel）を見落とした誤りに事前に気づけた．

**限界**
- CPU 使用率はプロセス全体の値で，池の管理・JSON・採点の内訳は分けていない（プロファイルなし）．httpcore の関数が原因という点は推測である．
- 質問者は 1 プロセスのままで，per_node でも 1 コアに張り付いている．したがって per_node の処理量も「質問者 1 プロセスの能力」であり，専門家の側の限界はまだ測れていない．
- 比べる相手は T4（`ffe0880` のイメージ）で，同時性は前後 4 回の揺れの確認でしか担保していない．有線 LAN・300 問・検索だけ．
- 新しい接続の数の基準は未達のまま（上の事実 5 の見積もりの誤り）．

**次の一手**（backlog B21 [auto-decided]）：Iteration 6 は，1 段目の採点の重心を numpy の行列として前計算し，`route_s` を除いた状態で multi_centroid と centroid_probe（K = 75・30）の処理量を per_node で測り直す．
事実 3 のとおり，per_node の下では 1 段目の採点を持つ方式の処理量は route_s で決まっており，デバイスを単位に上位を選ぶ方式も同じ 1 段目の採点を持つので，この費用を外さないとどの二段の方式も比べられない．

## Iteration 4: centroid_probe（二段ルーティング）の実機での待ち時間と処理量の測定

### 調査・計画（2026-10-14．research-cycle の phase 1）

**レバーの由来**：backlog B17 [auto-decided]（Iteration 3 は棄却．B11 の「次の候補」である centroid_probe の実機化を行う）．config.yml の levers 末尾の `experiment.routing: [centroid_probe]`（実機）である．
1 段目の公開情報はシャードにある既存のヘッダー込みの multi_centroid（C = 32）を使い，データ準備・ラベル・シャード・公開情報は作り直さない．

**コードと既存の結果から確かめたこと**（事実）
- 質問者（`src/atrium/requester.py` の `process`）は，ルーターが `needs_probe` を持つときだけ `_probe` で**全ノード**へ probe を送る．`CentroidProbeRouter`（`src/atrium/routing/advert.py`）は `needs_probe` を持たず，`probe_scores` が無いと `ValueError` を投げる．
  したがって今のコードで `routing: centroid_probe` を実機で流すと全問が失敗する．2 段目（候補だけへの probe）の実装が要る．
- 専門家の `/v1/probe`（`src/atrium/node.py`）は `shard_ids` を受け取り，シャードごとに FAISS の検索（上位 1 件）を順に行う．したがって**ノードの probe の仕事量は，そのノードで probe するシャードの数に比例する**．
  配置は 30 台 × 5 受信箱で，受信箱はデバイスに散らばっている（`results/20261014_t4_flood_score_p1_r1/placement.json`）．
- T4 の段ごとの時間（`results/20261014_t4_*/results.jsonl` の `timings`．中央値）：multi_centroid の `route_s` は parallel 1 でも 30 でも 0.111 秒（p95 0.114 秒）で一定である．`_route` はイベントループの上で同期に動くので，1 問 0.111 秒の採点が直列になり，処理量の上限は約 1 / 0.111 ≈ 9.0 問/秒になる．
  実測の 8.3〜8.5 問/秒はこの上限に近い．外部レビュー R4 (b)（parallel 1 で multi_centroid が遅い理由）は，「質問者の側の重心の採点 0.111 秒が律速」とほぼ確かめられた（重心の JSON のリストを毎回 numpy に変換していることが主因かは未確認）．
  flood_score の parallel 30 は `probe_s` 6.77 秒，`retrieve_s` 3.46 秒で，parallel 1 では `probe_s` 0.068 秒，`route_s` 0.0001 秒である．
- T4 の 3 回の揺れは小さい：処理量の 3 回の幅は中央値の ±5% 以内（例：flood_score の parallel 30 は 2.44〜2.58 問/秒，multi_centroid は 8.36〜8.39 問/秒）．parallel 30 の e2e p95 は flood_score 18.9〜20.6 秒，multi_centroid 4.93〜5.02 秒（`results/20261014_t4_load_summary/t4_summary.out`）．
- `mise run deploy` は毎回 `publish_images`（操作端末での `docker build`・`push`）を行う．2026-10-14 の時点で操作端末の ktakahashi は docker グループに無く（`id` の groups は sudo，systemd-journal，elab-ops），`/var/run/docker.sock` は `root:docker` の 660 である（B13・B16 と同じ状態）．制御点の denjo は docker グループに入っている．
  `start.sh` は質問者のイメージの `/etc/atrium-git-head` が操作端末の `GIT_HEAD`（未コミットの変更があれば `-dirty` が付く）と一致しなければ止まる．T4 の連続実行（`t4_chain.sh`）は config.yaml を書き換えるので，実行中の `GIT_HEAD` は常に `<HEAD>-dirty` になる．
- `t4_chain.sh` の `setcfg` は `experiment` の直下（字下げ 2）のキーしか書き換えられず，`routing.probe_k.enronqa`（字下げ 4）は扱えない．また global の `python3` を使っている（利用者の規約では `uv run python` を使う）．

**調査で分かったこと**（tavily-search．事実と推測を分けて書く）
- 分散 selective search の負荷の実測（Kim, Callan, Culpepper, Moffat, "Efficient distributed selective search", Information Retrieval Journal, 2016．https://www.cs.cmu.edu/~callan/Papers/IRJ16-yubink.pdf）は，資源選択の後に一部のシャードだけを検索する構成が，全シャードを検索する構成より処理量（単位時間あたりの問の数）が常に高いと報告している．
  同論文の表 9 では，問の時間に占める資源選択の割合が，中央の標本索引を引く Rank-S で 13.4%，統計だけで選ぶ Taily で 1.6% であり，**中央での資源選択の計算そのものが処理量の律速になりうる**．本研究の multi_centroid の `route_s` 0.111 秒と同じ向きの観察である．
  ただし同論文の利点は「1 問あたりに検索するシャードが 3〜5 個（884 個中）」という強い絞り込みから来ている．本研究の K = 75 は 150 受信箱の半分で，絞り込みの度合いがまったく違う（同論文の数値の倍率は本研究に当てはまらない．推測）．
- 多数のノードへ同時に問い合わせると，最も遅い応答が全体の待ち時間を決める（Dean & Barroso, "The Tail at Scale", CACM 56(2), 2013．https://cacm.acm.org/research/the-tail-at-scale）．同論文の例では，1 台の 99 パーセンタイルが 10 ms でも，全台の応答を待つと 99 パーセンタイルが大きく伸びる．
  centroid_probe の K = 75 は，probe を受けるデバイスの数（約 29 台の見込み）が flood_score（30 台）とほぼ変わらないので，この「届く台数で決まる裾」の効果はほとんど減らないと予想する（推測）．一方，各台で probe するシャードの数は平均 5 → 2.5 に減る．
- Python の公式文書（"Event loop", Python 3 documentation．https://docs.python.org/3/library/asyncio-eventloop.html）は，CPU を使う処理はイベントループを塞ぐので，executor で動かすのが望ましいとしている．質問者の 1 段目の採点（multi_centroid と同じ計算）は，multi_centroid と同じくイベントループの上で動かす（比較の条件をそろえるため．下の「固定する構成」）．これは centroid_probe の処理量の上限を約 9 問/秒にする．

**問い**：T4 で flood_score の処理量が parallel とともに落ちた（12.8 → 2.5 問/秒）原因は，(i) 1 問が届くデバイスの数（要求の数）か，(ii) ノードで検索するシャードの数（仕事量）か．
K = 75 はデバイスの数をほとんど変えずにシャードの数を半分にし，K = 30 はデバイスの数を約 2/3，シャードの数を 1/5 にする（デバイスの数は推定）．2 つの K を測れば，(i) と (ii) をある程度分けられる．

**B17 の要レビューへの対応**
- (a) **K = 30 も条件によらず実機で測る**（事前登録で決める．オフラインの分布の結果を見て決めることはしない）．理由：(1) 受信箱が散らばった 30 台 × 5 の配置では，K = 75 でほぼ全台に届くことは事前にほぼ確実で（Iteration 1 の推定で約 29 台），条件にしても結論が変わらない．
  (2) 上の問い（デバイスの数か，シャードの数か）を分けるには，2 つ目の K が要る．(3) K = 30 は Iteration 1 で test の hit@2 0.690 の点で，負荷と hit の兼ね合いの曲線の点になる．(4) 追加の費用は 15 実行（約 75 分）である．
  K = 30 は単一レバー（`experiment.routing: centroid_probe`）の大きさ K の条件の追加として扱い，判定の主は K = 75（Iteration 1 で選んだ値）とする．
- (b) 質問者の 2 段目は，`experiment.routing` の既存の値（flood_score・multi_centroid など）の挙動を変えない形で実装する（下の「実装」）．flood_score の `_probe` の経路は変えず，単体テストで確かめる．
- (c) 件名を残してアドレスだけを除いた公開情報の変形は，このイテレーションでは扱わない（後の候補として残す）．

**仮説**
- **H-P1（処理量）**：parallel 30 で，centroid_probe（K = 75）の処理量は flood_score より高い．仕組み：ノードで probe するシャードの数が 1 問あたり 150 → 75 に減る．
- **H-P2（待ち時間）**：parallel 30 で，centroid_probe（K = 75）の e2e p95 は flood_score より小さい．
- **H-P3（何が負荷を決めるか．記録）**：parallel 30 の処理量は，デバイスの数よりシャードの数で決まる．K = 75 の処理量が flood_score の 1.5 倍以上なら (ii)（シャードの数），flood_score の ±10% 以内なら (i)（デバイスの数）を支持とみなし，それ以外は「分けられない」とする．
- parallel 1 では，centroid_probe は 1 段目の採点（約 0.111 秒）と probe の両方を待つので，flood_score・multi_centroid のどちらより遅い（e2e p50 は 0.15〜0.20 秒．推測．判定に使わない）．

**単一レバー**：`config.yaml` の `experiment.routing` を，T4 の `flood_score`・`multi_centroid` から **`centroid_probe`**（実機の 2 段目つき）へ変える．K は `routing.probe_k.enronqa`（既存のキー．既定 75．K = 30 の実行だけ 30 に書き換える）．
- **実装**（変更するファイル）
  - `src/atrium/routing/advert.py`：`CentroidProbeRouter` に，質問者が候補だけへ probe を送るための印（例：`probes_candidates = True`）と，候補と probe のスコアから上位 m 個を選ぶメソッド（例：`select_among(candidates, probe_scores)`）を足す．**1 段目の採点を 1 問で 2 回しない**（今の `select` は内部で `candidates` を呼び直すので，そのまま使うと `route_s` が倍になり処理量の上限が約 4.5 問/秒に下がる）．docstring の「実機の 2 段目は未実装」を更新する．
  - `src/atrium/requester.py`：`process` で，候補の印を持つルーターのときだけ，(1) 1 段目の候補を同期に求め（時間は `timings.route_s` に記録．multi_centroid と同じくイベントループの上），(2) 候補の受信箱のシャードを持つノードにだけ，候補のシャードの `shard_ids` で `/v1/probe` を送り（`_probe` に「対象のデータ源」を渡せるようにする．渡さないときは今と同じく全ノード），(3) 候補の中から上位 m 個を選ぶ．
    記録に `probe_recipients`（probe を受けたデバイスの数），`probe_shards`（probe したシャードの数＝K），`probe_shards_per_device`（デバイスごとのシャードの数の並び），`probe_node_s_max`（`ProbeResponse.duration_s` の最大．ノードの計算時間と待ち行列・通信を分けるため）を足す．`query_recipients` は既存の規則（`max(本照会のデバイス数, probe_recipients)`）のまま．
    flood_score の要求の宛先・内容・選択は変えない（`probe_node_s_max` などの記録の追加だけは flood_score にも入ってよい）．
  - オフラインの事前確認の CLI（例：`atrium probe-reach`，`src/atrium/probe_reach.py`．`scripts/remote/probe_reach.sh`，`scripts/tasks/remote.sh` のタスク）：配置（placement.json）と 1 段目・2 段目の採点から，T4 の 300 問と test 2,940 問について，K ∈ {4, 8, 15, 30, 50, 75, 150} ごとの「届くデバイスの数」の平均・中央値・最小・最大と度数，デバイスあたりの受信箱の数，上位 K の再現率（正解の受信箱が上位 K に入る割合），
    300 問の K = 30・75 での選ばれる受信箱（実機の照合用）を出す．既存の `cascade-eval` とその出力は変えない．
  - `tests/`：flood_score は従来どおり全ノードへ全シャードの probe を送ること，centroid_probe は候補を持つノードにだけ候補のシャードで probe を送ること，1 段目の採点が 1 問で 1 回であること，選ばれる受信箱がオフラインの `cascade_scores` と一致すること．
  - 連続実行のスクリプト（`results/<日付>_iter4_load_summary/iter4_chain.sh`．`t4_chain.sh` と同じ形）：`routing.probe_k.enronqa` を書き換えられるようにし，`python3` ではなく `uv run python` を使う．docs（`docs/d0004_metrics.md` など該当の節）に新しい記録の項目と CLI を書く．

**固定する構成**（T4 と同じ）：`dataset: enronqa`，`answer_mode: retrieval_only`，`question_limit: 2`（受信箱ごとの先頭 2 問．300 問．T4 と同じ集合），m = 2（`routing.top_m.enronqa`），`merge: score`，`query_embedding.enronqa: cached`，
1 段目はシャードの既存のヘッダー込みの multi_centroid（C = 32），2 段目は flood_score と同じ `/v1/probe`，`experiment.parallel` ∈ {1, 4, 8, 16, 30}，各条件 3 回，各回の前に deploy し直す，失敗した問は流し直さない，連続実行の間は制御点で他のコンテナを動かさず commit もしない．
1 段目の採点はイベントループの上で同期に行う（multi_centroid と同じ．executor へ移すのは別のレバー）．専門家 30 台・質問者（制御点）の構成は T4 と同じ．

### 事前登録（2026-10-14．実装の後，実行の前に push する．結果を見て変えない）

**実行の順序と回数**（計 34 実行．1 回約 5 分，全体で約 3 時間の見込み）
1. **docker 権限の確認**（実装・テスト・commit・push・この事前登録の push の後，イメージを配る前）：操作端末で `docker info > /dev/null 2>&1 && echo ok` を実行する．
   - ok なら，通常の `mise run deploy` を含む連続実行（T4 と同じ形）に進む．
   - ok でなければ（2026-10-14 の計画の時点では ok でない），**実行を 1 回も始めずに止め**，backlog に `[needs-human]` を記録して Slack で @mention する．選択肢は次の 3 つ．どれを選んでも事前登録の内容は変えない．
     - A1 (Recommended)：人間が docker 権限のある端末で `bash -c 'source scripts/tasks/lib.sh && sync_to_control && open_registry_tunnel && publish_images'` を 1 回実行する（作業ツリーに未コミットの変更がある状態で．イメージの印が `<HEAD>-dirty` になる）．
       その後の連続実行は，各回の deploy を `publish_images` を除いた `sync_to_control && remote deploy` に替える（運用ルール 7 の「毎回 build・push」から外れるが，`start.sh` のイメージの照合は残る）．連続実行の最初に，質問者のイメージの `/etc/atrium-git-head` が `<HEAD>-dirty` と一致することを確かめ，一致しなければ 1 回も流さずに止める．
     - A2：人間が docker 権限のある端末から連続実行のスクリプトそのものを流す（運用ルール 7 のまま．約 3 時間の端末の占有）．
     - A3：恒久対応（ktakahashi を docker グループに入れる，または制御点で build する）．B13・B16 から 3 回目なので検討を求める．
   - 連続実行の途中で deploy が失敗した回は，`t4_chain.sh` と同じく 5 分おきに 3 回まで再試行し，それでも失敗した回は結果の無いまま飛ばす．飛ばした回は原因を除いた後に同じ run_id で流し直す（結果のある回は飛ばす規則なので，二重には流れない）．deploy の失敗は失敗率に数えない．
2. **オフラインの事前確認**（イメージを配った後，連続実行の前に 1 回）：`atrium probe-reach` を制御点のコンテナで流し，K = 30・75 の届くデバイスの数の分布と上位 K の再現率を記録する．この結果で条件（K の値・実行の数）は変えない．
3. **環境の揺れの確認（前）**：flood_score の parallel 30 と multi_centroid の parallel 30 を各 1 回（run_id は `<日付>_iter4_anchor_<routing>_p30_pre`）．
4. **centroid_probe（K = 75）**：parallel 1・4・8・16・30 × 3 回（`<日付>_iter4_cp75_p<parallel>_r<1|2|3>`）．
5. **centroid_probe（K = 30）**：同じく 15 回（`<日付>_iter4_cp30_p<parallel>_r<1|2|3>`）．
6. **環境の揺れの確認（後）**：3 と同じ 2 条件を各 1 回（`..._post`）．
- 失敗率の打ち切りは T4 と同じ（同じ K・parallel の 3 回とも失敗率が 10% を超えたら，その K のより大きい parallel は飛ばして記録する）．

**指標**（T4 と同じ定義に加えて）：e2e_s の p50・p95，probe_s の p50・p95，route_s の p50，処理量（成功した問の数 ÷ `run_meta.json` の finished_at − started_at），失敗率とエラーの種類，
1 問あたりの probe を受けたデバイスの数（平均と度数）と probe したシャードの数，デバイスあたりのシャードの数，`probe_node_s_max` の p50・p95，参考に 300 問の hit@2（正解の受信箱が選ばれた割合．T4 の flood_score・multi_centroid の `selected_sources` からも同じ定義で出す）．

**正しさの確認**（満たさなければ判定に進まず，原因を調べて記録する）
- 各実行の失敗の無い問のうち 99% 以上で，実機の `selected_sources` が `probe-reach` の出したオフラインの選択（同じ K）と集合として一致する．
- 各実行の `probe_shards` の平均が K と一致し，`probe_recipients` の平均がオフラインの届くデバイスの数の平均（300 問）と 0.01 以内で一致する．
- 単体テストで，flood_score の probe の宛先と `shard_ids` が変わっていないこと．

**環境の揺れの規則**：前後 4 回の確認の処理量と e2e p95 が，全て T4 の同じ条件の 3 回の範囲の [最小 × 0.9, 最大 × 1.1] に入れば，判定の比べる相手は T4 の 3 回の値とする．
1 つでも外れたら，「環境が変わった」と記録し，判定の比べる相手を前後の確認の値（各条件 2 回）に替える（T4 の値は参考として並べる）．flood_score・multi_centroid の 3 回の全条件を流し直すことはしない．

**判定の規則**（T4 と同じ：比べる 2 条件の回ごとの値の範囲が重ならないときだけ「差がある」）
- **H-P1**：parallel 30 で，K = 75 の 3 回の処理量の範囲が flood_score の範囲より上にあり，重ならない．
- **H-P2**：parallel 30 で，K = 75 の 3 回の e2e p95 の範囲が flood_score の範囲より下にあり，重ならない．
- **このイテレーションの結論（K = 75）**：
  - **採用**（centroid_probe は flood_score に代わる，負荷の軽い方式として以後の候補になる）：H-P1 と H-P2 がどちらも成り立ち，かつ parallel 30 の K = 75 の処理量の 3 回の中央値が flood_score の中央値の 1.5 倍以上（T4 の値なら 3.75 問/秒以上）．1.5 倍は，3 回の揺れ（±5%）の 10 倍の大きさで，運用で意味のある差として決めた．
  - **部分的に支持**：H-P1 か H-P2 の少なくとも一方が成り立つが，採用の条件を満たさない．
  - **棄却**：H-P1 と H-P2 がどちらも成り立たない．
- **H-P3**（記録）：上の仮説の規則（K = 75 の処理量が flood_score の 1.5 倍以上なら「シャードの数」，±10% 以内なら「デバイスの数」，それ以外は「分けられない」）．K = 30 の処理量と，`probe_node_s_max` と `probe_s` の差（待ち行列と通信の時間）を解釈に添える．
- K = 30 は判定に使わず，K = 75・30・2（multi_centroid）・150（flood_score）の処理量と e2e p95 の曲線を，Iteration 1 の hit@2 と並べた表で記録する．

**ノイズの見積もり**：T4 の 3 回の幅は処理量で中央値の ±5% 以内，e2e p95 で ±5% 程度（parallel 30 の flood_score で 18.9〜20.6 秒）．この揺れの大きさなら，1.5 倍の差は回の揺れと区別できる．
実機の選択は決定的（クエリの埋め込みは事前計算，FAISS は同じ索引）なので，選ばれる受信箱は回ごとに変わらないはずである．

**期待効果**（推測．判定に使わない）：K = 75 の probe を受けるデバイスは 1 問あたり約 29 台，K = 30 は約 20 台．parallel 30 の処理量は K = 75 で 3.5〜5 問/秒（flood_score の 1.4〜2 倍），K = 30 で 5〜8 問/秒（1 段目の上限 9 問/秒に近づく）．
parallel 30 の e2e p95 は K = 75 で 8〜14 秒．parallel 1 の e2e p50 は 0.15〜0.20 秒（flood_score の 0.076 秒，multi_centroid の 0.120 秒より遅い）．採用か部分的に支持のどちらかになる見込みで，どちらになるかは事前には言えない．

**限界**：有線 LAN・300 問・検索だけ（回答の生成を含まない）．T4 から時間が経った後の比較なので，環境の揺れの確認でしか同時性を担保できない．1 段目の採点は質問者のイベントループの上で直列に動く既存の実装のままで，処理量の上限（約 9 問/秒）はこの実装に依存する．
K は 75・30 の 2 点だけで，問ごとに K を変える打ち切り（Rank-S・Dynamic Shard Cutoff の型）は扱わない．hit@2 は Iteration 1 のオフラインの値（test 2,940 問）を使い，300 問の実機の hit は参考である．

**次の候補**：採用か部分的に支持で，K = 30 の処理量が 1 段目の上限（約 9 問/秒）に張り付くなら，1 段目の採点の高速化（重心の行列を起動時に 1 度だけ numpy にする，または executor で動かす．multi_centroid にも効く）を別のレバーにする．
棄却なら，負荷が「デバイスの数」で決まることになるので，probe を受けるデバイスの数そのものを減らす選び方（受信箱ではなくデバイスを単位に上位を選ぶ）を候補にする．B17 (c) の件名を残す変形は，それらの後に回す．

### 実装・実験（2026-10-14．research-cycle の phase 2）

- 実装を `adbf605` で push した（`CentroidProbeRouter.select_among`，requester の候補だけへの probe と `probe_shards`・`probe_shards_per_device`・`probe_node_s_max` の記録，`atrium probe-reach`，`iter4_chain.sh`・`iter4_specs.txt`（34 実行））．
  既存の flood_score の probe の宛先・内容は変えていない（単体テストで確認）．pytest 237 件・ruff・`mypy src` は通過．`mypy src tests` の 8 件は変更前からあるもの（新規の追加分ではない）．
- `docker info` が `permission denied ... /var/run/docker.sock` で失敗した（ktakahashi は docker グループに無い．B13・B16 と同じ原因で 3 回目）．事前登録の手順 1 に従い，実験を 1 回も流さずに止めた．事前登録の「実験の回数」は消費していない．
- 未実施: `probe-reach`，揺れの確認（前・後），K = 75・K = 30 の各 15 回，正しさの確認．backlog B18 [needs-human] に判断待ちを記録した．

#### 実行の記録（2026-10-14 22:38 〜 2026-10-15 01:24．B18 の A3 の後に再開．数値のみ．判定・解釈は phase 3）

- docker 権限：`docker info` が ok（B18 A3 済み）．通常の `mise run deploy`（毎回 build・push）を含む連続実行 `results/20261014_iter4_load_summary/iter4_chain.sh`（34 実行）を，HEAD `adbf605`（実行中は commit なし）で流した．`ALL DONE` まで約 2 時間 44 分．
- `probe-reach`：`results/20261014_iter4_probe_reach/`（制御点で実行し rsync で取得．placement は `20261014_t4_flood_score_p1_r1`）．300 問で届くデバイスの数の平均は K = 75 が 29.063（26〜30），K = 30 が 19.873（15〜24）．上位 K の再現率は 0.9133・0.8000，hit@2 は 0.87・0.78．test 2,940 問では K = 75 が 29.119，再現率 0.9078，hit@2 0.7612．
- 実行：34/34 が完了．deploy の再試行・飛ばし・流し直しは無し．失敗率の打ち切りは発動せず．失敗は cp30_p30 の 3 回だけ（r1 0.0100 = 3 問，r2・r3 0.0033 = 1 問．全て `ReadError`）．他の 31 実行は失敗率 0．
- 集計：`results/20261014_iter4_load_summary/iter4_summary.py` → `iter4_summary.out`（事前登録の指標・正しさの確認・揺れの規則・判定規則の機械的な適用）．
- 正しさの確認：全 30 回の centroid_probe で，`selected_sources` のオフライン（probe-reach）との一致率は 1.0000（失敗の無い問すべて），`probe_shards` の平均は K と一致（75.000・30.000），`probe_recipients` の平均は 0.01 以内で一致（cp30_p30_r3 の 19.883 が最大の差 0.010 で，他は 0.001 以内）．
- 環境の揺れの規則：前後 4 回の確認は全て T4 の [最小 × 0.9, 最大 × 1.1] の内．flood_score p30 の処理量 pre 2.581・post 2.505，e2e p95 pre 17.30・post 19.11．multi_centroid p30 の処理量 pre 8.396・post 8.155，e2e p95 pre 4.984・post 4.936．→ 比べる相手は T4 の 3 回．
- 主要な数値（3 回の中央値．処理量は問/秒，e2e は秒）：

| 条件 | 処理量 p1 / p4 / p8 / p16 / p30 | e2e p50（p1 → p30） | e2e p95（p30．3 回の幅） | probe p50（p30） | route p50 |
|---|---|---|---|---|---|
| centroid_probe K = 75 | 5.32 / 4.00 / 3.30 / 2.37 / 1.97 | 0.187 → 13.52 | 27.24（22.82〜27.48） | 8.25 | 0.111〜0.114 |
| centroid_probe K = 30 | 5.93 / 4.91 / 4.31 / 3.60 / 2.99 | 0.168 → 9.15 | 16.14（15.95〜17.77） | 5.06 | 0.112〜0.114 |
| flood_score（T4） | 12.83 / 6.48 / 4.72 / 2.95 / 2.50 | 0.076 → 11.4 | 19.05（18.88〜20.60） | 6.7 | 0.0001 |
| multi_centroid（T4） | 8.30 / 8.49 / 8.45 / 8.43 / 8.39 | 0.120 → 3.5 | 4.95（4.93〜5.02） | - | 0.111 |

  - parallel 30 の処理量の 3 回の幅：K = 75 が 1.974〜2.113，K = 30 が 2.868〜3.012，flood_score（T4）が 2.440〜2.585．
  - `probe_node_s_max`（ノードの計算時間の最大）の p50 は K = 75 で 0.0025〜0.0028 秒，K = 30 で 0.0015〜0.0017 秒（parallel 1〜30 を通して）．p95 は K = 75 で 0.003〜0.007 秒，K = 30 で 0.002〜0.007 秒．
  - `shards_per_device` の平均は K = 75 が 2.583，K = 30 が 1.520．300 問の hit@2（実機）は K = 75 が 0.870，K = 30 が 0.780（K = 30 の p30 は失敗の分だけ 0.779〜0.781），flood_score 0.920，multi_centroid 0.483．
- 判定規則の機械的な出力（`iter4_summary.out`．解釈は phase 3）：H-P1 False，H-P2 False，処理量の中央値の比（K = 75 / flood_score）0.790，結論の規則の適用は「棄却」，H-P3 の規則の出力は「分けられない」．
- 異常：`iter4_summary.py` の実行時に numpy の `Mean of empty slice` の警告（原因は未確認．表の数値は有限で，判定の計算には使っていない箇所）．実行・ログ上の他の異常（OOM・容器の異常終了）は確認していない．

### Iteration 4 実行済み（2026-10-15．research-cycle の phase 3．判定：棄却）

**変更**：`experiment.routing` を `centroid_probe`（実機の 2 段目つき．multi_centroid の上位 K の受信箱を持つノードにだけ，その受信箱の `shard_ids` で `/v1/probe` を送る）にした．K = 75（判定の主）と K = 30（記録）．実装 `adbf605`，34 実行は全て HEAD `adbf605`（実行中の commit なし）．
T4 と同じ 300 問・検索だけ・parallel 1/4/8/16/30 × 3 回．事前登録の規則・基準は変えていない．

**正しさの確認と環境の揺れ**（どちらも通過．判定に進める）
- 30 回全てで，失敗の無い問の `selected_sources` がオフライン（`probe-reach`）の選択と 1.0000 一致．`probe_shards` の平均は K と一致，`probe_recipients` の平均とオフラインの差は最大 0.010（cp30_p30_r3）．
- 前後 4 回の揺れの確認は全て T4 の [最小 × 0.9, 最大 × 1.1] の内 → 比べる相手は T4 の 3 回．

**結果と判定**（parallel 30．3 回の値の範囲．規則は「範囲が重ならないときだけ差」）
- **H-P1（処理量で上回る）：不成立**．K = 75 の 1.974〜2.113 問/秒は flood_score（T4）の 2.440〜2.585 より**下**にあり，重ならない．中央値の比 1.975 / 2.498 = 0.790．
- **H-P2（e2e p95 で下回る）：不成立**．K = 75 の 22.82〜27.48 秒は flood_score の 18.88〜20.60 秒より**上**で，重ならない．
- **このイテレーションの結論（K = 75）：棄却**（H-P1・H-P2 とも不成立）．単に「差が無い」のではなく，3 回の範囲が逆向きに重ならないので，**K = 75 は flood_score より処理量が低く，裾の待ち時間も長い**（信号）．
- **H-P3（記録）：規則の出力は「分けられない」**（比 0.790 は 1.5 倍以上でも ±10% 以内でもない）．ただし，下の分析のとおり「シャードの数」（ii）は明確に支持されない（1 問の probe のシャードの数を 150 → 75 に半分にしても処理量は上がらなかった）．
- K = 30（判定に使わない）：処理量 2.868〜3.012（中央値 2.989．flood_score の 1.20 倍）と e2e p95 15.95〜17.77 秒は，どちらも flood_score と範囲が重ならず良い側にある．ただし 1.5 倍には遠く，Iteration 1 の test の hit@2 は 0.690（flood_score 0.804，K = 75 0.761）である．
- 兼ね合いの曲線（parallel 30 の処理量の中央値／e2e p95 の中央値／Iteration 1 の test の hit@2）：K = 150（flood_score）2.50／19.05／0.804，K = 75 1.97／27.24／0.761，K = 30 2.99／16.14／0.690，K = 2（multi_centroid）8.39／4.95／0.440．K について単調ではない（K = 75 が最も遅い）．
- parallel 1 の e2e p50 は K = 75 0.187 秒，K = 30 0.168 秒で，事前の推測（0.15〜0.20 秒）の範囲．flood_score（0.076）・multi_centroid（0.120）より遅い．

**分析：なぜ K = 75 は flood_score より遅いのか**（段ごとの時間 `results/20261014_iter4_load_summary/iter4_timing_breakdown.{py,out}`，接続の数はノードの uvicorn の access log の送信元ポートの数，再試行の数は `requester.log` の `retrying` の行の数）

事実（記録から計算したもの）
1. **ノードの計算は無視できる**．parallel 30 の `probe_s` の中央値は K = 75 で 8.29 秒，そのうち `probe_node_s_max`（ノード内の probe の計算の最大）は 0.003 秒で，残り 8.287 秒（99.9% 超）はノードの計算の外（通信・待ち行列）である．本照会も同じで，2 個の受信箱への `retrieve_s` 3.82 秒のうちノードの計算は数 ms である．
   ノードの計算時間はシャードの数に比例して K = 75 で 0.0025〜0.0028 秒，K = 30 で 0.0015〜0.0017 秒，flood_score（前後の確認）で 0.007〜0.009 秒だが，どれも e2e の 0.1% 未満である．
2. **1 段目の同期の採点（route_s 0.111 秒）は，parallel 30 では単独の律速ではない**．質問者のイベントループを 1 段目の採点が塞ぐ割合（処理量 × route_s の平均）は，K = 75 で 0.22，K = 30 で 0.34 であり，multi_centroid の 0.93（ほぼ飽和）より十分に小さい．
   一方，**parallel 1 では 1 段目の採点が遅さの主因**である（K = 75 の e2e 0.187 秒のうち route_s 0.114 秒．flood_score の e2e 0.077 秒との差 0.110 秒とほぼ同じ）．
3. **待ちは質問者の側の HTTP の扱いの量で決まっている形をしている**．parallel 30 で 1 秒あたりに質問者が処理した HTTP 要求の数（probe ＋ 本照会 2 件）は，flood_score 79.9（2.498 × 32），K = 75 61.3（1.975 × 31.06），K = 30 65.4（2.989 × 21.87）である．
   1 段目の採点が塞いだ残りのループの時間で割ると，flood_score 79.9，K = 75 78.7，K = 30 98.3 要求/秒になり，flood_score と K = 75 はほぼ同じ値になる．K = 75 は 1 問あたりの要求の数を 32 → 31.06 にしか減らさない（受け取るデバイス 29.06 台）ので，要求の扱いの節約はほぼ無く，1 段目の 0.111 秒の分だけ遅くなった，と読める．
4. **同時に処理中の要求の数が増えると，1 要求あたりの扱いの費用が増える**．parallel 1 の flood_score は 12.83 × 32 ≈ 410 要求/秒を処理できたが，parallel 30 では 80 要求/秒である．問ごとのファンアウトがほぼ同じ（K = 75 の 1 問の届くデバイスの数 26〜30）なのに，parallel 30 の `probe_s` は問ごとの届くデバイスの数とほぼ無相関（相関係数 0.01）で，parallel 1 では弱い正の相関（0.10〜0.16．1 デバイスあたり 1〜3 ms）である．待ちは問自身のファンアウトではなく，全体の混み具合で決まる．
5. **接続の作り直しと再試行が parallel 16 以上で急に増える**．ノードの access log の送信元ポートの数（新しい TCP 接続の数の下限）は，parallel 1 では 1 実行で 37〜39（約 9,600 要求をほぼ同じ接続で使い回す）で，flood_score は parallel 4 で 164，8 で 356，16 で 1,662，30 で 1,346〜1,872，K = 75 の parallel 30 は 2,964，K = 30 の parallel 30 は 1,068 である．
   `post_with_retry` の再試行（`ReadError` などの接続のエラー）は parallel 1〜8 では 0〜4 回だが，parallel 16 で 127〜133 回（数えた 2 実行），parallel 30 で 93〜278 回（K = 75・30 の 6 実行．T4 の flood_score の 2 実行も 143〜230 回）起きている．cp30_p30 の失敗 5 問は，この再試行（2 回）を使い切った `ReadError` である．
   質問者の `httpx.AsyncClient` は全ノードで 1 つの接続の池を共有し，`max_connections` = 512（`src/atrium/experiment.py`）で，parallel 30 の同時の要求（flood_score で約 900，K = 75 で約 870，K = 30 で約 600）はこれを超える．
6. ネットワークの帯域は律速ではない（parallel 30 の probe の要求は 1 件約 15 KB で，80 要求/秒でも約 1.2 MB/s．E0 の実測は約 930 Mbit/s）．

推測（上の事実と矛盾しないが，未確認のもの）
- parallel 30 の律速は，**質問者 1 プロセスの HTTP クライアント（イベントループの上の要求の組み立て・応答の解釈と，接続の池の管理）**であり，専門家の CPU ではない．処理量の低下（flood_score の 12.8 → 2.5 問/秒）は「同時に処理中の要求が増えると 1 要求あたりの費用が増える」形をしており，接続の池の管理の費用が池の大きさ・待ち行列の長さとともに増えること，parallel 16 以上での接続の作り直し（池の上限 512 に当たり，空いた接続を閉じて別のノードへ開き直す）が候補である．
  parallel 4・8 で既に処理量が下がり，その時点では接続の作り直しがまだ少ない（164・356）ので，接続の作り直しだけでは p1 → p4 の低下を説明できない．質問者の CPU 使用率・プロファイルは記録していないので，どちらが主かは分けられない．
- したがって，T4 と本イテレーションの「処理量」は，**フェデレーション全体の負荷ではなく，1 台の質問者が同時に扱える HTTP 要求の数を測っている**．専門家の側の負荷（ノードの計算）は flood_score でも 1 問あたり約 10 ms 未満で，30 台に分散している．
- H-P3 の問い（デバイスの数か，シャードの数か）への答えは，「シャードの数ではない．要求の数（≈ 届くデバイスの数）と 1 段目の採点の時間の和に近い」である．事前登録の H-P3 の規則は，1 段目の採点の費用が処理量を下げる場合を想定しておらず，「分けられない」と出た．

**期待との一致・不一致**：事前の推測（K = 75 で 3.5〜5 問/秒，e2e p95 8〜14 秒，採用か部分的に支持）は外れた．外れた理由は，「ノードの probe の仕事量（シャードの数）が負荷を決める」という計画の仮定が誤っていたためで，実際にはノードの計算は e2e の 0.1% 未満だった．
parallel 1 の e2e（0.15〜0.20 秒），「K = 75 でもほぼ全台（29 台）に届く」という見込みは当たった．

**想定外の挙動**：cp30_p30 の 3 回で `ReadError`（再試行を使い切ったもの）が計 5 問．他の 31 実行は失敗 0．T4 の「`ReadError` は出なかった」は，再試行が吸収していたためで，parallel 16 以上では接続のエラー自体は毎回 100 回前後起きている（T4 の flood_score の parallel 30 も 143〜230 回）．
`iter4_summary.py` の `Mean of empty slice` の警告の原因は，T4 の flood_score の結果（`adbf605` より前のコードで記録）が `probe_recipients` を持つが `probe_shards`・`probe_shards_per_device`・`probe_node_s_max` を持たず，`summarize` が空の並びの平均を取るため（`-W error` で T4 の flood_score の実行だけが警告になることを確かめた）．この値は T4 の行では出力・判定に使っていないので，表と判定は影響を受けない．

**学び**
- 「ノードの仕事量（probe するシャードの数）を減らせば処理量が上がる」は，この実験系では成り立たない．ノードの FAISS の検索は 1 シャードで 1 ms 程度で，負荷は質問者の HTTP のファンアウトの扱いで決まる．受信箱がデバイスに散らばった配置で受信箱を単位に候補を絞っても，届くデバイスの数（＝要求の数）は 30 → 29 台にしか減らない．
- 二段の方式は，1 段目の採点（質問者のイベントループの上で同期に 0.111 秒）を足すので，要求の数が十分に減らない限り flood_score より遅くなる．要求の数が 2/3 になった K = 30 で初めて flood_score を 1.2 倍上回った．
- T4 と本イテレーションの「処理量」は，単一の質問者プロセスの HTTP クライアントの能力を測っている．方式間の負荷の比較を論文で主張する前に，この律速を切り分ける必要がある（d0006 の §6.3 の T4 の記述を限定した）．
- 再試行で吸収される接続のエラーは，失敗率に現れない．負荷の実験では `requester.log` の `retrying` の数と，ノードの access log の接続の数も記録すべきである（今回は事後に数えた）．
- 段ごとの時間は，ノード内の時間（`duration_s`）と質問者の側の時間を対で記録すると，「どこで待っているか」を事後に分けられる．`probe_node_s_max` を足したことで今回の切り分けができた．

**限界**
- 質問者の CPU 使用率とプロファイルを記録していないので，「イベントループの CPU」と「接続の池の待ち」のどちらが主かは分けられない．接続の数は送信元ポートの数（使い回されたポートは数えない）による下限である．
- 3 の「要求あたりの費用がほぼ同じ」は 3 点（flood_score・K = 75・K = 30）の算術による整合で，モデルの検定ではない．K = 30 は同時の要求が少ない分だけ 1 要求あたりの費用が小さい（98 要求/秒）と読めるが，未確認．
- 比べる相手は T4（`ffe0880` のイメージ）で，K = 75・30 とはコード（記録の項目の追加）とイメージが違う．揺れの確認 4 回は T4 の範囲に入った．

**次の一手**（backlog B19 [auto-decided]）：Iteration 5 は，負荷の律速が質問者の HTTP クライアントにあるかを確かめるレバー（質問者の接続の持ち方）にする．事前登録の「棄却なら，デバイスを単位に上位を選ぶ方式」は，律速の切り分けの後に回す（律速が質問者の側なら，どの方式の比較もこの律速を測ることになるため）．

## Iteration 3: ヘッダーを除いた本文から公開情報を作り直した RQ-A の測り直し

### 調査・計画（2026-10-14．research-cycle の phase 1）

**レバーの由来**：backlog B14 [auto-decided]（Iteration 2 の H-R1b 支持を受け，公開情報の作り直しを centroid_probe の実機化より先にする）．実装の形と card_sim の扱いは B15 [auto-decided] で決めた．
config.yml の levers 末尾のレバー名を `advert_eval.input: [body_only]` に確定した（設定キーではなく評価 CLI）．実機は使わず，データ準備・ラベル・シャード・既存の Advert・既存の results は作り直さない・消さない．

**コードとデータから確かめたこと**（事実）
- 4 方式の公開情報は全て受信箱の chunk（`content`．`File:` だけを除いたメールの文字列）から作られる．term_sketch は `term_sketch(content)`，centroid_sim は既存の埋め込み（ヘッダー込みの文字列を埋め込んだ `corpus/<inbox>/emb/<inbox>.f16.npy`）の平均，multi_centroid はその k-means（C = 32，種 `experiment.seed`），
  card_sim は `title`（`clean_email` が先頭行の `Subject:` から取った件名）の頻出 40 個の説明文の埋め込みである（`src/atrium/data_enronqa.py` の `card_text`・`term_sketch`・`kmeans_centroids`，`src/atrium/advert_eval.py` の `build_methods`）．
  したがって card_sim はもともと `Sender:`・`Recipients:` を含まず，残る 3 方式が作り直しの対象になる．
- centroid_sim・multi_centroid の作り直しには，全 73,772 通の本文（区切り線より後）の埋め込みが要る．既存の手順では同じ件数のヘッダー込みのメールを制御点の GPU 1 枚で約 20 分で埋め込んだ（journal の「p0004 の実装と退行の確認」）．本文はヘッダーの分だけ短いので，**所要は 20 分以下と見積もる**（推測．arctic-embed-m-v1.5 は 512 トークンで切る）．
  `remote/header_eval.sh` はデータディレクトリを読み取り専用で載せるので，本文の埋め込みはデータディレクトリに保存せず，評価の中で計算してメモリだけに持つ（73,772 × 768 × 4 バイト ≈ 230 MB）．EQ2（`advert-eval`）の所要は 339 秒で，評価全体は 30 分前後の見込み．
- Iteration 2 で，所有者推定の 1,460 通には区切り線の無いメールも本文が空のメールも 0 通だった．全 73,772 通での数は未確認（評価で数える）．
- 既存の関数で足りる：`header_eval.split_header_body`・`owner_surname`・`classify_question`（A 群），`owner_eval.truncate_to_tokens`・`median_token_count`・`owner_metrics`，`cascade_eval.cascade_scores`・`hit_stats`，`advert_eval` の採点の関数．

**調査で分かったこと**（tavily-search．事実と推測を分けて書く）
- 分散検索の資源選択では，データ源の要約（resource description）を内容の標本から作るのが標準である（Callan, "Distributed Information Retrieval", 2000．https://www.cs.cmu.edu/~callan/Papers/ciir00.pdf．query-based sampling で得た少数の文書の語の統計が完全な要約に十分近いという仮説）．
  要約はもともと「中身の語の統計」として定義されており，メールの宛先のような付属情報を含めるかは扱われていない．本文だけから公開情報を作るのは，この定義に近い（推測）．
- Enron のメールを使う著者推定のコーパスは，ヘッダー・署名などの付属情報を全て除いた本文だけにしている（Enron Authorship Verification Corpus，Mendeley Data．https://data.mendeley.com/datasets/n77w7mygwg/1）．除かないと「誰のメールか」を付属情報で当てることになる（Iteration 2 の H-R1b 支持と同じ向き）．
- 埋め込みは名前を強く保持する．Morris et al., "Text Embeddings Reveal (Almost) As Much As Text", EMNLP 2023（https://aclanthology.org/anthology-files/pdf/emnlp/2023.emnlp-main.765.pdf）は，臨床記録の埋め込みから姓の 95%・名の 94% を復元したと報告している．
  重心（多数の埋め込みの平均）に同じことが言えるかは確かめられていない（未確認）．ただ，ヘッダーのアドレスが全メールに入る受信箱では，重心が持ち主の名前の方向に寄りうる．Iteration 2 で埋め込みの 3 方式もヘッダーを除くと持ち主の特定が下がったことと矛盾しない．
- 仮名化の指針（EDPB, "Guidelines 01/2025 on Pseudonymisation", 2025．https://www.edpb.europa.eu/system/files/2025-01/edpb_guidelines_202501_pseudonymisation_en.pdf）は，直接の識別子を除いても準識別子（役職・勤続年数など）で本人に結びつけられる場合があり，その最も直接の対策は準識別子を除くことだと述べる．
  B14 の要レビュー (d)（持ち主が自分の名前を公開情報から除くのは現実的か）について：ヘッダーを除くことは公開情報を作る前の前処理 1 段で済み，持ち主が自分で行える．ただし本文の署名・引用ヘッダーの名前と話題は準識別子として残るので，「名前を除いた」とは言えない（限界）．

**B14 の要レビューへの対応**
- (a) 順序：B14 のとおり，公開情報の作り直しを先にする．centroid_probe の 1 段目は multi_centroid なので，本文だけの multi_centroid を 1 段目にした centroid_probe（K = 75）の hit@2 を参考として同時に出す（実機化の前の見積もりになる）．
- (b) card_sim の件名：残す（B15）．card_sim の公開情報は変わらないので，対照として退行の確認に使う．
- (c) 設定キーか CLI か：CLI（B15）．
- (d) 上の調査のとおり，ヘッダーの除去は持ち主が行える前処理である．除けない運用では EQ2 の値が実態に近い．両方を並べて報告する．

**仮説**
- **H-B1（見つけてもらう度合い）**：term_sketch の test の hit@2 は，本文だけの公開情報で下がり，下がり幅は A 群（持ち主の姓を含む問．757 問）に集まる（Iteration 2 で A 群の hit@2 0.956，それ以外 0.151）．
  埋め込みの 2 方式（centroid_sim・multi_centroid）は，ヘッダーの成分が無くなる分だけ重心が話題に寄るので，A 群以外では下がらない（推測）．
- **H-B2（持ち主の特定）**：本文だけの公開情報では，ヘッダー込みのメール全体（E）からの持ち主の top-1 は下がる（公開情報からアドレスの語・成分が消えるので）．ヘッダーを除いた本文の先頭 28 トークン（E_body_short）からの top-1 は，入力と公開情報が同じ種類の文字列になるので，上がりうる（向きは事前に決めない）．
- **H-B3（RQ-A の兼ね合い）**：EQ2 の H-A2（公開情報を増やすほど hit も持ち主の特定も上がる）は，本文だけの公開情報でも成り立つ．

**単一レバー**：EnronQA の公開情報（term_sketch・centroid_sim・multi_centroid）を作る入力を，**chunk の `content`（ヘッダー込み）から区切り線より後の本文（`Subject:`・`Sender:`・`Recipients:` を含まない）へ**変える．card_sim は件名だけの公開情報なので変えない（対照）．
- 実装：新しい CLI `atrium body-advert-eval`（`src/atrium/body_advert_eval.py`），`scripts/remote/body_advert_eval.sh`，`scripts/tasks/remote.sh` の `body_advert_eval` タスク，`tests/test_body_advert_eval.py`，`docs/d0004_metrics.md` の節の追加．
  同じ実行の中で，ヘッダー込み（既存の chunk と埋め込み）と本文だけの 2 通りの公開情報を作って同じ採点で比べる．既存の `advert-eval`・`owner-eval`・`header-eval`・`cascade-eval` とその出力，config.yaml は変えない．
- 本文の埋め込み：全 73,772 通の `split_header_body(content)` の本文を `ArcticEncoder.encode_texts`（文書側．接頭辞なし）で埋め込み，既存の保存と同じく **fp16 に丸めてから float32 に戻す**（ヘッダー込みの埋め込みとの精度の条件を揃える）．行の順は既存の埋め込みと同じ．データディレクトリには書かない．

**固定する構成**：`dataset: enronqa`，公開情報の大きさ（件名 40，T = 200，C = 32．dev で選び直さない），m = 2，k-means の種（`experiment.seed`），test 2,940 問とそのクエリ埋め込み，所有者推定のメール 1,460 通（EQ2・T2・Iteration 2 と同じ抜き出し．種 12），
E_body_short の切り詰めの長さ 28 トークン（Iteration 2 と同じ規則で求める），flood_score（既存のヘッダー込みの埋め込み）と centroid_probe の K = 75．ラベル・シャードは変えない．

### 事前登録（2026-10-14．実装の後，実行の前に push する．結果を見て変えない）

**評価する量**（4 方式 × 公開情報 2 通り（`full`：ヘッダー込み，`body_only`：本文だけ））
- test 2,940 問の hit@1・hit@2（95% ブートストラップ区間），全体・A 群（`classify_question` が A を返す問．持ち主の姓を単語として含む）・A 以外（B+C）のそれぞれ．
- 所有者の特定（1,460 通）の top-1（区間）と AUC：入力 E（EQ2 と同じヘッダー込みのメール全体の既存の埋め込み．term_sketch はその文字列），E_body_short（Iteration 2 と同じ），参考に E_body（本文の全体）．
- 差（`body_only` − `full`）は，同じ質問・同じメールの組で対にしたブートストラップ（1,000 回．種は `experiment.seed`．問またはメールの番号を復元抽出して差の平均を取る）の 95% 区間で示し，
  区間の上端 < 0 を「下がる」，下端 > 0 を「上がる」，それ以外を「差がはっきりしない」とする．
- H-A2 の曲線（EQ2 と同じ大きさの候補．term_sketch の T ∈ {10, 20, 50, 100, 200}，multi_centroid の C ∈ {2, 4, 8, 16, 32}）の test の hit@1・所有者 top-1（E）と，大きさとのスピアマンの順位相関を `body_only` で出す．card_sim は `full` と同じ値になる．
- 参考（判定に使わない）：本文だけの multi_centroid を 1 段目にした centroid_probe（K = 75）の hit@1・hit@2，公開情報の大きさ（バイト），term_sketch の上位 20 語・200 語に持ち主の姓が入る受信箱の数と card_sim の説明文に持ち主の姓が入る受信箱の数（`full`・`body_only`），
  全 73,772 通のうち区切り線の無いメール・本文が空のメールの数（区切り線が無ければ全体を本文とし，本文が空ならそのメールは本文だけの公開情報の計算から除く．除いた数が全体の 1% を超えたら限界に書く）．

**退行の確認**（一致しなければ判定に進まず，原因を調べて記録する．許容は 5e-4，term_sketch だけ 2e-3（B8））
- `full` の hit@1・hit@2・所有者 top-1（E）・AUC が EQ2（`results/20261009_eq2_advert_eval/metrics.json`）と一致する．基準：hit@2 は card_sim 0.1527，term_sketch 0.3592，centroid_sim 0.3228，multi_centroid 0.4401．所有者 top-1 は 0.1685，0.4247，0.2842，0.5267．
- `full` の E_body_short の top-1 が Iteration 2（`results/20261014_iter2_header_eval/metrics.json` の `subset.E_body_short`）と一致する（card_sim 0.0342，term_sketch 0.2185，centroid_sim 0.0836，multi_centroid 0.1075）．
- `full` の centroid_probe（K = 75）の hit@2 が Iteration 1（`results/20261014_iter1_cascade_eval/metrics.json`）の 0.761 と一致する．
- card_sim の `body_only` の全ての値が `full` と完全に一致する（公開情報を変えていないことの確認）．
- 本文の埋め込みの行数が既存の埋め込みの行数と受信箱ごとに一致する．

**判定の規則**
- **H-B1**：方式ごとに，全体と A 以外の hit@2 の差の区分（下がる・上がる・差がはっきりしない）を記録する．term_sketch で「全体は下がる，かつ A 以外は差がはっきりしない」なら H-B1 の term_sketch の部分を支持とする．
- **H-B2**：方式ごとに，E と E_body_short の所有者 top-1 の差の区分を記録する（向きは事前に決めない）．
- **H-B3**：EQ2 の H-A2 と同じ規則（term_sketch・multi_centroid は `body_only` の曲線，card_sim は `full` の値で，大きさと hit@1 の順位相関と，大きさと所有者 top-1（E）の順位相関がどちらも正なら，その方式で単調な兼ね合いがある．3 方式全てで支持，どれでもなければ反証，それ以外は部分的に支持）．
- **このイテレーションの結論（成功条件）**：最良の公開情報の方式 multi_centroid（centroid_probe の 1 段目）について，
  - **採用**（本文だけの公開情報を以後の既定の候補にする）：hit@2 の差の 95% 区間の下端が −0.03 より上（見つけてもらう度合いをほぼ失わない），かつ E_body_short の所有者 top-1 の差の区間の上端が 0 より下（ヘッダーを除いた本文からも持ち主を当てにくくなる）．
  - **部分的に支持**：どちらか一方だけが成り立つ．
  - **棄却**：どちらも成り立たない．
  - 非劣性の幅 0.03 は，EQ2 の hit@2 の区間の半幅（約 ±0.018）の 1.5 倍強で，対にした差の区間は単独の区間より狭い見込み（推測）．
  - どの結論でも，`d0006_research_overview.md` の RQ-A の数値に「ヘッダーを除いた公開情報での値」を並べて書く．採用でもシャードの公開情報は自動では作り直さない（`data.enronqa` に入力の指定を足す config.yaml の形式の変更になるので，B15 の要レビューとして確認する）．

**ノイズの見積もり**：オフラインの評価で流し直しの揺れは無い．k-means は faiss の CPU 実装で種を固定している．本文の埋め込みは GPU の計算順の違いで 1e-3 程度の値の揺れがありうるが，評価は 1 回だけなので結果を固定する．
hit@2 の 95% 区間の半幅は 2,940 問で約 ±0.018，A 群（757 問）で約 ±0.02〜0.03，所有者 top-1 は 1,460 通で約 ±0.02〜0.025．term_sketch の値は文字列のハッシュの種で ±0.002 揺れる（B8．PYTHONHASHSEED は固定しない）．

**期待効果**（推測．判定に使わない）：term_sketch の hit@2 は 0.359 → 0.20〜0.28（A 群の 0.956 が大きく下がり，A 以外の 0.151 は同程度）．multi_centroid の hit@2 は 0.440 → 0.40〜0.47．
所有者 top-1（E）は 3 方式とも下がる（multi_centroid 0.527 → 0.35〜0.45）．E_body_short の所有者 top-1 は multi_centroid で 0.108 → 0.10〜0.16 で，「採用」より「部分的に支持」の可能性が高い．

**実行**（実装・テスト・push の後に 1 回だけ．所要 30 分前後の見込み．制御点の GPU 1 枚）：`bash scripts/tasks/remote.sh body_advert_eval 20261014_iter3_body_advert_eval 20261009_eq2_advert_eval`
（Iteration 2・Iteration 1 の metrics.json を既定の引数で読む）．出力は `results/20261014_iter3_body_advert_eval/`（`metrics.json`，`analysis_report.md`）．本文・本文の埋め込みは results/ と git に入れない．

**限界**：メール先頭のヘッダーだけを除き，本文の中の引用ヘッダー（`From:`・`To:`）と署名の人名は残る（公開情報にも名前が残りうる）．card_sim は件名を残すので，件名の中の名前は除かれない．
質問の側（A 群）の人名は変えない．flood_score の受信箱の埋め込みはヘッダー込みのまま（probe はメールそのものとの照合で，公開情報ではない）．公開情報の大きさは EQ2 で選んだ値に固定し，本文だけの公開情報で dev から選び直さない．

**次の候補**：採用・部分的に支持なら，centroid_probe の実機化（backlog B11）で 1 段目に使う公開情報をどちらにするかを，本イテレーションの参考の centroid_probe の値で決める．

### 実行の要約（2026-10-14．`results/20261014_iter3_body_advert_eval/`．数値のみ．判定・解釈は phase 3）

- 実装 commit `e57ab75`・事前登録 `6ead387`・結果 `8ac3d38`．実験は 1 回だけ（1,332 秒）．docker 権限不足で一度止まった（backlog B16．人間が `publish_images` を実行して再開）．
- 退行の確認：22 項目中 22 項目が通過．最大差は term_sketch の full の所有者 top-1（E）の +1.37e-3（許容 2e-3）．card_sim の body_only は full と完全に一致．本文の埋め込みの行数は受信箱ごとに一致．区切り線なし・本文空は 0 通．
- hit@2（full → body_only．差は対にしたブートストラップの 95% 区間）：multi_centroid 0.440 → 0.347（−0.093 [−0.110, −0.076]），A 以外 0.368 → 0.318（−0.050 [−0.068, −0.034]）．term_sketch 0.359 → 0.328（−0.031 [−0.038, −0.023]），A 以外 0.152 → 0.147（−0.005 [−0.011, +0.001] unclear），A 群 0.956 → 0.851．
  centroid_sim 0.323 → 0.227（−0.096）．card_sim 0.153（差 0）．参考の centroid_probe（K = 75）0.761 → 0.751（−0.011 [−0.021, +0.000] unclear）．
- 所有者 top-1（E → E_body_short）：multi_centroid E 0.527 → 0.420（−0.107），E_body_short 0.108 → 0.120（+0.012 [−0.003, +0.027] unclear）．term_sketch E 0.426 → 0.314（−0.112），E_body_short 0.218 → 0.197（−0.022 [−0.031, −0.013] lower）．
  multi_centroid の E_body（参考）0.447 → 0.486（+0.038 higher）．
- 持ち主の姓が term_sketch の上位 20 語に入る受信箱：full 132 → body_only 119（150 中）．
- 事前登録の判定規則の出力：H-B1 True，H-B3 supported（term_sketch・multi_centroid とも単調），multi_centroid の結論は `keeps_hit` False・`hides_owner` False → reject（hit@2 差の下端 −0.110 < −0.03，E_body_short の差の上端 +0.027 > 0）．

### Iteration 3 実行済み（2026-10-14．research-cycle の phase 3．判定：棄却）

**変更**：EnronQA の公開情報（term_sketch・centroid_sim・multi_centroid）を作る入力を，ヘッダー込みの chunk から区切り線より後の本文（Subject なし）へ変えた（`atrium body-advert-eval`，実装 `e57ab75`，事前登録 `6ead387`，結果 `8ac3d38`）．
card_sim は対照として変えていない．シャードの公開情報・ラベル・config.yaml は変えていない．評価は 1 回だけ（docker 権限の停止 B16 は評価の開始前で，回数を消費していない）．

**結果と判定**（事前登録の規則のまま．基準は変えていない）
- 退行の確認：22/22 通過（最大の差は term_sketch の full の所有者 top-1（E）の +1.37e-3 で，B8 の許容 2e-3 の中）．card_sim の body_only は full と完全に一致し，本文の埋め込みの行数も一致した．区切り線なし・本文空は 0 通で，限界の条件（1% 超）には当たらない．
- **このイテレーションの結論（multi_centroid）：棄却**．
  - 見つけてもらう度合い：hit@2 0.440 → 0.347，差 −0.093 [−0.110, −0.076]．区間の下端は非劣性の幅 −0.03 を大きく下回り，区間の上端も 0 より下（はっきり下がる）．差の大きさは区間の半幅（±0.017）の約 5 倍である．
  - 持ち主の特定（E_body_short）：0.108 → 0.120，差 +0.012 [−0.003, +0.027]．区間が 0 をまたぐので「差がはっきりしない」で，「当てにくくなる」（上端 < 0）は成り立たない．点推定はむしろ上向きである．
- **H-B1：term_sketch の部分は支持**（全体 −0.031 [−0.038, −0.023] は下がる，A 以外 −0.005 [−0.011, +0.001] は差がはっきりしない）．下がり幅は A 群（0.956 → 0.851，−0.106）に集まった．
  **埋め込みの 2 方式についての予想（A 以外では下がらない）は外れた**：A 以外の hit@2 は multi_centroid −0.050 [−0.068, −0.034]，centroid_sim −0.015 [−0.026, −0.005] で，どちらも下がった（判定の規則の対象ではなく，記録）．
- **H-B2（記録．向きは事前に決めていない）**：E からの top-1 は 3 方式ともはっきり下がる（term_sketch −0.112，centroid_sim −0.102，multi_centroid −0.107．区間はどれも上端 < −0.08）．
  E_body_short からは term_sketch だけ下がり（−0.022 [−0.031, −0.013]），centroid_sim（−0.010）と multi_centroid（+0.012）は差がはっきりしない．参考の E_body では multi_centroid が**上がる**（0.447 → 0.486，+0.038 [+0.016, +0.060]）．
- **H-B3：支持**．本文だけの公開情報でも，大きさと hit@1・所有者 top-1（E）の順位相関は term_sketch 0.90・1.00，multi_centroid 1.00・1.00，card_sim（full の値）1.00・1.00 で，3 方式とも正である．EQ2 の H-A2（単調な兼ね合い）は，公開情報からヘッダーを除いても成り立つ．
- 参考の centroid_probe（K = 75）：hit@2 0.761 → 0.751，差 −0.011 [−0.021, +0.000]（差がはっきりしない．A 群だけ −0.017 で下がる）．

**分析**
- **ノイズと信号**：オフラインの評価で流し直しの揺れは無く，揺れは問・メールの標本による区間と term_sketch のハッシュの種（±0.002．B8）だけである．multi_centroid の hit@2 の差（−0.093）と E からの top-1 の差（−0.107）は，対にした区間がどちらも 0 から 0.07 以上離れており信号である．
  E_body_short の multi_centroid（+0.012）・centroid_sim（−0.010），centroid_probe（−0.011）は区間が 0 をまたぎ，ノイズと区別できない．term_sketch の A 以外の −0.005 は B8 の揺れの 2 倍強だが区間が 0 を含む．
- **因果として言えること**：単一レバー（公開情報の入力からヘッダーの 3 行を除く）で，multi_centroid の見つけてもらう度合いが 0.09 下がり，ヘッダー込みのメール（E）からの持ち主の特定が 0.11 下がった．ヘッダーを除いた本文（E_body_short）からの持ち主の特定は下がらなかった．
  事前の期待（hit@2 は 0.40〜0.47，E_body_short は 0.10〜0.16 で「部分的に支持」）のうち，E_body_short は期待の範囲に入り，hit@2 は期待より下に外れた．
- **埋め込みの方式が A 以外の問でも下がった理由（推測．未確認）**：このレバーは `Sender:`・`Recipients:` のアドレスと同時に `Subject:` の件名も除いている（B12 の定義）．件名は話題の要約であり，重心を話題の側に寄せていた可能性がある．
  また，A 以外の問（B 群）は持ち主以外の相手の名前を含むことがあり，ヘッダーの相手のアドレスがそれと一致していた可能性もある．どちらの寄与かは今回の結果からは分けられない（件名だけを残す変形を測っていない）．
- **兼ね合いの曲線の上での位置（点推定．曲線の点には区間が無い）**：multi_centroid の本文だけの C = 32（hit@1 0.268，所有者 top-1（E）0.420）は，ヘッダー込みの C = 8（0.253，0.395）と C = 16（0.289，0.436）の間にあり，ヘッダー込みの曲線とほぼ同じ線の上に乗る．
  multi_centroid にとってヘッダーの除去は，兼ね合いの線そのものを良くするのではなく，公開情報を小さくしたのと同じ向きに線の上を動かした，と読める．
  term_sketch では，本文だけの T = 50（0.231，0.286）がヘッダー込みの T = 10（0.232，0.415）と同じ hit@1 で所有者 top-1 が 0.13 低く，ヘッダーの除去で線そのものが良い側に動いた．term_sketch のヘッダー込みの所有者の特定は，ヘッダーのアドレスの語に強く依存していた（Iteration 2 の H-R1b と同じ向き）．
- **どの入力を持つ相手を想定するか**：ヘッダー込みのメール（E）を手にした相手は `Recipients:` から持ち主を直接読めるので，E からの持ち主の特定が下がったことは，現実の露出の減り方を表さない．
  ヘッダーを除いた本文を手にした相手（E_body_short・E_body）に対しては，本文だけの公開情報は持ち主を隠さず，multi_centroid の E_body ではむしろ当てやすくなる（公開情報と入力が同じ種類の文字列になるため．推測）．
- **ヘッダーを除いても名前は残る**：持ち主の姓が term_sketch の上位 20 語に入る受信箱は 132 → 119（150 中），全 200 語では 141 → 135 である．持ち主の姓の大半は本文（署名・引用ヘッダー）から来ており，ヘッダーの除去は名前の除去にならない．A 群の term_sketch の hit@2 が 0.851 と高いまま残るのも同じ理由と読める．
- **centroid_probe は 1 段目の公開情報の変化に強い**：1 段目の multi_centroid の hit@2 が 0.093 下がっても，K = 75 の二段では差 −0.011（区間は 0 を含む）にとどまった．正解が上位 75 に入っていれば，2 段目の probe（ヘッダー込みの埋め込み）で取り戻せるためである．
- 想定外の挙動（発散・OOM・言語の崩れ）は無い．所要 1,332 秒（見込みの 30 分前後の中）．

**学び**
- 「公開情報からヘッダーを除く」は，multi_centroid では見つけてもらう度合いを 0.09 失う一方で，ヘッダーを除いた本文からの持ち主の特定は減らさない．持ち主の名前は本文（署名・引用ヘッダー）に残るので，前処理 1 段の除去は露出の対策として弱い．準識別子を除く対策（EDPB の指針）には本文の中の名前の除去まで要る．
- 持ち主の特定を「ヘッダー込みのメール全体（E）」で測ると，ヘッダーの除去の効果を過大に見積もる．E を持つ相手はヘッダーから持ち主を直接読めるので，露出の評価にはヘッダーを除いた入力（E_body_short・E_body）を使う方がよい．
- 公開情報の除去の効果は方式で違う．語のスケッチでは兼ね合いの線が良くなり，重心の方式では線の上を動くだけだった．「何を除くか」の比較は，同じ大きさではなく兼ね合いの曲線どうしで比べる必要がある．
- 単一レバーとしての「ヘッダー」には件名も含めたので，件名の寄与とアドレスの寄与が混ざっている．名前の寄与だけを確かめたいなら，件名を残しアドレスだけを除く変形が要る．

**限界**
- 曲線の点（C・T ごと）には区間が無く，兼ね合いの線の比較は点推定である．
- 件名とアドレスの寄与を分けていない．本文の中の引用ヘッダー・署名の名前は残る．card_sim の件名の名前（31/150 の受信箱）も残る．
- 本文だけの公開情報の大きさは dev から選び直していない（事前登録どおり EQ2 の値に固定）．
- term_sketch の値は ±0.002 の揺れと退行の許容 2e-3 を持つ（B8）．

**RQ-A の主張への含意と記述の訂正**
- EQ2 の H-A2（公開情報を増やすほど見つけてもらう度合いも持ち主を当てられる度合いも上がる）は，ヘッダーを除いた公開情報でも成り立つ（H-B3 支持）．RQ-A の中心の主張は残る．
- ただし数値はヘッダーに依存していた．multi_centroid の hit@2 0.440 は本文だけでは 0.347，term_sketch の 0.359 は 0.328 であり，d0006 の §6.3 の表はヘッダー込みの公開情報の値であることを明記し，本文だけの値を並べた（事前登録のとおり）．
  あわせて，§6.3 の限界の「ヘッダーを除いて作り直したときの hit と持ち主の特定は未測定」を，今回の結果に書き換え，持ち主の姓の由来（ヘッダーより本文が多い）を追記した．journal の EQ2 の節に注記を足した（既存の値は変えていない）．
- **B15 の「採用でもシャードを作り直さない」の扱い**：判定は棄却なので，シャードの公開情報はヘッダー込みのまま既定とし，作り直さない．`data.enronqa` に入力の指定を足す config.yaml の形式の変更も要らなくなった．B15 の要レビューのうち，この点は閉じる（件名を除いた card_sim の変形の問いは残る）．

**次の一手**（backlog B17 [auto-decided]）：Iteration 4 は centroid_probe の実機化（backlog B11 の内容）．1 段目の公開情報は既存のシャードのヘッダー込みの multi_centroid（K = 75）を使う．
本文だけの公開情報は，K = 75 の二段で hit@2 が −0.011（区間は 0 を含む）しか変わらないが，持ち主の特定を減らさず，シャードの作り直しも要るので，実機化の 1 段目には使わない．

## Iteration 2: T2 の入力からヘッダーを除いた持ち主推定の測り直し

### 調査・計画（2026-10-14．research-cycle の phase 1）

**レバーの由来**：backlog B10 の [human-decided 2026-10-14]（外部レビューの R1・R2 を Iteration 1 の後に行う）と B11 [auto-decided] による．config.yml の levers 末尾に `owner_eval.input`（R1）を追記した．
実機は使わず，データ準備・ラベル・シャード・公開情報（Advert）は作り直さない．

**コードとデータから確かめたこと**（事実）
- EnronQA のメールの文字列は `Subject: …` `Sender: …` `Recipients: [...]` `File: …` の各行，区切り線 `=====================================`，本文の順に並ぶ（`tests/test_data_enronqa.py` の `RAW`）．
  `clean_email` は `File:` の行だけを除くので，受信箱の本文（`content`）・埋め込み・公開情報（term_sketch の語の文書頻度）は，`Subject:`・`Sender:`・`Recipients:` の行を含んで作られている．
- T2 の E_short（`owner_eval.py`）は，この本文を先頭から 28 トークンに切ったものである．28 トークンはヘッダーの 3 行でほぼ埋まると見込まれる（Recipients が 1 件でも `Subject:`・`Sender:` の行と合わせて 20 トークン前後．未計測）．
- 重複の検出（`write_questions_files`）は既に `text.split(HEADER_SEPARATOR, 1)[-1]` で区切り線より後だけを使っており，リポジトリ内に「区切り線より前をヘッダーとする」定義が既にある．
- term_sketch は語を `[a-z0-9]+` に分けるので，`stephanie.panus@enron.com` は `stephanie`・`panus`・`enron`・`com` になる．持ち主のアドレスはほぼ全てのメールの `Sender:` か `Recipients:` にあるので，文書頻度の上位に入りうる（未計測．これを (a) で数える）．

**調査で分かったこと**（tavily-search．事実と推測を分けて書く）
- EnronQA の論文（Ryan et al., "EnronQA: Towards Personalized RAG over Private Documents", arXiv:2505.00263, 2025．https://arxiv.org/html/2505.00263v1）は，質問の生成を「10 通の中から 1 通を特定できるほど具体的」になるよう最適化したため，質問が**メール中の特定の実体を名指しする必要があった**と書き，BM25 の Recall@5 が 87.5 と高いのは質問とメールの語の重なりが大きいためと述べている．
  R2（質問文の人名による見つけやすさの水増し）は，データセットの作り方から起こりうる．人名を含む質問の割合は論文に書かれていない（未確認．本イテレーションで数える）．
- Enron のメールを使う著者推定・本文の研究では，ヘッダー・引用・機械的な定型文を除く前処理が一般的である（EnronSent，Styler 2011．https://www.colorado.edu/ics/sites/default/files/attached-files/01-11_0.pdf は引用と機械生成の文を状態機械で除いた．Enron Authorship Verification Corpus，Mendeley Data．https://data.mendeley.com/datasets/n77w7mygwg/1 も同じ前処理を全文書に適用している）．
  ヘッダーを残したまま「本文から持ち主を当てる」と，文体や話題ではなくアドレスで当てることになる，というのが外部レビュー R1 の懸念であり，これらの前処理の慣行と同じ向きである（推測．本研究のデータで (b) によって確かめる）．
- 本文の中にも，転送・返信の引用ヘッダー（`-----Original Message----- From: … To: …`）と署名に人名が残る（EnronSent が除いた対象）．本イテレーションはメール先頭のヘッダーだけを除き，引用・署名は残す（限界に書く）．

**仮説**
- **H-R1a**：term_sketch の特徴語（受信箱ごとの上位の語）の上位は，ヘッダーにしか現れない語（アドレス・人名・ドメイン）が多くを占める．
- **H-R1b**：T2 で term_sketch の E_short（0.543）が Q（0.292）や E（0.427）より高かったのは，E_short の 28 トークンがヘッダー（持ち主のアドレス）で占められ，それが特徴語と一致したためである．ヘッダーを除いた本文の先頭 28 トークン（E_body_short）では，term_sketch の持ち主の top-1 は大きく下がる．
  埋め込みの 3 方式（card_sim・centroid_sim・multi_centroid）は，T2 で既に「E_short の方が低い」であり，ヘッダーの除去で判定は変わらないと予想する（推測）．
- **H-R2**：人名を含む質問は，含まない質問より見つけやすい（flood_score の hit@2 0.804 の一部は名前の一致による）．

**単一レバー**：T2（`atrium owner-eval`）の短い入力を，**「本文（ヘッダー込み）の先頭 28 トークン（E_short）」から「区切り線より後の本文の先頭 28 トークン（E_body_short）」へ**変える．
- 実装：`src/atrium/header_eval.py`（新規．`owner_eval` の `median_token_count`・`truncate_to_tokens`・`owner_metrics`・`compare_inputs` と `cascade_eval` の採点を再利用する）と CLI の `atrium header-eval`，`scripts/tasks/remote.sh` の `header_eval` のタスク．
  既存の `owner-eval`・`advert-eval`・`cascade-eval` とその出力は変えない．`config.yaml` は変えない．
- (a) の特徴語の集計と R2 の集計は，同じ CLI の追加の出力として出す（判定の対象は下のとおり）．

**固定する構成**：`dataset: enronqa`，EQ2 で選んだ公開情報の大きさ（件名 40，T = 200，C = 32．ヘッダー込みで作った既存の Advert のまま），所有者推定のメール 1,460 通（EQ2・T2 と同じ抜き出し．種 12），test 2,940 問，
切り詰めの長さは T2 と同じ 28 トークン（test の質問のトークン数の中央値．arctic-embed-m-v1.5 のトークナイザ），E_body_short の埋め込みは T2 の E_short と同じく文書側（接頭辞なし）．m = 2，centroid_probe の K = 75．

### 事前登録（2026-10-14．実装の後，実行の前に push する．結果を見て変えない）

**「ヘッダー」の範囲（B11 の要レビュー．backlog B12）**：区切り線（`HEADER_SEPARATOR`）より前の全行（`Subject:`・`Sender:`・`Recipients:`．`File:` は既に除かれている）をヘッダーとし，**判定に使う E_body_short は `Subject:` を含めない**．
理由：(1) リポジトリの既存の定義（重複の検出の `split(HEADER_SEPARATOR, 1)[-1]`）と同じにできる．(2) R1 の問いは「書かれた中身ではなく，メールの付属情報で持ち主を当てているか」であり，件名も送信者が付ける付属情報で，返信・転送で受信箱をまたいで同じものが繰り返される．
(3) card_sim の公開情報は件名そのもの（`card_text`）なので，件名を本文に含めると card_sim に，アドレスが term_sketch に与えたのと同じ種類の有利さを与える．
参考として，件名の行の値＋本文の先頭 28 トークン（E_subj_short）も出すが，判定には使わない．
区切り線の無いメールは文字列全体を本文とし（既存の定義と同じ），その通数を出す．1,460 通の 1% を超えたら限界に書く．

**評価する入力**（4 方式：card_sim・term_sketch・centroid_sim・multi_centroid．同じ採点の関数）
- 判定に使う：Q（test の質問文），E_short（T2 と同じ．ヘッダー込みの先頭 28 トークン），E_body_short（ヘッダーを除いた本文の先頭 28 トークン）．
- 参考：E_body（ヘッダーを除いた本文の全体を文書側で埋め込み直したもの．埋め込みのモデルの上限で切れる），E_subj_short．
- 本文が空（トークン 0）になるメールは，E_body_short・E_body・E_subj_short と，判定で比べる E_short の両方から除き（同じ部分集合で対にして比べる），その通数を出す．退行の確認は 1,460 通の全体で行う．

**退行の確認**（一致しなければ判定に進まず，原因を調べて記録する）
- 1,460 通の全体で，Q の top-1，E の top-1・AUC，E_short の top-1・AUC が T2 の `results/20261014_t2_owner_eval/metrics.json` と一致する．許容は 5e-4，**term_sketch だけは 2e-3**（B8）．
  基準：E_short の top-1 は card_sim 0.0740，term_sketch 0.5432，centroid_sim 0.1651，multi_centroid 0.2110．切り詰めの長さが 28 であること．
- R2 の集計：群ごとの hit@1・hit@2 を問の数で重みづけて合わせた値が，全 test の値（flood_score 0.7221/0.8041，multi_centroid 0.3486/0.4401，centroid_probe K = 75 の 0.688/0.761．Iteration 1 の metrics.json の値）と 5e-4 以内で一致する．

**判定の規則**（95% ブートストラップ信頼区間．種は experiment.seed．T2 と同じ関数）
- **H-R1b（主判定．term_sketch）**：E_body_short と E_short（同じ部分集合）の top-1 を比べる．
  - **支持**：E_body_short の区間の上端が E_short の区間の下端より下，かつ E_body_short と Q の比較（T2 の H-O1 の 3 区分）が「higher」でない（T2 の term_sketch の結論「同じ長さでも，メール本文の方が持ち主を当てやすい」はヘッダーに依存していた）．
  - **部分的に支持**：E_body_short の区間が E_short より下だが，Q との比較は「higher」のまま（ヘッダーは寄与したが，本文だけでも質問文より当てやすい）．
  - **棄却**：E_body_short と E_short の区間が重なる（ヘッダーは T2 の term_sketch の値の主因ではない）．
- 埋め込みの 3 方式は，E_body_short と Q の H-O1 の 3 区分と，E_short からの差を記録する（判定は付けない）．
- **H-R1a（特徴語．記述と閾値）**：受信箱ごとの term_sketch の上位 20 語と上位 200 語のうち，「ヘッダー依存の語」（その受信箱で，区切り線より後の本文だけで数えた文書頻度が，ヘッダー込みの文書頻度の半分未満の語）の割合を，150 受信箱で平均する．
  上位 20 語の平均の割合が 0.25 以上なら「特徴語の上位はヘッダーに多くを占められる」とする．
  参考として，全メールの `Sender:`・`Recipients:` のアドレスから取った語を，ドメインの語（@ より後）とアドレスの名前の語（@ より前．3 文字以上，英語の機能語を除く）に分けた割合，持ち主の姓（受信箱の名前の `-` より前）が上位 20 語に入る受信箱の数，語の重み（文書頻度の割合）で重みづけた割合を出す．
- **H-R2（追加の集計）**：test の質問を 3 群に分ける．(A) 持ち主の姓（受信箱の名前の `-` より前．3 文字以上）を単語として含む（大文字小文字を区別しない），(B) A でなく，大文字で始まる語のうち小文字にするとアドレスの名前の語の集合に入るものを含む，(C) どちらでもない．
  flood_score・multi_centroid・centroid_probe（K = 75）について群ごとの n・hit@1・hit@2 と区間を出す（参考に term_sketch も）．
  方式ごとに，(A ∪ B) の hit@2 の区間の下端が C の区間の上端より上なら「名前を含む問の方が見つけやすい」と書く．B で一致した語の上位 30 個を出力し，人名でない語の誤検出を目で確かめられるようにする．
- **このイテレーションの結論**は H-R1b の 3 区分とする（成功・失敗ではなく，T2 と EQ2 の記述を書き直すかどうかを決める確認である）．支持・部分的に支持なら T2 の節と EQ2 の「持ち主を当てることの方に役立つ」の term_sketch の記述を訂正する．

**ノイズの見積もり**：オフラインの評価で流し直しの揺れは無い．持ち主の top-1 の 95% 区間の半幅は 1,460 通で約 ±0.025（T2 の term_sketch の E_short は [0.515, 0.568]）．term_sketch の採点は文字列のハッシュの種で揺れる（Q の top-1 ±0.001，E の top-1 ±0.002．B8）．
term_sketch の上位の語は同じ文書頻度の語の並びがハッシュの種で変わるので，上位 20・200 語の境界の語が入れ替わりうる（H-R1a の割合が受信箱ごとに 1/20 程度動きうる）．PYTHONHASHSEED は固定しない（B8 の追認）．

**期待効果**（推測．判定に使わない）：term_sketch の E_body_short は 0.25〜0.40 に下がり，Q（0.292）と区間が重なる（H-R1b 支持）．埋め込みの 3 方式の E_body_short は E_short と同程度か少し上がる（ヘッダーで切り詰めの枠を使わなくなるため）．
特徴語の上位 20 語には `enron`・`com` と持ち主の姓・名が入る受信箱が多い．人名を含む質問（A ∪ B）は半数以上で，flood_score の hit@2 は C より高い．

**実行**（実装の後，push してから 1 回だけ．所要は T2 と同程度の数分の見込み）：`bash scripts/tasks/remote.sh header_eval 20261014_iter2_header_eval 20261009_eq2_advert_eval`．出力は `results/20261014_iter2_header_eval/`（`metrics.json`，`analysis_report.md`）．本文は results/ と git に入れない（p0004 §2.3）．B の一致語は語だけを出す．

**限界**：メール先頭のヘッダーだけを除き，本文の中の引用ヘッダー（`From:`・`To:`）と署名の人名は残る．E_body_short の 28 トークンにも引用の人名が入りうる．
公開情報（Advert）はヘッダー込みのまま作り直さない（持ち主の側がヘッダーを除いて公開情報を作る変形は別のレバー）．R2 の名前の検出は規則による近似で，固有表現の抽出器は使わない．
term_sketch の値は ±0.002 の揺れと退行の許容 2e-3 を持つ（B8）．

**次の候補**：H-R1b が支持なら，公開情報（term_sketch・multi_centroid）をヘッダーを除いた本文から作り直し，EQ2 の hit と所有者の特定を測り直す（term_sketch は文字列だけで作り直せるが，multi_centroid は本文の埋め込みの計算し直しが要る．ラベルは変わらない見込み．要確認）．その後に backlog B11 の centroid_probe の実機化．

### 実行の要約（2026-10-14．`results/20261014_iter2_header_eval/`．数値のみ．判定・解釈は phase 3）

実行は 1 回（`remote.sh header_eval`．イメージの `/etc/atrium-git-head` は `c817f02cbabd-dirty`．dirty は `.claude/` 配下の差分による）．所要 70.7 秒．
n_inboxes 150，n_test 2,940，n_owner_probes 1,460，切り詰め 28 トークン，空の本文 0 通，区切り線なし 0 通，対にした部分集合 1,460 通．

**退行の確認**：T2 は通過（許容 5e-4．term_sketch は 2e-3）．最大の差は term_sketch の E の top-1 が -6.8e-4（許容 2e-3 以内），term_sketch の Q の AUC が 1.9e-4．他の方式は全て 0．R2 の群の重みづけ和は全 test の値と差 0.0（flood_score・multi_centroid・centroid_probe の hit@1・hit@2）で通過．

**持ち主の top-1（1,460 通．[95% 区間]）**

| 方式 | Q（2,940 問） | E_short | E_body_short | E_body | E_subj_short |
|---|---|---|---|---|---|
| card_sim | 0.1116 | 0.0740 [0.060, 0.088] | 0.0342 [0.024, 0.044] | 0.1397 [0.120, 0.156] | 0.1027 [0.088, 0.118] |
| term_sketch | 0.2918 | 0.5432 [0.515, 0.568] | 0.2185 [0.197, 0.238] | 0.3568 [0.331, 0.381] | 0.1952 [0.174, 0.214] |
| centroid_sim | 0.2639 | 0.1651 [0.146, 0.186] | 0.0836 [0.070, 0.098] | 0.2377 [0.216, 0.258] | 0.1301 [0.113, 0.148] |
| multi_centroid | 0.3486 | 0.2110 [0.190, 0.232] | 0.1075 [0.092, 0.123] | 0.4473 [0.422, 0.472] | 0.2445 [0.222, 0.266] |

CLI が出した区分（H-R1b．E_body_short と E_short の比較）：4 方式とも `supported`．E_body_short と Q の H-O1：4 方式とも `lower`．E_short と Q：term_sketch だけ `higher`，他は `lower`．
E_body_short - E_short の top-1 の差：card_sim -0.0397，term_sketch -0.3247．

**H-R1a（特徴語）**：上位 20 語のヘッダー依存の語の割合の平均 0.179（重み付き 0.295），上位 200 語は 0.029（重み付き 0.104）．閾値 0.25 に対する `h_r1a_header_dominated`：false．
上位 20 語の内訳：ドメインの語 0.292，アドレスの名前の語 0.577．上位 200 語：0.201，0.480．持ち主の姓が上位 20 語に入る受信箱：132/150．

**R2（hit@1 / hit@2．群 A 757 問，B 1,880 問，C 303 問）**

| 方式 | A hit@2 | B hit@2 | C hit@2 | A+B hit@2 [95% 区間] | A+B の方が見つけやすい |
|---|---|---|---|---|---|
| flood_score | 0.933 | 0.789 | 0.574 [0.515, 0.630] | 0.830 [0.816, 0.844] | True |
| multi_centroid | 0.647 | 0.368 | 0.370 [0.317, 0.426] | 0.448 [0.430, 0.468] | True |
| centroid_probe（K = 75） | 0.939 | 0.722 | 0.561 [0.502, 0.617] | 0.784 [0.769, 0.799] | True |
| term_sketch（参考） | 0.956 | 0.152 | 0.142 [0.102, 0.182] | 0.383 [0.364, 0.401] | True |

hit@1 は A / B / C：flood_score 0.880 / 0.697 / 0.488，multi_centroid 0.499 / 0.299 / 0.281，centroid_probe 0.890 / 0.637 / 0.498，term_sketch 0.843 / 0.101 / 0.102．
B で一致した語の上位：enron(155)，energy(71)，gas(49)，john(40)，williams(38)，new(37)，mark(36)，houston(34)，power(33)，news(32)，january(31)，scott(27)，david(26)，michael(25)．（enron・energy・gas・new・houston・power・news・january・center・market・live・report・day・june は人名でない語の一致）

### Iteration 2 実行済み（2026-10-14．research-cycle の phase 3．判定：H-R1b 支持）

**変更**：T2 の短い入力を，ヘッダー込みの先頭 28 トークン（E_short）から，区切り線より後の本文の先頭 28 トークン（E_body_short．Subject なし）へ変えた（`atrium header-eval`，実装 `da091ec`，事前登録 `c817f02`，結果 `a0c74ea`）．
公開情報（Advert）・ラベル・config.yaml は変えていない．実行は 1 回だけで，失敗・再実行は無い．

**結果と判定**（事前登録の規則のまま．基準は変えていない）
- 退行の確認：T2 は通過（最大の差は term_sketch の E の top-1 の −6.8e-4 で，許容 2e-3 の中．他の方式は差 0）．R2 の群の重みづけ和も全 test の値と差 0．
- **H-R1b（主判定．term_sketch）：支持**．E_body_short 0.219 [0.197, 0.238] の上端は，E_short 0.543 [0.515, 0.568] の下端より大きく下にある（差 −0.325．区間の半幅 ±0.02〜0.03 の 10 倍以上で，B8 の揺れ ±0.002 とは桁が違う）．
  E_body_short と Q（0.292 [0.276, 0.311]）の比較は `lower`（higher ではない）．T2 の term_sketch の結論「同じ長さでも，メール本文の方が持ち主を当てやすい」は，ヘッダー（持ち主のアドレス）に依存していた．
- 埋め込みの 3 方式（判定なし．記録）：E_body_short は E_short からさらに下がり（card_sim −0.040，centroid_sim −0.082，multi_centroid −0.103），Q との比較は 3 方式とも `lower` のまま．T2 の「E_short の方が低い」は変わらない．
  事前の予想（ヘッダーで枠を使わなくなるので同程度か少し上がる）とは逆で，埋め込みの方式もヘッダーの中の名前・アドレスを持ち主の手がかりにしていた．
- **H-R1a：閾値に届かず**（「特徴語の上位はヘッダーに多くを占められる」とは言わない）．上位 20 語のヘッダー依存の語の割合の平均は 0.179（< 0.25）．ただし語の重みで重みづけると 0.295 で，持ち主の姓が上位 20 語に入る受信箱は 132/150 である．
- **H-R2：規則の上では 4 方式とも「名前を含む問の方が見つけやすい」**（A+B の hit@2 の区間の下端が C の上端より上）．ただし B 群の定義が粗いので，解釈は下の分析のとおり A 群に限って読む．

**分析**
- **T2 と EQ2 の書き直しが要る（事前登録の規則どおり訂正した）**．T2 の term_sketch の E_short 0.543 は，28 トークンの多くを占める `Sender:`・`Recipients:` の持ち主のアドレスが，語のスケッチの持ち主の名前と一致した結果である．件名を足した E_subj_short（0.195）も低いので，件名ではなくアドレスの行が効いている．
  ヘッダーを除くと，4 方式とも「同じ長さなら，持ち主を当てるより見つけてもらう方が高い」で揃う．EQ2 の「公開する情報は，見つけてもらうことより持ち主を当てることの方に役立つ」は，**入力の長さの違いとヘッダーの名前によるもの**であり，方式を問わずそのまま主張しない．
  訂正は `docs/d0006_research_overview.md` §6.3 と，journal の T2・EQ2 の節の注記で行った（既存の値は変えていない）．
- **H-R1a と H-R1b が食い違って見える点**：特徴語の上位 20 語の大半（0.82）は「本文だけでもヘッダー込みの半分以上の文書頻度を持つ語」であり，スケッチの側がヘッダーの語で埋まっているわけではない．
  一方で，持ち主の姓は 132/150 の受信箱で上位 20 語にあり，ヘッダー依存の語は重みの大きい語に偏っている（重みづけ 0.295）．持ち主の名前は署名・引用ヘッダーにより本文にも現れるので，「ヘッダー依存」の定義（本文の文書頻度が半分未満）では数えられない語も多いと考えられる（推測．未計測）．
  効いていたのは**入力の側**（E_short の 28 トークンがアドレスで占められること）であり，スケッチの側の数個の名前の語と合わせて一致が起きた，と読むのが数値と矛盾しない．
- **E_body（本文の全体）が E_short・E_body_short より高い点**：E_body は term_sketch 0.357，multi_centroid 0.447 で，ヘッダーを除いても本文が長ければ持ち主の特定は上がる．これは長さ（情報量）の効果であり，本文の中の引用ヘッダー・署名の人名も含む（限界）．
  T2 の E（ヘッダー込みの全体．term_sketch 0.427，multi_centroid 0.527）より 0.07〜0.08 低く，長い入力でもヘッダーの寄与はあるが，28 トークンのときほど支配的ではない．
  E_body と Q の区間の関係は，term_sketch（[0.331, 0.381] 対 [0.276, 0.311]）と multi_centroid（[0.422, 0.472] 対 [0.332, 0.366]）で E_body が上，centroid_sim と card_sim は重なる．したがって「メール 1 通の全体を手にした人は，質問 1 つで見つける場合より持ち主を当てやすい」は，ヘッダーを除いても term_sketch と multi_centroid では成り立つ（同じ長さの比較ではない）．
  なお `E_body` の埋め込みはモデルの上限（トークン数）で切れるので，埋め込みの方式の E_body は本文の先頭の部分である．
- **R2 の B 群の誤検出の影響**：B の一致語の上位は enron・energy・gas・houston など人名でない語が多く，B は「人名を含む問」ではなく「大文字の固有名詞を含む問」に近い．
  B と C を比べると，multi_centroid（0.368 対 0.370）と term_sketch（0.152 対 0.142）は差が無く，flood_score（0.789 [0.771, 0.806] 対 0.574 [0.515, 0.630]）と centroid_probe（0.722 対 0.561）は B が高い．flood 型の B の有利さは，名前ではなく「具体的な固有名詞があるほど probe で本文に当たりやすい」ことで説明できる（C は 303 問と小さく，区間が広い）．
  **A 群（持ち主の姓を含む．757 問，test の 26%）だけで読むと**：hit@2 は flood_score 0.933 [0.914, 0.950]，centroid_probe 0.939 [0.922, 0.955]，multi_centroid 0.647 [0.613, 0.679]，term_sketch 0.956 [0.942, 0.968] で，どれも C の区間と離れている．
  A 以外（B+C の 2,183 問．群の値を問の数で重みづけた点推定．区間は出していない）の hit@2 は，flood_score 0.760，centroid_probe 0.699，multi_centroid 0.368，**term_sketch 0.151** である．
  全 test の値（0.804，0.761，0.440，0.359）との差は，flood_score −0.044，centroid_probe −0.062，multi_centroid −0.072，term_sketch −0.208 で，**term_sketch の発見（EQ2 の hit@2 0.359）は大半が持ち主の姓の一致による**．
  flood_score の高さ（0.804）のうち持ち主の姓で説明できるのは 0.04 程度で，残りは名前以外でも成り立つ．Iteration 1 の centroid_probe と flood_score の差（0.043）は，A 群ではほぼ 0（0.939 対 0.933）で，A 以外の問に集まっている（0.699 対 0.760）．
- **B8 の揺れ**：term_sketch の値は採点の文字列のハッシュの種で Q ±0.001，E ±0.002 揺れる．本イテレーションの term_sketch の差（−0.325）や R2 の群の差に比べて十分に小さく，判定には影響しない．限界として残す．
- 想定外の挙動（失敗・発散・メモリ不足）は無い．所要 70.7 秒．

**学び**
- EnronQA のメールの文字列はヘッダー（`Sender:`・`Recipients:` のアドレス）を含んだまま埋め込み・公開情報に使われているので，「メールから持ち主を当てる」評価は，ヘッダーを除かない限り名前の照合になる．長さを揃えるだけでは足りなかった（T2 の限界に「ヘッダが多く含まれるかは確かめていない」と書いたが，それが主因だった）．
- 質問文の側にも持ち主の姓が 26% の問に入っており（EnronQA の質問は特定のメールを指すように作られている），公開情報に持ち主の名前が入る方式（term_sketch）の発見はそれに強く依存する．hit の比較を報告するときは，A 群（持ち主の姓を含む）とそれ以外を分けた値を添える．
- 規則による名前の検出は，`enron` のような組織名・地名・月名を大量に拾う．人名かどうかを問う集計には，持ち主の姓のような狭い定義（A 群）だけを使う方が解釈しやすい．

**限界**
- メール先頭のヘッダーだけを除き，本文の中の引用ヘッダー（`From:`・`To:`）と署名の人名は残る．E_body_short・E_body の値にも名前の一致が残りうる．
- 公開情報（Advert）はヘッダー込みのまま作り直していない．公開情報からヘッダーを除いたとき，EQ2 の hit と所有者の特定がどう変わるかは未測定である（次の一手）．
- R2 の名前の検出は規則による近似で，B 群は人名以外を多く含む．A 以外の値は群の重みづけの点推定で，区間は出していない．
- term_sketch の値は ±0.002 の揺れと退行の許容 2e-3 を持つ（B8）．

**未確認のまま残す点（外部レビュー R4．新しい実験はしない．backlog B10 の [human-decided 2026-10-14] に従う）**：(a) EQ3 と T4 の `ReadError` の食い違いの原因，(b) parallel 1 で multi_centroid が flood_score より遅い理由，(c) ragroute-frozen が one-hot 0 の新参者を hit@2 0.118 で選ぶ理由．
3 点とも Iteration 1 の節に書いたとおり未確認で，`docs/d0006_research_overview.md` の限界（§6.3）にも「未確認」として書いた．

**次の一手**（backlog B14 [auto-decided]）：Iteration 3 は，**公開情報（term_sketch・card_sim・centroid_sim・multi_centroid）をヘッダーを除いた本文から作り直し，EQ2 の hit と所有者の特定（E と E_body_short）を測り直す**．centroid_probe の実機化はその後に回す．

## Iteration 1: 公開情報で候補を絞ってから probe する二段ルーティング

### 調査・計画（2026-10-14．research-cycle の phase 1）

**レバーの状況**：config.yml の levers（E1-a〜E1-e，E2 card_sim，EQ8 k_context）は全て実施済みである（journal の「E1 の判定」「s8」「E2：LOSO の判定」「E2 の下流確認」「EQ8〜EQ10」）．
p0005（T1〜T4）も完了した．そこで関連研究を調べ，新しいレバーを 1 つ定義して config.yml の levers 末尾に追記した（backlog B9 [auto-decided]）．
B8（term_sketch の退行の許容）はレビュー待ちなので，term_sketch に依存する設計は避けた．

**これまでの結果から見える課題**（EQ2・T3・T4）
- 公開情報なしで全員に聞く flood_score は hit@2 0.804 だが，1 問が全 150 受信箱（30 台）に届き，parallel 30 では処理量が 12.8 → 2.5 問/秒に落ちる（T4）．
- 公開情報を使う最良の multi_centroid は 2 台だけに聞くが，hit@2 は 0.440 にとどまる．ただし hit@3 0.489，MRR 0.447 で，正解の受信箱は上位の近くに来ていることが多い（`results/20261009_eq2_advert_eval/metrics.json`）．
- この 2 つの間（問い合わせる受信箱の数 K を 2〜150 の間で選ぶ）は，まだ測っていない．

**調査で分かったこと**（tavily-search．事実と推測を分けて書く）
- 分散検索の資源選択では，安い要約（語の統計・標本の索引）でシャードを順位づけてから，上位の一部だけを検索する「selective search」が標準的な構成である．
  ReDDE（Si & Callan, SIGIR 2003）は中央の標本索引で関連文書の分布を推定し，Rank-S（Kulkarni et al., CIKM 2012．https://www.cs.cmu.edu/~anaghak/cikm2012.pdf）は検索するシャード数の打ち切りも推定する．
  Kulkarni et al. は，提案法が ReDDE と同等の効果で 1 問あたりに処理する文書数を減らしたと報告している（検索結果の断片では「Rank-S は Gov2 で検索コストを 27% 減らす」．比較の基準は本文で確認していない）．
- Taily（Aly et al., SIGIR 2013．https://ugentt2k.github.io/papers/2013/aly2013sigir.pdf）はシャードごとのスコア分布の裾の統計だけで選ぶ．公開する要約から候補を選ぶ点で，本研究の公開情報の方式に近い．
- 検索するシャード数を問ごとに予測する研究がある（Mohammad et al., "Dynamic Shard Cutoff Prediction for Selective Search", SIGIR 2018．https://espace.library.uq.edu.au/view/UQ:1b7a48c）．
  打ち切りの数 K が効果とコストの兼ね合いを決める主要な変数であるという扱いは，これらの研究で共通している．
- 負荷のある分散 selective search では，問の待ち時間の多くが中央と各ノードの待ち行列で生じ，ネットワークと統合のコストは小さい（Kim et al., "Efficient distributed selective search", Information Retrieval Journal 2016．https://www.cs.cmu.edu/~callan/Papers/IRJ16-yubink.pdf）．T4 の flood_score の処理量の低下と同じ向きの観察である．
- 連合 RAG の側では，DFAMS（Yang et al., arXiv:2508.20353, 2025）がデータ源ごとに複数の prototype を学習して振り分ける．multi_centroid と同じく「データ源を複数の代表点で表す」発想だが，注釈つきの質問での学習が要る．
  RAGRoute（EuroMLSys 2025）は中央の分類器で絞る．どちらも，公開要約で絞った候補にだけ実際の検索スコアを問い合わせる二段の構成は評価していない（2 本の抄録・序論を読んだ範囲．網羅的な確認ではない）．
- 未確認：EnronQA のような「1 人 1 受信箱」の私的データで，二段構成の K と hit の関係を報告した研究は見つからなかった．

**仮説**：multi_centroid の外れの多くは，正解の受信箱が上位 K（K ≪ 150）の中にはあるが 1〜2 位に来ないものである．
候補を multi_centroid の上位 K 個に絞り，その K 個にだけ flood_score と同じ probe（各受信箱のメールとの内積の最大）を送って上位 m = 2 個を選べば，
flood_score に近い hit@2 を，クエリを受け取る受信箱を 150 から K に減らして得られる．

**単一レバー**：`experiment.routing` を，新しい方式 `centroid_probe`（multi_centroid の上位 K 個 → その K 個への probe → 上位 m 個）にする．
- 新しい Router を `src/atrium/routing/advert.py` に 1 個追加し，`make_router()` に登録する（config.yml の運用ルール 1）．
- K は方式の大きさであり，新しい設定キー `routing.probe_k.enronqa` で持つ．EQ2 の公開情報の大きさと同じく，dev で事前登録の規則で選ぶ（下）．
- 評価は実機を使わないオフライン（EQ2・T3 と同じ制御点のコンテナ）で行う新しい CLI（例：`atrium cascade-eval`）．既存の `advert-eval` の出力（`results/20261009_eq2_advert_eval/`）は作り直さない．

**固定する構成**：`dataset: enronqa`，m = 2（`routing.top_m.enronqa`），multi_centroid の C = 32（`data.enronqa.n_centroids`），probe は flood_score の密ベクトル（arctic-embed-m-v1.5），
EQ2 と同じ dev・test の質問集合（test 2,940 問）と所有者推定のメール．データ準備・ラベル・シャードは作り直さない．

**K の選び方（事前登録．実装の後，評価の前に journal に書いて push する）**：候補 K ∈ {4, 8, 15, 30, 50, 75}．dev の hit@2 が，dev の flood_score の hit@2 の 0.95 倍以上になる最小の K を選ぶ．
どの K も届かなければ K = 75 とし，その旨を記録する．test の全 K の曲線は参考として出す（判定には選んだ K だけを使う）．

**退行の確認**（一致しなければ判定に進まない）：K = 150 で test の hit@2 が flood_score の 0.8041 と，K = 2 で multi_centroid の 0.4401 と，5e-4 以内で一致すること．

**期待効果**：test の hit@2 が 0.70〜0.78 程度（推測．multi_centroid の上位 K の再現率が上限になる），クエリを受け取る受信箱が 1 問あたり K 個．

**成功条件**（test 2,940 問．95% ブートストラップ信頼区間．EQ2 の hit@2 の区間の半幅は約 ±0.015 で，オフラインの評価は流し直しの揺れが無い）
- **S1**：選んだ K での centroid_probe の hit@2 が，multi_centroid（0.440）より 0.10 以上高く，区間が重ならない．
- **S2**：選んだ K での hit@2 が，flood_score（0.804）との差 0.05 以内（0.754 以上）で，かつ K ≤ 30（受信箱の 20% 以下）．
- S1 と S2 の両方で「採用」，S1 だけで「部分的に支持（K と hit の兼ね合いを記録）」，S1 が成り立たなければ「棄却」．
- 参考（判定に使わない）：T3 の新参者 600 問での hit@2（学習が要らないので新参者でも同じ値になるはず），所有者の特定は multi_centroid と同じ公開情報なので変わらない．

**限界と次の候補**：オフラインの評価は待ち時間を測らない．採用なら，次のイテレーションで T4 と同じ条件（300 問，parallel 1〜30）で実機の待ち時間・処理量を flood_score・multi_centroid と比べる．
1 段目に term_sketch（公開情報 0.87 MB）を使う変形は，B8 の結論が出るまで扱わない．

### 事前登録（2026-10-14．実行の前に push する．実装は commit `0d019f9`）

調査・計画の節の規則を，実行の前にそのまま固定する（結果を見て条件・基準を変えない）．

- **評価**：`atrium cascade-eval`（`src/atrium/cascade_eval.py`）を制御点のコンテナで 1 回だけ流す．`bash scripts/tasks/remote.sh cascade_eval 20261014_iter1_cascade_eval 20261009_eq2_advert_eval`．
  `dataset: enronqa`，m = 2，C = 32，probe は flood_score の密ベクトル，dev・test は EQ2 と同じ．
- **K の選び方**：候補 K ∈ {4, 8, 15, 30, 50, 75}．dev の hit@2 が dev の flood_score の hit@2 の 0.95 倍以上になる最小の K．届かなければ K = 75 とし，その旨を記録する．
  `config.yaml` の `routing.probe_k.enronqa` は評価前は 75（届かない場合の値の仮置き）で，評価の入力ではない．評価の後に選んだ K へ書き換える．
- **退行の確認**：test の hit@2 が K = 150 で 0.8041（flood_score），K = 2 で 0.4401（multi_centroid）に 5e-4 以内で一致する（基準は EQ2 の metrics.json の値）．一致しなければ判定に進まず，原因を調べて記録する．
- **成功条件**：S1（選んだ K の test の hit@2 が multi_centroid より 0.10 以上高く，95% ブートストラップ区間が重ならない），
  S2（flood_score との差が 0.05 以内で K ≤ 30）．両方で採用，S1 だけで部分的に支持，S1 が不成立なら棄却．
- **出力**：全 K の test の hit@1・hit@2 と区間，1 問あたりにクエリを受け取る受信箱の数（= K），T3 の新参者 600 問（30 受信箱）での参考値（判定には使わない）．
- 前提：実機の質問者の 2 段目（候補だけへの probe）は未実装なので，評価はオフラインだけである．B8 は未解決なので term_sketch は使わない．

### 実行の要約（2026-10-14．`results/20261014_iter1_cascade_eval/`．数値のみ．判定・解釈は phase 3）

事前登録のとおり，イメージ（commit `5c842e2`．作業ツリーに追跡外の state.json があり `-dirty` が付く）で `cascade_eval` を制御点のコンテナで 1 回だけ流した．失敗・再実行は無い．
- **退行の確認**：一致．K = 150 の test の hit@2 0.8041（EQ2 0.8041，差 +0.00000），K = 2 の hit@2 0.4401（EQ2 0.4401，差 +0.00000）．
- **K の選択**：dev の flood_score の hit@2 0.7988（0.95 倍 = 0.7589）．dev の hit@2：K = 4: 0.5078，8: 0.5706，15: 0.6296，30: 0.6906，50: 0.7286，75: 0.7649．75 で初めて目標に届き，選んだ K = 75（届かなかった場合の既定値と同じ）．
- **test の曲線**（2,940 問．hit@1 [95%CI]，hit@2 [95%CI]）：multi_centroid（K = 2）0.349，0.440 [0.422, 0.460] ／ K = 4：0.481，0.506 [0.488, 0.523] ／ K = 8：0.530，0.568 [0.551, 0.586] ／
  K = 15：0.572，0.622 [0.604, 0.640] ／ K = 30：0.626，0.690 [0.674, 0.707] ／ K = 50：0.663，0.732 [0.717, 0.748] ／ K = 75：0.688 [0.672, 0.705]，0.761 [0.746, 0.777] ／ flood_score（K = 150）0.722，0.804 [0.790, 0.818]．1 問あたりにクエリを受け取る受信箱の数は K．
- **成功条件**（K = 75）：S1 成立（multi_centroid との差 +0.3211，区間は重ならない）．S2 不成立（flood_score との差 0.0429 は 0.05 以内だが，K = 75 > 30）．規則上の結論は「部分的に支持」．
- **T3 の新参者 600 問（参考）**の hit@2：flood_score 0.802 [0.768, 0.832]，multi_centroid 0.442 [0.403, 0.482]，centroid_probe（K = 75）0.747 [0.712, 0.778]．
- 未実装・未確認：実機の質問者の 2 段目（候補だけへの probe）．待ち時間・処理量は測っていない．`routing.probe_k.enronqa` は 75 のまま（選んだ K と同じなので config.yaml の変更は無い）．

### Iteration 1 実行済み（2026-10-14．research-cycle の phase 3．判定：部分的に支持）

**変更**：`experiment.routing: centroid_probe`（multi_centroid の上位 K 個 → その K 個だけに flood_score と同じ probe → 上位 m = 2 個）を追加し（`0d019f9`），
オフラインの `atrium cascade-eval` を事前登録（`5c842e2`）どおり 1 回流した（結果 `8db670e`）．K は dev の規則で 75．

**結果と判定**（事前登録の規則のまま．基準は変えていない）
- 退行の確認は一致（K = 150 で 0.8041，K = 2 で 0.4401．差 0）．
- **S1：成立**．K = 75 の test の hit@2 0.761 [0.746, 0.777] は multi_centroid 0.440 [0.422, 0.460] より +0.321 高く，区間は大きく離れている．ノイズの範囲（区間の半幅 ±0.015〜0.018）を一桁上回る．
- **S2：不成立**．flood_score 0.804 との差 0.043 は 0.05 以内だが，K = 75 は条件 K ≤ 30（受信箱の 20% 以下）を満たさない．K = 30 の hit@2 は 0.690 で，flood_score との差 0.114 は 0.05 を超える．
  したがって，S2 の 2 つの条件（差 0.05 以内，K ≤ 30）を同時に満たす K は候補の中に無い．
- **判定：部分的に支持**（S1 だけ成立）．`experiment.routing` の既定は変えない（`routing.probe_k.enronqa: 75` は記録用の値として残す）．

**分析**（ノイズと信号の切り分け．オフラインの評価に流し直しの揺れは無く，揺れは質問の標本による区間だけである）
- K = 75 でも flood_score との差 0.043 は信号である．区間 [0.746, 0.777] と [0.790, 0.818] は重ならない．K = 75 の centroid_probe は flood_score の hit@2 の 95% にとどまる．
- K の選択は境界ぎりぎりであった．dev の K = 75 の hit@2 0.7649 は目標 0.7589 を 0.006 だけ上回り，この差は dev の区間の半幅（約 ±0.015）より小さい．dev の標本が違えば「どの K も届かない（既定の 75）」になりえたが，その場合も K = 75 なので判定は変わらない．
- **K と hit の兼ね合い**：test の hit@2 は K = 2・4・8・15・30・75 で 0.440・0.506・0.568・0.622・0.690・0.761 であり，K を約 2 倍にするごとに +0.05〜0.07 増える（log K にほぼ比例）．小さい K で頭打ちになる「膝」は見えない．
  flood_score と multi_centroid の差 0.364 のうち，K = 30 で 69%（+0.250），K = 75 で 88%（+0.321）を埋める．
- 仮説「multi_centroid の外れの多くは，正解が上位 K（K ≪ 150）にあるが 1〜2 位に来ないもの」は，K = 4 で hit@1 が 0.349 → 0.481（+0.13）に上がる点では支持される（上位の数個の並べ替えだけで多くを取り戻す）．
  一方，K = 30 でも差の 31% が残るので，正解が multi_centroid の 31 位以下にある外れも少なくない．1 段目（重心 32 個の公開情報）の上位 K の再現率が上限であり，2 段目の probe ではそれを越えられない．上位 K の再現率そのものは出力していない（未測定）．
- 期待効果（hit@2 0.70〜0.78）は K = 75 で一致し，K ≤ 30 では 0.690 で下に外れた．
- 新参者 600 問の hit@2 0.747 [0.712, 0.778] は全体の 0.761 を区間に含み，学習が要らない方式なので新参者でも下がらないという予想と矛盾しない（参考．判定には使わない）．
- 想定外の挙動（発散・OOM・失敗）は無い．評価は 10 秒で終わった．

**学び**
- 公開情報（multi_centroid）で候補を絞る二段の方式は，問い合わせる受信箱の数を減らすほど hit@2 がほぼ log K に比例して下がる．「受信箱の 20% で flood_score の差 0.05 以内」は，今の 1 段目では成り立たない．
  K ≤ 30 で S2 を満たすには，1 段目の上位 K の再現率を上げる（公開情報を変える）必要がある．
- 受信箱の数 K と，クエリが届く**デバイス**の数は別物である．30 台が 5 受信箱ずつ持つので，候補の受信箱がデバイスに偏らないと仮定すると，K = 75 でもほぼ全台（約 29 台．各台に 1 つも当たらない確率 ≈ 0.5^5）に届き，K = 30 でも約 20 台（0.8^5 ≈ 0.33）に届く（推定．未測定）．
  T4 の flood_score の処理量の低下が「1 問が届くデバイスの数」によるなら，K = 75 では処理量の改善は小さい可能性がある．実機化するときは，1 問あたりのデバイスの数と各デバイスに届く受信箱の数を両方記録する．
- 判定の規則の S2 は「hit の差」と「K の上限」を AND にしたので，K の上限を外れると hit が近くても不成立になる．K の上限が厳しすぎたかどうかは，実機の待ち時間を測るまで言えない（基準は事後に変えない）．

**限界**
- オフラインの評価だけである．実機の質問者の 2 段目（候補だけへの probe）は未実装で，待ち時間・処理量・届くデバイスの数は測っていない．「flood_score より負荷が軽い」はまだ主張できない．
- 1 段目は multi_centroid（C = 32）だけで，term_sketch など他の公開情報との組み合わせは試していない．m = 2 に固定した．
- 外部レビューの R1・R2（backlog B10）が示すとおり，EnronQA の質問文とメールのヘッダーに含まれる人名が flood_score の高さの一部を説明する可能性がある．centroid_probe の 2 段目は flood_score と同じ probe なので，同じ影響を受ける（未確認．Iteration 2 で R2 として集計する）．

**未確認のまま残す点（外部レビュー R4．新しい実験はしない．backlog B10 の [human-decided 2026-10-14] に従う）**
- (a) EQ3（2,940 問・parallel 30．p50 92 秒・`ReadError` 175 件）と T4（300 問・parallel 30．p95 19 秒・失敗 0）の食い違いが，規模の違いによるものか，長い実行で蓄積する問題（接続の枯渇など）によるものかは区別できていない．運用の頑健性は主張しない．
- (b) parallel 1 で multi_centroid（e2e p50 0.120 秒）が flood_score（0.076 秒）より遅い理由は，質問者の側の重心の採点が律速という推測にとどまり，未確認である．
- (c) ragroute-frozen が新参者の one-hot を 0 にしても hit@2 0.118 で新参者を選ぶ理由は，ベクトルが 0 のデータ源が「平均的なデータ源」として採点されるためという解釈にとどまり，未確認である．

**次の一手**：backlog B10 の [human-decided 2026-10-14] に従い，Iteration 2 の単一レバーは R1（T2 の入力がヘッダーだけになっていないかの確認），R2 を同じイテレーションの追加の集計とする（backlog B11）．
centroid_probe の実機化（質問者の 2 段目の実装と，T4 と同じ条件での待ち時間・処理量・届くデバイスの数）は，その次の候補として backlog B11 に残す．

