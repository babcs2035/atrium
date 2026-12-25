# d0002 設定：config.yaml の各項目

`config.yaml` は実験条件の唯一の情報源である．操作端末・制御点・各ノードのコンテナが同じファイルを読む．
型と既定値は `src/atrium/config.py` が定め，未知のキー（誤記）は読み込み時にエラーになる．
値の確認は `uv run atrium config get <キー>`（例: `cluster.control`）で行う．

## 設定の経路（環境変数を使わない）

実験・環境の制御は `config.yaml` の編集だけで行い，環境変数や `.env` ファイルでは何も制御しない．

| 値を使うもの | 経路 |
|---|---|
| Python のコード（専門家ノード・質問者・分析など） | `load_config()` が `config.yaml` を読む．コードは `os.environ` を読まない（テストで検査している） |
| 専門家ノードのシャード・ノード ID | deploy が `atrium render-compose` で，`docker/compose.node.yml` のひな形を埋めた `compose.yml` を作り，`atrium node` の引数として渡す |
| compose（ポート・Ollama のバージョン・並列数・UID など） | 同上．ひな形の変数は `render-compose` が `config.yaml` から埋める．埋まらない変数があればエラーになる |
| シェルスクリプト | 起動のたびに `src/atrium/shell_config.py`（Python と PyYAML だけで動く）が `config.yaml` を読んでシェルの変数にする（`eval "$(python3 src/atrium/shell_config.py config.yaml)"`）．設定を書き出すファイルは無い．操作端末のタスクは，先に `atrium.config` で検証してから読む．操作端末だけが持つ git のコミットは，start の引数で制御点へ渡す |
| 実験の記録に残すコミット | イメージの build 時に `/etc/atrium-git-head` へ書き込み，実験の記録（`run_meta.json`）と start の照合が同じファイルを読む |

Ollama・Hugging Face・uv など外部のツールが読む環境変数（`OLLAMA_MODELS`，`HF_HUB_OFFLINE`，`HF_HOME` など）は，
そのツールの設定に必要なので compose とイメージに書いてある．これらは `config.yaml` から変えられる条件ではなく，
基盤の固定の構成である（`OLLAMA_NUM_PARALLEL` だけは `llm.requester_num_parallel` から埋める）．

## experiment

