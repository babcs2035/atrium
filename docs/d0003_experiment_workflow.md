# d0003 実験の手順：mise タスク・所要時間・失敗時の確認先

全てのタスクは操作端末（gpu2）のリポジトリの直下で実行する．各タスクは最初に `config.yaml` を検証して読み込み，リポジトリを制御点（`ssh wafl-ctrl5`）の `cluster.remote_dir`（以下 `<remote_dir>`．既定は `/home/denjo/workspace/ktakahashi/atrium`）へ同期する．

## 1. 一連の流れ

```bash
mise run setup                 # 1 回目は数日（データ準備）．2 回目以降はイメージの build だけ
mise run data-status           # データ準備の完了を確かめる
# config.yaml を実験したい条件にする
mise run deploy
mise run start
mise run analyze
mise run stop
```

## 2. 各タスク

### setup（環境構築）

1. 操作端末で `uv sync --extra requester`（分析・テスト用の環境）
2. 制御点で registry（`atrium-registry`，`127.0.0.1:5000`）を起動する
3. 操作端末で `atrium-node` と `atrium-full` のイメージを build し，SSH の転送（操作端末の 15000 番 →
   制御点の 5000 番）を通して registry へ push する．制御点の回線はデータ準備の取得で混み合い，
   制御点で build すると PyPI や Docker Hub からの取得が失敗しやすいため，build は操作端末で行う．
   制御点は push されたイメージを pull して使う
4. 外部のイメージ（ollama・llama.cpp・iperf3）・Ollama のモデル・E0 の GGUF を操作端末で取得し，
   registry の `mirror/` と制御点のデータディレクトリへ送る（`scripts/tasks/fetch_assets.sh`．各ノードは
   インターネットに出ない）
5. 制御点で `scripts/remote/prepare_data.sh` を `setsid nohup` で起動し，データ準備をバックグラウンドで始める
   （SSH が切れても続く）．MedCPT の埋め込みは制御点と wafl500〜509 の GPU 11 枚で分担する

`mise run setup -- medrag` のように，データ準備の対象を絞れる（既定は `feb4rag medrag` の順）．
データ準備の各段は冪等であり，成果物があれば飛ばす．止まった場合は再び `mise run setup` を実行すれば
続きから再開する（中断した GPU PC に残った埋め込みも回収してから分担し直す）．
ログは制御点の `<data_dir>/logs/prepare.log`（全体）と `data-feb4rag.log`（FeB4RAG），
GPU PC ごとの埋め込みのログは制御点の `<remote_dir>/artifacts/logs/embed/<host>.log` にある．
状態は `prepare.status`（`running` / `done` / `failed (exit N)`）に書かれる．

### data-status（データ準備の進み具合）

データ準備の状態，各データセットの成果物の有無，MedRAG の埋め込み済みファイル数（制御点に回収済みのもの），
GPU PC ごとのログの末尾，ディスクの空きを表示する．

### deploy（実験準備）

最初に，操作端末でイメージを build して registry へ push する（setup の 3 と同じ．コードの変更はこれで各ノードに届く）．
制御点と各ノードは push されたイメージを取得し，置き換わって参照されなくなった自前のイメージ
（ラベル `org.atrium.project=atrium` を持つもの）だけを消す．

`experiment.kind=e1_routing` のとき:

1. データ準備の完了を確かめる（`manifest.json`・`labels.json`・`split.json`，`ragroute` なら `router.pt`）．
   さらに `atrium check-data` で，ラベルを作ったときの設定（`labels_meta.json`）と今の `config.yaml` を照合する
   （[d0002](d0002_configuration.md) の retrieval）
2. `artifacts/<dataset>/placement.json` を作る（シャードを `cluster.experts` の先頭から割り当てる）
3. 各専門家へシャード・`config.yaml`・compose（ひな形を `atrium render-compose` で埋めたもの．[d0002](d0002_configuration.md)）を配り，`docker compose up -d --force-recreate` する．
   `answer_mode=local_answer` なら `llm.expert_model` を取得する．
   専門家が自分の LLM で答える方式（`local_answer` は全ての専門家，`delegate_gpu` は GPU の専門家）では，
   最初の要求でのモデルの読み込みを計測に含めないよう，`llm.num_ctx` でモデルを読み込んでおく
4. 質問者へ質問・manifest・クエリ埋め込み・ルーター・qrels・配置を配り，Ollama を起動する．
   `answer_mode=snippet_return` なら `llm.requester_model` を取得する．質問者の Ollama で答える方式
   （`snippet_return` は `llm.requester_model`，`snippet_return_small` は `llm.expert_model`）では，そのモデルを同じく読み込んでおく
5. 配置から外れた専門家のコンテナを止める
6. 全専門家の `/healthz` が応答するまで待つ（最長 10 分．PubMed のシャードは索引の組み立てに数分かかる）

`experiment.kind=e0_measure` のとき: 対象ホストの専門家のコンテナを止め，`atrium-full`・llama.cpp・iperf3 の
イメージと GGUF を用意する．

各ホストの出力は制御点の `<remote_dir>/artifacts/logs/deploy/<host>.log` に残る．

### start（実験実行）

`mise run start [run_id]`．run_id を省略すると現在時刻（`YYYYMMDD_HHMMSS`）になる．

制御点の `scripts/remote/start.sh` を `setsid nohup` で切り離して起動し，終了の印（`results/<run_id>/.exit`）を
1 分ごとに確かめて待つ．操作端末との接続が切れても実験は続き，同じ run_id で `mise run start <run_id>` を
実行すると待ち直す．前回が失敗で終わった run_id（一部の質問が失敗した終了コード 2 を含む）を渡すと続きから再開する（E1 は成功済みの質問を，
E0 は完了済みの計測を飛ばす）．制御点での出力は `results/<run_id>/start.log` にある．

開始の前に，質問者と専門家の `config.yaml` が今のものと同じか，質問者のイメージが今の git のコミットから
作られたものかを確かめ，違えば止まる（`mise run deploy` からやり直す）．

- `e1_routing`：質問者でコンテナ `atrium-run-<run_id>` を起動し，1 分ごとに処理済みの問数を記録して待つ．
  終了コードが 2 の場合は一部の質問が失敗したことを表し，結果は残る（各行の `error` を見る）．
