#!/usr/bin/env bash
# d0010 D3（Iteration 56）：専門家 20 台（wafl30x・wafl40x．192.168.13.100〜109・14.100〜109）の runner の確かめ（運用ルール 21）．制御点で動かす．
#   ssh wafl-ctrl5 bash -s < scripts/d0010/d3_runner_check.sh
# 各台で runner が動いていれば `sudo -n pkill -x runner` で止める（対象はこの 20 台の runner だけ）．
# 1 台 1 行：時刻（UNIX 秒）・台・止める前の load・runner の pid・止めたか・止めた後の runner の数・止めた後の load．
for s in 3 4; do
  for n in 0 1 2 3 4 5 6 7 8 9; do
    ip="192.168.1$s.10$n"
    (
      ssh -n -q -o BatchMode=yes -o ConnectTimeout=10 "$ip" '
        before=$(cut -d" " -f1 /proc/loadavg); pids=$(pgrep -x runner | tr "\n" ","); killed=0
        if [ -n "$pids" ]; then sudo -n pkill -x runner && killed=1; sleep 1; fi
        echo "$(date +%s) $(hostname) load_before=$before runner_pids=${pids:-none} killed=$killed runner_after=$(pgrep -x runner | wc -l) load_after=$(cut -d" " -f1 /proc/loadavg)"
      ' 2>&1 | grep -v '^\*\*'
    ) &
  done
done
wait
exit 0