| キー | 値 | 意味 |
|---|---|---|
| `kind` | `e0_measure` / `e1_routing` | E0（実機の実測）か，連合 RAG の実行か |
| `dataset` | `medrag` / `feb4rag` / `enronqa` | MIRAGE ＋ MedRAG コーパス（4 データ源）か，FeB4RAG（13 エンジン）か，EnronQA（150 人の受信箱．p0004） |
| `routing` | `ragroute` / `all` / `random` / `none`，p0004 で `oracle` / `flood_score` / `card_sim` / `term_sketch` / `centroid_sim` / `multi_centroid`，Iteration 1 で `centroid_probe`，Iteration 7 で `device_probe`，p0006 P4 で `term_probe`・`hybrid_probe`，p0007 A4 で `bm25_probe`，p0007 I4 で `central_local` | 問い合わせ先の選び方（RAGRoute の 4 方式と，公開情報を使う方式．[d0001](d0001_architecture.md) §5）．`central_local`（p0007 I4．EnronQA の `answer_mode: snippet_return`・`requester_procs: 1` だけ）は質問者が全 73,772 通の 1 つの索引を持ち，ノードに問い合わせずに上位 5 通を取って質問者の LLM が答える（B1 相当）．索引は `atrium.central_eval` と同じ作り（fp32 の内積・同点は行の番号の小さい方）で，質問者の起動時に作る．その秒数は `run_meta.json` の `central_index`（`total_s`・`read_docs_s`・`read_emb_s`・`n_docs`．`retrieval.fusion: rrf` のときの BM25 の索引の秒数 `bm25_s` は `total_s` に含む）に残る．deploy が質問者へ受信箱の chunk と埋め込みを配る．C1 との文書 ID の一致は `atrium central-local-eval` で確かめる |
| `answer_mode` | `retrieval_only` / `snippet_return` / `local_answer` / `snippet_return_small` / `delegate_gpu` / `gold_context` / `owner_answer` | LLM を呼ばず検索まで／断片返却型／宿る型／断片返却型で質問者が専門家と同じ小型のモデルを使う（B3．p0004）／GPU の無い専門家が対応づけた GPU の専門家に断片を渡して答えさせる（B4．p0004）／検索もルーティングもせず，正解のメール 1 通だけを文脈にして質問者が答える（C0．p0006．評価専用で EnronQA のみ．`run_meta.json` に `evaluation_only: true`．deploy が受信箱の chunk（本文）を質問者へ配る）／Router が選んだ上位 m 受信箱が，それぞれ自分の上位 5 通だけで 8B が答え，`answer.aggregate` で 1 つに統合する（p0007 I2．EnronQA のみ．GPU の無い専門家は B4 と同じく対応づけた GPU に断片を渡して答えさせる．詳細は下の `answer`） |
| `question_limit` | 整数または `null` | 各問題集の先頭からこの数だけを使う（動作確認用） |
| `question_split` | `test`（既定）/ `dev` / `holdout` / `holdout2` / `holdout_q` / `holdout3` / `holdout4` / `holdout5` | 流す質問の分割（p0007 A1）．`dev` は `dev_questions.jsonl`（設定の選択用．EnronQA のみ．`churn` とは併用できない）．`holdout`（d0009 A3）は `holdout_questions.jsonl`（test の受信箱ごとの並べ替えの 21〜40 番目．判定専用．`atrium data enronqa holdout`・`holdout-queries` が既存のファイルを変えずに追加する．クエリ埋め込みは `queries/holdout/`）．`holdout2`（d0009 B3）は同じ並べ替えの 41〜60 番目（`holdout2`・`holdout2-queries` の step．クエリ埋め込みは `queries/holdout2/`），`holdout_q` は holdout と holdout2 の連結（`holdout-q` の step．クエリ埋め込みは `queries/holdout_q/`）で，1 つの実行で両方を流すためのもの．`holdout3`（d0009 B3_inbox_context_live）は同じ並べ替えの 61〜80 番目（`holdout3`・`holdout3-queries` の step．クエリ埋め込みは `queries/holdout3/`．約 2,720 問）．`holdout4`（d0010 A2）・`holdout5`（Iteration 74）は同じ並べ替えの 81〜100・101〜120 番目（`holdout4`・`holdout5` と `-queries` の step．クエリ埋め込みは `queries/holdout4/`・`queries/holdout5/`）．`question_limit` は選んだ分割の中で各受信箱（問題集）の先頭からの数．`run_meta.json` に `question_split` が残る．採点（`judge.sh`）は dev の質問にも使える．`analyze` の `test` 欄は dev の実行では空になるので `all` 欄を見る |
| `parallel` | 整数 | 質問者が同時に処理する質問数 |
| `seed` | 整数 | `random` のルーティングと，FeB4RAG の重心の無作為抽出の種 |
| `http_pool` | `shared`（既定）/ `shared_unlimited` / `per_node` | 質問者の HTTP 接続の持ち方（Iteration 5）．`shared`：全ノードと Ollama で 1 つの池（`max_connections` = 512）．`shared_unlimited`：1 つの池のまま上限なし．`per_node`：専門家のノードの origin ごとに別の池（各 64 本）を持ち，ノード以外の宛先（質問者の Ollama など）は上限 512 の既定の池を使う．要求の内容・宛先・選択は変わらない．`run_meta.json` に `http_pool` と質問処理中の質問者の CPU 時間（`requester_cpu_s`・`requester_cpu_util`）が残る |
| `requester_procs` | 整数（既定 1） | 質問者のデバイスの上で問を分けて同時に流すプロセスの数（Iteration 8．`atrium.requester_procs`）．`parallel` は全プロセスの合計の同時の問の数で，各プロセスへほぼ均等に割る（30 を 4 個なら 8・8・7・7）．問は並べ替えた後の順に 1 問ずつ配る．各プロセスは自分で HTTP クライアント（`http_pool` に従う）とルーターを持ち，全プロセスの準備が済んでから一斉に流し始める．`parallel` ≥ `requester_procs` でなければならず，`churn` とは併用できない．1 は従来どおり 1 プロセス．`run_meta.json` の項目は [d0004](d0004_metrics.md) の「質問者・専門家の CPU」 |
| `node_workers` | 整数（既定 1） | 専門家ノード 1 台を動かすプロセスの数（Iteration 10．`atrium.node`）．2 以上では各プロセスが全シャードを読み込み（メモリはシャードの約 W 倍），同じポートを `SO_REUSEPORT` で開いて，カーネルが新しい接続を各プロセスへ振り分ける．親のプロセスは要求を受けず，子のどれかが終われば全てを止めて異常終了する（compose の `restart` で起き直す）．各ノードは deploy が配る `config.yaml` から読むので，変えたら deploy し直す．離脱の状態はプロセスごとに持つので `churn` とは併用できない．1 は従来どおり 1 プロセス |
| `transport` | `plain` \| `tls` \| `tls_token`（既定 `plain`） | ホストをまたぐ HTTP（質問者 → 専門家ノード，ノード → 委託先の `/v1/generate`，質問者 → GPU のノードの `/v1/generate`）の通信路（d0010 F2）．`plain` は HTTP（従来）．`tls` は HTTPS で，ノードは TLS だけで待ち受け，質問者とノードの委託の client は私設の CA（ECDSA P-256）の証明書だけを信頼して CA の署名と SAN の IP を検証する（`verify=False` は使わない．サーバの認証だけ）．同じホストの Ollama は変えない．証明書は deploy が `scripts/remote/tls_setup.sh` で制御点の `cluster.remote_dir/tls-ca/` に作り（既にあれば作り直さない．有効 30 日），各ホストの `cluster.remote_dir/tls/` へ `ca.crt`（ノードは自分の `node.crt`・`node.key`（権限 600）も）を配って compose が `/tls` に読み取り専用で mount する（container の中のパスは `atrium.tls`）．ノードが読むので変えたら deploy し直す．deploy のヘルスチェックは `curl --cacert` の `https`．`cluster.extra_requesters` とは併用できない．`tls_token` は `tls` に加え，全ての要求（https の宛先）に要求ごとの署名付きトークン（RFC 9421 の形．`Content-Digest`（本文の SHA-256）・`Signature-Input`（`@method`・`@path`・`@authority`・`content-digest`，`created`・`nonce`（128 bit）・`keyid`・`alg=hmac-sha256`）・`Signature`）を付け，ノードが `/v1/{probe,answer,retrieve,generate,profile,alive}` で検証する（`/healthz`・agent card・`/v1/admin/*` は対象外．失敗は理由を出さず全て 401．`created` は ±300 秒，同じ（keyid，nonce）の再使用は拒否）．鍵は送り手ごとの 32 B の対称鍵（質問者・専門家ノード・G-MODE 専用の `gmode`）で，`scripts/remote/token_setup.sh` が制御点の `tls-ca/token/` に作り，deploy が各ホストの `tls/token_key.json`（ノードは全送り手の表 `token_keys.json` も）へ配る（実装は `atrium.request_auth`．nonce の表はプロセスの中なので `node_workers: 1` だけで有効）．`/healthz` に検証・拒否・署名の累計の `auth` 欄が付く．`node-bench`・`failure-run` などの他の CLI は `plain` だけを扱う |
| `probe_body` | `per_request`（既定）/ `pre_encoded` | 質問者が `/v1/probe` に送る本文の作り方（Iteration 11．`atrium.requester`）．`per_request`：ノードごとに `ProbeRequest` → `model_dump` → httpx の `json=` で作る．`pre_encoded`：問ごと（検索器ごと）に埋め込みの JSON を 1 回だけ作り，ノードごとに `shard_ids` だけを差し替えた bytes を `content=` で送る．ノードが受け取る本文はバイト単位で同じ（`tests/test_probe_body.py`）で，NaN・inf は両方の経路で例外になる．`/v1/retrieve`・`/v1/answer` の本文は変わらない．`run_meta.json` に `probe_body` が残る．負荷の実験では `pre_encoded` を明示する（質問者の 1 要求の CPU が約 0.57 ms 減り，flood_score の質問者 1 プロセスの処理量が約 1.33 倍になる．Iteration 11） |
| `sniffio_lookup` | `search`（既定）/ `blocked` | 質問者のプロセスでの sniffio の import の扱い（Iteration 12．`atrium.requester.apply_sniffio_lookup`）．httpcore 1.0.9 は要求のたびに `import sniffio` を試み，sniffio が無い環境では失敗した import が残らず毎回 `sys.path` を探す．`search`：従来どおり．`blocked`：sniffio が入っていないときだけ，質問者のプロセス（`atrium run` と `requester_procs` の spawn の子）の始めに `sys.modules["sniffio"] = None` を置いて探索を省く（httpcore は同じ `ImportError` の枝で asyncio とみなすので，要求の内容と選択は変わらない）．入っている環境では何もしない．専門家ノード・依存は変えない．`run_meta.json` に `sniffio_lookup` と `sniffio_installed` が残る．負荷の実験では `probe_body: pre_encoded` と併せて `blocked` を明示する（質問者の 1 要求の CPU が flood_score で約 0.57 ms 減り，質問者 1 プロセスの処理量が約 1.49 倍になる．Iteration 12） |
| `pool_assign` | `stock`（既定）/ `lean` | 質問者のプロセスでの httpcore の接続の池の割り当ての実装（Iteration 13．`atrium.requester.apply_pool_assign`）．httpcore 1.0.9 の `AsyncConnectionPool._assign_requests_to_connections` は要求の開始と終了のたびに池の全接続を走査し，待機中の接続ごとに生存の確かめ（anyio の属性の辞書の組み立てと `getpeername`）と全接続のリストの組み立てを行う．`stock`：従来どおり．`lean`：質問者のプロセス（`atrium run` と `requester_procs` の spawn の子）の始めに，掃除を 1 回の走査にし，`get_extra_info("is_readable")` だけを生のソケットへ直接問う（判定は同じ `is_socket_readable`）．閉じる接続・残る接続・割り当て先は stock と同じ（`tests/test_pool_assign.py`．上流 PR #1035 の Bug 1・2 は取り込まない）．httpcore 1.0.9・anyio 4.15.1 以外では `RuntimeError` で止まる（黙って stock に戻さない）．1 プロセスに 1 回だけ当て，INFO のログ 1 行を残す．専門家ノード・依存は変えない．`run_meta.json` に `pool_assign` と `httpcore_version` が残る．負荷の実験では `probe_body: pre_encoded`・`sniffio_lookup: blocked` と併せて `lean` を明示する（質問者の 1 要求の CPU が flood_score で約 0.18 ms 減り，質問者 1 プロセスの処理量が約 1.16 倍になる．Iteration 13） |
| `retrieve_body` | `per_request`（既定）/ `pre_encoded` | 質問者が `/v1/retrieve` に送る本文の作り方（Iteration 14．`atrium.requester`）．`per_request`：シャードごとに `RetrieveRequest` → `model_dump` → httpx の `json=` で作る．`pre_encoded`：問ごと（検索器ごと）に埋め込みの JSON を 1 回だけ作り（`probe_body: pre_encoded` なら probe の本文と同じ bytes を共有する），faiss のシャードの本文を `{"shard_id":…,"k":…,"embedding":…,"query_id":…}` の bytes の連結で作って `content=` で送る．ノードが受け取る本文はバイト単位で同じ（`tests/test_retrieve_body.py`）．faiss 以外のシャードは従来どおり．`run_meta.json` に `retrieve_body` が残る |
| `churn` | `null` または `{availability, refresh_steps, schedule_seed, mean_up_steps}` | EQ7b（p0004）．指定すると，EnronQA の質問を 1 問ずつ順に流し（1 問 = 1 刻み），専門家の参加・離脱を実機に起こす．`dataset: enronqa`・`answer_mode: retrieval_only`・`parallel: 1`・`routing` が公開情報の方式か `flood_score` か `oracle` のときだけ使える．`availability` は稼働率，`refresh_steps` は質問者のメンバー表の更新間隔（刻み），`schedule_seed` は時刻表の種，`mean_up_steps`（既定 200）は稼働中の平均の長さ．時刻表と質問の順番は `atrium churn-eval`（EQ7a）と同じで，離脱は `/v1/admin/availability` で起こす（[d0001](d0001_architecture.md) §3）．結果は途中から再開せず，毎回作り直す |
| `central_generation` | `requester`（既定）/ `gpu_nodes` | `routing: central_local` の生成の置き場所（p0007 D）．`requester`：質問者の LLM で答える（中央）／`gpu_nodes`：索引（質問者が持つ）の上位 5 通と質問を，GPU の専門家（`placement.delegate_of` の委託先 = wafl500〜509）の `/v1/generate`（B4 の委託先と同じ経路．プロンプト・モデル・温度も同じ）へ，ホスト名順のラウンドロビンで 1 台に送って答えさせる（準集権．索引と検索は中央と同じ）．`routing: central_local` 以外では指定できず，`llm.expert_model_gpu`（省略時は `expert_model`）が `llm.requester_model` と同じでなければ拒否する（モデルを揃えた比較のため）．deploy は `gpu_nodes` のとき GPU の専門家へモデルを配って読み込んでおく．記録は `generated_by`・`docs_sent_to_generator`（[d0004](d0004_metrics.md)） |
| `peer_health` | `null`（既定）または `{interval_s, timeout_s, fail_threshold, recover_threshold}` | d0009 B1（`atrium.peer_health`）．指定すると `failure-run` の質問者が，全ノードの `GET /v1/alive`（離脱中は 503）を `interval_s`（既定 1.0 秒）ごとに確かめ（1 回の打ち切りは `timeout_s`．既定 2.0 秒．httpx と asyncio の両方で打ち切る），連続 `fail_threshold` 回（既定 1）の失敗でそのノードを 1 段目の候補・probe・回答の要求の送り先（`Requester.visible_urls`）から外し，連続 `recover_threshold` 回（既定 1）の成功で戻す．外すのは止まったと判定したノードそのものだけで，そのノードを委託先にする CPU のノードは外さない．要約を使う方式（`hybrid_probe`・`bm25_probe` など）は全データ源の要約を前提にするので，質問者は全データ源をルーターへ渡し，ルーターの中で見えないデバイスを上位 D 台を選ぶ前に外す（外した分だけ候補が減るのではなく，見えているデバイスの中の上位 D 台になる）．最初の確認で全ノードが生存のときだけ質問を流し始める．`churn`・`cluster.extra_requesters` とは併用できず，`failure-run` 以外（`run`・`freshness-run`・`join-run`）で指定するとエラーで止まる．結果は `failure.json` の `p2p[].peer_health`（事象の列・誤検出の回数・外した時刻・戻した時刻）と，問の行の `n_visible`・`delegate_down`．null なら出力は従来と同じ |

