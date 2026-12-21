#!/usr/bin/env bash
# d0010 F2（Iteration 58）の G-CLOCK：制御点から専門家 30 台の時刻のずれを測る（制御点で動かす．時計は直さない）．
#   ssh wafl-ctrl5 bash -s < scripts/d0010/f2_clock.sh
# 1 台 1 行 `<IP> offset_s=<台の時刻 − 制御点の ssh の往復の中点の時刻>`．ssh の往復は数百 ms あり，ずれの測りの誤差もその半分程度ある（5 秒の基準に対して十分に小さい）．
for s in 3 4 5; do
  for n in 0 1 2 3 4 5 6 7 8 9; do
    ip="192.168.1$s.10$n"
    (
      t0=$(date +%s.%N)
      remote=$(ssh -n -q -o BatchMode=yes -o ConnectTimeout=10 "$ip" 'date +%s.%N' 2> /dev/null | grep -E '^[0-9]+\.[0-9]+$')
      t1=$(date +%s.%N)
      if [ -z "$remote" ]; then echo "$ip offset_s=NA"; else python3 -c 'import sys; t0, r, t1 = map(float, sys.argv[1:4]); print(f"{sys.argv[4]} offset_s={r - (t0 + t1) / 2:.3f}")' "$t0" "$remote" "$t1" "$ip"; fi
    ) &
  done
done
wait
exit 0