- `e0_measure`：対象ホストを 1 台ずつ実測し，続けてホストの組ごとに RTT と iperf3 を測る．
  1 つの計測が失敗しても残りは続け，失敗は `e0/<host>/errors.txt` と `e0_summary.md` に残る．

結果は `results/<run_id>/` に回収される（失敗した場合も途中までの結果を回収する）．

### analyze（結果の分析）

`mise run analyze [run_id]`．run_id を省略すると最新の実行を分析する．

- `e1_routing`：制御点から `labels/`（ラベルと分割）を `artifacts/<dataset>/` へ取得し，
  `metrics.json` と `analysis_report.md` を作る．専門家のログと配置は，start が実行の直後に
  `results/<run_id>/logs/` と `placement.json` に集めてある．
- `e0_measure`：`e0_summary.md` を作る．

2 つの実行の正答率は `uv run atrium compare results/<A> results/<B>` で比べる（McNemar の正確検定）．
research-cycle の `metrics_cmd` は `uv run atrium metrics --json`（最新の `metrics.json` を 1 行で出す）である．

### 質問者に GPU が無いとき（d0009 A3）

制御点 wafl-ctrl5 の GPU は廃止された（運用ルール 8）．deploy は質問者の `nvidia-smi` で GPU の有無を調べ，無ければ GPU を要求せず Ollama を動かさない compose（`docker/compose.requester_cpu.yml`）を置く．
この質問者では，生成は GPU の専門家（`owner_answer`）か `cluster.requester_llm`（`central_local`）が行い，中央の再ランクは `retrieval.ce_scores: table` で事前に計算した表を引く．
表は GPU のある端末で `uv run atrium ce-table --data-dir <enronqa/ を含む置き場所> --split holdout` を実行して作り（`retrieval.fusion: rrf`・`merge: cross_encoder` の設定で），制御点の `<data_dir>/enronqa/ce_table/` へ置く．`--scorer-url`（繰り返せる）を付けると，採点を GPU の PC の score-server（fp32・最大長の指定なし）へ並列に送る（wafl500〜509 で作る手順．d0010 E3）．`--split` は test・dev・holdout・holdout2・holdout3．`fusion: none` の設定では表は `<split>_dense.jsonl` に書く（`--table-out` で書き出し先を替えると既存の表を残せる）．
`--compare-run results/p0007_a5_c1_rrf_ce --split test` を付けると，表から求めた上位 5 通が実機の実行の `top_doc_ids` と一致する割合を出す．

### stop / clean

- `mise run stop`：全ノードのコンテナを止める（削除しない）．実験の後に実行し，専門家のメモリと
  質問者の VRAM を解放する．次の実験は `mise run deploy` から始める．
- `mise run clean`：全ノード（GPU PC を含む）のコンテナを削除し，registry への逆トンネルを閉じる．
  `mise run clean -- --full` はさらに各ノードの `<remote_dir>` と Ollama のモデルを削除する（破壊的）．
  制御点のデータディレクトリは消さない．データ準備の実行中は何もせずに止まる．

### 同時に実行しないこと

mise のタスクはどれも始めに `config.yaml` を制御点へ同期する．deploy や start の最中に別のタスクを
動かすと，ノードごとに違う設定が配られうる（start はそれを検出して止まる）．タスクは 1 つずつ実行する．
deploy は，別のデータセットのシャードを専門家から消さない（切り替えを速くするため．FeB4RAG のシャードは
数十 MB）．

## 3. 所要時間の目安

データ準備と実験を実際に行ったときの実測値である（gpu2 での縮小構成の値を含む）．

| 処理 | 値 | 根拠 |
|---|---|---|
| MedCPT による文書の埋め込み | 約 200 断片/秒（実測） | RTX 3090（他のプロセスと共有），バッチ 64，Textbooks |
| StatPearls（約 30 万断片，9,651 ファイル）の埋め込み | 約 39 分（実測） | 1 ファイルが数十断片と小さく，ファイルごとの処理の費用が大きい |
| 約 5,400 万断片の埋め込み（GPU 1 枚） | 3〜4 日（見積もり） | 上の速さのまま全断片を処理した場合 |
| 同（GPU 11 枚で分担，fp16 の混合精度） | 約 5 時間 40 分（実測） | RTX 3060 1 枚あたり約 280 断片/秒．断片の配布（約 100 GB）に約 15 分，イメージの取得に約 10 分を含む．最も遅かったのは他の処理と GPU を共有した制御点 |
| シャードの作成（16 シャードの重心の計算） | 約 16 分（実測） | 毎回作り直す |
| MedRAG の関連ラベル（7,663 問 × 全断片の内積） | 約 25 分（実測） | 断片ファイルを 5 万断片ずつ区切って GPU で計算する |
| FeB4RAG の準備（13 エンジン．SGPT-5.8B は CPU） | 約 4 時間（実測） | 大半は SGPT-5.8B での trec-covid の重心（500 文書）と 790 問の埋め込み |
| E0（2 台．llama-bench 4 モデル・FAISS・MedCPT・ネットワーク） | 約 3 時間（実測） | 大半は 8B の pp4096（1 台あたり約 45 分） |
| MIRAGE 全 7,663 問（retrieval_only，routing=all） | 約 4 時間（100 問の実測から見積もり） | 1 問あたり約 1.9 秒．専門家は 1 シャード（約 419 万ベクトル）の検索に約 1.2 秒かかり，要求を順に処理する |
| MIRAGE 全 7,663 問（snippet_return，llama3.1:8b） | 約 14 時間（25 問の実測から見積もり） | 1 問あたり約 6.4 秒．質問者の生成（プロンプト中央値約 4,900 トークン，出力中央値約 280 トークン）が律速 |
| 宿る型（local_answer，qwen3:0.6b） | 1 回の回答に 30〜190 秒（実測） | 専門家の CPU での生成．並列に送ると専門家で待ち行列ができる |
| MIRAGE 全 7,663 問（snippet_return，merge=cross_encoder．質問者の LLM は別の GPU） | 約 17 時間（中断を挟んだ実行の，後半の速さ（約 7.6 問/分）から） | 再ランクが 1 問約 22 秒（p50），生成が約 7 秒．質問者の LLM を別の GPU に置いたので生成は速い |
| MedRAG の宿る型（local_answer，qwen3:0.6b．15 断片） | 1 問約 9 分（実測．成功した問の中央値） | 専門家（16 GB）のメモリ不足で，100 問のうち 64 問が失敗した．全問には現実的でない |
| EnronQA 2,940 問（retrieval_only，parallel 30） | term_sketch 約 1 分，multi_centroid 約 6 分（実測）．flood_score は 30 台への probe が重なり，数時間かかる | parallel 1 で流すと，どの方式も 1 問 0.1 秒前後（2,940 問で数分〜45 分．参加・離脱の再生） |
| EnronQA 2,940 問（断片返却型 B1，B3，B4．parallel 30） | 0.6〜1.7 時間（実測） | 質問者の LLM と GPU の専門家が律速 |
| EnronQA 2,940 問（宿る型 B2，B2'．parallel 30） | 十数時間（実測．再試行を含む） | CPU の専門家での生成が律速．文脈の通数 k を 5 から 1〜3 に減らすと 0.4〜2.7 時間 |
| 条件ごとの deploy | 約 3〜10 分 | 条件ごとに deploy し直す（KV キャッシュを空にするため） |
| EnronQA の採点（判定モデル qwen3:8b．制御点と wafl500〜509） | 約 2 時間（2,940 問 × 数条件） | |