`random` は質問 ID と種から乱数を作るので，並列度や実行順によらず同じ選択になる．
ルーターの学習の分割の種は RAGRoute に合わせてコードに固定してある（medrag 12，feb4rag 42）．

## retrieval

| キー | 既定値 | 意味 |
|---|---|---|
| `k_ret` | 50 | 各データ源から取得する件数．シャードに分けたデータ源は，各シャードから `k_ret` 件ずつ取って合わせ，上位 `k_ret` 件に絞る |
| `k_rerank` | 15 | 統合後に LLM へ渡す件数 |
| `merge` | `score` | `score`：検索スコアの降順／`cross_encoder`：bge-reranker-v2-m3 で再ランク／`qrels_oracle`：FeB4RAG の結果統合用ラベルの順（RAGRoute で再ランクを無効にした場合と同じ）．`routing: central_local` で `cross_encoder` を指定すると，質問者は中央の索引の上位 `k_ret` 通（RRF なら RRF の上位）を再ランクし，その上位 5 通（再ランクの順）で答える（p0007 A5 の C1-RRF-CE．記録の `rerank_pool`・`timings.rerank_s`）．再ランクと 8B の Ollama を質問者の 12 GB の GPU に同居させるとメモリ不足で問が失敗するので，`cluster.requester_llm` で質問者の LLM を別の GPU PC に分ける（下） |
| `fusion` | `none` | 受信箱（シャード）の中の検索（p0007 A2・I3）．`none`：質問の埋め込みとの内積の上位 k 通（従来）／`rrf`：BM25 と密ベクトルの RRF（k = 60）で選んだ上位 k 通．ノードは起動時に全断片の本文を 1 回読んで，そのシャードだけの統計の BM25 の転置索引（numpy の配列．`atrium.hybrid.Bm25Index`）を作り，`/v1/retrieve`（要求の `query_text`）・`/v1/answer`（`question`）の検索で使う．`/v1/probe`（ルーティング）は密ベクトルのまま．`score` は内積のまま，文脈の並びも内積の降順で，どの断片が上位 k 通に入るかだけが変わる．`routing: central_local` では質問者が全メールで統計を共有した BM25 も作り，同じ式で選ぶ（中央にも同じ改良を入れた C1-RRF）．BM25 の式・語への分け方は `atrium.advert_eval`・`atrium.central_eval` と同じ（語は `[a-z0-9]+`，k1 = 1.2，b = 0.75，メールの本文だけ）．faiss のシャード以外では指定を拒否する．`atrium fusion-eval` が受信箱の中と中央の Recall を出す |
| `inbox_context` | `rrf` | 候補の受信箱の中でノードが生成へ渡す文脈の選び方（d0009 B3_inbox_context_live）．`rrf`：RRF の上位 k 通を内積の降順に並べる（従来）／`bm25`：受信箱の BM25（`content` 全体・その受信箱だけの統計）の上位 k 通を BM25 の降順に並べる（同点は行の番号の小さい方．外した行は除く．`score` は内積のまま）．`fusion: rrf` のときだけ使える．`/v1/probe`（`query_text` なし）の検索は変わらず，候補の受信箱の選択に影響しない．`/v1/answer` は BM25 の順を内積で並べ替えず，複数のシャードを指す要求は 400 で拒否する（BM25 の統計が別で併合できないため．EnronQA の候補は 1 受信箱 1 シャード） |
| `central_context` | `default` | 中央（`routing: central_local`）の文脈の選び方（d0010 E3）．`default`：従来どおり（`fusion: rrf` なら RRF，`none` なら密ベクトルの内積の上位）／`bm25`：全メール（全受信箱で統計を共有）の BM25 の上位 k 通を BM25 の降順に並べる（同点は行の番号の小さい方．`score` は内積のまま）．`routing: central_local`・`fusion: rrf`・`merge: score` のときだけ使える．`fusion: none`・`merge: cross_encoder` の中央の再ランクの表は `ce_table/<split>_dense.jsonl`（`atrium ce-table` が `fusion: none` のとき書く）を引く |
| `fusion_depth` | 50 | `rrf` で順位を付ける，密ベクトル・BM25 それぞれの上位の件数（BM25 は得点が正のものだけ）．RRF の得点は Σ 1 / (60 + 順位)，同点は内積の高い方 |
| `ce_scores` | `live`（既定）/ `table` | `merge=cross_encoder` の得点の出どころ（d0009 A3）．`live`：質問者の cross-encoder がその場で採点する．`table`：事前に計算した表 `<data_dir>/enronqa/ce_table/<split>.jsonl` を引く（質問者に GPU が無いとき．表は GPU のある端末で `atrium ce-table --split <test\|holdout>` が作り，deploy が質問者へ配る）．`routing: central_local` と `merge: cross_encoder` のときだけ使える．表に無い組が出た問は失敗になる |
| `query_embedding.medrag` | `live` | 質問者がその場で MedCPT で埋め込む（埋め込み時間も計測に入る） |
| `query_embedding.feb4rag` | `cached` | 制御点で事前計算した埋め込みを使う（検索器が 8 種類あり，5.8B の SGPT を含むため） |

