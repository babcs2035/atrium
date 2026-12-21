#!/usr/bin/env bash
# d0010 F2（Iteration 57・58）：通信の暗号化と要求ごとの認証（experiment.transport: plain | tls | tls_token）の費用を，P（p ＝ 1・30）・R・C の 4 つのセルで，事前登録の順序で実機に流す連続実行（3 ラウンド × 2 通信 × 4 セル = 24 実行）．
# 環境変数 F2_SERIES が空なら Iteration 57（plain 対 tls．種 57．実行名 d0010_f2_<印>），tok なら Iteration 58（tls 対 tls_token．種 58．実行名 d0010_f2tok_<印>．
#   各ラウンドの前に G-CLOCK（f2_clock.sh）を記録し，tls_token の実行の前と後にノードの数え上げ（f2_auth_stats.sh）を取り，拒否が 1 以上の実行は無効にして流し直す）．
#   (nohup setsid sg docker -c "bash scripts/d0010/f2_chain.sh results/d0010_f2_tls/chain.log" > /dev/null 2>&1 < /dev/null &)
# 引数 2 個目以降に `<ラウンド名>:<実行の印>,<実行の印>,...` を並べるとその順に流す（省略時は事前登録の 3 ラウンド）．
#   実行の印は `<plain|tls|tls_token>_<p1|p30|r30|c30>_r<k>`（実行名は d0010_f2_<印>．F2_SERIES=tok なら d0010_f2tok_<印>）．`smoke_<通信>_<セル>` は受信箱ごとに先頭 1 問．例: smoke:smoke_tls_token_p30,smoke_tls_token_r30
# 各ラウンド：ノードを止める → wafl500〜509 の GPU の使用が無いのを最大 2 時間待つ（空かなければ記録して流す．他の研究者のプロセスには触れない）→ nvidia-smi を記録．
# 各実行：専門家 20 台の runner の確かめ（動いていれば止めて記録．運用ルール 21）→ 構成か通信が変わるなら deploy（その後に G-MODE．落ちたら 1 回だけ deploy をやり直す），
#   p だけなら sync_config → 熱の確かめ → GPU・ollama ps の記録 → 1 秒ごとの記録の開始（load_log.sh）→ 60 秒の空き → start → 記録の停止・アクセスの記録の取り戻し → config.yaml を元へ戻す．
# 失敗率 > 1%・熱（GPU 83 度以上）で止めた実行は，そのラウンドの最後に 1 回だけ `<印>x` として流し直す（流し直しても駄目ならそのセルのラウンドは無効．f2_verdict.py が決める）．
# results/<run>/load/markers.json がある実行は飛ばす．実行の間は commit しない．start が失敗したら（結果が無い）ノードを止めずにそこで終わる．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
LOG=$1
shift
D=scripts/d0009
E=scripts/d0010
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

F2_SERIES=${F2_SERIES:-}
CLOCK_MAX_S=5
RUN_PREFIX=d0010_f2_
[ "$F2_SERIES" = tok ] && RUN_PREFIX=d0010_f2tok_