`.claude/research/config.yml` の `timeout_min`（1,200 分）は，この表の MIRAGE 全問の snippet_return が収まる長さにしてある．
宿る型で全問を回すときは，これに収まらないので `question_limit` で絞る．

## 4. 失敗時の確認先

| 症状 | 確認すること |
|---|---|
| deploy が「missing ... data preparation has not finished」で止まる | `mise run data-status`．データ準備が終わるまで待つ |
| deploy の healthcheck が失敗する | 表示された `docker compose logs`．メモリ不足（OOM）なら `cluster.shard_budget_gb` を下げてシャードを作り直す |
| pull で `unexpected commit digest` や `invalid tar header` が出る | registry の blob が壊れている．制御点で `docker rm -f -v atrium-registry` してから `mise run setup` で push し直す．`full` イメージは層を数 GB 以下に分けてあり，push の再試行は 5 分待ってから行う（すぐ送り直すと検証中の upload と重なって壊れた） |
| registry からイメージを取得できない | 制御点で `docker ps` に `atrium-registry` があるか．ノードの `curl http://localhost:5000/v2/` |
| start がすぐ終わる | `results/<run_id>/requester.log`．多くはノードの自己紹介に欠けたデータ源がある（deploy のやり直し） |
| ラベル一致が 1.0 から大きく外れる | シャードの配布漏れ（`rsync -L` の失敗）か，`k_ret`・`k_rerank` をラベルの計算後に変えた |
| データ準備の状態が `failed (exit N)` | `prepare.log` の末尾．取得が途中で切れた場合は `mise run setup` で再開する（取得は Content-Length と照合し，切れたファイルは捨てて取り直す）．NCBI から StatPearls が取れないときは，別の場所で取得した `statpearls_NBK430685.tar.gz` を `atrium-data/medrag/corpus/statpearls/` に置けば取得は飛ばされる |
| FeB4RAG の取得（codeload.github.com）が極端に遅い | 制御点からの転送が 100 KB/s 程度まで落ちることがある．操作端末で同じコミットを clone し，`dataset/` を制御点の `atrium-data/feb4rag/repo/dataset` へ rsync すれば，取得の段は飛ばされる |
| 宿る型で専門家が 502 を返す | 専門家のカーネルログ（`dmesg`・`journalctl -k`）に `Out of memory` があれば，Ollama の `llama-server` が OOM で落ちている．`llm.num_ctx`・`local_answer.k_context`・`experiment.parallel` を下げる．`llm.timeout_s` を超えた生成も 502 になる |
| 連続実行（deploy → start）が `.exit` を見て 2 秒で終わる | 前の手動停止などで残った `results/<run_id>/.exit`（値 0）を，start が「完了済み」と見なす．制御点の該当ファイルを消す |
| 連続実行を別のプロセスから起動したら docker に触れない | プロセスが `docker` グループを持っていない．`sg docker -c '...'` の下で起動する |
| 選択肢を抽出できなかった割合が高い | `results.jsonl` の `answer`．`llm.num_predict` が足りずに JSON が途中で切れていないか |

## 5. EnronQA の採点とモデルの取得（p0004）

EnronQA の回答は自由記述なので，実験の後に判定モデル（`data.enronqa.judge_model`．既定は qwen3:8b）で採点する．
判定のプロンプトは EnronQA の原論文の付録 B.6 と同じで，判定モデルは正解のメールを見て回答が正解と一致するかを判定する．

```bash
bash scripts/tasks/remote.sh fetch_ollama_models qwen3:8b qwen3:14b qwen3:1.7b  # 制御点でモデルを取得する
bash scripts/tasks/judge.sh up qwen3:8b             # 制御点と wafl500〜509 の GPU で判定モデルを起動する
bash scripts/tasks/judge.sh validate <out_name>     # 付属の別解・誤答で判定モデルを検証する
bash scripts/tasks/judge.sh run <run_id>...         # 採点し，results/<run_id>/judgements.jsonl を取得する
mise run analyze <run_id>                           # 正答率に採点の結果を使う
bash scripts/tasks/judge.sh down
```

- データセットとモデルは全て制御点で取得する（gpu2 のディスクは空きが少ない）．
- `judgements.jsonl` には質問 ID・正誤・回答と正解のメールの最長共通部分列の比率だけを書く．メールの本文と判定モデルの出力は
  制御点の `<data_dir>/enronqa/judge_raw/` にだけ残す．