関連ラベルは `k_ret` と `k_rerank` で決まる（[d0001](d0001_architecture.md) §2.1）．
ラベルを作ったときの設定値は制御点の `labels/labels_meta.json` に残る（MedRAG は `data.medrag.sources`・`k_ret`・
`k_rerank`・検索器・`embed_precision`・`cluster.shard_budget_gb`，FeB4RAG は `data.feb4rag.sources`）．
deploy は `atrium check-data` で今の `config.yaml` と照合し，違えば止まる．その場合は制御点で該当する段
（`labels` 以降．`shard_budget_gb` や `embed_precision` なら `shards` や `embed` 以降）を作り直す．
自動では作り直さない．

## routing

| キー | 既定値 | 意味 |
|---|---|---|
| `random_k.medrag` / `random_k.feb4rag` / `random_k.enronqa` | 3 / 9 / 2 | `random` で選ぶデータ源の数（medrag・feb4rag は RAGRoute と同じ．enronqa は `top_m.enronqa` と同じにして比べる） |
| `ragroute_threshold` | 0.5 | `ragroute` の判定閾値（RAGRoute の推論コードと同じ）．検証データで Youden 指数が最大になる閾値は `router/train_report.json` に記録される |
| `top_m.enronqa` | 2（dev で選んだ値） | 公開情報を使う方式と `flood_score` が問い合わせるデータ源の数 m（p0004 の RQ-A） |
| `probe_k.enronqa` | 評価前は 75（仮置き） | `centroid_probe` が probe を送る候補の数 K（`multi_centroid` の上位 K 個．`top_m.enronqa` 以上）．`atrium cascade-eval` の dev で，hit@2 が `flood_score` の 0.95 倍以上になる最小の K（候補 {4, 8, 15, 30, 50, 75}．届かなければ 75）を選ぶ．実機（`experiment.routing: centroid_probe`）では，質問者が 1 段目の候補（既存のヘッダー込みの `multi_centroid`）を 1 問で 1 回だけ求め，候補のシャードを持つノードにだけ，候補の `shard_ids` で `/v1/probe` を送って上位 m 個を選ぶ．届くデバイスの数・シャードの数は `atrium probe-reach`（オフライン）と結果の `probe_*` で確かめる |
| `probe_d.enronqa` | 評価前は 30（仮置き．全台で `flood_score` と同じ選択） | `device_probe` が probe を送るデバイスの数 D．`multi_centroid` の受信箱の得点をデバイス（`placement.json` のノード）ごとに最大値でまとめた上位 D 台を選び，その D 台に載る全ての受信箱へ `/v1/probe` を送って上位 m 個を選ぶ．1 問あたりの要求の数は D ＋ m に決まる．`atrium device-probe-eval` の dev で，Iteration 7 の事前登録の規則（比べる centroid_probe の K の dev の hit@2 以上になる最小の D）で選ぶ．1 データ源 1 シャード（EnronQA）でだけ使える |
| `term_probe_d.enronqa` | 24 | `term_probe`（p0006 P4）が probe を送るデバイスの数 D．本文の語の文書頻度（CORI）の得点の上位 D 台．frontier-eval の dev の規則（dev の hit@2 が 0.78 以上になる最小の要求数）で選んだ値．要約は `atrium build-summary` が作った `<data_dir>/enronqa/summary/` を質問者が読む |
| `hybrid_probe_d.enronqa` | 16 | `hybrid_probe`（p0006 P4）が probe を送るデバイスの数 D．語の統計と本文の重心を質問ごとに標準化して足した得点の上位 D 台．選び方は `term_probe_d` と同じ |
| `summary_weight` | 0.5 | `hybrid_probe` で，本文の重心の得点（標準化後）に掛ける重み（frontier-eval の格子 0.5・1・2 で最良） |
| `bm25_probe_d.enronqa` | 24 | `bm25_probe`（p0007 A4）が probe を送るデバイスの数 D．1 段目は `hybrid_probe` と同じ要約の上位 D 台．A3 の事前登録の規則（dev の hit@3 が最大で，要求数が `hybrid_probe` の 1.5 倍以下）で選んだ値．既定の config は 24 |
| `bm25_weight` | 2.0 | `bm25_probe` の probe の得点 `z(密ベクトル) + w × z(BM25)` の BM25 側の重み w（A3 の格子 1・2 で dev が最良の 2）．標準化は probe に答えた受信箱の中（平均・母標準偏差）で行う．`owner_score: vote` でも BM25 側の重みに使う |
| `owner_score` | `fused_max`（既定）/ `vote` / `learned` / `size_debiased` | `bm25_probe` の 2 段目で受信箱を並べる得点の作り方（d0009 B3．`routing: bm25_probe` のときだけ `fused_max` 以外を使える）．`fused_max`：受信箱ごとの最大（従来）．`vote`：ノードが返す受信箱の上位 `owner_score_k` 通の得点を，1 問の中で答えた全受信箱でまとめて標準化し，`owner_score_agg` で受信箱の得点にして `z(agg dense) + bm25_weight × z(agg bm25)`．`learned`：`owner_ranker_path` の重みによる 7 個の特徴量（上位 5 通の得点）の線形和．`vote`・`learned` では probe の要求に `topk` を付ける（応答の数値が 2 → 2 + 2k に増える） |
| `owner_size_family` | `lin`（既定）/ `resid` | `owner_score: size_debiased` の補正の族．`lin`：`f − β·z(log n)`（z は答えた受信箱の中の標準化）．`resid`：問ごとに答えた受信箱の上で `f` を `log n` に回帰した傾きの分を γ 倍して引く．`owner_score: size_debiased` 以外で既定以外の値を書くと拒否する |
| `owner_size_weight` | 0.0 | 補正の重み（lin の β，resid の γ．0 は `fused_max` と同じ選択） |
| `owner_score_agg` | `sum`（既定）/ `expsum` | `vote` の受信箱の得点：標準化した得点の和 / `exp` の和（Macdonald & Ounis 2006 の CombSUM・expCombSUM に当たる） |
| `owner_score_k` | 1 | `vote` で使う上位の通数 k（3 か 5．node は最大 5 まで返す．`learned` は 5 で固定） |
| `owner_ranker_path` | なし | `learned` の重み（`atrium owner-score-eval` が dev から学習して書く JSON）のファイル名．`<data_dir>/enronqa/summary/` の下に置く（deploy が `summary/` ごと質問者へ配る）．`owner_score: learned` のときは必須 |
| `top_m.medrag` | 3 | MedRAG で `card_sim`（E2 の `desc_sim`）が問い合わせるデータ源の数（p0003 S5）．4 源の `train`・`val` で F1 が最大の k（候補 {1, 2, 3}）．MedRAG のデータ源は広告を持たないので，質問者が起動時に自己紹介文を MedCPT の文書側で埋め込んで付ける |

