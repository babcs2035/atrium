#!/usr/bin/env bash
# d0010 E3（Iteration 48）：中央の再ランクの表（dev の R_A・R_D，holdout3 の R_A．必要なら R_D）を wafl500〜509 の score-server（fp32）で作る．
#   (nohup setsid bash scripts/d0010/e3_tables.sh results/d0010_e3_tables/tables.log dev:ra dev:rd holdout3:ra > /dev/null 2>&1 < /dev/null &)
# 前提：score-server の起動（`bash scripts/tasks/remote.sh score_server start --dtype=float32 <host>...`）と SSH の転送（b3ic_hosts.sh tunnels-open scorer．
#   URL は results/d0010_e3_plan/scorer_args.txt）．各 <split>:<rule> の前に config.yaml を e3_config.py で替え，終わったら元へ戻す．
#   既存の表は上書きしない（R_A は <split>.jsonl，R_D は <split>_dense.jsonl．ファイルがあれば飛ばす）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
LOG=$1
shift
read -r -a SCORER_ARGS < results/d0010_e3_plan/scorer_args.txt
for spec in "$@"; do
  IFS=: read -r split rule <<< "$spec"
  case "$rule" in ra) file="$split.jsonl" ;; rd) file="${split}_dense.jsonl" ;; *) echo "unknown rule $rule" >> "$LOG"; exit 2 ;; esac
  if [ -s "artifacts/enronqa/ce_table/$file" ]; then echo "[$(date +%T)] $spec skip (exists)" >> "$LOG"; continue; fi
  uv run python scripts/d0010/e3_config.py "$rule" --split "$split" || exit 1
  echo "[$(date +%T)] BEGIN $spec" >> "$LOG"
  uv run atrium ce-table --data-dir artifacts --split "$split" "${SCORER_ARGS[@]}" > "$LOG.$split.$rule" 2>&1 < /dev/null
  rc=$?
  git checkout -- config.yaml
  echo "[$(date +%T)] END $spec rc=$rc" >> "$LOG"
  [ "$rc" -eq 0 ] || exit "$rc"
done
echo "[$(date +%F_%T)] ALL DONE" >> "$LOG"