- `judge.sh up` は GPU の PC の専門家のコンテナを止める（GPU を判定モデルに使うため）．実験の後に使う．
- 長い採点の途中で判定モデルの Ollama が止まることがある（p0007 の A5・A6 で計 3 回）．`judge.sh resume <run_id>...`
  （全候補も採点するなら `resume-candidates`）は `run`・`run-candidates` と同じ採点を，次のように途中から再開できる形で行う（p0007 A6-S1）．
  - 採点した件（質問・回答の組）を，1 件ずつ制御点の `<data_dir>/enronqa/judge_raw/<run_id>.<model>.progress.jsonl` へ追記する
    （判定モデルの出力を含むので results には置かない）．同じ run_id で再実行すると，判定モデルへの入力が同じ件を飛ばす．
  - 1 回の要求は 300 秒で打ち切り（`--request-timeout-s`），失敗した要求が 6 回連続したら，まだ送っていない要求は送らずに終わる．この場合は
    judgements.jsonl などの出力を書かず，終了コード 3 を返す（`atrium judge --resume --request-timeout-s <秒>` の直接の実行でも同じ）．
  - Ollama の起動し直しは呼び出し側が行う：`judge.sh up <model>` の後に，同じ `judge.sh resume ...` をもう一度実行する．
  - 採点が完了したときの出力は，`run` と同じ形式・同じ内容である．`resume` を付けない従来の実行は，進捗のファイルを読み書きしない．

## 6. 実機を使わない評価と連続実行

実機のノードを使わず，制御点のコンテナでスコアから評価するもの（メールの本文と埋め込みは制御点にだけあるため）は，次の手順で流す．
各評価の入力・出力・指標は [d0004](d0004_metrics.md) にある．

```bash
# 1. 今の作業ツリーでイメージを build して registry へ push する（deploy の前半だけ）
bash -c 'source scripts/tasks/lib.sh && sync_to_control && open_registry_tunnel && publish_images'
# 2. 制御点のコンテナで評価を 1 回流す（出力は制御点の results/<out_name>/）
bash scripts/tasks/remote.sh advert_eval   <out_name>                              # RQ-A（EQ2）
bash scripts/tasks/remote.sh cascade_eval  <out_name> <reference_run>              # 二段ルーティング centroid_probe（Iteration 1）
bash scripts/tasks/remote.sh probe_reach   <out_name> <placement_run>              # centroid_probe の K ごとの届くデバイスの数と再現率（Iteration 4）
bash scripts/tasks/remote.sh device_probe_eval <out_name> <placement_run> <reference_run>  # device_probe の D ごとの hit@2 と D の選択（Iteration 7．reference_run は Iteration 1 の cascade-eval）
bash scripts/tasks/remote.sh churn_eval    <out_name> <placement_run> <reference_run>   # 参加・離脱（EQ7a）
bash scripts/tasks/remote.sh churn_cascade_eval <out_name> <placement_run> <device_probe_run> <churn_run>  # 二段の方式の参加・離脱（Iteration 15．device_probe_run は Iteration 7 の device-probe-eval，churn_run は EQ7a）
bash scripts/tasks/remote.sh churn_join_eval <out_name> <placement_run> <cascade_run>  # 参加の通知の遅れ L ごとの評価（Iteration 16．cascade_run は Iteration 15 の churn-cascade-eval）
bash scripts/tasks/remote.sh churn_leave_eval <out_name> <placement_run> <join_run>  # 離脱の通知の遅れ L_leave ごとの評価（Iteration 17．join_run は Iteration 16 の churn-join-eval）
bash scripts/tasks/remote.sh churn_refill_eval <out_name> <placement_run> <join_run>  # 返事の無い probe の枠を補う変種の評価（Iteration 18．join_run は Iteration 16 の churn-join-eval）
bash scripts/tasks/remote.sh churn_budget_eval <out_name> <placement_run> <refill_run>  # device_probe の D ごとに補う変種と補わない構成を同じ問い合わせの数で比べる評価（Iteration 19．refill_run は Iteration 18 の churn-refill-eval）
bash scripts/tasks/remote.sh node_bench    <out_name> <placement_run> <target_host> <concurrency> [max_procs]  # 専門家ノード 1 台への負荷試験（Iteration 9．max_procs は負荷生成のプロセスの数の上限で省略時 4．deploy でノードを起動した後．placement_run は同じ deploy の実行）
bash scripts/tasks/remote.sh owner_eval    <out_name> <reference_run>              # 持ち主推定の入力を揃える（p0005 T2）
bash scripts/tasks/remote.sh header_eval   <out_name> <reference_run> [t2_run] [cascade_run]  # T2 の入力からヘッダーを除く（Iteration 2 の R1・R2）
bash scripts/tasks/remote.sh newcomer_eval <out_name> <reference_run> [n_newcomers]  # 150 人での新参者（p0005 T3）
bash scripts/tasks/remote.sh central_eval <out_name> <c1_run> [<name>=<run> ...]  # 中央集約ベースライン（p0006 P1．c1_run は routing=all・snippet_return の実行）
bash scripts/tasks/remote.sh exposure_eval <out_name> <p2p,...> <name>=<run>[:<1 問あたりの値>] ...  # 外に出た文書の重複なしの数と H-B の判定（p0007 B．p2p は判定に使う条件の name）
# 主構成（owner_answer）の露出を質問者と委託先の GPU の PC の受け手ごとに数える集計（d0009 A4）は，操作端末でオフラインに次を流す
# uv run python scripts/d0009/a4_exposure_total.py --h <run> [--h-reruns <run> ...] --h2 <run> --test <run> --out results/<out_name>
bash scripts/tasks/remote.sh frontier_eval <out_name> <placement_run|-> [methods] [--dataset enronqa|feb4rag|medrag]  # 汎用のルーティング方式のフロンティア（p0006 P2・P3．FeB4RAG・MedRAG は配置が要らないので - を渡す）
bash scripts/tasks/remote.sh build_summary <out_name> <placement_run>  # term_probe・hybrid_probe・bm25_probe の要約とオフラインの選択（p0006 P4・p0007 A4．bm25_probe の前に，同じ要約の bm25_stats.npz を作るため必ず流す）
# 3. 結果を操作端末へ取得する
rsync -az wafl-ctrl5:<remote_dir>/results/<out_name>/ results/<out_name>/
```

- `<reference_run>` は退行の確認の基準にする EQ2 の実行（`20261009_eq2_advert_eval`）．評価は実験の前に条件と基準を journal に書いて push し，結果を見て変えずに 1 回だけ流す．
- LOSO（`atrium loso`）と，EQ7b の集計（`atrium churn-live-report`）は操作端末で動く．
- 評価を流している間はリポジトリを編集しない（publish が作業ツリーから build するため）．