## llm

| キー | 既定値 | 意味 |
|---|---|---|
| `ollama_version` | `0.35.1` | 各ノードで使う Ollama のイメージのバージョン（registry の `mirror/ollama` を使う） |
| `requester_model` | `llama3.1:8b` | 断片返却型で質問者が使う Ollama のモデル（RAGRoute の既定と同じ系列） |
| `expert_model` | `qwen3:0.6b` | 宿る型で各専門家が使うモデル．E0 の実測で見直す |
| `expert_model_gpu` | `llama3.1:8b` | GPU を持つ専門家が宿る型で使うモデル（p0004）．省略すると `expert_model` と同じ |
| `answer_prompt_format` | `fill_in`（既定）/ `direct` | EnronQA の回答のプロンプトの user の文面（Iteration 27）．`fill_in`：原論文の穴埋めの書式（従来の挙動）／`direct`：メールと質問の後に，理由を述べてから `Answer:` の行に 1 文で答えさせる直接の指示（system の文面・文脈の並べ方・回答の取り出しは同じ）．`direct` は EnronQA の通常のプロンプトだけで，`answer.aggregate: abstain`（UNKNOWN を許す形）との組は `ValueError`．各ノードが自分の config.yaml を読むので，委託の受け側も同じ値で生成する |
| `num_predict` | 2048 | 生成の上限トークン数 |
| `num_ctx` | 16384 | 文脈長．15 断片 × 約 250 トークンに質問と指示を足しても収まる長さ |
| `think` | `false` | qwen3 系の思考モード |
| `temperature` | 0.0 | 生成の温度．0 で貪欲な復号（同じ入力に同じ回答．backlog B3） |
| `requester_num_parallel` | 2 | 質問者の Ollama が同時に処理する要求の数．8B・文脈長 16384 では 2 件分の KV キャッシュまでが 12 GB に収まる |
| `timeout_s` | 1800 | 1 回の生成の打ち切り時間（秒） |

