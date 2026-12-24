#!/usr/bin/env bash
# d0010 D1（Iteration 63）：実機の後の採点・検証の段階を順に流す駆動（wafl500〜509．d1_post.sh の ce → judge → verify → 派生 → abstain）．
#   (nohup setsid bash scripts/d0010/d1_post_driver.sh results/d0010_d1_scale150/post_driver.log > /dev/null 2>&1 < /dev/null &)
# 前提：30 台の構成で deploy した後で，各機の ~/workspace/ktakahashi/atrium/config.yaml の question_split を一時に test にしてある（scorer の古い image が読めないため）．
# 環境変数は Iteration 63 の値（D1_P_NS="30 150"・D1_PREFIX=d0010_d1f・D1_P_ROUNDS="1 2 3"・D1_OUT=results/d0010_d1_scale150）に固定する．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
LOG=${1:?usage: d1_post_driver.sh <log>}
export B3IC_HOSTS="wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509"
export D1_P_NS="30 150" D1_PREFIX=d0010_d1f D1_P_ROUNDS="1 2 3" D1_OUT=results/d0010_d1_scale150
HOSTS=scripts/d0009/b3ic_hosts.sh
say() { echo "[$(date +%F_%T)] $*" >> "$LOG"; }
fail() { say "FAILED: $*"; bash $HOSTS tunnels-close > /dev/null 2>&1; exit 1; }

say start
bash $HOSTS scorers-up > "$LOG.scorers_up" 2>&1 || fail scorers-up
bash $HOSTS tunnels-open scorer > "$LOG.tunnels" 2>&1 || fail tunnels-open-scorer
say "scorers ready"
bash scripts/d0010/d1_post.sh ce > "$LOG.ce" 2>&1 || fail ce
say "ce done"
bash $HOSTS tunnels-close > /dev/null 2>&1
bash $HOSTS scorers-down > /dev/null 2>&1
bash $HOSTS ollama-up qwen3:8b > "$LOG.ollama_up" 2>&1 || fail ollama-up-qwen3
bash $HOSTS tunnels-open ollama >> "$LOG.tunnels" 2>&1 || fail tunnels-open-ollama
bash scripts/d0010/d1_post.sh judge > "$LOG.judge" 2>&1 || fail judge
say "judge done"
bash $HOSTS tunnels-close > /dev/null 2>&1
bash $HOSTS ollama-up gemma4-12b-it-qat > "$LOG.ollama_up2" 2>&1 || fail ollama-up-gemma
bash $HOSTS tunnels-open ollama >> "$LOG.tunnels" 2>&1 || fail tunnels-open-ollama2
bash scripts/d0010/d1_post.sh verify > "$LOG.verify" 2>&1 || fail verify
say "verify done"
uv run python scripts/d0010/d1_verdict.py derive --other 150 > "$LOG.derive" 2>&1 || fail derive
say "derive done"
bash $HOSTS tunnels-close > /dev/null 2>&1
bash $HOSTS ollama-up qwen3:8b > "$LOG.ollama_up3" 2>&1 || fail ollama-up-qwen3-2
bash $HOSTS tunnels-open ollama >> "$LOG.tunnels" 2>&1 || fail tunnels-open-ollama3
bash scripts/d0010/d1_post.sh abstain > "$LOG.abstain" 2>&1 || fail abstain
say "abstain done"
bash $HOSTS tunnels-close > /dev/null 2>&1
bash $HOSTS all-down > /dev/null 2>&1
say "ALL POST DONE"