条件ごとに deploy し直す実験（EQ8〜EQ10・EQ7b・負荷試験）は，条件の一覧（`<run_id> key=value ...` の行）を読んで，各回の前に deploy → start → analyze を行う連続実行のスクリプトで流す．
実際のスクリプトは `results/20261011_eq8_summary/eq8_chain.sh`（EQ8〜EQ10．採点を含む）と `results/20261014_t4_load_summary/t4_chain.sh`（負荷試験．失敗した問を流し直さず，失敗率が高い条件より上を飛ばす）にある．

```bash
(nohup setsid sg docker -c "bash <chain.sh> <log> <specs>" > <log>.nohup 2>&1 < /dev/null &)
```

- 連続実行の間は，commit しない（HEAD が進むと，deploy で作ったイメージと start の版が合わず止まる）．`config.yaml` は各回の後と終了時に元へ戻る．
- 起動するプロセスが `docker` グループを持たないと docker のソケットに触れないので，`sg docker -c` で起動する．
- 結果のある回は飛ばされるので，止まったら同じ条件の一覧で再実行すればよい．

## 7. 実機の動的な測定（p0007 C・E1・E2．`freshness-run`・`failure-run`・`join-run`）

新しいメールの追従（C）・障害（E1）・参加（E2）を，31 台の実機の壁時計で測る．3 つのコマンドは質問者のコンテナで動き，
ノードの管理 API（[d0001](d0001_architecture.md) §3）で状態を変える．測る時間は壁時計なので，**実機を専有して 1 つずつ流す**（他の実験・deploy と同時に流さない）．

### 7.0 共通の準備

```bash
# 1. config.yaml を次にする（既存のキーの意味は変わらない．node_admin は追加のキー）
#    cluster.node_admin: true       # ノードを atrium-node-embed（CPU 版の torch つき）で動かし，埋め込みモデルと中央の索引の資材を配る
#    experiment.routing: hybrid_probe / answer_mode: retrieval_only   # 答えられるかを，上位 5 通に正解のメールが入るかで測る
#    experiment.node_workers: 1 / requester_procs: 1 / question_limit: null
# 2. 各ノードの空きを確かめる（atrium-node-embed は約 3 GB．ディスクの使用率が 90% を超えるなら deploy しない）
bash scripts/tasks/remote.sh data_status   # 制御点の空き．ノードは ssh <host> df -h / で確かめる
# 3. deploy（条件ごとの deploy の約 3〜10 分に，node-embed の build・取得が加わる）
mise run deploy
```

流し方は 3 つとも同じで，制御点で切り離して起動し，終了の印を待ち，結果を `results/<run_id>/` に回収する．

```bash
bash scripts/tasks/live_run.sh <freshness_run|failure_run|join_run> <run_id> [コマンドの引数...]
```

- 流している間は commit しない（HEAD が進むと，deploy で作ったイメージと版が合わず止まる）．`mise run check` は流す前に通しておく．
- 出力は `<run_id>/verdict.json`（`verdict_original`）・`sim_vs_live.json`（オフラインの予測と実機の値）・`run_meta.json`．
  メール本文は保存しない．回答文を残す実行（`snippet_return` など）は `scripts/tasks/sanitize_results.py` を通してから commit する．

### 7.1 新しいメールへの追従（`freshness-run`．C）

```bash
# 本番（約 30 分．T = 600 秒の待ちを含む．後から届くメール 294 通を 0.5 秒間隔で届ける）
bash scripts/tasks/live_run.sh freshness_run p0007_c_freshness --intervals 0,60,600,inf --arrival-gap-s 0.5
# 小さな確認（20 通だけ．判定の符号検定は 5 通以上が要る）
bash scripts/tasks/live_run.sh freshness_run p0007_c_smoke --intervals 0,5,inf --n-arrivals 20
# 測定の道具の負荷を抑えた本番（p0007 C の測り直し．下の注意）．routed を含めて，繰り返しを 2 秒で打ち切る
bash scripts/tasks/live_run.sh freshness_run p0007_c_freshness_quiet --intervals 0,60,600,inf --arrival-gap-s 0.5 --poll-timeout-s 2
# 主構成の取得（bm25_probe・RRF）・H の質問で BM25 の追加の費用を測る（d0009 A5．question_split は config.yaml．中央の転送は届いて未転送のメールをまとめて足す）
bash scripts/tasks/live_run.sh freshness_run d0009_a5b_r1 --intervals 0,60,600,inf --arrival-gap-s 0.5 --poll-timeout-s 2 --central-coalesce
```

- **`--poll-timeout-s`（既定 30 秒）に注意**：答えられないメール（持ち主の上位 5 通に入らない 11%，routed では 30%）は，上限まで間隔 0 で検索を繰り返す．
  既定のままだと 289 通の本番では，この繰り返しが 1 プロセスのノードを占有して，答えられるメールの時間も届いた順に伸びる（先頭 40 通の p50 0.6 秒が最後の 40 通で 7 秒．p0007 C の主の実行）．
  答えられるメールは全て 1 回目の検索で答えられるので，2 秒にすれば時間は変わらず負荷が下がる（p50 0.39 秒）．
- 質問者の HTTP クライアントは，待機中の接続を 2 秒で捨てる（`CLIENT_KEEPALIVE_EXPIRY_S`）．ノード（uvicorn）が閉じる 5 秒と同じ httpx の既定では，同じ時刻に作った接続の束が閉じた直後に再利用されて `ReadError` になり，測定が止まった．
- 時間と正答率は別の実行で測る（`answer_mode: retrieval_only` と `snippet_return`）．`snippet_return` の実行では，質問者が生成を順に待つので中央の転送の壁時計が遅れる．
  イベントは予定の時刻の順に処理するので，どの質問がどの時点の索引を見るかは変わらない．この実行は `--no-routed --poll-timeout-s 2` で流し，**時間は使わず正答率だけを使う**（routed の繰り返しが生成を呼ぶため）．
- 3 回の実行の集計は `uv run python results/p0007_c_live/c_report.py`（`results/p0007_c_verdict/`）．

