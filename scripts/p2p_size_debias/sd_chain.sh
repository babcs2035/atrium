#!/usr/bin/env bash
# Iteration 68（p2p.probe_size_debias）：scripts/d0010/e3_chain.sh と同じ連続実行．設定だけ sd_config.py（P_sd）にする．各腕は `<arm>:<split>:<run_id>`（arm は無視される）．
#   (nohup setsid sg docker -c "E3_ORDER='ra:dev:d0010_e3_dev_ra rb:dev:d0010_e3_dev_rb' bash scripts/d0010/e3_chain.sh results/d0010_e3_plan/chain_dev.log" > /dev/null 2>&1 < /dev/null &)
# 環境変数: E3_ORDER（空白区切りの腕．必須）／E3_LIMIT（受信箱ごとの先頭の数．smoke 用）／E3_HOSTS（温度・GPU を見る台．既定 wafl500〜509）．
# 各腕：前の腕のノードを止める → 他の研究者の GPU の使用が無いのを最大 2 時間待つ（空かなければ記録して流す．他のプロセスには触れない）→ 設定 → deploy →
#   10 台の GPU の温度 <= 60 度を最大 60 分待つ（超えたら記録して始める．B135）→ GPU・ollama ps の記録・温度の monitor（記録のみ．15 秒ごと）→ start
#   （失敗した問が残ったら同じ run_id で 1 回だけ再開）→ 記録 → analyze → config.yaml を元へ戻す．台は外さない（B132・B138）．
# results/<run_id>/run_meta.json があり finished_at が入っている（完走した）腕は飛ばす．中断した腕は同じ run_id で deploy からやり直す．
# 実行の間は commit しない．start が失敗したら（結果が無い）ノードを止めずにそこで終わる．
# 1 回目の start が終わったとき（流し直しの前）に run_meta.json を phase1_run_meta.json へ写す（流し直しは finished_at を上書きする．Iteration 23 の学び）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
LOG=$1
D=scripts/d0009
E=scripts/d0010
FREE_MIB=1000
NEED_CONSEC=3
INTERVAL_S=60
MAX_WAIT_S=7200
HOT_C=60
COOL_MAX_S=3600
COOL_POLL_S=30
read -r -a ORDER <<< "${E3_ORDER:?E3_ORDER is required}"
read -r -a HOSTS <<< "${E3_HOSTS:-wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509}"
MONITOR_PID=
cleanup() {
  [ -n "$MONITOR_PID" ] && kill "$MONITOR_PID" 2> /dev/null
  git checkout -- config.yaml
}
trap cleanup EXIT

retry() {
  local out=$1 i
  shift
  for i in 1 2 3; do
    "$@" > "$out" 2>&1 < /dev/null && return 0
    if [ "$i" -lt 3 ]; then
      echo "[$(date +%T)] attempt $i failed: $(basename "$out"); retrying in 300s" >> "$LOG"
      sleep 300
    fi
  done
  return 1
}

max_gpu_mem_used() { # 10 台の GPU の使用メモリ（MiB）の最大
  for h in "${HOSTS[@]}"; do
    ssh -n -o BatchMode=yes -o ConnectTimeout=15 "$h" "nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits" 2> /dev/null | grep -v '^\*\*'
  done | sort -n | tail -1
}

# 他の研究者の GPU の使用が無い（使用メモリが FREE_MIB 未満）状態が NEED_CONSEC 回続くのを最大 MAX_WAIT_S 秒待つ．戻り値 0：空いた／1：空かなかった
wait_for_free_gpus() {
  local consec=0 waited=0 used
  while [ "$waited" -lt "$MAX_WAIT_S" ]; do
    used=$(max_gpu_mem_used)
    echo "[$(date +%T)] max GPU memory used on wafl500-509: ${used:-?} MiB" >> "$LOG"
    if [ -n "${used:-}" ] && [ "$used" -lt "$FREE_MIB" ]; then consec=$((consec + 1)); else consec=0; fi
    if [ "$consec" -ge "$NEED_CONSEC" ]; then return 0; fi
    sleep "$INTERVAL_S"
    waited=$((waited + INTERVAL_S))
  done
  return 1
}

# 10 台の GPU の温度の最大（読めない機があれば 999）
max_temp() {
  local h t max=0
  for h in "${HOSTS[@]}"; do
    t=$(ssh -n -q -o BatchMode=yes -o ConnectTimeout=10 "$h" "nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits" 2> /dev/null | grep -E '^[0-9]+$')
    [ -z "$t" ] && t=999
    [ "$t" -gt "$max" ] && max=$t
  done
  echo "$max"
}