# random.Random(57) で，各ラウンドに ['plain', 'tls'] を shuffle し，続けて各通信について ['P', 'R', 'C']，P は [1, 30] を shuffle した結果（事前登録）
DEFAULT_ROUNDS=(
  "r1:tls_c30_r1,tls_p30_r1,tls_p1_r1,tls_r30_r1,plain_p1_r1,plain_p30_r1,plain_r30_r1,plain_c30_r1"
  "r2:plain_p30_r2,plain_p1_r2,plain_c30_r2,plain_r30_r2,tls_r30_r2,tls_p1_r2,tls_p30_r2,tls_c30_r2"
  "r3:plain_c30_r3,plain_p1_r3,plain_p30_r3,plain_r30_r3,tls_p30_r3,tls_p1_r3,tls_r30_r3,tls_c30_r3"
)
# Iteration 58：random.Random(58) で，各ラウンドに ['tls', 'tls_token'] を shuffle し，続けて各通信について ['P', 'R', 'C']，P は [1, 30] を shuffle した結果（事前登録）
TOK_ROUNDS=(
  "r1:tls_token_r30_r1,tls_token_c30_r1,tls_token_p30_r1,tls_token_p1_r1,tls_c30_r1,tls_r30_r1,tls_p1_r1,tls_p30_r1"
  "r2:tls_p1_r2,tls_p30_r2,tls_c30_r2,tls_r30_r2,tls_token_p1_r2,tls_token_p30_r2,tls_token_r30_r2,tls_token_c30_r2"
  "r3:tls_token_c30_r3,tls_token_r30_r3,tls_token_p30_r3,tls_token_p1_r3,tls_c30_r3,tls_p1_r3,tls_p30_r3,tls_r30_r3"
)
if [ "$#" -gt 0 ]; then ROUNDS=("$@")
elif [ "$F2_SERIES" = tok ]; then ROUNDS=("${TOK_ROUNDS[@]}")
else ROUNDS=("${DEFAULT_ROUNDS[@]}"); fi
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

# 実行の前と後のノードの数え上げ（f2_auth_stats.sh の出力）から，その間に拒んだ要求の数（30 台の合計）を出す．取れなければ -1
auth_rejected_delta() {
  python3 - "results/$1/auth_before.jsonl" "results/$1/auth_after.jsonl" << 'PY'
import json, sys

def total(path):
    out = {}
    for line in open(path, encoding="utf-8"):
        row = json.loads(line)
        health = row["healthz"]
        out[row["host"]] = None if health is None or "auth" not in health else health["auth"]["rejected_total"]
    return out

before, after = total(sys.argv[1]), total(sys.argv[2])
if any(v is None for v in before.values()) or any(v is None for v in after.values()) or before.keys() != after.keys():
    print(-1)
else:
    print(sum(after[h] - before[h] for h in after))
PY
}

# 実行が有効か（失敗率 <= FAIL_RATE_MAX・熱で止めていない）．戻り値 0：有効／1：流し直しの対象
run_is_valid() {
  local run=$1
  [ -f "results/$run/hot_abort.txt" ] && return 1
  # tls_token：ノードが拒んだ要求（401）が 1 以上なら偽の拒否（費用ではなく誤り）として無効（G-F）
  if [ -f "results/$run/auth_after.jsonl" ] && [ "$(auth_rejected_delta "$run")" != 0 ]; then return 1; fi
  python3 - "results/$run/results.jsonl" "$FAIL_RATE_MAX" << 'PY'
import json, sys
rows = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8")]
failed = sum(r["error"] is not None for r in rows)
sys.exit(0 if rows and failed / len(rows) <= float(sys.argv[2]) else 1)
PY
}

DEPLOYED_KEY=
# 構成の準備：構成（P・R・C）か通信が前の実行と違えば deploy（G-MODE つき），p だけなら sync_config（運用ルール 7．parallel はノードが読まない値）
prepare_config() {
  local run=$1 kind=$2 par=$3 transport=$4
  shift 4
  if ! uv run python $E/f2_config.py "$kind" --parallel "$par" --transport "$transport" "$@" >> "$LOG" 2>&1; then
    say "$run SETCFG FAILED"; exit 1
  fi
  local key="$transport:$kind"
  if [ "$key" != "$DEPLOYED_KEY" ]; then
    local attempt
    for attempt in 1 2; do
      if ! retry "$LOG.$run.deploy" mise run deploy; then say "$run DEPLOY FAILED"; exit 1; fi
      if ssh -q "$CTRL" "cd $REMOTE_DIR && bash scripts/d0010/f2_gmode.sh" > "results/$run/gmode.txt" 2>&1 < /dev/null && ! grep -q FAIL "results/$run/gmode.txt"; then
        break
      fi
      say "$run G-MODE FAILED (attempt $attempt)"
      if [ "$attempt" = 2 ]; then say "$run G-MODE FAILED twice; stopping"; exit 1; fi
    done
    DEPLOYED_KEY=$key
    say "$run deployed ($key; G-MODE ok)"
    for h in "${GPU_HOSTS[@]}"; do
      echo "== $h"; ssh -n -q "$h" 'docker exec atrium-ollama-1 env | grep "^OLLAMA"; docker inspect -f "{{.Config.Image}}" atrium-ollama-1' 2>&1 | grep -v '^\*\*'
    done > "results/$run/ollama_env.txt" 2>&1
  else
    if ! retry "$LOG.$run.sync" bash scripts/tasks/remote.sh sync_config; then say "$run SYNC_CONFIG FAILED"; exit 1; fi
  fi
}