- test の正解メールの 10%（種 12）を実験の開始時に持ち主の索引から外し，途中で 1 通ずつ届ける．**届けなかったメールは P2P・中央とも外したまま**にする．
- P2P：持ち主のデバイスが CPU で埋め込み（`embed_s`），索引に足し（`add_s`），足した直後から持ち主のデバイスへ質問を繰り返す．
  **答えられるまでの時間は，持ち主のデバイスへ直接質問したとき（direct）の正解のメールが上位 5 通に入るまで**を主とする．公開情報（hybrid_probe の要約）は
  届いたメールを含んで作ってあり，作り直さないので，設定の routing を通した時間（routed）は参考にとどめる．
- 中央：間隔 T（開始を 0 とする T の倍数の時刻）に，届いたメールを持ち主のデバイスから取り出し（転送の大きさ・時間），質問者が埋め込んで索引に足す（`embed_s`・`add_s`）．T = ∞ は転送しない（打ち切り）．
- 判定（事前登録）：P2P の p50 < 1 秒，かつ中央の T ≥ 60 秒の全てより有意に短い（対にした片側の符号検定，α = 0.05）．`verdict.json` の `comparisons` に T ごとの p 値がある．
- 新しいメールについての正答率：`answer_mode: snippet_return` で deploy して流すと，届いてから 1 秒後（`--ask-delay-s`）の質問の回答が `<run_id>/<条件>/results.jsonl` に残る．
  `bash scripts/tasks/judge.sh up qwen3:8b` の後 `bash scripts/tasks/judge.sh run <run_id>/p2p <run_id>/central_T0 <run_id>/central_T60 ...` で採点し
  （判定モデルの原文は `<data_dir>/enronqa/judge_raw/` に条件名で残るので，同じ条件名の実行は上書きされる），
  `uv run atrium freshness-accuracy --run-dir results/<run_id>` で条件ごとの正答率（`accuracy.json`）を出す．
- 失敗時：`pre_arrival_hit_rate` が 0 でない（外した直後にメールが見つかる）なら外し方か質問の誤りで，結果を使わない．`/v1/admin/embedder/load` が 501 なら deploy が `node_admin` でない．

### 7.2 障害（`failure-run`．E1）

```bash
# 本番（約 30 分．止め方 2 種 × k 4 通り × 約 80 秒 ＋ 中央の再起動）
bash scripts/tasks/live_run.sh failure_run p0007_e1_failure --ks 1,3,6,10 --modes availability,container
# 小さな確認（availability だけ．k = 1・3）
bash scripts/tasks/live_run.sh failure_run p0007_e1_smoke --ks 1,3 --modes availability --down-s 15 --baseline-s 5 --post-s 10
# 中央の停止時間 S を振った再集計（d0009 A5．実機は使わない．results/d0009_a6_failure_r{1,2,3} を読み，results/d0009_a5_outage_sweep へ書く）
uv run python scripts/d0009/a5s_verdict.py
```

- 止めるノードは `host` の一覧から種 12 で k 台を選ぶ（`choose_names`）．質問は `--stream-parallel` 本（既定 4）で流し続け，`--answer-deadline-s`（既定 5 秒）までに
  正解のメールが上位 5 通に入った質問を「答えられた」として，答えられた割合を時間の関数にする（止まったノードへの要求は応答が無く，既定の打ち切りが 120 秒と長いので，
  時間切れの質問は答えられなかったものとして数え，ほかの質問を止めない）．時刻 0 は止める操作が終わった時刻．止める前（`--baseline-s`）・
  復旧の操作を始めるまで（`--down-s`．P2P は k 台を再開，中央は再起動の開始．**中央も同じだけ止まっているとみなす**）・復旧のあと（`--post-s`）を測る．
- 止め方：`availability` は `/v1/admin/availability`（プロセスは生きていて 503）．`container` は `docker compose stop node` と `start node`
  （node サービスだけ．**データ・イメージ・Ollama は消さない**）．質問者のコンテナは ssh できないので，`failure_run.sh` が `results/<run_id>/ctl/req/` の頼みを
  `scripts/remote/failure_control.sh` の決まり（許可のホストの node サービスの stop・start だけ）で ssh で実行する．
  **止めたノードは必ず再開する**：(1) `atrium failure-run` は途中で失敗・SIGTERM でも再開してから終わる，(2) `failure_run.sh` は終了時に `ctl/stopped.txt` に残ったホストを全て再開する
  （再開できないホストがあれば終了コード 1 と，手で再開するコマンドを出す）．万一止まったままのときは，ノードで `cd <remote_dir> && docker compose start node`．
- 検出：生存の確認（`/v1/profile`）を `--poll-interval-s` ごとに繰り返し，止めた直後から最初に失敗するまでの時間（`detection_s`）．availability は 503 で数 ms，
  コンテナの停止は，止まったポートが SYN に応答しないので生存の確認の打ち切り（2 秒）で止まったと分かる（実機の煙試験）．実際の質問が最初に失敗（時間切れ）するまでの時間は `first_failed_request_s`．
  質問者の要求の既定の打ち切り（`RETRIEVE_TIMEOUT_S` = 120 秒）の間，その要求を待つので，質問者に失敗検出の仕組みが無い今の実装では，止まったノードに probe を送る質問は時間切れになる．
- 再開：再開の頼みから `/v1/profile` が返事をするまでの時間（`ready_s`．コンテナの起動・索引の読み込みを含む）．
- 中央：中央の索引を持つ子プロセスを強制終了し，起動し直して最初の質問に答えるまでの時間（`restart_to_answer_s`．インタプリタの起動・import・索引の読み込みを含む．`index_load` が `central_index` と同じ内訳）．
  冗長化（2 台）は `central.redundancy` に切り替え時間の見込み（検出の測定値＋操作 0 秒の仮定）とデータ複製の費用を残す．2 台目は立てない．
- 判定（事前登録）：窓 W = `--down-s` ＋ 中央の再起動の時間 ＋ `--post-s` の中の答えられた割合の時間積分が，測った全ての（止め方，k）で P2P > 中央（中央は `--down-s` ＋ 再起動の時間まで 0）．
  `verdict.json` の `rows` に値が並ぶ．中央の再起動の時間は索引がページキャッシュにある温かい状態の値（コンテナの中の子プロセス）で，ディスクから読み直すと長くなる（限界）．
  `sim_vs_live.json`：止めている間の答えられた割合の予測（平常の割合 × 正解の受信箱が動いている割合）と実測．
