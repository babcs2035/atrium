#!/usr/bin/env bash
# 実験の間の CPU・NIC・GPU の状態を各ホストで 1 秒ごとに記録し，制御点の results/<out>/load/<host>.csv へ取り戻す（d0010 D3．Iteration 56）．
#
# 使い方（制御点で．`bash scripts/tasks/remote.sh load_log ...` で操作端末から呼ぶ）:
#   bash scripts/remote/load_log.sh start <out_name> <host>...
#   bash scripts/remote/load_log.sh stop  <out_name> <host>...
#   bash scripts/remote/load_log.sh access <out_name> <since_epoch> <until_epoch> <expert_host>...
# start は各ホストの $REMOTE_DIR/load/<out_name>/sampler.{sh,pid,csv} へ記録を始める（運用ルール 15：記録は REMOTE_DIR の下だけに置く）．
# CSV の先頭の `# nics=` の行は合計した物理 NIC の名前（/sys/class/net/<if>/device があるもの）．列は次のとおり
#   ts,cpu_busy,cpu_total,n_cpu,loadavg1,rx_bytes,tx_bytes,gpu_util,gpu_mem_mib,gpu_power_w,gpu_temp_c,sw_thermal,hw_slowdown
# cpu_busy・cpu_total は /proc/stat の先頭行の累計（jiffies．atrium.cpu_stat.parse_proc_stat と同じ定義），rx・tx は物理 NIC の合計の累計．
# GPU の無いホストでは gpu_* の列が空欄．GPU の温度が 83 度以上になったら記録のディレクトリに HOT のファイルを置く（熱の確かめ．d3_chain.sh）．
# access は専門家ノードの container（atrium-node-1）の uvicorn のアクセスの記録と，GPU の PC の Ollama（atrium-ollama-1）の GIN の記録から，
# 時刻・道・状態の番号だけ（本文は取らない）を results/<out_name>/access/<host>.tsv へ書く（since・until は UNIX 秒）．
source "$(dirname "$0")/lib.sh"

USAGE="usage: load_log.sh start|stop <out_name> <host>... | access <out_name> <since_epoch> <until_epoch> <host>..."
ACTION=${1:?$USAGE}
OUT=${2:?$USAGE}
shift 2
SINCE=""
UNTIL=""
if [ "$ACTION" = access ]; then
  SINCE=${1:?$USAGE}
  UNTIL=${2:?$USAGE}
  shift 2
