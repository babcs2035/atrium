#!/usr/bin/env bash
# Iteration 71（p2p.answer_selector_listwise_feature）：一覧の検証（atrium listwise-features）を wafl500〜509 で流す駆動（rt_post.sh の検証の部分を写し，熱の運用を足した）．
#   (nohup setsid bash scripts/p2p_selector_listwise/lw_post.sh <smoke|dev|h3> results/p2p_selector_listwise/post_<stage>.log > /dev/null 2>&1 < /dev/null &)
# smoke：dev の先頭 100 問（300 呼び出し）を results/p2p_selector_listwise/dev/ へ（本番の dev の一部として dev の段階が --resume で使い回す）．
# dev：dev の全問．h3：H3 の P-rrf の 3 回（E3 の P_RUNS["rrf"]）．G-D の結果を commit・push した後にだけ流す（事前登録）．
# 環境変数 LW_MAX_CHARS（既定 2000．試運転で文脈長の超過が 1% 超のときだけ 1000 へ 1 回下げる）．
# wafl500〜509 だけを使う（gpu4・wafl-ctrl5 の GPU は使わない．運用ルール 8・14）．他の研究者の GPU のプロセスがあれば b3ic_hosts.sh が起動を拒む．
# 熱：b3ic_monitor.sh が thermal.csv に記録し，83 °C 以上の機をその段階の残りから外す（B135．wafl501・509 は振り分けの最後）．
# 24 時間進まないとき（行が増えない）は止めて log に残す．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
STAGE=${1:?usage: lw_post.sh <smoke|dev|h3> <log>}
LOG=${2:?usage: lw_post.sh <smoke|dev|h3> <log>}
OUT=results/p2p_selector_listwise
export B3IC_HOSTS="wafl500 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl501 wafl509"
HOSTS=scripts/d0009/b3ic_hosts.sh
MODEL=gemma4-12b-it-qat
MAX_CHARS=${LW_MAX_CHARS:-2000}
DROPPED_FILE=$OUT/dropped_hosts.txt
ACTIVE_FILE=$OUT/active_hosts.txt
THERMAL=$OUT/thermal.csv
HOT_C=60
DROP_C=83
COOL_MAX_S=900
COOL_POLL_S=20
STALL_MAX_S=86400
RETRY_WAIT_S=60
say() { echo "[$(date +%F_%T)] $*" >> "$LOG"; }
mkdir -p "$OUT"
read -r -a ALL_HOSTS <<< "$B3IC_HOSTS"

# 段階ごとの（run_dir → out_dir）の対
case "$STAGE" in
  smoke) LIMIT_ARGS=(--limit 100); PAIRS=("results/p2p_rt_dev_p_rrf|$OUT/dev") ;;
  dev) LIMIT_ARGS=(); PAIRS=("results/p2p_rt_dev_p_rrf|$OUT/dev") ;;
  h3)
    LIMIT_ARGS=()
    PAIRS=()
    for d in results/d0010_e3_fair_central/rejudge/e3rj_p_rrf_r1 results/d0010_e3_h3_p_rrf_r2 results/d0010_e3_h3_p_rrf_r3; do
      PAIRS+=("$d|$OUT/h3/$(basename "$d")")
    done
    ;;
  *) echo "unsupported stage $STAGE" >&2; exit 2 ;;
esac

shutdown_hosts() {
  [ -n "${MONITOR_PID:-}" ] && kill "$MONITOR_PID" > /dev/null 2>&1
  bash $HOSTS tunnels-close > /dev/null 2>&1
  bash $HOSTS all-down > /dev/null 2>&1
}
fail() {
  say "FAILED: $*"
  shutdown_hosts
  exit 1
}