- 診断：`failure.json` の `p2p[].questions`（質問ごとの記録）を，止めている間（`0 <= t_s < down_s`）の時間切れか否かで分けると，container の停止で割合が下がる原因を切り分けられる
  （`results/p0007_e_live/e_report.py` の `diag_rows`．p0007 E の結果：時間切れの質問が下がりの全てで，時間内に答えた質問の割合は平常と同じ）．
  集計は `uv run python results/p0007_e_live/e_report.py`（`results/p0007_e_verdict/`）．本番の実測の値（p0007 E）は journal の「p0007 E：障害と参加の結果と判定」．
- 主構成（`answer_mode: owner_answer`．d0009 A6 障害）：質問は `experiment.question_split`・`question_limit` で選ぶ（test・null なら従来どおり全問）．「答えられた」は
  `--answer-deadline-s` 以内に `error` なしで終わり，選んだ候補の文脈（`owner_answer.candidates[chosen_index].context_doc_ids`）に正解のメールがあること
  （`answer.save_candidates: true` が要る．正誤は採点しない）．`p2p[].owner` に，回答を返した割合・持ち主の候補が入った割合・締め切りの半分以内の割合と，失敗の形
  （deadline・http・table_miss・other）を残す．`retrieval.ce_scores: table` の表（`ce_table/holdout_owner.jsonl`）に無い組は KeyError（table_miss）の失敗になるので，
  止めた台を避けて別の受信箱が選ばれる測定の前に，`scripts/d0009/a6f_owner_table_all.py` で全受信箱の上位 5 通へ表を作り足す．流し方は `scripts/d0009/a6f_chain.sh`．
- 止まったノードを外す仕組み（d0009 B1．`experiment.peer_health`）：質問者が `/v1/alive` で全ノードの生存を確かめ，止まったノードを問い合わせ先から外す（設定の意味は [d0002](d0002_configuration.md)）．
  実行は `scripts/d0009/b1_chain.sh`（`b1_config.py` で a6f の条件に `peer_health` を足して deploy → smoke → r1〜r3．smoke で止めていないノードが外されたら `fail_threshold` を 2 へ 1 回だけ上げて流し直す）．
  結果は `results/d0009_b1_exclusion_{smoke,r1,r2,r3}/`，集計は `uv run python scripts/d0009/b1_verdict.py`（`results/d0009_b1_exclusion/{verdict.json,b1_summary.json,analysis_report.md}`．Iteration 30 との比較を含む）．
- 失敗時：`ctl/ack` が出ずに `TimeoutError` なら `failure_run.sh` の watcher が動いていない（`results/<run_id>/start.log`）．`node_admin` でなければ管理 API が無く availability が 404．

### 7.3 参加（`join-run`．E2）

```bash
# 本番（1 時間以上の見込み．最初のメンバー 27 台が同時に公開情報を作る準備と，加わる 3 台の公開情報の作成が，各 10 分以上．感度は 3 通りの質問の流れ）
bash scripts/tasks/live_run.sh join_run p0007_e2_join --n-devices 3 --delays 0,10,100
# 動作確認（数分．最初のメンバーを 3 台，公開情報に使うメールを受信箱ごとに 40 通に絞る．本番の測定ではない）
bash scripts/tasks/live_run.sh join_run p0007_e2_smoke --n-devices 1 --delays 0,10 --stream-questions 80 \
  --initial-devices 3 --summary-max-docs 40
```

- **デバイスの CPU での公開情報の作成は長い**：本文の埋め込み（arctic-embed-m）を CPU で全メール（1 台に約 2,400 通）に対して行う．煙試験の実測は，GPU の PC（192.168.15.106）の CPU で
  1 通 0.17 秒（200 通で 38.6 秒）．i5-8350U のノード（13.x・14.x）では，全メールの作成が 120 秒の打ち切りを超え，同じノードで 2 つの作成が重なると 12 分以上でも終わらなかった
  （全メールの所要時間は本番で初めて測る）．打ち切りは `SUMMARY_TIMEOUT_S` = 1 時間．同じノードへ要求を重ねると遅くなるので，本番は 1 台ずつ 1 回だけ要求する（準備の 27 台は別々のノード）．
  これが P2P の参加の時間の主な費用で，GPU のデバイスも CPU で作る（既存機材の費用の測定のため）．
- 加えるデバイスはホストの無作為抽出（種 12．3 台 = 15 受信箱）．測定の始めに `/v1/admin/availability` で離脱させ，参加の時刻に有効にする
  （**既存の churn の再生は `experiment.churn`・retrieval_only・CHURN_ROUTINGS を要求し，hybrid_probe の要約の配布を持たないので，代替として availability API で後から有効化する**．ノードの起動・索引の読み込みの時間は含まない）．
- P2P：参加の時刻 t0 から，(a) 有効になる（`up_s`），(b) デバイスが自分のメールだけから公開情報（hybrid の要約．語の統計と本文の重心）を作る（`/v1/admin/summary`．デバイスの CPU．`device_*_s` に内訳），
  (c) 質問者がプロファイルを取り，全デバイスの公開情報から CORI の重みを作り直してルーターを差し替える（メンバー表に載る．`member_s`），(d) その受信箱の質問に答えられる（`answers[].answer_s`）．
  公開情報の大きさは `payload_bytes`（JSON）・`published_bytes`（`advert_bytes` と同じ数え方）．デバイスの外へ出たメールは 0 通．
- 中央：同じ t0 から，加わる受信箱の全メールを持ち主のデバイスから取り出し（`transfer_bytes`・`transfer_s`），質問者が埋め込み（`embed_s`），索引に足し（`add_s`），質問に答えられるまで．
- 判定（事前登録）：P2P の答えられるまでの時間（受信箱ごと）の中央値が中央より短い，または中央の 1.25 倍以内で転送量が小さい（`verdict.json` の `branch`）．
- 通知の遅れ L_join（`delays`）：質問の流れ（加わる受信箱の全質問と，同数の他の質問を混ぜたもの）の中で，質問者が加わったデバイスの公開情報を使い始めるのを L 問遅らせたときの，通知の前後の hit と，各受信箱が最初に答えられた位置．
- `sim_vs_live.json`：参加前の hit（予測 0）と実測，組み立てた要約とオフラインの `build-summary` の要約の probe の候補の一致率（配置が違えば null）．
- 本番の所要（p0007 E2）：約 1 時間 36 分．最初のメンバー 27 台の公開情報の作成を含む準備が約 1 時間（デバイスの p50 1,085 秒），加わる 3 台は同時に作り，
  i5-8350U のノードで 1,281〜1,499 秒（1 通 0.49〜0.52 秒），GPU の PC の CPU で 313 秒（1 通 0.15 秒）．中央は 3 台を順に転送・埋め込みして 132 秒．
