#!/usr/bin/env bash
# d0010 F1（Iteration 51）：役ごとの再生の候補の和の実行（results/d0010_f1_h4_cands_<役>）の採点・検証と，2 腕の V2 の派生・棄権の判定（wafl500〜509．gpu4 の GPU は使わない）．
# a2_post.sh と同じ手順で，腕と置き場所を「役」ごとにしたもの．
# 環境変数: B3IC_HOSTS（既定は wafl500〜509 の 10 台）．F1_PREFIX（既定 results/d0010_f1_h4_）．F1_OUT（既定 results/d0010_f1_permission）．
#   bash scripts/d0010/f1_post.sh ce <役>        # 和の全候補の ce_features（score-server．b3ic_hosts.sh scorers-up・tunnels-open scorer の後）
#   bash scripts/d0010/f1_post.sh judge <役>     # qwen3:8b で候補の正誤（b3ic_hosts.sh ollama-up qwen3:8b・tunnels-open ollama の後）
#   bash scripts/d0010/f1_post.sh verify <役>    # gemma4-12b-it-qat で候補の検証の得点 v（ollama-up gemma4-12b-it-qat の後）
#   bash scripts/d0010/f1_post.sh assemble <役>  # 和の ce・採点・検証を各腕の候補の番号へ写す（CPU）
#   bash scripts/d0010/f1_post.sh derive <役>    # V2 が選んだ最終回答の派生の実行（CPU）
#   bash scripts/d0010/f1_post.sh abstain <役>   # 派生の V2 の最終回答の棄権の判定（qwen3:8b）
#   bash scripts/d0010/f1_post.sh report         # f1_verdict.py report（verdict.json）
# 失敗したら 60 秒おきに繰り返す（resume なので続きから）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
STAGE=${1:?usage: f1_post.sh ce|judge|verify|assemble|derive|abstain <role> | report}
ROLE=${2:-}
HOSTS=scripts/d0009/b3ic_hosts.sh
PREFIX=${F1_PREFIX:-results/d0010_f1_h4_}
OUT=${F1_OUT:-results/d0010_f1_permission}
UNION=${PREFIX}cands_${ROLE}
read -r -a ALL_HOSTS <<< "${B3IC_HOSTS:-wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509}"
OLLAMA_URLS=$(B3IC_HOSTS="${ALL_HOSTS[*]}" bash $HOSTS urls ollama)
SCORER_ARGS=$(B3IC_HOSTS="${ALL_HOSTS[*]}" bash $HOSTS urls scorer)
VERIFY_MODEL=gemma4-12b-it-qat
RETRY_WAIT_S=60
[ "$STAGE" != report ] && [ -z "$ROLE" ] && { echo "role is required for $STAGE" >&2; exit 2; }

case "$STAGE" in
  ce)
    # shellcheck disable=SC2086
    until uv run python scripts/d0009/b3icl_ce_features.py "$UNION" $SCORER_ARGS --resume; do
      rc=$?
      echo "ce_features exit $rc; retry in ${RETRY_WAIT_S}s"
      [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
      sleep "$RETRY_WAIT_S"
    done
    ;;
  judge)
    share=()
    for p in artifacts/enronqa/judge_raw/*.qwen3_8b.progress.jsonl; do share+=(--share-progress "$p"); done
    # shellcheck disable=SC2086
    until uv run atrium judge --data-dir artifacts $OLLAMA_URLS --run-dir "$UNION" --resume --with-candidates "${share[@]}"; do
      rc=$?
      echo "judge exit $rc; retry in ${RETRY_WAIT_S}s"
      [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
      sleep "$RETRY_WAIT_S"
    done
    ;;
  verify)
    until uv run atrium verify-features --run-dir "$UNION" --out-dir "$UNION" --data-dir artifacts \
      --model "$VERIFY_MODEL" ${OLLAMA_URLS//--ollama-url/--url} --resume > "$UNION/verify.log" 2>&1; do
      echo "verify-features failed; retry in ${RETRY_WAIT_S}s ($(date +%s))"
      sleep "$RETRY_WAIT_S"
    done
    tail -1 "$UNION/verify.log"
    ;;
  assemble)
    uv run atrium acl-eval --stage replay-assemble --data-dir artifacts --out-dir "$OUT" --arm-prefix "$PREFIX" --role "$ROLE"
    ;;
  derive)
    uv run python scripts/d0010/f1_verdict.py derive "$ROLE"
    ;;
  abstain)
    # shellcheck disable=SC2086
    until uv run atrium abstain-judge --data-dir artifacts $OLLAMA_URLS --run-dir "${PREFIX}base_${ROLE}_V2" --run-dir "${PREFIX}acl_${ROLE}_V2" --out-dir "$OUT/labels" --resume; do
      rc=$?
      echo "abstain-judge exit $rc; retry in ${RETRY_WAIT_S}s"
      [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
      sleep "$RETRY_WAIT_S"
    done
    ;;
  report)
    uv run python scripts/d0010/f1_verdict.py report
    ;;
  *)
    echo "unknown stage $STAGE" >&2
    exit 2
    ;;
esac