hot_hosts() { # 冷えていない機（温度が読めない・Slowdown が Active の機も含める）
  local h row temp sw hw
  for h in "${HOSTS_NOW[@]}"; do
    row=$(ssh -n -q -o BatchMode=yes -o ConnectTimeout=10 "$h" "nvidia-smi --query-gpu=temperature.gpu,clocks_event_reasons.sw_thermal_slowdown,clocks_event_reasons.hw_slowdown --format=csv,noheader,nounits" 2> /dev/null | grep -E '^[0-9]+,' | tr -d ' ' | tr ',' ' ')
    read -r temp sw hw <<< "$row"
    if [ -z "$temp" ] || [ "$temp" -gt "$HOT_C" ] || [ "$sw" != NotActive ] || [ "$hw" != NotActive ]; then echo -n "$h($temp,$sw) "; fi
  done
}
active_hosts() { # 83 °C 未満で温度が読め，SW Thermal Slowdown が Active でない機（空白区切り．外した機は log に残す）
  local h row temp sw keep=() dropped=()
  for h in "${HOSTS_NOW[@]}"; do
    row=$(ssh -n -q -o BatchMode=yes -o ConnectTimeout=10 "$h" "nvidia-smi --query-gpu=temperature.gpu,clocks_event_reasons.sw_thermal_slowdown --format=csv,noheader,nounits" 2> /dev/null | grep -E '^[0-9]+,' | tr -d ' ' | tr ',' ' ')
    read -r temp sw <<< "$row"
    if [ -z "$temp" ] || [ "$temp" -ge "$DROP_C" ] || [ "$sw" = Active ]; then dropped+=("$h(${temp:-unreadable},${sw:-?})"); else keep+=("$h"); fi
  done
  [ "${#dropped[@]}" -gt 0 ] && say "dropped from this attempt: ${dropped[*]}"
  echo "${keep[*]}"
}

say "start stage=$STAGE max_chars=$MAX_CHARS"
bash $HOSTS free > "$LOG.free" 2>&1 || fail "other researchers' GPU processes are present: $(tr '\n' ' ' < "$LOG.free")"
bash $HOSTS ollama-up "$MODEL" > "$LOG.ollama_up" 2>&1 || fail ollama-up-gemma
bash $HOSTS tunnels-open ollama > "$LOG.tunnels" 2>&1 || fail tunnels-open-ollama
: > "$DROPPED_FILE"
B3IC_DROPPED_FILE=$DROPPED_FILE B3IC_ACTIVE_FILE=$ACTIVE_FILE \
  nohup setsid bash scripts/d0009/b3ic_monitor.sh "$THERMAL" "[a]trium listwise-features" > /dev/null 2>&1 < /dev/null &
MONITOR_PID=$!

for pair in "${PAIRS[@]}"; do
  run_dir=${pair%%|*}
  out_dir=${pair##*|}
  mkdir -p "$out_dir"
  last_progress=$(date +%s)
  last_lines=$(cat "$out_dir/listwise_features.jsonl" 2> /dev/null | wc -l)
  attempt=0
  while true; do
    attempt=$((attempt + 1))
    HOSTS_NOW=()
    for h in "${ALL_HOSTS[@]}"; do grep -qw "$h" "$DROPPED_FILE" 2> /dev/null || HOSTS_NOW+=("$h"); done
    waited=0
    while [ -n "$(hot_hosts)" ] && [ "$waited" -lt "$COOL_MAX_S" ]; do
      sleep "$COOL_POLL_S"
      waited=$((waited + COOL_POLL_S))
    done
    ACTIVE=$(active_hosts)
    if [ -z "$ACTIVE" ]; then say "no usable host; waiting"; sleep "$COOL_POLL_S"; continue; fi
    echo "$ACTIVE" > "$ACTIVE_FILE"
    read -r -a URL_ARGS <<< "$(B3IC_HOSTS="$ACTIVE" bash $HOSTS urls ollama | sed 's/--ollama-url/--url/g')"
    say "$run_dir attempt $attempt: hosts=[$ACTIVE]"
    uv run atrium listwise-features --run-dir "$run_dir" --out-dir "$out_dir" --data-dir artifacts \
      --model "$MODEL" --max-chars "$MAX_CHARS" "${URL_ARGS[@]}" "${LIMIT_ARGS[@]}" --resume \
      > "$out_dir/run.$attempt.stdout" 2> "$out_dir/run.$attempt.stderr"
    rc=$?
    left=$(tail -n 1 "$out_dir/run.$attempt.stdout" | python3 -c "import json,sys; print(json.load(sys.stdin)['n_failed'])" 2> /dev/null || echo unknown)
    say "$run_dir attempt $attempt: exit $rc, n_failed=$left"
    if [ "$rc" -eq 0 ] && [ "$left" = 0 ]; then break; fi
    lines=$(cat "$out_dir/listwise_features.jsonl" 2> /dev/null | wc -l)
    now=$(date +%s)
    if [ "$lines" -gt "$last_lines" ]; then last_lines=$lines; last_progress=$now; fi
    if [ $((now - last_progress)) -ge "$STALL_MAX_S" ]; then fail "no progress for 24 hours on $run_dir"; fi
    sleep "$RETRY_WAIT_S"
  done
  cp "$out_dir/run.$attempt.stdout" "$out_dir/summary.json"
  say "$run_dir done"
done

shutdown_hosts
say "ALL LISTWISE DONE stage=$STAGE"
