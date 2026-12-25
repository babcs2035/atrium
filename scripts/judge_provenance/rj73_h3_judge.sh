#!/usr/bin/env bash
# Iteration 73 追加（B204）：E3 の H3 の主の比較（P-rrf の 3 回・C* の 3 回）を wafl500〜509・qwen3:8b で 1 つの段のうちに採点し直す駆動．
#   (nohup setsid bash scripts/judge_provenance/rj73_h3_judge.sh > /dev/null 2>&1 < /dev/null &)
# 出力は results/rj73_h3_rejudge/ の下（6 つの実行のディレクトリ rj73h3_{p_rrf,cstar}_r{1,2,3}，env_{start,end}.txt，thermal.csv，judge.log，stage.log）．
# 元の results は symlink で参照するだけで書き換えない．--share-progress は一切渡さない（採点の環境を 1 つの段にそろえるため）．
# 実行の順は P-rrf の 3 回（全候補つき）→ C* の 3 回．各回の前に，直近 10 回の記録で 83 °C 以上か Slowdown が Active の機を外す．wafl500〜509 だけを使う（運用ルール 8・14）．
# 他の研究者の GPU のプロセスがあれば b3ic_hosts.sh が起動を拒む．83 °C 以上か SW Thermal Slowdown が Active の機は次の実行から外す．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
OUT=results/rj73_h3_rejudge
ALL_HOSTS="wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509"
HOTLIM_C=83
RETRY_WAIT_S=60
THERMAL_INTERVAL_S=60
HOSTS_SH=scripts/d0009/b3ic_hosts.sh
# 実行名 | 元 | 候補を採点するか
RUNS=(
  "rj73h3_p_rrf_r1|results/d0009_b3icl_h3_rrf|1"
  "rj73h3_p_rrf_r2|results/d0010_e3_h3_p_rrf_r2|1"
  "rj73h3_p_rrf_r3|results/d0010_e3_h3_p_rrf_r3|1"
  "rj73h3_cstar_r1|results/d0010_e3_h3_cstar_r1|0"
  "rj73h3_cstar_r2|results/d0010_e3_h3_cstar_r2|0"
  "rj73h3_cstar_r3|results/d0010_e3_h3_cstar_r3|0"
)
mkdir -p "$OUT"
LOG=$OUT/stage.log
say() { echo "[$(date +%F_%T)] $*" >> "$LOG"; }
export B3IC_HOSTS="$ALL_HOSTS"

env_record() { # env_record <out>：各台の Ollama の版・qwen3:8b の digest・GPU の名前とドライバ，続けて GPU の状態と他の研究者のプロセスの数（snap）
  local out=$1 h
  : > "$out"
  for h in $B3IC_HOSTS; do
    {
      echo "## $h $(date +%FT%T)"
      ssh -q -o BatchMode=yes -o ConnectTimeout=15 "$h" 'docker exec atrium-ollama-1 ollama --version 2>&1; docker exec atrium-ollama-1 ollama list 2>&1; nvidia-smi --query-gpu=name,driver_version --format=csv,noheader' 2> /dev/null | grep -v '^\*\*'
    } >> "$out"
  done
  bash $HOSTS_SH snap "$out"
}

thermal_loop() { # 温度・SW Thermal Slowdown を thermal.csv に追記する（背景で動かす）
  while true; do
    for h in $ALL_HOSTS; do
      echo "$(date +%s),$h,$(ssh -q -o BatchMode=yes -o ConnectTimeout=15 "$h" 'nvidia-smi --query-gpu=temperature.gpu,utilization.gpu,clocks_event_reasons.sw_thermal_slowdown --format=csv,noheader,nounits' 2> /dev/null | tr -d ' ')" >> "$OUT/thermal.csv"
    done
    sleep "$THERMAL_INTERVAL_S"
  done
}

cool_hosts() { # 直近 10 回の記録に 83 °C 以上か Slowdown が Active があれば外した一覧
  local keep="" h bad
  for h in $ALL_HOSTS; do
    bad=$(grep ",$h," "$OUT/thermal.csv" 2> /dev/null | tail -10 | awk -F, -v lim="$HOTLIM_C" '$3+0>=lim || $5=="Active"' | wc -l)
    if [ "$bad" -gt 0 ]; then say "dropping $h (hot or slowdown in recent samples: $bad)"; else keep="$keep $h"; fi
  done
  echo "$keep"
}

fail() {
  say "FAILED: $*"
  kill "$THERMAL_PID" 2> /dev/null
  bash $HOSTS_SH tunnels-close > /dev/null 2>&1
  bash $HOSTS_SH all-down > /dev/null 2>&1
  exit 1
}

say start
# 同じ名前の進捗が既にあれば止める（採点の混在を作らないため）
for spec in "${RUNS[@]}"; do
  name=${spec%%|*}
  [ -e "artifacts/enronqa/judge_raw/$name.qwen3_8b.progress.jsonl" ] && { say "progress for $name already exists; abort"; exit 1; }
done
# 実行のディレクトリ（元のファイルへの symlink．あるものだけ）
for spec in "${RUNS[@]}"; do
  IFS='|' read -r name src _ <<< "$spec"
  mkdir -p "$OUT/$name"
  for f in results.jsonl run_meta.json ce_features.jsonl verify_features.jsonl; do
    [ -e "$src/$f" ] && [ ! -e "$OUT/$name/$f" ] && ln -s "$(pwd)/$src/$f" "$OUT/$name/$f"
  done
done

bash $HOSTS_SH free > "$OUT/free_check.txt" 2>&1 || fail "other researchers' GPU processes present"
bash $HOSTS_SH ollama-up qwen3:8b > "$OUT/ollama_up.log" 2>&1 || fail ollama-up
bash $HOSTS_SH tunnels-open ollama >> "$OUT/ollama_up.log" 2>&1 || fail tunnels-open
env_record "$OUT/env_start.txt"
thermal_loop &
THERMAL_PID=$!
START_EPOCH=$(date +%s)
echo "$START_EPOCH" > "$OUT/start_epoch.txt"

for spec in "${RUNS[@]}"; do
  IFS='|' read -r name _ cand <<< "$spec"
  hosts=$(cool_hosts)
  [ -n "$hosts" ] || fail "no host below the temperature limit"
  read -r -a OLLAMA_ARGS <<< "$(B3IC_HOSTS="$hosts" bash $HOSTS_SH urls ollama)"
  cand_args=()
  [ "$cand" = 1 ] && cand_args=(--with-candidates)
  say "judge $name on:$hosts"
  # 未完了の終了コード 3 と monitor の 143 は続きから繰り返す（--share-progress は渡さない）
  until uv run atrium judge --data-dir artifacts "${OLLAMA_ARGS[@]}" --resume "${cand_args[@]}" --run-dir "$OUT/$name" >> "$OUT/judge.log" 2>&1; do
    rc=$?
    say "judge $name exit $rc"
    [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && fail "judge $name rc=$rc"
    sleep "$RETRY_WAIT_S"
  done
  say "judge $name done"
done

echo "$(date +%s)" > "$OUT/end_epoch.txt"
kill "$THERMAL_PID" 2> /dev/null
env_record "$OUT/env_end.txt"
bash $HOSTS_SH tunnels-close > /dev/null 2>&1
bash $HOSTS_SH all-down > /dev/null 2>&1
say "ALL DONE"
