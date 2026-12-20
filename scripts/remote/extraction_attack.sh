#!/usr/bin/env bash
# 制御点で query_sampling の抽出の攻撃（d0010 A3．`atrium extraction-attack`）を質問者のコンテナで流し，結果を results/<run_id>/ に集める．
#
# 使い方（先に `uv run python scripts/d0010/a3_config.py qs` で config.yaml を作り `mise run deploy` する．実行の後は `git checkout -- config.yaml`）:
#   bash scripts/remote/extraction_attack.sh <run_id> <git_head> [extraction-attack の引数...]
#   例: bash scripts/remote/extraction_attack.sh d0010_a3_live_qs 0123456789ab
#   smoke: ... d0010_a3_live_qs_smoke 0123456789ab --n-queries 20
# 同じ run_id で実行し直すと，残っているコンテナを待ち直す（コンテナが終わっていれば results.jsonl の続きから再開する）．
# 操作端末からは scripts/tasks/live_run.sh extraction_attack <run_id> ... で切り離して起動する．
source "$(dirname "$0")/lib.sh"

RUN_ID=${1:?usage: extraction_attack.sh <run_id> <git_head> [extraction-attack args...]}
GIT_HEAD=${2:?usage: extraction_attack.sh <run_id> <git_head> [extraction-attack args...]}
shift 2
OUT="results/$RUN_ID"
mkdir -p "$OUT"
trap 'echo $? > "$OUT/.exit"' EXIT

verify_deployed "$GIT_HEAD"
cp "artifacts/$DATASET/placement.json" "$OUT/placement.json"
# 終了コード 2 は一部の問の失敗（結果は残る）．live_run.sh へはそのまま返す
run_requester_job "$RUN_ID" extraction-attack --data-dir /data --placement /app/placement.json \
  --out-dir "/app/results/$RUN_ID" --ollama-url "$REQUESTER_OLLAMA_URL" "$@"
log "finished: $OUT"