## local_answer

| キー | 既定値 | 意味 |
|---|---|---|
| `k_context` | 15 | 宿る型で各専門家が自分のシャードから使う断片数 |
| `aggregate` | `vote` | 複数の専門家の回答の統合（選択肢の多数決） |
| `timeout_s` | 1800 | 1 台の専門家への回答の要求の打ち切り時間（秒）．専門家の Ollama は要求を順番に処理するので，並列に送った要求の待ち時間も含む（CPU の 0.6B で 1 回 30〜190 秒を実測） |

## answer

`answer_mode: owner_answer`（p0007 I2．EnronQA のみ）の設定．他の `answer_mode` では使われない．省略すると既定値になり，従来の挙動は変わらない．

| キー | 既定値 | 意味 |
|---|---|---|
| `owner_m` | 2 | 候補にする受信箱の数 m．`owner_answer` では Router がこの数だけ選ぶ（`routing.top_m.enronqa` の代わりに使う．`oracle` など選ぶ数を持たない方式は従来どおり）．m を変えるときは `routing.top_m` を変えない |
| `aggregate` | `max_score` | 候補の回答の統合の規則．`max_score`：検索の最高得点の受信箱の回答（B4 に相当）／`abstain`：「メールに答えが無ければ UNKNOWN」のプロンプト（`prompts.ENRON_ABSTAIN_TEMPLATE`）で答えさせ，UNKNOWN でない回答のうち得点最高のもの（全て UNKNOWN なら `max_score`）／`agree`：正規化した回答の文字列（NFKC・小文字・英数字以外を空白に）の一致で票を数え，同票は得点で決める／`llm_select`：質問者の LLM（`llm.requester_model`）が候補の回答から 1 つを選ぶ（番号を読み取れなければ `max_score`．候補が 1 つなら呼ばない）／`cross_encoder`（p0007 F-6．オフラインの R3′ と同じ選び方を実機で行う）：通常のプロンプトで答えさせ，各候補の文脈の上位 5 通（題・本文）をノードが `/v1/answer` の応答（`with_context_docs: true` の要求にだけ付く `context_docs`）で質問者へ返し，質問者の bge-reranker-v2-m3（`CrossEncoderReranker`．質問者の GPU）が質問との関連度を候補ごとに測り（4 組ずつ），最大の候補の回答を採る（得点の無い候補は最低．同点は候補の並びの先の方）．候補の文書（`owner_m` × 5 通）が質問者へ渡るので，メールは質問者の外に出る文書として数える |
| `save_candidates` | `false` | p0007 A5．`true` なら全候補の回答と，候補ごとの選び方の特徴量を `owner_answer.candidates` に残す（下）．統合の結果（採る回答）は変わらない．ノードへの `/v1/answer` に `with_features: true` を付け，ノードは生成に Ollama の `logprobs` を求める（温度 0 の生成文は変わらないことを 0.35.1 で確認） |

結果（`results.jsonl`）には，1 問ごとに `owner_answer`（`aggregate`・`candidate_sources`・`n_candidates`・`n_requests`・`n_requests_total`・`n_generations`・`n_unknown`・`chosen_source`・`chosen_index`・`chosen_unknown`・`fell_back_to_max_score`・`vote_groups`・`select_parse_failed`），`node_answers`（候補ごとの `unknown`・`top_score`・`delegated_to`・生成の計測値）が残る．
回答の本文は，採った 1 つ（`answer`・`final_answer`）だけを残す（候補の回答にはメールの引用が混ざりうるため）．commit の前に `scripts/tasks/sanitize_results.py` を通す．

`save_candidates: true` のときだけ，`owner_answer.candidates` に候補ごとに次を残す：`source`・`answer`（"Answer:" の後ろ．`sanitize_results.py` が `final_answer` と同じ規則で整形する）・`unknown`・`top_score`（密ベクトルの最高得点）・`probe_dense`・`probe_bm25`・`probe_fused`（bm25_probe の probe の得点と融合得点 z(dense) + w·z(bm25)．他の Router は null．記録の `probe_selected_scores` にも残る）・`bm25_max`・`rrf_max`（受信箱の中の BM25 と RRF の得点の最大．`retrieval.fusion: rrf` のときだけ）・`avg_logprob`・`n_logprob_tokens`（生成の対数確率の平均）・`context_doc_ids`（文脈の文書 ID．本文は残さない）．
候補ごとの採点は `bash scripts/tasks/judge.sh run-candidates <run_id>`（`candidate_judgements.jsonl`），cross-encoder の得点は `uv run atrium select-features --run-dir results/<run_id> --data-dir <データ>`（`ce_features.jsonl`），規則の評価は `uv run atrium select-eval`（`select_eval.json`．`atrium.select_eval` の docstring に規則の一覧）．
`aggregate: cross_encoder` のときは，`owner_answer` に `ce_max`（候補ごとの cross-encoder の得点．文脈が無ければ null）と `ce_docs_received`（質問者へ渡った文書の数）が加わり，`timings.ce_s`（得点を求めた時間．質問者の cross-encoder が別の問の採点で使われている間の待ちを含む）が残る．`save_candidates: true` なら各候補にも `ce_max` が加わる．メールの本文は記録しない．
実機の選択とオフラインの R3′ の一致は，`atrium select-features --run-dir results/<run> --data-dir <データ>`（GPU のある制御点のコンテナ）が `ce_live_agreement.json`（`strict`・`tie_tolerant`・`max_abs_score_diff`）に書く．
`aggregate: max_score` と `save_candidates: true` の組では，全候補が通常のプロンプト（UNKNOWN を許さない）で答え，実機は検索の最高得点の候補を採る．このときの規則の評価は `select-eval --ignore-unknown`（UNKNOWN による除外をしない R0′〜R6′．p0007 A6）で行う．

