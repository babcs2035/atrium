#!/usr/bin/env bash
# d0010 D1（Iteration 61・62・63）：専門家のデバイスの数 N ∈ {30, 15}（Iteration 62 は {30, 60}．Iteration 63 は {30, 150}）で R30（取得だけ・p ＝ 30）・P30（P-rrf・p ＝ 30）・P1（P-rrf・p ＝ 1・受信箱ごとの先頭 2 問）を，
# 事前登録の順序（results/d0010_d1_scale/order.json．random.Random(61)）で実機に流す連続実行（3 ラウンド × 2 台数 × 3 セル = 18 実行）．
#   (nohup setsid sg docker -c "bash scripts/d0010/d1_chain.sh results/d0010_d1_scale/chain.log" > /dev/null 2>&1 < /dev/null &)
# 環境変数 D1_ORDER（order.json の場所．既定は Iteration 61 の results/d0010_d1_scale/order.json）・D1_PREFIX（実行名の前の部分．既定は d0010_d1．
#   Iteration 62 は D1_ORDER=results/d0010_d1_scale60/order.json D1_PREFIX=d0010_d1e，Iteration 63 は D1_ORDER=results/d0010_d1_scale150/order.json D1_PREFIX=d0010_d1f）で実験を選ぶ．
# 引数 2 個目以降に `<ラウンド名>:<実行の印>,<実行の印>,...` を並べるとその順に流す（省略時は order.json の順）．
#   実行の印は `<n30|n15|n60|n150>_<r30|p30|p1>_r<k>`（実行名は d0010_d1_<印>）．`smoke_<n30|n15>_<r30|p30|p1>` は受信箱ごとに先頭 1 問．例: smoke:smoke_n15_r30,smoke_n15_p1
# 各ラウンド：ノードを止める → wafl500〜509 の GPU の使用が無いのを最大 2 時間待つ（空かなければ記録して流す．他の研究者のプロセスには触れない）→ nvidia-smi を記録．
# 各実行：専門家 20 台の runner の確かめ（動いていれば止めて記録．運用ルール 21）→ 台数か構成（R か P）が変わるなら deploy（その後に配置・container の確かめ d1_deploy_check.sh），
#   p だけなら sync_config → 熱の確かめ → GPU・ollama ps の記録 → 1 秒ごとの記録の開始（load_log.sh．31 台）→ 60 秒の空き → start → 記録の停止・アクセスの記録の取り戻し → config.yaml を元へ戻す．
# 失敗率 > 1%・熱（GPU 83 度以上）で止めた実行は，そのラウンドの最後に 1 回だけ `<印>x` として流し直す（流し直しても駄目ならそのセルのラウンドは無効．d1_verdict.py が決める）．
# results/<run>/load/markers.json がある実行は飛ばす．実行の間は commit しない．start が失敗したら（結果が無い）ノードを止めずにそこで終わる．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
LOG=$1
shift
D=scripts/d0009
E=scripts/d0010
ORDER=${D1_ORDER:-results/d0010_d1_scale/order.json}
PREFIX=${D1_PREFIX:-d0010_d1}
export ORDER
FREE_MIB=1000
NEED_CONSEC=3
INTERVAL_S=60
MAX_WAIT_S=7200
IDLE_S=60
HOT_C=83
HOT_WAIT_MAX_S=1800
FAIL_RATE_MAX=0.01
CTRL=wafl-ctrl5
REMOTE_DIR=/home/denjo/workspace/ktakahashi/atrium
GPU_HOSTS=(wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509)
EXPERTS=()
for n in 0 1 2 3 4 5 6 7 8 9; do for s in 3 4 5; do EXPERTS+=("192.168.1$s.10$n"); done; done
CPU_EXPERTS=()
for n in 0 1 2 3 4 5 6 7 8 9; do for s in 3 4; do CPU_EXPERTS+=("192.168.1$s.10$n"); done; done
LOAD_HOSTS=("$CTRL" "${EXPERTS[@]}")

# order.json（事前登録．結果を見る前に固定）から各ラウンドの並び（台数の順．各台数の中は r30 → p30 → p1）を作る
if [ "$#" -gt 0 ]; then
  ROUNDS=("$@")