# 全機が HOT_C 度以下になるのを最大 COOL_MAX_S 秒待つ．待った秒数と最後の最高温度を results/<run>/cool_wait.txt に残す
wait_cool() {
  local run=$1 waited=0 t
  while true; do
    t=$(max_temp)
    if [ "$t" -le "$HOT_C" ]; then echo "cool: max ${t}C after ${waited}s" > "results/$run/cool_wait.txt"; return 0; fi
    if [ "$waited" -ge "$COOL_MAX_S" ]; then echo "NOT cool: max ${t}C after ${waited}s (started anyway)" > "results/$run/cool_wait.txt"; return 1; fi
    sleep "$COOL_POLL_S"
    waited=$((waited + COOL_POLL_S))
  done
}

for spec in "${ORDER[@]}"; do
  IFS=: read -r arm SPLIT run <<< "$spec"
  if python3 -c "import json,sys; sys.exit(0 if json.load(open(sys.argv[1])).get('finished_at') else 1)" "results/$run/run_meta.json" 2> /dev/null; then
    echo "[$(date +%T)] $run skip (finished)" >> "$LOG"; continue
  fi
  echo "[$(date +%F_%T)] BEGIN $run" >> "$LOG"
  mkdir -p "results/$run"
  bash scripts/tasks/remote.sh stop > "$LOG.$run.stop" 2>&1 < /dev/null
  if wait_for_free_gpus; then confound=none; else confound="GPU not free after ${MAX_WAIT_S}s; run anyway"; fi
  echo "[$(date +%T)] $run confound=$confound" >> "$LOG"
  echo "$confound" > "results/$run/gpu_wait_result.txt"
  bash $D/gpu_apps_snapshot.sh > "results/$run/gpu_apps_pre_deploy.txt" 2>&1 < /dev/null
  limit_args=()
  [ -n "${E3_LIMIT:-}" ] && limit_args=(--limit-per-inbox "$E3_LIMIT")
  if ! uv run python scripts/p2p_size_debias/sd_config.py --split "$SPLIT" "${limit_args[@]}" >> "$LOG" 2>&1; then
    echo "[$(date +%T)] $run SETCFG FAILED" >> "$LOG"; exit 1
  fi
  if ! retry "$LOG.$run.deploy" mise run deploy; then
    echo "[$(date +%T)] $run DEPLOY FAILED" >> "$LOG"; exit 1
  fi
  echo "[$(date +%T)] $run deployed" >> "$LOG"
  wait_cool "$run"; echo "[$(date +%T)] $run $(cat "results/$run/cool_wait.txt")" >> "$LOG"
  bash $D/gpu_apps_snapshot.sh > "results/$run/gpu_apps_pre.txt" 2>&1 < /dev/null
  bash $D/ollama_ps_snapshot.sh > "results/$run/ollama_ps_start.txt" 2>&1 < /dev/null
  nohup setsid bash $D/b3icl_monitor.sh "results/$run/thermal.csv" > /dev/null 2>&1 < /dev/null &
  MONITOR_PID=$!
  mise run start "$run" > "$LOG.$run.start" 2>&1 < /dev/null; rc=$?
  inner=$(grep -oE '\(exit [0-9]+\)' "$LOG.$run.start" | tail -1 | tr -dc '0-9')
  [ -f "results/$run/run_meta.json" ] && [ ! -f "results/$run/phase1_run_meta.json" ] && cp "results/$run/run_meta.json" "results/$run/phase1_run_meta.json" && wc -l < "results/$run/results.jsonl" > "results/$run/phase1_n_rows.txt"
  bash $D/ollama_ps_snapshot.sh > "results/$run/ollama_ps_end.txt" 2>&1 < /dev/null
  bash $D/gpu_apps_snapshot.sh > "results/$run/gpu_apps_post.txt" 2>&1 < /dev/null
  echo "[$(date +%T)] $run start=$rc inner=${inner:-?}" >> "$LOG"
  if [ "${inner:-}" = 2 ]; then
    # 失敗した問（502・timeout）だけを同じ run_id・同じ設定で 1 回流し直す
    mise run start "$run" > "$LOG.$run.start_resume" 2>&1 < /dev/null; rc=$?
    inner=$(grep -oE '\(exit [0-9]+\)' "$LOG.$run.start_resume" | tail -1 | tr -dc '0-9')
    echo "[$(date +%T)] $run resume start=$rc inner=${inner:-?}" >> "$LOG"
  fi
  kill "$MONITOR_PID" 2> /dev/null; MONITOR_PID=
  if [ ! -f "results/$run/run_meta.json" ]; then
    echo "[$(date +%T)] $run START FAILED (nodes are left running; inspect $LOG.$run.start)" >> "$LOG"; exit 1
  fi
  mise run analyze "$run" > "$LOG.$run.analyze" 2>&1 < /dev/null; echo "[$(date +%T)] $run analyze=$?" >> "$LOG"
  git checkout -- config.yaml
done
bash scripts/tasks/remote.sh stop > "$LOG.final_stop" 2>&1 < /dev/null
echo "[$(date +%F_%T)] ALL DONE" >> "$LOG"