```yaml
# 例：bm25_probe（D = 24．p0007 A4）．probe に質問の語ごとの IDF・長さの平均を載せ，ノードが本文だけの BM25 も返す．
# 要約（<data_dir>/enronqa/summary/）に bm25_stats.npz が要る（atrium build-summary が作る）．ノードは起動時に本文だけの転置索引を作る
#   experiment: {routing: bm25_probe, answer_mode: owner_answer, dataset: enronqa}
# 例：hybrid_probe（D = 16）の上位 3 受信箱が答え，UNKNOWN を許して統合する
experiment: {routing: hybrid_probe, answer_mode: owner_answer, dataset: enronqa}
answer: {owner_m: 3, aggregate: abstain}
# 例：A6・F-6 の標準構成．bm25_probe・RRF・m = 3 の候補を通常のプロンプトで答えさせ，質問者の cross-encoder（R3′）で選ぶ
#   experiment: {routing: bm25_probe, answer_mode: owner_answer, dataset: enronqa, parallel: 30, http_pool: per_node}
#   retrieval: {fusion: rrf}
#   answer: {owner_m: 3, aggregate: cross_encoder}   # 選ばずに全候補を残してオフラインで評価するなら aggregate: max_score・save_candidates: true
```

## e0

| キー | 意味 |
|---|---|
| `hosts` | 実測するホスト（GPU なしの専門家の代表） |
| `iperf_pairs` | RTT と iperf3 のスループットを測るホストの組 |
| `gguf_models` | llama-bench で測る GGUF（Hugging Face のリポジトリとファイル名） |
| `faiss_vectors` | FAISS（fp16 平坦索引）の検索時間を測るベクトル数 |
| `faiss_queries` | FAISS と MedCPT で測る 1 クエリの試行回数 |

## cluster

| キー | 既定値 | 意味 |
|---|---|---|
| `control` | `wafl-ctrl5` | 操作端末から `ssh` で入る制御点の名前 |
| `ssh_user` | `denjo` | 制御点から各デバイスへ SSH するユーザー（デバイスごとに `ssh_user` で上書きできる） |
| `remote_dir` | `/home/denjo/workspace/ktakahashi/atrium` | 制御点と全ノードで成果物（リポジトリの写し・シャード・compose・結果）を置く絶対パス．全ホスト共通で，デプロイ先を変えるときはこの 1 か所だけを変える |
| `data_dir` | `/home/denjo/workspace/ktakahashi/atrium/atrium-data` | 制御点のデータディレクトリ（絶対パス）．全ホストのデータを `remote_dir` の下に集約するため，その直下に置く．`sync_to_control` の `--delete` から除外している |
| `registry_port` | 5000 | 制御点のローカル registry．wafl500〜509 には制御点の 127.0.0.1:5000 への SSH 転送が既に張られており，それをそのまま使う |
| `node_port` | 8100 | 専門家ノードの HTTP ポート |
| `shard_budget_gb` | 6.0 | 1 シャードの fp16 の埋め込みの目安．変えるとシャードの切り方が変わるので，制御点で `shards` 以降の段を作り直す必要がある |
| `node_admin` | `false` | p0007 I5〜I7（`freshness-run`・`failure-run`・`join-run`）の測定用．`true` にすると，専門家ノードが管理 API（`/v1/admin/docs/*`・`/v1/admin/embedder/load`・`/v1/admin/availability`）を持ち，`atrium-node-embed` のイメージ（`atrium-node` に CPU 版の torch と sentence-transformers を足した約 3 GB）で動き（メールをその場で埋め込む），deploy が埋め込みモデル（arctic-embed-m-v1.5）を各ノードと質問者の `hf-cache` へ配る．質問者には中央の索引の資材（chunk・埋め込み）も配る．`experiment.node_workers: 1` が要る．deploy の前に各ノードの空きを確かめる（`atrium-full` は 13 GB 近くあり，専門家には使わない） |

### デバイス（`requester`・`experts`・`gpu_workers`）

実験で使うデバイスは役割ごとのリストに書く．**1 台のデバイスが同時に持つ役割は 1 つだけ**で，役割はどのリストに置くかで決まる．
同じホストを 2 か所（または同じリストに 2 回）書くと，読み込み時にエラーになる．
ただし `experts` と `gpu_workers` の両方に置くことだけは許す．GPU PC は，データ準備（`gpu_workers`）→ 実験（`experts`）→ 採点の順に
時間を分けて使い，同時には持たないためである（p0004 §8.1．ユーザーの承認 U2）．
`requester_llm` を省略すると，質問者の LLM は質問者と同じホストで動く（制御点が質問者と質問者の LLM を兼ねる）．

```yaml
cluster:
  requester: {host: "wafl-ctrl5"}
  experts:
    - {host: "192.168.13.100"}
    - {host: "192.168.13.101", ssh_user: alice}   # デバイスごとに SSH のユーザーを変えられる
  gpu_workers:
    - {host: "192.168.15.100"}
```