else
  mapfile -t ROUNDS < <(python3 - << 'PY'
import json
import os
order = json.load(open(os.environ["ORDER"], encoding="utf-8"))["order"]
for rnd, devices in order.items():
    tags = [f"{n}_{cell}_{rnd}" for n in devices for cell in ("r30", "p30", "p1")]
    print(f"{rnd}:{','.join(tags)}")
PY
)
fi
HOT_WATCH_PIDS=()
cleanup() {
  [ "${#HOT_WATCH_PIDS[@]}" -gt 0 ] && kill "${HOT_WATCH_PIDS[@]}" 2> /dev/null
  git checkout -- config.yaml
}
trap cleanup EXIT
mkdir -p "$(dirname "$LOG")"
say() { echo "[$(date +%F_%T)] $*" >> "$LOG"; }

retry() {
  local out=$1 i
  shift
  for i in 1 2 3; do
    "$@" > "$out" 2>&1 < /dev/null && return 0
    if [ "$i" -lt 3 ]; then
      say "attempt $i failed: $(basename "$out"); retrying in 300s"
      sleep 300
    fi
  done
  return 1
}

max_gpu_mem_used() { # 10 台の GPU の使用メモリ（MiB）の最大
  for h in "${GPU_HOSTS[@]}"; do
    ssh -n -o BatchMode=yes -o ConnectTimeout=15 "$h" "nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits" 2> /dev/null | grep -v '^\*\*'
  done | sort -n | tail -1
}

# 他の研究者の GPU の使用が無い（使用メモリが FREE_MIB 未満）状態が NEED_CONSEC 回続くのを最大 MAX_WAIT_S 秒待つ．戻り値 0：空いた／1：空かなかった
wait_for_free_gpus() {
  local consec=0 waited=0 used
  while [ "$waited" -lt "$MAX_WAIT_S" ]; do
    used=$(max_gpu_mem_used)
    say "max GPU memory used on wafl500-509: ${used:-?} MiB"
    if [ -n "${used:-}" ] && [ "$used" -lt "$FREE_MIB" ]; then consec=$((consec + 1)); else consec=0; fi
    if [ "$consec" -ge "$NEED_CONSEC" ]; then return 0; fi
    sleep "$INTERVAL_S"
    waited=$((waited + INTERVAL_S))
  done
  return 1
}

# 10 台の GPU の温度の最大（読めない機は数えない）
max_temp() {
  local h t max=0
  for h in "${GPU_HOSTS[@]}"; do
    t=$(ssh -n -q -o BatchMode=yes -o ConnectTimeout=10 "$h" "nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits" 2> /dev/null | grep -E '^[0-9]+$')
    [ -n "$t" ] && [ "$t" -gt "$max" ] && max=$t
  done
  echo "$max"
}

# 専門家 20 台（wafl30x・wafl40x）の runner の確かめ（中身は d3_runner_check.sh．動いていれば止める．運用ルール 21）．1 台 1 行を $1 へ書く
runner_check() {
  # ssh が終わらないことがあった（出力は揃っているのに戻らない）ので，時間を区切る
  timeout 120 ssh -q "$CTRL" bash -s < $E/d3_runner_check.sh > "$1" 2>&1
}

# 実行中の熱の確かめ：GPU の PC ごとに ssh を 1 本張り，ホストの記録（load_log.sh）が GPU 83 度以上の印 HOT を置くか記録が止まるまで待つ．
# 温度を定期的に問い合わせる ssh を使わない（その通信が測る NIC に載り，通信量の小さい C の B_q を歪めたため）．この接続は待つだけで，流す通信は keepalive だけ．
# 印が出たらその実行の質問者の container を止める（失敗率の規則と同じく，ラウンドの最後に 1 回だけ流し直す）
HOT_WATCH_PIDS=()
hot_watch() {
  local run=$1 h
  for h in "${GPU_HOSTS[@]}"; do
    (
      out=$(ssh -n -q -o BatchMode=yes -o ServerAliveInterval=60 "$h" \
        "d=$REMOTE_DIR/load/$run; while [ ! -e \$d/HOT ] && kill -0 \$(cat \$d/sampler.pid) 2> /dev/null; do sleep 5; done; [ -e \$d/HOT ] && echo HOT" 2> /dev/null | grep -v '^\*\*')
      if [ "$out" = HOT ]; then
        echo "$(date +%s) $h GPU temperature >= ${HOT_C}C; stopped atrium-run-$run" >> "results/$run/hot_abort.txt"
        ssh -n -q "$CTRL" "docker stop atrium-run-$run" > /dev/null 2>&1
      fi
    ) &
    HOT_WATCH_PIDS+=("$!")
  done
}

