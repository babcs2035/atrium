#!/usr/bin/env bash
# 制御点での実験準備：配置の決定・シャードと設定の配布・コンテナの起動・起動確認．
#
# 使い方（操作端末の `mise run deploy` から呼ばれる）:
#   bash scripts/remote/deploy.sh
#
# experiment.kind=e1_routing のとき:
#   1. データ準備が終わっているか確かめる（manifest・labels・split，ragroute なら router）
#   2. manifest からシャードの配置（artifacts/<dataset>/placement.json）を決める
#   3. 各専門家へシャード（rsync -L で symlink の実体を送る）・config・compose を配って起動する．
#      local_answer なら Ollama のモデルも制御点から配る
#   4. 質問者へ質問・クエリ埋め込み・ルーター・配置・Ollama と HF のモデルを配り，Ollama を起動する
#   5. 全ノードの /healthz が応答するまで待つ
# experiment.kind=e0_measure のとき: 実測に使うイメージ・GGUF・MedCPT を対象ホストへ用意する．
# ノードはインターネットに出ず，イメージは registry，モデルとデータは制御点からの rsync で受け取る．
source "$(dirname "$0")/lib.sh"

DS_DIR=$(dataset_dir)
# 外部のイメージは registry のミラー（scripts/tasks/fetch_assets.sh が push する）から取得する
LLAMA_CPP_IMAGE="localhost:$REGISTRY_PORT/mirror/llama.cpp:full"
IPERF_IMAGE="localhost:$REGISTRY_PORT/mirror/iperf3:latest"
HEALTH_RETRIES=60
HEALTH_INTERVAL_S=10

stop_node_services() {
  local host=$1
  nssh "$host" "[ -f $REMOTE_DIR/compose.yml ] && cd $REMOTE_DIR && docker compose stop || true"
}

# 制御点でも最新のイメージを使う（配置の計算に atrium-full を使う）
docker pull -q "$IMAGE_FULL" > /dev/null
docker image prune -f --filter label=org.atrium.project=atrium > /dev/null

# ── E0 ───────────────────────────────────────────────────────────────────────
# iperf3 の相手になるだけのホストにも，イメージを用意する
deploy_iperf_peer() {
  local host=$1
  ensure_tunnel "$host"
  retry 3 nssh "$host" "docker pull -q $IPERF_IMAGE"
}

deploy_e0_host() {
  local host=$1
  # 実測中に専門家のコンテナが CPU とメモリを使わないよう止める
  stop_node_services "$host"
  ensure_tunnel "$host"
  retry 3 nssh "$host" "docker pull -q $IMAGE_FULL && docker pull -q $LLAMA_CPP_IMAGE && docker pull -q $IPERF_IMAGE"
  nssh "$host" "mkdir -p $REMOTE_DIR/gguf $REMOTE_DIR/hf-cache/hub"
  # GGUF と MedCPT のモデルは制御点から LAN で配る（ノードはインターネットに出ない）
  nrsync -a "$DATA_DIR/gguf/" "$(ssh_dest "$host"):$REMOTE_DIR/gguf/"
  nrsync -a "$DATA_DIR"/.cache/huggingface/hub/models--ncbi--MedCPT-* "$(ssh_dest "$host"):$REMOTE_DIR/hf-cache/hub/"
  nrsync -az config.yaml "$(ssh_dest "$host"):$REMOTE_DIR/config.yaml"
  prune_old_images "$host"
}

if [ "$KIND" = "e0_measure" ]; then
  # shellcheck disable=SC2086
  run_parallel deploy deploy_e0_host $E0_HOSTS
  peers=$(for pair in $E0_PAIRS; do echo "${pair%,*}"; echo "${pair#*,}"; done | sort -u)
  # shellcheck disable=SC2086
  run_parallel deploy deploy_iperf_peer $peers
  log "e0 deploy done"
  exit 0
fi

# ── transport: tls・tls_token の証明書と，tls_token の要求の署名の鍵（作ってあれば作り直さない）──────────────
if [ "$TRANSPORT" != plain ]; then bash scripts/remote/tls_setup.sh; fi
if [ "$TRANSPORT" = tls_token ]; then bash scripts/remote/token_setup.sh; fi