- 失敗時：途中で止まっても `atrium join-run` と `join_run.sh` が全ノードを有効にし直す．直らなければ `curl -X POST http://<host>:8100/v1/admin/availability -d '{"up": true}' -H 'content-type: application/json'`．
- 主構成での測り直し（`routing: bm25_probe`・`answer_mode: owner_answer`．d0009 A6 参加）：config は `scripts/d0009/a6j_config.py`（P の条件 ＋ `cluster.node_admin: true`），
  流し方は `scripts/d0009/a6j_chain.sh`（表の確かめ → deploy → smoke → 3 ラウンド）．引数の違いは次のとおり．
  `--delays=`（空．通知の遅れの感度を流さない．`live_run.sh` は引数を 1 つの文字列に展開するので空の値は `=` で結ぶ）・`--max-tries-per-inbox 5`・
  `--central-mode c1_rrf_ce`・`--owner-table /data/enronqa/ce_table/holdout_owner_join.jsonl`・`--central-table /data/enronqa/ce_table/holdout_join.jsonl`．
  - P2P：ルーターは `Bm25ProbeRouter`．`Bm25Stats` は公開情報から質問者が組み立てる（`device_summary.assemble_bm25_stats`．各デバイスの公開情報の `bm25_len_total`
    〔本文の `tokenize` の語数（フィルタ前．最小 1）の合計〕・`n_docs`・語ごとの文書頻度の合計．`atrium build-summary` と同じ定義）．質問は `question_split` の
    各受信箱の先頭 `--max-tries-per-inbox` 問（ファイルの順．test は従来どおり質問 ID の順）．「答えられた」は選んだ候補の文脈に正解のメール（`owner_answer`．正誤は採点しない）．
    試行ごとの記録（`answers[].rows[]`：qid・answered・finished_s・e2e_s・failure_kind・時間の内訳）を残す．表に無い組の失敗は `failure_kind: table_miss`．
  - 中央（`--central-mode c1_rrf_ce`）：RRF の上位 `retrieval.k_ret` 通を cross-encoder の表で並べ替えた上位 5 通 → 生成（`central_generation: gpu_nodes`．GPU の PC の `/v1/generate`）．
    「答えられた」は上位 5 通に正解かつ失敗なし．索引への追加（BM25 の作り直し）は別のスレッドで行い（`bm25_s` に残る），その間の検索は追加前の索引で答える
    （`CentralIndex` は行列と BM25 を一緒に公開する）．表は `scripts/d0009/a6j_tables.py`（gpu4）で作り足す（既存の表は書き換えず，`holdout_owner_join.jsonl`・`holdout_join.jsonl` を新しく置く）．
  - `sim_vs_live.json` の `bm25_stats_vs_offline`（G-A）：質問者が組み立てた `Bm25Stats` と `summary/bm25_stats.npz` の差（`n_docs`・`avg_doc_len` の相対差・語ごとの文書頻度の不一致の数）．
  - 集計：`scripts/d0009/a6j_verdict.py` → `results/d0009_a6_join/{verdict,join_summary}.json`．

## 8. 負荷・エネルギーの測定（p0007 D．`results/p0007_d_live/`）

条件（`central`・`central_norrf`・`semi`・`p2p`・`p2p_ref`）× parallel × 3 回を，ブロックランダム化して流す．中央（`routing: central_local`）の生成を GPU の専門家 10 台へ分ける準集権は
`experiment.central_generation: gpu_nodes`（[d0002](d0002_configuration.md)）．

```bash
python3 results/p0007_d_live/make_specs.py > results/p0007_d_live/specs.txt      # 3 ブロックの順序（種 12）と各実行の設定
nohup bash results/p0007_d_live/d_chain.sh results/p0007_d_live/chain.log results/p0007_d_live/specs.txt > results/p0007_d_live/chain.nohup 2>&1 &
uv run python results/p0007_d_live/d_report.py --out-dir results/p0007_d_verdict     # 3 回の範囲・判定（verdict_original）・K3/K4・エネルギー
mise run stop
```

- `d_chain.sh`：条件が替わる行の前に `mise run deploy`（ノードを作り直す），同じ条件の中は `scripts/remote/sync_config.sh` で config.yaml だけを配り直す
  （`mise run start` が配った設定の一致を確かめるため．ノードが読まない `experiment.parallel`・`question_limit` だけが違うときに限る）．
  各実行の前後に `scripts/remote/energy_log.sh` で GPU 11 台の電力を記録し（アイドルを前後に約 20 秒），`gpu_apps_snapshot.sh` で他の利用者の GPU の使用を残す．
  `results/<run_id>/run_meta.json` が無い行だけ流す（再開できる）．実行の間は commit しない（イメージの git のコミットが変わると start が止まる）．
- **GPU の PC は他の研究と共有されうる**：`gpu_apps_pre.txt`・`gpu_apps_post.txt` に ollama 以外の GPU プロセス（使用率）が出ていたら，その実行の処理量・decode・エネルギーは共有の影響を含む．
  エネルギーの事前登録の主（11 台の合計）も他の利用者の電力を含むので，使う GPU だけの増分（`d_report.py` の `net_j_per_q_used_gpu`・`est_gross_j_per_q_used_gpu`）を併用する．
- エネルギーは GPU の消費電力だけ（RAPL は全台で読めない）．CPU の専門家の電力は測れない．
- `energy_log.sh` の記録は制御点自身の `$REMOTE_DIR/energy/<run_id>/` にも置かれる．`mise` のタスクの同期（`sync_to_control`）がこれを消さないよう `--exclude /energy/` を付けてある．