| リスト | 役割 | 現在の構成 |
|---|---|---|
| `requester`（1 台） | 質問者．質問を投げ，断片返却型では回答も生成する | wafl-ctrl5（制御点が兼ねる） |
| `extra_requesters`（省略可．既定は空） | 追加の質問者（d0009 A1）．`requester` と合わせて N 台の質問者になり，EnronQA の問を並べた順（種 `experiment.seed` の shuffle）の i 番目を i mod N 番目の質問者（0 が `requester`）へ配る．`experiment.parallel` は N 台の合計で，`requester_procs` の割り方と同じく各台へほぼ均等に割る（`parallel` ≥ N）．`experts` と `gpu_workers` のデバイスも置け，そのデバイスは専門家と質問者を兼ねる（`requester`・`requester_llm` との重複と，この中の重複は拒否する）．追加の質問者は `docker/compose.requester_extra.yml`（project 名 `atrium-requester`．専門家の `compose.yml` は書き換えない）の `atrium-node-embed`（CPU 版の torch．GPU・Ollama なし）で動く．各台は準備の後に同じ時刻（`--start-at`）まで待って一斉に流し始め，結果を `results/<run_id>/req<i>/` に書き，start が `atrium merge-requesters` で 1 つの実行（`results.jsonl` の各行に `requester_index`・`requester_host`，`run_meta.json` に `requester_count`・`requesters`）にまとめる．`requester_procs` = 1・`churn` なし・`routing` ≠ `central_local`・`dataset` = `enronqa` が要る．既存の `requester` の形式は変えない | 空 |
| `requester_llm`（省略可．1 台） | 質問者の LLM（Ollama，`llm.requester_model`）を動かす GPU PC．省略すると質問者と同じホストで動かす．質問者の GPU で再ランク（`merge=cross_encoder`）を動かすと 8B の Ollama と VRAM を取り合い，一部の層が CPU で動いて生成が約 4 倍遅くなるため，別の GPU に分ける | 省略（制御点が兼ねる）．MedRAG の `merge=cross_encoder` を流すときだけ，`{host: "192.168.15.100"}`（wafl500）にし，`experts` と `gpu_workers` から wafl500 を外す（役割は 1 つだけ）．p0007 A5 の C1-RRF-CE（EnronQA の `central_local`）では wafl509（`192.168.15.109`）を使った（`results/p0007_a5_live/ce_chain.sh` が実行の間だけ書き換える．`central_local` はノードに問い合わせないので，専門家が 29 台でも結果は変わらない） |
| `experts` | 専門家．シャード数だけ先頭から使い，足りなければ巡回して 1 台に複数のシャードを載せる（EnronQA は 150 個の受信箱を全台に均等に配る）．GPU を持つ専門家は Ollama を GPU で動かし，`llm.expert_model_gpu` を使う | CPU の 192.168.13.100〜109，192.168.14.100〜109 の後ろに，GPU の 192.168.15.100〜109（計 30 台） |
| `gpu_workers` | データ準備の埋め込みを制御点の GPU と分担する GPU PC | 192.168.15.100〜109（wafl500〜509） |

各要素のキーは `host`（必須）と `ssh_user`（省略時は `cluster.ssh_user`）である．
質問者には制御点（`cluster.control` と同じホスト）を指定できる．その場合の `REMOTE_DIR` の扱いは [d0001](d0001_architecture.md) §1 にある．
`e0.hosts` と `e0.iperf_pairs` のホストは `experts` に含まれていなければならない（E0 は専門家の機種を測る実験である）．

## data

`data.medrag` と `data.feb4rag` は取得元（URL とコミット）・検索器・自己紹介文を定める．
`sources` の順序はルーターの one-hot の順序でもあるため，学習後に変えるとルーターの読み込み時にエラーになる．

| キー | 意味 |
|---|---|
| `medrag.sources` | 4 データ源（RAGRoute と同じ順序） |
| `medrag.article_encoder` / `query_encoder` | MedCPT の文書側・クエリ側のモデル |
| `medrag.embed_precision` | MedCPT の埋め込みの計算精度（`fp32` / `fp16_autocast`．既定は後者．文書とクエリの両方に使う） |
| `medrag.embed_batch_size` | 埋め込みのバッチの大きさ（既定 128．RTX 3060 の 12 GB に収まる大きさ） |
| `medrag.medrag_commit` | StatPearls の断片化に使う MedRAG のスクリプトのコミット |
| `medrag.mirage_url` / `statpearls_url` | MIRAGE のベンチマークと StatPearls の tarball の取得元 |
| `medrag.descriptions` | 各データ源の自己紹介文（Agent Card の description） |
| `feb4rag.sources` | 13 エンジン（signal1m・robust04・trec-news を除く．RAGRoute と同じ） |
| `feb4rag.feb4rag_commit` | FeB4RAG のリポジトリのコミット |
| `feb4rag.beir_hf_repo` | BEIR のコーパスを取得する Hugging Face のデータセット（`{name}` はエンジン名） |
| `feb4rag.centroid_sample` / `centroid_sample_overrides` | 重心の推定に使う文書数（5.8B の SGPT を CPU で動かす trec-covid は少なくする） |

### data.enronqa（p0004．省略できる）

EnronQA（Enron の 150 人の受信箱）を使う実験の設定である．省略すると `dataset: enronqa` は使えないが，
既存の `medrag`・`feb4rag` の実験には影響しない．受信箱 1 個が 1 個のデータ源で，1 個のシャードになる．

| キー | 意味 |
|---|---|
| `enronqa.sources` | 150 個の受信箱の ID（順序はルーターの one-hot の順序にもなる） |
| `enronqa.hf_repo` / `hf_revision` | 取得元の Hugging Face のデータセットと，固定するリビジョン |
| `enronqa.encoder` / `embed_batch_size` | メールとクエリの埋め込みの符号化器（Snowflake arctic-embed-m-v1.5）とバッチの大きさ |
| `enronqa.test_per_inbox` / `dev_per_inbox` / `train_per_inbox` | 受信箱あたりに抜き出す質問の数（評価／公開情報の大きさの選択／中央の分類器の学習） |
| `enronqa.duplicate_jaccard` | 他の受信箱にほぼ同じメールがある質問を主評価から除く Jaccard 類似度の閾値 |
| `enronqa.k_context` | 1 問の回答に使うメールの数（受信箱からの取得数と統合後の数の両方．原論文と同じ 5） |
| `enronqa.owner_probe_per_inbox` | 所有者特定の評価で受信箱ごとに抜き出すメールの数 |
| `enronqa.card_subjects` / `term_sketch_size` / `n_centroids` | 公開情報の大きさ（Agent Card に載せる件名の数，語のスケッチの語数 T，重心の数 C）．dev で選ぶ |
| `enronqa.ragroute_negatives` | 中央の分類器の学習で 1 問あたりに使う関連の無い受信箱の数 |
| `enronqa.judge_model` / `judge_reference_model` | 自由記述の回答を採点する判定モデル（既定は qwen3:8b．質問者の llama3.1:8b と別系統にして自己贔屓を避ける）と，判定モデルとの一致（Cohen の κ）を測る参照モデル（qwen3:14b） |
| `enronqa.judge_validate_n` / `judge_kappa_n` | 判定モデルの検証に使う件数（付属の別解・誤答それぞれ／κ の測定） |

`retrieval.query_embedding.enronqa` は `cached`（制御点で事前計算する）である．`retrieval.k_ret`・`k_rerank` は MedRAG・FeB4RAG の
値のまま変えず，EnronQA では `enronqa.k_context` を使う．
