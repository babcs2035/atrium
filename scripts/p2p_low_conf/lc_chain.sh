#!/usr/bin/env bash
# Iteration 74（p2p.low_confidence_reexplore）：dev の GPU の段（生成・検証・採点）を wafl500〜509 で流す駆動．
#   (nohup setsid bash scripts/p2p_low_conf/lc_chain.sh gen    > /dev/null 2>&1 < /dev/null &)   # G0 の標本 → 本番の生成（4〜6 位の候補・C* の答え直し）
#   (nohup setsid bash scripts/p2p_low_conf/lc_chain.sh verify > /dev/null 2>&1 < /dev/null &)   # 新しい候補・C* の回答・答え直しの検証の得点（gemma4）
#   (nohup setsid bash scripts/p2p_low_conf/lc_chain.sh judge  > /dev/null 2>&1 < /dev/null &)   # rj74 の 1 つの段の採点（qwen3:8b．--share-progress なし）
# 出力は results/p2p_low_conf/chain_<段>.log・thermal_<段>.csv，採点は results/rj74_dev_rejudge/（env_{start,end}.txt・thermal.csv・stage.log）．
# 他の研究者の GPU のプロセスがあれば b3ic_hosts.sh が起動を拒む．83 °C 以上か SW Thermal Slowdown が Active の機は次の繰り返しから外す（運用ルール 14）．
# 破壊的な操作はしない（container の停止・起動と SSH の転送だけ）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
STAGE=${1:?usage: lc_chain.sh gen|verify|judge}
OUT=results/p2p_low_conf
RJ=results/rj74_dev_rejudge
ALL_HOSTS="wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509"
HOTLIM_C=83
RETRY_WAIT_S=60
MAX_ANY_RETRIES=30
THERMAL_INTERVAL_S=60
HOSTS_SH=scripts/d0009/b3ic_hosts.sh
VERIFY_MODEL=gemma4-12b-it-qat
JUDGE_MODEL=qwen3:8b
export B3IC_HOSTS="$ALL_HOSTS"
mkdir -p "$OUT" "$RJ"
if [ "$STAGE" = judge ]; then
  THERMAL=$RJ/thermal.csv
  LOG=$RJ/stage.log
else
  THERMAL=$OUT/thermal_$STAGE.csv
  LOG=$OUT/chain_$STAGE.log
fi
say() { echo "[$(date +%F_%T)] $*" >> "$LOG"; }

env_record() { # env_record <out>：各台の Ollama の版・モデルの digest・GPU の名前とドライバ，続けて GPU の状態と他の研究者のプロセスの数
  local out=$1 h
  : > "$out"
  for h in $ALL_HOSTS; do
    {
      echo "## $h $(date +%FT%T)"
      ssh -q -o BatchMode=yes -o ConnectTimeout=15 "$h" 'docker exec atrium-ollama-1 ollama --version 2>&1; docker exec atrium-ollama-1 ollama list 2>&1; nvidia-smi --query-gpu=name,driver_version --format=csv,noheader' 2> /dev/null | grep -v '^\*\*'
    } >> "$out"
  done
  bash $HOSTS_SH snap "$out"
}

thermal_loop() { # 温度・SW Thermal Slowdown を THERMAL に追記する（背景で動かす）
  while true; do
    for h in $ALL_HOSTS; do
      echo "$(date +%s),$h,$(ssh -q -o BatchMode=yes -o ConnectTimeout=15 "$h" 'nvidia-smi --query-gpu=temperature.gpu,utilization.gpu,clocks_event_reasons.sw_thermal_slowdown --format=csv,noheader,nounits' 2> /dev/null | tr -d ' ')" >> "$THERMAL"
    done
    sleep "$THERMAL_INTERVAL_S"
  done
}

cool_hosts() { # THERMAL の最後の記録で 83 °C 以上か Slowdown が Active の機を外した一覧
  local keep="" h last t s
  for h in $ALL_HOSTS; do
    last=$(grep ",$h," "$THERMAL" 2> /dev/null | tail -1)
    t=$(echo "$last" | cut -d, -f3)
    s=$(echo "$last" | cut -d, -f5)
    if [ -n "$t" ] && { [ "${t%.*}" -ge "$HOTLIM_C" ] 2> /dev/null || [ "$s" = Active ]; }; then
      say "dropping $h (temp=$t slowdown=$s)"
    else
      keep="$keep $h"
    fi
  done
  echo "$keep"
}

finish() { # 背景の記録を止め，転送と container を止める（始めの状態に戻す．削除はしない）
  kill "$THERMAL_PID" 2> /dev/null
  bash $HOSTS_SH tunnels-close > /dev/null 2>&1
  bash $HOSTS_SH all-down > /dev/null 2>&1
}

fail() {
  say "FAILED: $*"
  finish
  exit 1
}