run_one() {
  local tag=$1 body limit=() transport cell kind par run t0 t1 rc inner
  case "$tag" in smoke_*) body=${tag#smoke_}; limit=(--limit-per-inbox 1) ;; *) body=$tag ;; esac
  # 印は `<通信>_<セル>_r<k>[x]`（通信は plain・tls・tls_token）．後ろから切る
  local rest=$body
  case "$tag" in smoke_*) ;; *) rest=${body%_r*} ;; esac
  cell=${rest##*_}
  transport=${rest%_*}
  kind=${cell:0:1}
  par=${cell:1}
  run="${RUN_PREFIX}${tag}"
  if [ -f "results/$run/load/markers.json" ]; then say "$run skip (done)"; return 0; fi
  say "BEGIN $run"
  mkdir -p "results/$run"
  runner_check "results/$run/runner_pre.txt"
  say "$run runner check: $(grep -c 'killed=1' "results/$run/runner_pre.txt") killed of $(grep -c 'load_before' "results/$run/runner_pre.txt")"
  prepare_config "$run" "$kind" "$par" "$transport" "${limit[@]}"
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
  if [ "$transport" = tls_token ]; then ssh -q "$CTRL" "cd $REMOTE_DIR && bash scripts/d0010/f2_auth_stats.sh" > "results/$run/auth_before.jsonl" 2> /dev/null < /dev/null; fi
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
  if [ "$transport" = tls_token ]; then
    ssh -q "$CTRL" "cd $REMOTE_DIR && bash scripts/d0010/f2_auth_stats.sh" > "results/$run/auth_after.jsonl" 2> /dev/null < /dev/null
    say "$run node rejected requests (30 nodes, sum of delta): $(auth_rejected_delta "$run")"
  fi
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
  if [ "$F2_SERIES" = tok ]; then
    # G-CLOCK：専門家 30 台の時刻のずれ（制御点から測る．|ずれ| > CLOCK_MAX_S の台があれば止めて記録する．時計は直さない）
    ssh -q "$CTRL" bash -s < $E/f2_clock.sh > "$LOG.$round.clock.txt" 2> /dev/null
    if ! python3 - "$LOG.$round.clock.txt" "$CLOCK_MAX_S" << 'PY'
import re, sys
vals = [m.group(1) for line in open(sys.argv[1]) if (m := re.search(r"offset_s=(\S+)", line))]
ok = len(vals) == 30 and all(v != "NA" and abs(float(v)) <= float(sys.argv[2]) for v in vals)
sys.exit(0 if ok else 1)
PY
    then say "round $round G-CLOCK FAILED (see $LOG.$round.clock.txt); stopping"; exit 1; fi
    say "round $round G-CLOCK ok"
  fi
  RETRY=()
  for tag in "${TAGS[@]}"; do
    run_one "$tag"
    if ! run_is_valid "${RUN_PREFIX}${tag}"; then say "${RUN_PREFIX}${tag} invalid (failure rate or heat); retry at the end of $round"; RETRY+=("$tag"); fi
  done
  for tag in "${RETRY[@]}"; do
    run_one "${tag}x"
    run_is_valid "${RUN_PREFIX}${tag}x" || say "${RUN_PREFIX}${tag}x is invalid again; the cell-round is invalid"
  done
  say "ROUND $round END"
done
bash scripts/tasks/remote.sh stop > "$LOG.final_stop" 2>&1 < /dev/null
say "ALL DONE"