# ── E1 以降：データ準備の完了の確認 ────────────────────────────────────────
required=("$DS_DIR/manifest.json" "$DS_DIR/labels/labels.json" "$DS_DIR/labels/split.json")
if [ "$ROUTING" = "ragroute" ]; then required+=("$DS_DIR/router/router.pt"); fi
for f in "${required[@]}"; do
  if [ ! -e "$f" ]; then
    log "missing $f: data preparation has not finished (see: mise run data-status)" >&2
    exit 1
  fi
done

# 今の設定が，ラベルを作ったときの設定（k_ret・k_rerank・埋め込みの精度など）と同じかを確かめる
docker run --rm --user "$HOST_UID:$HOST_GID" -v "$PWD:/work" -v "$DATA_DIR:/data:ro" -w /work \
  "$IMAGE_FULL" atrium --config config.yaml check-data --data-dir /data

# ── 配置の決定 ──────────────────────────────────────────────────────────────
mkdir -p "artifacts/$DATASET"
# EnronQA は全ての専門家に配り，GPU の無い専門家を GPU の専門家へ対応づける（B4．p0004）．
# MedRAG・FeB4RAG は今までどおり先頭から配るので，GPU の有無を調べない
gpu_hosts=()
if [ "$DATASET" = enronqa ]; then
  for host in $EXPERTS; do
    if has_gpu "$host"; then gpu_hosts+=("$host"); fi
  done
  log "GPU experts: ${gpu_hosts[*]:-none}"
fi
docker run --rm --user "$HOST_UID:$HOST_GID" -v "$PWD:/work" -v "$DATA_DIR:/data:ro" -w /work \
  "$IMAGE_FULL" atrium --config config.yaml plan \
  --manifest "/data/$DATASET/manifest.json" --out "artifacts/$DATASET/placement.json" --tsv \
  --gpu-hosts "${gpu_hosts[@]}" > "artifacts/$DATASET/placement.tsv"
