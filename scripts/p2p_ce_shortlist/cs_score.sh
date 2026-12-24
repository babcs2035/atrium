#!/usr/bin/env bash
cd /home/ktakahashi/workspace/atrium
export B3IC_HOSTS="wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509"
H=scripts/d0009/b3ic_hosts.sh
L=results/p2p_ce_shortlist/score.log
echo "[$(date +%T)] start" >> $L
bash $H scorers-up >> $L 2>&1 || { echo FAILED-up >> $L; exit 1; }
bash $H tunnels-open scorer >> $L 2>&1 || { echo FAILED-tun >> $L; exit 1; }
read -r -a A <<< "$(bash $H urls scorer)"
for spec in "dev 8" "holdout3 3"; do
  set -- $spec
  until uv run python scripts/p2p_ce_shortlist/cs_eval.py score --split $1 --n $2 "${A[@]}" >> $L 2>&1; do
    rc=$?; echo "rc=$rc" >> $L; [ $rc -ne 3 ] && break; sleep 30
  done
  bash $H snap results/p2p_ce_shortlist/thermal.csv
done
bash $H tunnels-close >> $L 2>&1
bash $H scorers-down >> $L 2>&1
bash $H all-down >> $L 2>&1
echo "[$(date +%T)] ALL DONE" >> $L