# 実行が有効か（失敗率 <= FAIL_RATE_MAX・熱で止めていない）．戻り値 0：有効／1：流し直しの対象
run_is_valid() {
  local run=$1
  [ -f "results/$run/hot_abort.txt" ] && return 1
  python3 - "results/$run/results.jsonl" "$FAIL_RATE_MAX" << 'PY'
import json, sys
rows = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8")]
failed = sum(r["error"] is not None for r in rows)
sys.exit(0 if rows and failed / len(rows) <= float(sys.argv[2]) else 1)
PY
}

DEPLOYED_KEY=
# 構成の準備：台数か構成（R か P）が前の実行と違えば deploy（運用ルール 7），p だけなら sync_config（parallel・question_limit はノードが読まない値）
prepare_config() {
  local run=$1 devices=$2 kind=$3 par=$4
  shift 4
  if ! uv run python $E/d1_config.py "$kind" --parallel "$par" --devices "$devices" "$@" >> "$LOG" 2>&1; then
    say "$run SETCFG FAILED"; exit 1
  fi
  local key="$devices:$kind"
  if [ "$key" != "$DEPLOYED_KEY" ]; then
    if ! retry "$LOG.$run.deploy" mise run deploy; then say "$run DEPLOY FAILED"; exit 1; fi
    DEPLOYED_KEY=$key
    # G-DEPLOY・G-PLACE：配置の台数・container の起動と停止・healthz を確かめて記録する（FAIL があれば止める）
    ssh -q "$CTRL" "cd $REMOTE_DIR && bash scripts/d0010/d1_deploy_check.sh $devices" > "results/$run/deploy_check.txt" 2>&1 < /dev/null
    if grep -q FAIL "results/$run/deploy_check.txt"; then say "$run DEPLOY CHECK FAILED"; exit 1; fi
    say "$run deployed ($key; deploy check ok)"
    for h in "${GPU_HOSTS[@]}"; do
      echo "== $h"; ssh -n -q "$h" 'docker exec atrium-ollama-1 env | grep "^OLLAMA"; docker inspect -f "{{.Config.Image}}" atrium-ollama-1' 2>&1 | grep -v '^\*\*'
    done > "results/$run/ollama_env.txt" 2>&1
  else
    if ! retry "$LOG.$run.sync" bash scripts/tasks/remote.sh sync_config; then say "$run SYNC_CONFIG FAILED"; exit 1; fi
  fi
}