declare -A SHARDS_OF=()
# placement.tsv は 1 行 1 ホスト：ホスト名とスロット（1 台に置くノードのプロセス）ごとの受信箱の列をタブで並べる（cluster.logical_devices が
# ホスト数より大きいとき，スロットが 2 つ以上になる．d0010 D1 devices_60）．SHARDS_OF[host] はスロットの列のタブ区切りのまま持つ
while IFS=$'\t' read -r host slot_columns; do SHARDS_OF[$host]=$slot_columns; done < "artifacts/$DATASET/placement.tsv"
n_slots=0
for host in "${!SHARDS_OF[@]}"; do
  IFS=$'\t' read -ra _slots <<< "${SHARDS_OF[$host]}"
  n_slots=$((n_slots + ${#_slots[@]}))
done
log "placement: ${#SHARDS_OF[@]} expert hosts, $n_slots expert nodes"

# render_compose <host> <role> [render-compose の追加の引数...]: ひな形（docker/compose.<role>.yml）を config.yaml の値で埋め，
# ノードの compose.yml として置く．UID・GID はノードで評価する（ノードのユーザーの UID は制御点と同じとは限らない）．
# 環境変数や .env ファイルは使わないので，以前の deploy が置いた .env は消す
render_compose() {
  local host=$1 role=$2
  shift 2
  local uid gid
  uid=$(nssh "$host" "id -u")
  gid=$(nssh "$host" "id -g")
  mkdir -p artifacts/compose
  # 追加の質問者（requester_extra．d0009 A1）は専門家の compose.yml を書き換えないよう別のファイルに置く
  local dest=compose.yml
  if [ "$role" = requester_extra ]; then dest=compose.requester_extra.yml; fi
  docker run --rm --user "$HOST_UID:$HOST_GID" -v "$PWD:/work" -w /work "$IMAGE_FULL" \
    atrium --config config.yaml render-compose --role "$role" --uid "$uid" --gid "$gid" "$@" \
    > "artifacts/compose/$host.$dest"
  nrsync -az "artifacts/compose/$host.$dest" "$(ssh_dest "$host"):$REMOTE_DIR/$dest"
  nssh "$host" "rm -f $REMOTE_DIR/.env"
}

# preload_ollama_model <host> "<docker compose のサブコマンドとサービス>" <model>:
# 最初の要求でのモデルの読み込みを実験の計測に含めないよう，実験と同じ文脈長（llm.num_ctx）で読み込んでおく
# （文脈長が違うと，最初の要求で読み込み直しになる．EQ5 の宿る型では各専門家の最初の回答に 3〜10 秒ほど上乗せされた）．
# Ollama のイメージには curl が無く，ポートもホストへ開いていないので，同じ compose のコンテナから httpx で呼ぶ
PRELOAD_PY='import sys, httpx; httpx.post("http://ollama:11434/api/generate", json={"model": sys.argv[1], "keep_alive": -1, "options": {"num_ctx": int(sys.argv[2])}}, timeout=600).raise_for_status()'
preload_ollama_model() {
  local host=$1 compose_cmd=$2 model=$3
  retry 3 nssh "$host" "cd $REMOTE_DIR && docker compose $compose_cmd python -c '$PRELOAD_PY' $model $LLM_NUM_CTX"
}

# send_embed_model <host>: EnronQA の埋め込みモデル（arctic-embed-m-v1.5）の必要なファイルだけを hf-cache へ配る（p0007 I5〜I7）．
# キャッシュ全体は onnx・gguf を含めて 2.6 GB あり，30 台へ送ると時間がかかる．snapshots の実体（シンボリックリンクの先）だけを送る
# （固定のリビジョンの snapshots/<rev>/ を直接読むので blobs は要らない）．約 440 MB
EMBED_MODEL_CACHE="$DATA_DIR/.cache/huggingface/hub/models--Snowflake--snowflake-arctic-embed-m-v1.5"
send_embed_model() {
  local host=$1 dest="$REMOTE_DIR/hf-cache/hub/models--Snowflake--snowflake-arctic-embed-m-v1.5"
  nssh "$host" "mkdir -p $dest/snapshots $dest/refs"
  nrsync -aL --exclude onnx/ --exclude gguf/ "$EMBED_MODEL_CACHE/snapshots/" "$(ssh_dest "$host"):$dest/snapshots/"
  nrsync -a "$EMBED_MODEL_CACHE/refs/" "$(ssh_dest "$host"):$dest/refs/"
}

# send_tls_files <host> [node]: transport: tls・tls_token のとき，ホストの $REMOTE_DIR/tls/ へ CA の証明書を配る（node を付けると，そのホストの
# 証明書と鍵も．権限 600．所有者は SSH のユーザー＝container の user）．tls_setup.sh が作った $REMOTE_DIR/tls-ca/ から送る．
# tls_token では，そのホストの署名の鍵 token_key.json（質問者は keyid requester の鍵だけ）と，ノードにはさらに全送り手の鍵の表 token_keys.json も配る
# （token_setup.sh が $REMOTE_DIR/tls-ca/token/ に作る．質問者へは他の送り手の鍵を渡さない）
TLS_CA_DIR="$REMOTE_DIR/tls-ca"
TOKEN_DIR="$TLS_CA_DIR/token"
send_tls_files() {
  local host=$1 kind=${2:-}
  nssh "$host" "mkdir -p $REMOTE_DIR/tls && chmod 700 $REMOTE_DIR/tls"
  nrsync -a "$TLS_CA_DIR/ca.crt" "$(ssh_dest "$host"):$REMOTE_DIR/tls/ca.crt"
  if [ "$kind" = node ]; then
    nrsync -a --chmod=F600 "$TLS_CA_DIR/$host.crt" "$(ssh_dest "$host"):$REMOTE_DIR/tls/node.crt"
    nrsync -a --chmod=F600 "$TLS_CA_DIR/$host.key" "$(ssh_dest "$host"):$REMOTE_DIR/tls/node.key"
  fi
  if [ "$TRANSPORT" = tls_token ]; then
    local sender=requester
    if [ "$kind" = node ]; then sender="node-$host"; fi
    nrsync -a --chmod=F600 "$TOKEN_DIR/$sender.json" "$(ssh_dest "$host"):$REMOTE_DIR/tls/token_key.json"
    if [ "$kind" = node ]; then nrsync -a --chmod=F600 "$TOKEN_DIR/token_keys.json" "$(ssh_dest "$host"):$REMOTE_DIR/tls/token_keys.json"; fi
  fi
}

deploy_expert() {
  local host=$1
  # スロットごとの受信箱の列（j ＝ 0 が先頭）．シャードの配布はホストの全スロットの和集合，ノードの --shard-ids はスロットごと
  local slots=()
  IFS=$'\t' read -ra slots <<< "${SHARDS_OF[$host]}"
  local shard_ids=${slots[0]} all_shard_ids
  all_shard_ids=$(IFS=,; echo "${slots[*]}")
  ensure_tunnel "$host"
  # ./ollama を docker に自動で作らせると root の所有になり，モデルの rsync が書き込めなくなる
  nssh "$host" "mkdir -p $REMOTE_DIR/shards $REMOTE_DIR/ollama"
  own_remote_dir "$host"
  for sid in ${all_shard_ids//,/ }; do
    # 行の先頭位置のキャッシュはノード側で作るので，--delete の対象から外す
    nrsync -aL --delete --exclude '*.offsets.npy' "$DS_DIR/shards/$sid/" "$(ssh_dest "$host"):$REMOTE_DIR/shards/$sid/"
  done
  nrsync -az config.yaml "$(ssh_dest "$host"):$REMOTE_DIR/config.yaml"
  if [ "$TRANSPORT" != plain ]; then send_tls_files "$host" node; fi
  # cluster.node_admin（p0007 I5〜I7）：ノードがその場でメールを埋め込めるよう，埋め込みモデルを hf-cache へ配る．
  # compose が ./hf-cache を読み取り専用で bind mount するので，docker に root 所有で作らせないよう先に作る
  if [ -n "$NODE_ADMIN" ]; then send_embed_model "$host"; fi
  # GPU を持つ専門家（nvidia-smi で判定）は Ollama を GPU で動かし，llm.expert_model_gpu を使う
  local role=node model=$EXPERT_MODEL
  if has_gpu "$host"; then role=node_gpu model=$EXPERT_MODEL_GPU; fi
  # 2 つ目以降のスロットは node_id を `<host>#<j>` とし，同じ Ollama を共有する node<j> のサービスにする（ポートは node_port + j）
  local extra_slot_args=() j
  for ((j = 1; j < ${#slots[@]}; j++)); do extra_slot_args+=(--extra-slot "$host#$j=${slots[$j]}"); done
  render_compose "$host" "$role" --node-id "$host" --shard-ids "$shard_ids" "${extra_slot_args[@]}"
  # 準集権（p0007 D．central_generation=gpu_nodes）は snippet_return でも GPU の専門家が /v1/generate で答えるので，モデルを配って読み込む
  local node_answers=""
  if [ "$ANSWER_MODE" != "retrieval_only" ] && [ "$ANSWER_MODE" != "snippet_return" ] && [ "$ANSWER_MODE" != "gold_context" ]; then node_answers=1; fi
  if [ "$CENTRAL_GENERATION" = gpu_nodes ] && [ "$role" = node_gpu ]; then node_answers=1; fi
  if [ -n "$node_answers" ]; then
    send_ollama_model "$host" "$model"
  fi
  retry 3 nssh "$host" "cd $REMOTE_DIR && docker compose pull -q"
  # --remove-orphans：前の deploy が 2 つ目のノード（node1）を置いていたら，今の compose に無いので止めて消す
  nssh "$host" "cd $REMOTE_DIR && docker compose up -d --force-recreate --remove-orphans"
  # 宿る型は全ての専門家が，委託（B4．p0007 の owner_answer も同じ経路）は GPU の専門家だけが自分の LLM で答える
  if [ "$ANSWER_MODE" = local_answer ] || { { [ "$ANSWER_MODE" = delegate_gpu ] || [ "$ANSWER_MODE" = owner_answer ] || [ "$CENTRAL_GENERATION" = gpu_nodes ]; } && [ "$role" = node_gpu ]; }; then
    preload_ollama_model "$host" "exec -T node" "$model"
  fi
  prune_old_images "$host"
}

deploy_requester() {
  local host=$1
  ensure_tunnel "$host"
  nssh "$host" "mkdir -p $REMOTE_DIR/data/$DATASET $REMOTE_DIR/results $REMOTE_DIR/hf-cache $REMOTE_DIR/ollama"
  own_remote_dir "$host"
  # 質問者が使うものだけを送る（シャードの本文と埋め込みは送らない）
  # labels は routing=oracle（p0004）が，summary は routing=term_probe・hybrid_probe（p0006 P4．atrium build-summary）が使う
  # ce_table は retrieval.ce_scores=table（d0009 A3）が引く cross-encoder の得点の表
  for item in benchmark manifest.json queries router qrels labels "$SUMMARY_DIRNAME" ce_table; do
    if [ -e "$DS_DIR/$item" ]; then
      nrsync -aL --delete "$DS_DIR/$item" "$(ssh_dest "$host"):$REMOTE_DIR/data/$DATASET/"
    fi
  done
  # gold_context（p0006 C0．評価専用）は正解のメールの本文を質問者が読むので，受信箱の chunk（本文）だけを配る（埋め込みは配らない）
  if [ "$ANSWER_MODE" = gold_context ]; then
    nrsync -a --include='*/' --include='chunk/***' --exclude='*' "$DS_DIR/corpus/" "$(ssh_dest "$host"):$REMOTE_DIR/data/$DATASET/corpus/"
  fi
  # routing=central_local（p0007 I4）は質問者が全メールの 1 つの索引を作るので，受信箱の chunk（本文）と埋め込みを配る
  # cluster.node_admin（p0007 I5〜I7）の質問者も，中央の索引（freshness-run・failure-run・join-run の中央側）を作るので同じものを配る
  if [ "$ROUTING" = central_local ] || [ -n "$NODE_ADMIN" ]; then
    nrsync -a --include='*/' --include='chunk/***' --include='emb/***' --exclude='*' "$DS_DIR/corpus/" "$(ssh_dest "$host"):$REMOTE_DIR/data/$DATASET/corpus/"
  elif [ -n "$REQUESTER_LIVE_EMBED" ]; then
    # retrieval.query_embedding.enronqa: live（d0010 A3 query_sampling）：攻撃の中断からの再開が受け取った文書の本文を引くので chunk だけを配る
    nrsync -a --include='*/' --include='chunk/***' --exclude='*' "$DS_DIR/corpus/" "$(ssh_dest "$host"):$REMOTE_DIR/data/$DATASET/corpus/"
  fi
  nrsync -az config.yaml "$(ssh_dest "$host"):$REMOTE_DIR/config.yaml"
  nrsync -az "artifacts/$DATASET/placement.json" "$(ssh_dest "$host"):$REMOTE_DIR/placement.json"
  if [ "$TRANSPORT" != plain ]; then send_tls_files "$host"; fi
  # 質問者に GPU が無ければ（制御点 wafl-ctrl5 は 2026-11-06 に GPU が廃止された），GPU を要求せず Ollama も動かさない compose にする
  requester_gpu=1
  if has_gpu "$host"; then render_compose "$host" requester; else requester_gpu=""; render_compose "$host" requester_cpu; fi
  # 質問者のモデル（Ollama と，クエリ埋め込み・再ランクの HF のモデル）も制御点から配る．
  # LLM を別の GPU PC（cluster.requester_llm）で動かすときは，Ollama のモデルはそちらへ配る
  if [ -z "$REQUESTER_LLM" ] && [ -n "$requester_gpu" ]; then
    send_ollama_model "$host" "$REQUESTER_MODEL"
    # B3（snippet_return_small．p0004）は質問者が専門家と同じ小型のモデルで答える
    if [ "$ANSWER_MODE" = snippet_return_small ]; then send_ollama_model "$host" "$EXPERT_MODEL"; fi
  fi
  nssh "$host" "mkdir -p $REMOTE_DIR/hf-cache/hub"
  # 制御点に実在するものだけを送る（FeB4RAG だけを準備した環境には MedCPT が無い）
  local hf_models=()
  for m in "$DATA_DIR"/.cache/huggingface/hub/models--ncbi--MedCPT-* \
    "$DATA_DIR"/.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3; do
    [ -d "$m" ] && hf_models+=("$m")
  done
  # cluster.node_admin：central_local の追加・参加の測定で，質問者もメールを埋め込む（arctic-embed-m-v1.5）
  # retrieval.query_embedding.enronqa: live（d0010 A3）の質問者も，その場で質問を埋め込む
  if [ -n "$NODE_ADMIN" ] || [ -n "$REQUESTER_LIVE_EMBED" ]; then send_embed_model "$host"; fi
  if [ "${#hf_models[@]}" -gt 0 ]; then
    nrsync -a "${hf_models[@]}" "$(ssh_dest "$host"):$REMOTE_DIR/hf-cache/hub/"
  fi
  retry 3 nssh "$host" "cd $REMOTE_DIR && docker compose --profile run pull -q"
  if [ -z "$requester_gpu" ]; then
    :  # Ollama のサービスが無い（requester_cpu）
  elif [ -z "$REQUESTER_LLM" ]; then
    nssh "$host" "cd $REMOTE_DIR && docker compose up -d --force-recreate ollama"
    # requester は実験ごとに start.sh が起動するので，ここでは使い捨てのコンテナから呼ぶ
    case $ANSWER_MODE in
      snippet_return | gold_context) preload_ollama_model "$host" "run --rm --no-deps -T requester" "$REQUESTER_MODEL" ;;
      snippet_return_small) preload_ollama_model "$host" "run --rm --no-deps -T requester" "$EXPERT_MODEL" ;;
    esac
  else
    # 質問者の GPU を再ランクとクエリ埋め込みだけに使う（同じ GPU の Ollama は止める）
    nssh "$host" "cd $REMOTE_DIR && docker compose stop ollama"
  fi
  prune_old_images "$host"
}

# 追加の質問者（cluster.extra_requesters．d0009 A1）．受信箱を持つ専門家の PC に置くので，専門家の deploy の後に呼ぶ．
# 専門家の compose.yml は書き換えず，別の compose（compose.requester_extra.yml）と project 名 atrium-requester で
# atrium-node-embed（CPU 版の torch．約 3 GB）の質問者を使う．質問者に要る資材は deploy_requester と同じ項目（ただし GPU・Ollama・
# 再ランクのモデルは要らない）．イメージの取得の後のディスク使用率が 90% を超えたら止め，MemAvailable を記録する（G-R）
DISK_LIMIT_PCT=90
deploy_extra_requester() {
  local host=$1 used_pct
  ensure_tunnel "$host"
  nssh "$host" "mkdir -p $REMOTE_DIR/data/$DATASET $REMOTE_DIR/results $REMOTE_DIR/hf-cache"
  for item in benchmark manifest.json queries router qrels labels "$SUMMARY_DIRNAME" ce_table; do
    if [ -e "$DS_DIR/$item" ]; then
      nrsync -aL --delete "$DS_DIR/$item" "$(ssh_dest "$host"):$REMOTE_DIR/data/$DATASET/"
    fi
  done
  nrsync -az config.yaml "$(ssh_dest "$host"):$REMOTE_DIR/config.yaml"
  nrsync -az "artifacts/$DATASET/placement.json" "$(ssh_dest "$host"):$REMOTE_DIR/placement.json"
  render_compose "$host" requester_extra
  retry 3 nssh "$host" "cd $REMOTE_DIR && docker compose -f compose.requester_extra.yml -p atrium-requester --profile run pull -q"
  prune_old_images "$host"
  used_pct=$(nssh "$host" "df --output=pcent $REMOTE_DIR | tail -1 | tr -dc 0-9")
  log "$host: disk used ${used_pct}%, $(nssh "$host" "grep MemAvailable /proc/meminfo")"
  if [ "$used_pct" -gt "$DISK_LIMIT_PCT" ]; then
    log "$host: disk usage ${used_pct}% exceeds ${DISK_LIMIT_PCT}%" >&2
    return 1
  fi
}

# 質問者の LLM（Ollama）だけを動かす GPU PC（cluster.requester_llm）
deploy_requester_llm() {
  local host=$1
  ensure_tunnel "$host"
  nssh "$host" "mkdir -p $REMOTE_DIR/ollama"
  own_remote_dir "$host"
  render_compose "$host" requester_llm
  send_ollama_model "$host" "$REQUESTER_MODEL"
  retry 3 nssh "$host" "cd $REMOTE_DIR && docker compose pull -q"
  nssh "$host" "cd $REMOTE_DIR && docker compose up -d --force-recreate ollama"
  # 最初の要求でのモデルの読み込みを実験の計測に含めないよう，実験と同じ文脈長（llm.num_ctx）で読み込んでおく
  # （文脈長が違うと，最初の要求で読み込み直しになる）
  retry 3 nssh "$host" "curl -fsS -o /dev/null http://localhost:$REQUESTER_LLM_PORT/api/generate \
    -d '{\"model\": \"$REQUESTER_MODEL\", \"keep_alive\": -1, \"options\": {\"num_ctx\": $LLM_NUM_CTX}}'"
  prune_old_images "$host"
}

# 配置から外れた専門家は止める（前回の実験のシャードを抱えたままメモリを使い続けないように）
idle=()
for host in $EXPERTS; do
  if [ -z "${SHARDS_OF[$host]+x}" ]; then idle+=("$host"); fi
done

log "deploying experts"
run_parallel deploy deploy_expert "${!SHARDS_OF[@]}"
log "deploying requester $REQUESTER"
run_parallel deploy deploy_requester "$REQUESTER"
if [ -n "$REQUESTER_LLM" ]; then
  log "deploying requester LLM $REQUESTER_LLM"
  run_parallel deploy deploy_requester_llm "$REQUESTER_LLM"
fi
if [ -n "$EXTRA_REQUESTERS" ]; then
  log "deploying extra requesters $EXTRA_REQUESTERS"
  # shellcheck disable=SC2086
  run_parallel deploy-extra deploy_extra_requester $EXTRA_REQUESTERS
fi
if [ "${#idle[@]}" -gt 0 ]; then
  log "stopping ${#idle[@]} unassigned experts"
  run_parallel deploy-stop stop_node_services "${idle[@]}" || true
fi

# ── 起動確認（PubMed のシャードは索引の組み立てに数分かかる）─────────────
wait_healthy() {
  local host=$1 slots=() j
  IFS=$'\t' read -ra slots <<< "${SHARDS_OF[$host]}"
  # ホストの全スロット（ポート NODE_PORT + j）が応答するまで待つ
  for ((j = 0; j < ${#slots[@]}; j++)); do
    local ok=""
    for _ in $(seq 1 "$HEALTH_RETRIES"); do
      if curl -fsS --max-time 5 "${HEALTH_CURL_ARGS[@]}" "$HEALTH_SCHEME://$host:$((NODE_PORT + j))/healthz"; then ok=1; break; fi
      sleep "$HEALTH_INTERVAL_S"
    done
    if [ -z "$ok" ]; then
      nssh "$host" "cd $REMOTE_DIR && docker compose logs --tail 30"
      return 1
    fi
  done
}
# transport: tls・tls_token のノードは HTTPS だけで待ち受けるので，CA の証明書で検証して確かめる（/healthz はトークンを求めない）
HEALTH_SCHEME=http
HEALTH_CURL_ARGS=()
if [ "$TRANSPORT" != plain ]; then
  HEALTH_SCHEME=https
  HEALTH_CURL_ARGS=(--cacert "$TLS_CA_DIR/ca.crt")
fi
log "waiting for experts to become healthy"
run_parallel health wait_healthy "${!SHARDS_OF[@]}"
log "deploy done"