# run_until_done <name> <kind> <flag> <command...>：cool_hosts の機の URL を <flag> の形で後ろに付けて流す．終了コード 3・143 は続きから繰り返す
run_until_done() {
  local name=$1 kind=$2 flag=$3 rc hosts urls any_retries=0
  shift 3
  while true; do
    hosts=$(cool_hosts)
    [ -n "$hosts" ] || fail "no host below the temperature limit"
    urls=$(B3IC_HOSTS="$hosts" bash $HOSTS_SH urls "$kind")
    urls=${urls//--$kind-url/$flag}
    say "$name on:$hosts"
    # shellcheck disable=SC2086
    "$@" $urls >> "$LOG" 2>&1
    rc=$?
    [ "$rc" -eq 0 ] && return 0
    say "$name exit $rc"
    # verify-features は Ollama の一時的な停止で 1 を返すので，検証の段だけ他の終了コードも繰り返す（上限 MAX_ANY_RETRIES 回）
    if [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ]; then
      if [ "$STAGE" != verify ] || [ "$any_retries" -ge "$MAX_ANY_RETRIES" ]; then fail "$name rc=$rc"; fi
      any_retries=$((any_retries + 1))
    fi
    sleep "$RETRY_WAIT_S"
  done
}

say "start $STAGE"
bash $HOSTS_SH free > "$OUT/free_check_$STAGE.txt" 2>&1 || { say "other researchers' GPU processes present"; exit 1; }
case "$STAGE" in
  gen)
    bash $HOSTS_SH gen-up >> "$LOG" 2>&1 || { say "FAILED gen-up"; exit 1; }
    bash $HOSTS_SH tunnels-open node >> "$LOG" 2>&1 || { say "FAILED tunnels-open"; exit 1; }
    ;;
  verify)
    bash $HOSTS_SH ollama-up $VERIFY_MODEL >> "$LOG" 2>&1 || { say "FAILED ollama-up"; exit 1; }
    bash $HOSTS_SH tunnels-open ollama >> "$LOG" 2>&1 || { say "FAILED tunnels-open"; exit 1; }
    ;;
  judge)
    # 同じ名前の進捗が既にあれば止める（採点の混在を作らないため）
    for name in rj74_dev_orig rj74_dev_new rj74_dev_cstar rj74_dev_cstar_re; do
      [ -e "artifacts/enronqa/judge_raw/$name.qwen3_8b.progress.jsonl" ] && { say "progress for $name already exists; abort"; exit 1; }
    done
    bash $HOSTS_SH ollama-up $JUDGE_MODEL >> "$LOG" 2>&1 || { say "FAILED ollama-up"; exit 1; }
    bash $HOSTS_SH tunnels-open ollama >> "$LOG" 2>&1 || { say "FAILED tunnels-open"; exit 1; }
    env_record "$RJ/env_start.txt"
    date +%s > "$RJ/start_epoch.txt"
    ;;
  *)
    echo "unknown stage $STAGE" >&2
    exit 2
    ;;
esac
thermal_loop &
THERMAL_PID=$!

case "$STAGE" in
  gen)
    run_until_done "generate g0" node --node-url uv run python scripts/p2p_low_conf/lc_eval.py generate --part g0
    run_until_done "generate main" node --node-url uv run python scripts/p2p_low_conf/lc_eval.py generate --part main
    ;;
  verify)
    # 新しい候補（番号は 4〜6 位の候補の順）．既存の CLI（--resume．同じ入力は 1 回だけ）
    run_until_done "verify new candidates" ollama --url uv run atrium verify-features --run-dir "$RJ/rj74_dev_new" \
      --out-dir "$RJ/rj74_dev_new" --data-dir artifacts --model "$VERIFY_MODEL" --resume
    run_until_done "verify C* answers" ollama --url uv run python scripts/p2p_low_conf/lc_eval.py verify-cstar
    ;;
  judge)
    # 全ての腕を同じ段・同じ環境で採点する（--share-progress は渡さない）．採点の順は元の候補 → 新しい候補 → C* → C* の答え直し
    for name in rj74_dev_orig rj74_dev_new rj74_dev_cstar rj74_dev_cstar_re; do
      cand_args=()
      case "$name" in rj74_dev_orig | rj74_dev_new) cand_args=(--with-candidates) ;; esac
      run_until_done "judge $name" ollama --ollama-url uv run atrium judge --data-dir artifacts --resume "${cand_args[@]}" --run-dir "$RJ/$name"
      say "judge $name done"
    done
    date +%s > "$RJ/end_epoch.txt"
    ;;
esac
kill "$THERMAL_PID" 2> /dev/null
[ "$STAGE" = judge ] && env_record "$RJ/env_end.txt"
bash $HOSTS_SH tunnels-close > /dev/null 2>&1
bash $HOSTS_SH all-down > /dev/null 2>&1
say "ALL DONE $STAGE"
