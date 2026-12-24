#!/usr/bin/env bash
# 実験の間の CPU・NIC・GPU の状態を各ホストで 1 秒ごとに記録し，制御点の results/<out>/load/<host>.csv へ取り戻す（d0010 D3．Iteration 56）．
#
# 使い方（制御点で．`bash scripts/tasks/remote.sh load_log ...` で操作端末から呼ぶ）:
#   bash scripts/remote/load_log.sh start <out_name> <host>...
#   bash scripts/remote/load_log.sh stop  <out_name> <host>...
#   bash scripts/remote/load_log.sh access <out_name> <since_epoch> <until_epoch> <expert_host>...
# start は各ホストの $REMOTE_DIR/load/<out_name>/sampler.{sh,pid,csv} へ記録を始める（運用ルール 15：記録は REMOTE_DIR の下だけに置く）．
# CSV の先頭の `# nics=` の行は合計した物理 NIC の名前（/sys/class/net/<if>/device があるもの）．列は次のとおり
#   ts,cpu_busy,cpu_total,n_cpu,loadavg1,rx_bytes,tx_bytes,gpu_util,gpu_mem_mib,gpu_power_w,gpu_temp_c,sw_thermal,hw_slowdown,tcp_active_opens,tcp_passive_opens
# 末尾の 2 列（d0010 F2 で追加）は /proc/net/snmp の Tcp の ActiveOpens・PassiveOpens の累計（ホスト全体．接続を開いた回数）．
# 同じ記録のディレクトリの containers.csv（d0010 F2 で追加）は，名前が atrium- で始まる container ごとの 1 秒ごとの行
#   ts,name,cgroup_usage_usec,eth0_rx_bytes,eth0_tx_bytes,tcp_active_opens,tcp_passive_opens,tcp_out_segs,tcp_retrans_segs
# （cgroup v2 の cpu.stat の usage_usec の累計と，container の網の名前空間の /proc/<pid>/net/dev の eth0 と /proc/<pid>/net/snmp の Tcp の累計．root は要らない．
# 接続を開いた回数は container の網の名前空間のものを使う（ホストの /proc/net/snmp は container の接続を数えない）．
# container の集合は 5 秒ごとに docker ps で引き直す．実行の途中で起動する質問者の container は，起動からの累計がそのまま最初の標本になる）．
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
rm -f "$dir/HOT" "$dir/containers.csv" "$dir/mem.csv"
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
# container ごとの記録（containers.csv．d0010 F2）．集合は REFRESH_EVERY 回ごとに引き直す
REFRESH_EVERY=5
ctr_ids=(); ctr_names=(); ctr_pids=()
tick=0
refresh_containers() {
  local id name pid
  ctr_ids=(); ctr_names=(); ctr_pids=()
  while read -r id name; do
    pid=$(docker inspect -f "{{.State.Pid}}" "$id" 2> /dev/null) || continue
    ctr_ids+=("$id"); ctr_names+=("$name"); ctr_pids+=("$pid")
  done < <(docker ps --no-trunc --filter name=atrium- --format "{{.ID}} {{.Names}}" 2> /dev/null)
}
sample_containers() {
  local ts=$1 i k v usec ifn rx tx act pas osegs retr x y z w line out="" nl
  printf -v nl "\n"
  for i in "${!ctr_ids[@]}"; do
    usec=""; rx=""; tx=""; act=""; pas=""; osegs=""; retr=""
    while read -r k v; do
      if [ "$k" = usage_usec ]; then usec=$v; break; fi
    done < "/sys/fs/cgroup/system.slice/docker-${ctr_ids[$i]}.scope/cpu.stat" 2> /dev/null
    while read -r line; do
      case "$line" in *eth0:*) IFS=": " read -r ifn rx _ _ _ _ _ _ _ tx _ <<< "$line"; break ;; esac
    done < "/proc/${ctr_pids[$i]}/net/dev" 2> /dev/null
    while read -r k _ _ _ _ x y _ _ _ _ z w _; do
      if [ "$k" = "Tcp:" ]; then act=$x; pas=$y; osegs=$z; retr=$w; fi
    done < "/proc/${ctr_pids[$i]}/net/snmp" 2> /dev/null
    out+="$ts,${ctr_names[$i]},$usec,$rx,$tx,$act,$pas,$osegs,$retr$nl"
  done
  printf "%s" "$out" >> "$dir/containers.csv"
}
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
  tcp=","
  while read -r k _ _ _ _ a p _; do
    if [ "$k" = "Tcp:" ]; then tcp="$a,$p"; fi
  done < /proc/net/snmp
  ts=$EPOCHREALTIME
  echo "$ts,$busy,$total,$n_cpu,$l1,$net,$g,$tcp"
  if [ $((tick % REFRESH_EVERY)) -eq 0 ]; then refresh_containers; fi
  tick=$((tick + 1))
  sample_containers "$ts"
  # MemAvailable（kB．d0010 D1 devices_60 の G-MEM．1 台に 2 つのノードのプロセスを置くときの資源の確かめ）
  while read -r k v _; do
    if [ "$k" = "MemAvailable:" ]; then echo "$ts,$v" >> "$dir/mem.csv"; break; fi
  done < /proc/meminfo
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
    # container ごとの記録（d0010 F2．無ければ飛ばす）
    nrsync -a "$(ssh_dest "$host"):$REMOTE_LOAD_DIR/containers.csv" "$LOCAL_LOAD_DIR/$host.containers.csv" 2> /dev/null || true
    # MemAvailable の記録（d0010 D1 devices_60．無ければ飛ばす）
    nrsync -a "$(ssh_dest "$host"):$REMOTE_LOAD_DIR/mem.csv" "$LOCAL_LOAD_DIR/$host.mem.csv" 2> /dev/null || true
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
    # 1 台に 2 つ目以降のノード（サービス node1〜node4．d0010 D1 devices_60・devices_150）があれば，その記録も同じ host の記録へ足す
    for extra in node1 node2 node3 node4; do
      nssh "$host" "docker ps -aq -f name=^atrium-$extra-1\$ | grep -q . && docker logs -t --since $SINCE --until $UNTIL atrium-$extra-1 2>&1" || true
    done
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
