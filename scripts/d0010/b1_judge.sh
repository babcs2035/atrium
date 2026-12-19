#!/usr/bin/env bash
# d0010 B1（Iteration 47）：H の 6 回（d0009_a3_{p1,p2,p3,c1,c2,c3}）の棄権の採点の駆動．判定モデル qwen3:8b を wafl500〜509 の Ollama で動かす．
# 使い方（リポジトリの直下．gpu4 の GPU は使わない．運用ルール 14）:
#   bash scripts/d0010/b1_judge.sh up        他の研究者の GPU のプロセスが無いことを確かめ，Ollama に qwen3:8b を載せ，SSH の転送を開く
#   bash scripts/d0010/b1_judge.sh env       env_raw/<host>/ に Ollama の版・モデルの digest・GPU 名と温度を保存する（G-ENV．env.json は b1_truthfulness.py env）
#   bash scripts/d0010/b1_judge.sh equiv     dev の 60 件を台ごとに採点する（G-EQ．equivalence/out_<host>.jsonl）
#   bash scripts/d0010/b1_judge.sh drift     既存の確かめの 200 件を採点する（G-DRIFT．drift_check/out.jsonl．G-EQ を通った台だけ）
#   bash scripts/d0010/b1_judge.sh judge     6 回を採点して labels/<run>/ に書く（G-EQ を通った台だけ．--resume）．GPU の状態を gpu_usage.log に記録する
#   bash scripts/d0010/b1_judge.sh down      転送を閉じ，Ollama を止める（モデル・image は削除しない）
# 使う機は B3IC_HOSTS（既定は wafl500〜509）．equiv 以降の「G-EQ を通った台」は equivalence/passed_hosts.txt（b1_truthfulness.py equivalence が書く）．
# 83 °C 以上の機には新しい要求を送らない（b3ic_hosts.sh と同じ規則．B120）ので，judge の中で温度を見て，超えた機は外して再開する．
set -uo pipefail
cd /home/ktakahashi/workspace/atrium || exit 1
OUT=results/d0010_b1_truthfulness
HOSTS_SH=scripts/d0009/b3ic_hosts.sh
ALL_HOSTS="wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509"
MODEL=qwen3:8b
RUNS=(d0009_a3_p1 d0009_a3_p2 d0009_a3_p3 d0009_a3_c1 d0009_a3_c2 d0009_a3_c3)
INCOMPLETE_EXIT_CODE=3
TEMP_LIMIT_C=83
SNAP_INTERVAL_S=60
export B3IC_HOSTS=${B3IC_HOSTS:-$ALL_HOSTS}
SSH_B=(-q -o BatchMode=yes -o ConnectTimeout=15)
mkdir -p "$OUT"

passed_hosts() { cat "$OUT/equivalence/passed_hosts.txt"; }
urls_for() { B3IC_HOSTS="$1" bash "$HOSTS_SH" urls ollama; } # 空白区切りの host の一覧 → --ollama-url の引数
host_temp() { ssh "${SSH_B[@]}" "$1" 'nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits' 2> /dev/null | tail -n 1; }

cmd=${1:?usage: b1_judge.sh up|env|equiv|drift|judge|down}
case "$cmd" in
  up)
    bash "$HOSTS_SH" free || { echo "a GPU is used by another user; stop" >&2; exit 1; }
    bash "$HOSTS_SH" snap "$OUT/gpu_usage.log"
    bash "$HOSTS_SH" ollama-up "$MODEL" || exit 1
    bash "$HOSTS_SH" tunnels-open ollama || exit 1
    ;;
  env)
    for h in $B3IC_HOSTS; do
      n=${h#wafl5}
      d="$OUT/env_raw/$h"
      mkdir -p "$d"
      curl -fsS -m 30 "http://127.0.0.1:115$n/api/version" > "$d/version.json" || exit 1
      curl -fsS -m 30 "http://127.0.0.1:115$n/api/tags" > "$d/tags.json" || exit 1
      ssh "${SSH_B[@]}" "$h" 'nvidia-smi --query-gpu=name,temperature.gpu --format=csv,noheader,nounits' 2> /dev/null | tail -n 1 > "$d/gpu.txt"
    done
    ;;
  equiv)
    mkdir -p "$OUT/equivalence"
    for h in $B3IC_HOSTS; do
      read -r -a url <<< "$(urls_for "$h")"
      uv run atrium abstain-judge --model "$MODEL" "${url[@]}" \
        --table results/d0009_a2_fabrication/dev_prompt_check/table.jsonl \
        --table-out "$OUT/equivalence/out_$h.jsonl" || echo "$h: equiv failed" >&2
    done
    ;;
  drift)
    mkdir -p "$OUT/drift_check"
    read -r -a url <<< "$(urls_for "$(passed_hosts)")"
    uv run atrium abstain-judge --model "$MODEL" "${url[@]}" \
      --table results/d0009_a2_fabrication/manual_check/table.jsonl \
      --table-out "$OUT/drift_check/out.jsonl"
    ;;
  judge)
    mkdir -p "$OUT/labels"
    hosts=$(passed_hosts)
    (while true; do bash "$HOSTS_SH" snap "$OUT/gpu_usage.log"; sleep "$SNAP_INTERVAL_S"; done) &
    snap_pid=$!
    trap 'kill "$snap_pid" 2> /dev/null' EXIT
    while true; do
      # 温度が上限以上の機は外す（残りが 0 になったら冷めるまで待つ）
      usable=""
      for h in $hosts; do
        t=$(host_temp "$h")
        if [ -n "$t" ] && [ "$t" -lt "$TEMP_LIMIT_C" ]; then usable="$usable $h"; else echo "$h: ${t:-unknown} C; excluded this round" >&2; fi
      done
      if [ -z "$usable" ]; then sleep 120; continue; fi
      read -r -a url <<< "$(urls_for "${usable# }")"
      args=()
      for r in "${RUNS[@]}"; do args+=(--run-dir "results/$r"); done
      uv run atrium abstain-judge --model "$MODEL" "${url[@]}" "${args[@]}" --out-dir "$OUT/labels" --resume 2>&1 | tee -a "$OUT/judge.log"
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