fi
HOSTS=("$@")
[ ${#HOSTS[@]} -gt 0 ] || { echo "$USAGE" >&2; exit 2; }

SAMPLE_INTERVAL_S=1
REMOTE_LOAD_DIR="$REMOTE_DIR/load/$OUT"
LOCAL_LOAD_DIR="results/$OUT/load"

# ホストで動かす記録の本体（$1: 記録のディレクトリ，$2: 間隔の秒）．記録のループは別ファイル（sampler.sh）へ書き出して
# setsid で切り離す（SSH が切れても続け，stop で止める）．bash の $EPOCHREALTIME と read だけで読み，1 秒ごとの fork を減らす
SAMPLER_SCRIPT='
dir=$1; interval=$2
mkdir -p "$dir"
rm -f "$dir/HOT"
if [ -f "$dir/sampler.pid" ]; then kill "$(cat "$dir/sampler.pid")" 2> /dev/null || true; fi
cat > "$dir/sampler.sh" <<"EOS"
interval=$1
dir=$(dirname "$0")
HOT_C=83
nics=""
for d in /sys/class/net/*; do
  n=$(basename "$d")
  case "$n" in lo|docker*|veth*|br-*) continue ;; esac
  [ -e "$d/device" ] && nics="$nics $n"
done
n_cpu=$(nproc --all)
gpu_ok=0
command -v nvidia-smi > /dev/null 2>&1 && nvidia-smi -L > /dev/null 2>&1 && gpu_ok=1
echo "# nics=${nics# }"
# 標本の間隔を 1 秒に保つ（nvidia-smi の呼び出しの時間ぶんだけ単純な sleep では伸びる．遅れたら待たずに次へ進む）
target=${EPOCHREALTIME/./}
while :; do
  read -r _ u n s i w q sq st _ < /proc/stat
  busy=$((u + n + s + q + sq + st)); total=$((busy + i + w))
  read -r l1 _ < /proc/loadavg
  net=$(awk -v nics="$nics" "BEGIN{split(nics, a, \" \"); for (k in a) want[a[k]]=1} {gsub(\":\", \" \")} (\$1 in want){rx+=\$2; tx+=\$10} END{printf \"%d,%d\", rx, tx}" /proc/net/dev)
  g=",,,,,"
  if [ "$gpu_ok" = 1 ]; then
    g=$(nvidia-smi --query-gpu=utilization.gpu,memory.used,power.draw,temperature.gpu,clocks_event_reasons.sw_thermal_slowdown,clocks_event_reasons.hw_slowdown --format=csv,noheader,nounits 2> /dev/null | head -n 1 | tr -d " ")
  fi
  echo "$EPOCHREALTIME,$busy,$total,$n_cpu,$l1,$net,$g"
  # GPU の温度が HOT_C 度以上になったら印のファイル HOT を置く（ホストの中だけで見る．実行中に温度を ssh で問い合わせると，その通信が測る NIC に載るため．d3_chain.sh が接続を 1 本張って待つ）
  IFS=, read -r _ _ _ temp _ <<< "$g"
  if [[ "$temp" =~ ^[0-9]+$ ]] && [ "$temp" -ge "$HOT_C" ]; then touch "$dir/HOT"; fi
  target=$((target + interval * 1000000))
  delay=$((target - ${EPOCHREALTIME/./}))
  if [ "$delay" -gt 0 ]; then
    printf -v wait_s "%d.%06d" $((delay / 1000000)) $((delay % 1000000))
    sleep "$wait_s"
  else
    target=${EPOCHREALTIME/./}
  fi
done
EOS
setsid nohup bash "$dir/sampler.sh" "$interval" > "$dir/sampler.csv" 2> /dev/null < /dev/null &
echo $! > "$dir/sampler.pid"
'

start_host() {
  local host=$1
  # nssh は標準入力を読ませないので，スクリプトを渡すここだけ ssh を直接使う
  ssh "${SSH_OPTS[@]}" "$(ssh_dest "$host")" bash -s -- "$REMOTE_LOAD_DIR" "$SAMPLE_INTERVAL_S" <<< "$SAMPLER_SCRIPT"
}

stop_host() {
  local host=$1
  nssh "$host" "[ -f $REMOTE_LOAD_DIR/sampler.pid ] && kill \$(cat $REMOTE_LOAD_DIR/sampler.pid) 2> /dev/null; true"
  if nssh "$host" "[ -f $REMOTE_LOAD_DIR/sampler.csv ]"; then
    nrsync -a "$(ssh_dest "$host"):$REMOTE_LOAD_DIR/sampler.csv" "$LOCAL_LOAD_DIR/$host.csv"
  else
    log "$host: no load record"
    return 1
  fi
}

LOCAL_ACCESS_DIR="results/$OUT/access"
# uvicorn のアクセスの行（`<時刻> INFO:     <相手> - "POST /v1/probe HTTP/1.1" 200 OK`）と Ollama の GIN の行
# （`<時刻> [GIN] ... | 200 | ... | POST     "/api/generate"`）から，時刻・道・状態の番号を取る．ノードの道は /v1/ だけ（/healthz は数えない）
ACCESS_AWK='
/"(GET|POST) \/v1\// { match($0, /"(GET|POST) [^ ]+ HTTP[^"]*" [0-9]+/); s = substr($0, RSTART, RLENGTH); split(s, a, " "); printf "%s\t%s\t%s\n", $1, a[2], a[4] }
/\[GIN\]/ { n = split($0, f, "|"); if (n >= 5) { st = f[2]; gsub(/ /, "", st); pt = f[n]; gsub(/^ +| +$/, "", pt); split(pt, b, " "); printf "%s\tollama:%s\t%s\n", $1, b[2], st } }
'

access_host() {
  local host=$1
  mkdir -p "$LOCAL_ACCESS_DIR"
  {
    nssh "$host" "docker logs -t --since $SINCE --until $UNTIL atrium-node-1 2>&1"
    nssh "$host" "docker logs -t --since $SINCE --until $UNTIL atrium-ollama-1 2>&1" || true
  } | awk "$ACCESS_AWK" | sed 's/"//g' > "$LOCAL_ACCESS_DIR/$host.tsv"
}

case "$ACTION" in
  access)
    run_parallel "load_access_$OUT" access_host "${HOSTS[@]}"
    log "access logs: $LOCAL_ACCESS_DIR"
    ;;
  start)
    run_parallel "load_start_$OUT" start_host "${HOSTS[@]}"
    log "load start done: ${#HOSTS[@]} hosts"
    ;;
  stop)
    mkdir -p "$LOCAL_LOAD_DIR"
    run_parallel "load_stop_$OUT" stop_host "${HOSTS[@]}"
    log "load stop done: $LOCAL_LOAD_DIR"
    ;;
  *)
    echo "$USAGE" >&2
    exit 2
    ;;
esac