run_one() {
  local tag=$1 body limit=() devices cell kind par run t0 t1 rc inner
  case "$tag" in smoke_*) body=${tag#smoke_}; limit=(--limit-per-inbox 1) ;; *) body=$tag ;; esac
  # 印は `n<台数>_<セル>_r<k>[x]`．セルは r30（R・p ＝ 30）・p30（P・p ＝ 30）・p1（P・p ＝ 1．受信箱ごとの先頭 2 問）
  devices=${body%%_*}; devices=${devices#n}
  cell=${body#*_}; cell=${cell%%_*}
  kind=${cell:0:1}
  par=${cell:1}
  if [ "$cell" = p1 ] && [ "${#limit[@]}" -eq 0 ]; then limit=(--limit-per-inbox 2); fi
  run="${PREFIX}_${tag}"
  if [ -f "results/$run/load/markers.json" ]; then say "$run skip (done)"; return 0; fi
  say "BEGIN $run"
  mkdir -p "results/$run"
  runner_check "results/$run/runner_pre.txt"
  say "$run runner check: $(grep -c 'killed=1' "results/$run/runner_pre.txt") killed of $(grep -c 'load_before' "results/$run/runner_pre.txt")"
  prepare_config "$run" "$devices" "$kind" "$par" "${limit[@]}"
  # 冷えるのを待つ（83 度以上の台があるまま始めない．待っても冷えなければ流して熱の印を残す）
  local waited=0 t
  while t=$(max_temp); [ "$t" -ge "$HOT_C" ] && [ "$waited" -lt "$HOT_WAIT_MAX_S" ]; do sleep 30; waited=$((waited + 30)); done
  echo "max temp ${t}C after waiting ${waited}s" > "results/$run/cool_wait.txt"
  bash $D/gpu_apps_snapshot.sh > "results/$run/gpu_apps_pre.txt" 2>&1 < /dev/null
  bash $D/ollama_ps_snapshot.sh > "results/$run/ollama_ps_start.txt" 2>&1 < /dev/null
  runner_check "results/$run/runner_idle.txt"
  # 1 秒ごとの記録を始め，60 秒の空き（問を流さない）を置く
  retry "$LOG.$run.load_start" bash scripts/tasks/remote.sh load_log start "$run" "${LOAD_HOSTS[@]}" || { say "$run LOAD START FAILED"; exit 1; }
  local idle_start idle_end
  HOT_WATCH_PIDS=()
  hot_watch "$run"
  idle_start=$(date +%s.%N)
  sleep "$IDLE_S"
  idle_end=$(date +%s.%N)
  t0=$(date +%s.%N)
  mise run start "$run" > "$LOG.$run.start" 2>&1 < /dev/null; rc=$?
  t1=$(date +%s.%N)
  inner=$(grep -oE '\(exit [0-9]+\)' "$LOG.$run.start" | tail -1 | tr -dc '0-9')
  say "$run start=$rc inner=${inner:-?}"
  # 記録を止めて取り戻す（制御点の results/<run>/load・access から操作端末へ）
  bash scripts/tasks/remote.sh load_log stop "$run" "${LOAD_HOSTS[@]}" > "$LOG.$run.load_stop" 2>&1 < /dev/null
  # 記録が止まれば待ちの接続は 5 秒以内に終わる
  wait "${HOT_WATCH_PIDS[@]}"
  HOT_WATCH_PIDS=()
  bash scripts/tasks/remote.sh load_log access "$run" "$(printf '%.0f' "$idle_start")" "$(printf '%.0f' "$(echo "$t1 + 5" | bc)")" "${EXPERTS[@]}" > "$LOG.$run.access" 2>&1 < /dev/null
  rsync -az "$CTRL:$REMOTE_DIR/results/$run/load" "$CTRL:$REMOTE_DIR/results/$run/access" "results/$run/" >> "$LOG" 2>&1
  printf '{"idle_start": %s, "idle_end": %s, "run_start": %s, "run_end": %s}\n' "$idle_start" "$idle_end" "$t0" "$t1" > "results/$run/load/markers.json"
  bash $D/ollama_ps_snapshot.sh > "results/$run/ollama_ps_end.txt" 2>&1 < /dev/null
  bash $D/gpu_apps_snapshot.sh > "results/$run/gpu_apps_post.txt" 2>&1 < /dev/null
  if [ ! -f "results/$run/run_meta.json" ]; then
    say "$run START FAILED (nodes are left running; inspect $LOG.$run.start)"; exit 1
  fi
  git checkout -- config.yaml
}

for spec in "${ROUNDS[@]}"; do
  round=${spec%%:*}
  IFS=, read -r -a TAGS <<< "${spec#*:}"
  say "ROUND $round BEGIN"
  bash scripts/tasks/remote.sh stop > "$LOG.$round.stop" 2>&1 < /dev/null
  DEPLOYED_KEY=
  if wait_for_free_gpus; then confound=none; else confound="GPU not free after ${MAX_WAIT_S}s; run anyway"; fi
  say "round $round confound=$confound"
  echo "$confound" > "$LOG.$round.gpu_wait_result.txt"
  bash $D/gpu_apps_snapshot.sh > "$LOG.$round.gpu_apps_round_start.txt" 2>&1 < /dev/null
  runner_check "$LOG.$round.runner_round_start.txt"
  RETRY=()
  for tag in "${TAGS[@]}"; do
    run_one "$tag"
    if ! run_is_valid "${PREFIX}_${tag}"; then say "${PREFIX}_${tag} invalid (failure rate or heat); retry at the end of $round"; RETRY+=("$tag"); fi
  done
  for tag in "${RETRY[@]}"; do
    run_one "${tag}x"
    run_is_valid "${PREFIX}_${tag}x" || say "${PREFIX}_${tag}x is invalid again; the cell-round is invalid"
  done
  say "ROUND $round END"
done
bash scripts/tasks/remote.sh stop > "$LOG.final_stop" 2>&1 < /dev/null
say "ALL DONE"
