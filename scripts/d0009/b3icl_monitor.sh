#!/usr/bin/env bash
# d0009 B3_inbox_context_live（Iteration 43）：wafl500〜509 の GPU の温度・使用率・メモリ・Slowdown を POLL_S 秒ごとに CSV へ追記する（記録のみ．process は止めない）．
#   (nohup setsid bash scripts/d0009/b3icl_monitor.sh <out.csv> > /dev/null 2>&1 < /dev/null &)
# 熱の減速は正答率の測定を無効にしない（B137 (a)）．止めるときは monitor の process を pid で止める．
OUT=${1:?usage: b3icl_monitor.sh <out.csv>}
POLL_S=15
read -r -a HOSTS <<< "${B3ICL_HOSTS:-wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509}"
[ -s "$OUT" ] || echo "ts,host,temp_c,util_pct,mem_mib,sw_thermal,hw_slowdown" > "$OUT"
while :; do
  now=$(date +%s)
  for h in "${HOSTS[@]}"; do
    row=$(ssh -n -q -o BatchMode=yes -o ConnectTimeout=10 "$h" "nvidia-smi --query-gpu=temperature.gpu,utilization.gpu,memory.used,clocks_event_reasons.sw_thermal_slowdown,clocks_event_reasons.hw_slowdown --format=csv,noheader,nounits" 2> /dev/null | grep -E '^[0-9]+,' | tr -d ' ')
    [ -n "$row" ] && echo "$now,$h,$row" >> "$OUT"
  done
  sleep "$POLL_S"
done
