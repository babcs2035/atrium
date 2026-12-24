#!/usr/bin/env bash
# d0010 B3（Iteration 64）：H4 の V2 の最終回答（results/d0010_a2_h4_base_V2）を CRAG の 4 分類で採点し直す駆動．判定モデル qwen3:8b を wafl500〜509 の Ollama で動かす．
# 使い方（リポジトリの直下．gpu4 の GPU は使わない．運用ルール 14）:
#   bash scripts/d0010/b3_judge.sh free      他の研究者の GPU のプロセスが無いかを確かめる（無ければ 0）
#   bash scripts/d0010/b3_judge.sh up        空きを確かめ，Ollama に qwen3:8b を載せ，SSH の転送を開く
#   bash scripts/d0010/b3_judge.sh judge     採点して labels/<run>/crag4.jsonl に書く（--resume．GPU の状態を gpu_usage.log に記録）
#   bash scripts/d0010/b3_judge.sh down      転送を閉じ，Ollama を止める（モデル・image は削除しない）
# 使う機は B3IC_HOSTS（既定は wafl500〜509）．83 °C 以上の機には新しい要求を送らない（b1_judge.sh と同じ規則．B120）．
set -uo pipefail
cd /home/ktakahashi/workspace/atrium || exit 1
OUT=results/d0010_b3_calibration
HOSTS_SH=scripts/d0009/b3ic_hosts.sh
ALL_HOSTS="wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509"
MODEL=qwen3:8b
RUN=results/d0010_a2_h4_base_V2
INCOMPLETE_EXIT_CODE=3
TEMP_LIMIT_C=83
SNAP_INTERVAL_S=60
export B3IC_HOSTS=${B3IC_HOSTS:-$ALL_HOSTS}
SSH_B=(-q -o BatchMode=yes -o ConnectTimeout=15)
mkdir -p "$OUT"

urls_for() { B3IC_HOSTS="$1" bash "$HOSTS_SH" urls ollama; } # 空白区切りの host の一覧 → --ollama-url の引数
host_temp() { ssh "${SSH_B[@]}" "$1" 'nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits' 2> /dev/null | tail -n 1; }

cmd=${1:?usage: b3_judge.sh free|up|judge|down}
case "$cmd" in
  free)
    bash "$HOSTS_SH" free
    ;;
  up)
    bash "$HOSTS_SH" free || { echo "a GPU is used by another user; stop" >&2; exit 1; }
    bash "$HOSTS_SH" snap "$OUT/gpu_usage.log"
    bash "$HOSTS_SH" ollama-up "$MODEL" || exit 1
    bash "$HOSTS_SH" tunnels-open ollama || exit 1
    ;;
  judge)
    mkdir -p "$OUT/labels"
    (while true; do bash "$HOSTS_SH" snap "$OUT/gpu_usage.log"; sleep "$SNAP_INTERVAL_S"; done) &
    snap_pid=$!
    trap 'kill "$snap_pid" 2> /dev/null' EXIT
    while true; do
      # 温度が上限以上の機は外す（残りが 0 になったら冷めるまで待つ）
      usable=""
      for h in $B3IC_HOSTS; do
        t=$(host_temp "$h")
        if [ -n "$t" ] && [ "$t" -lt "$TEMP_LIMIT_C" ]; then usable="$usable $h"; else echo "$h: ${t:-unknown} C; excluded this round" >&2; fi
      done
      if [ -z "$usable" ]; then sleep 120; continue; fi
      read -r -a url <<< "$(urls_for "${usable# }")"
      uv run atrium crag4-judge --model "$MODEL" "${url[@]}" --run-dir "$RUN" --out-dir "$OUT/labels" --resume 2>&1 | tee -a "$OUT/judge.log"
      rc=${PIPESTATUS[0]}
      echo "judge exit $rc"
      [ "$rc" -eq 0 ] && break
      [ "$rc" -eq "$INCOMPLETE_EXIT_CODE" ] || exit "$rc"
      sleep 60
    done
    ;;
  down)
    bash "$HOSTS_SH" tunnels-close
    bash "$HOSTS_SH" all-down
    ;;
  *)
    echo "unknown command $cmd" >&2
    exit 2
    ;;
esac
