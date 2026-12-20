#!/usr/bin/env bash
# d0010 A2（Iteration 50）：H4 の再生の候補の和の実行（results/d0010_a2_h4_cands）の採点・検証と，各腕の V2 の派生・棄権の判定・集計（wafl500〜509．gpu4 の GPU は使わない）．
# b3icl_post.sh と同じ手順で，腕の代わりに「候補の和」を 1 回だけ処理する（3 腕の候補の大半が同じ（質問，受信箱）なので）．
# 環境変数: B3IC_HOSTS（既定は wafl500〜509 の 10 台）．A2_PREFIX（既定 results/d0010_a2_h4_）．
#   bash scripts/d0010/a2_post.sh ce        # 和の全候補の ce_features（score-server．b3ic_hosts.sh scorers-up・tunnels-open scorer の後）
#   bash scripts/d0010/a2_post.sh judge     # qwen3:8b で候補の正誤（b3ic_hosts.sh ollama-up qwen3:8b・tunnels-open ollama の後）
#   bash scripts/d0010/a2_post.sh verify    # gemma4-12b-it-qat で候補の検証の得点 v（ollama-up gemma4-12b-it-qat の後）
#   bash scripts/d0010/a2_post.sh assemble  # 和の ce・採点・検証を各腕の候補の番号へ写す（CPU）
#   bash scripts/d0010/a2_post.sh derive    # V2 が選んだ最終回答の派生の実行（CPU）
#   bash scripts/d0010/a2_post.sh abstain   # 派生の V2 の最終回答の棄権の判定（qwen3:8b）
#   bash scripts/d0010/a2_post.sh report    # a2_verdict.py report（a2_replay.json）
# 失敗したら 60 秒おきに繰り返す（resume なので続きから）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
STAGE=${1:?usage: a2_post.sh ce|judge|verify|assemble|derive|abstain|report}
HOSTS=scripts/d0009/b3ic_hosts.sh
PREFIX=${A2_PREFIX:-results/d0010_a2_h4_}
OUT=${A2_OUT:-results/d0010_a2_dp_adverts}
UNION=${PREFIX}cands
read -r -a ALL_HOSTS <<< "${B3IC_HOSTS:-wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509}"
OLLAMA_URLS=$(B3IC_HOSTS="${ALL_HOSTS[*]}" bash $HOSTS urls ollama)
SCORER_ARGS=$(B3IC_HOSTS="${ALL_HOSTS[*]}" bash $HOSTS urls scorer)
VERIFY_MODEL=gemma4-12b-it-qat
RETRY_WAIT_S=60
ARM_DIRS=()
for label in base sel half; do [ -f "${PREFIX}${label}/results.jsonl" ] && ARM_DIRS+=("${PREFIX}${label}"); done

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
    uv run atrium dp-advert-eval --stage replay-assemble --data-dir artifacts --placement results/d0009_a3_p1/placement.json \
      --out-dir "$OUT" --plan-dir "$OUT/replay_plan" --arm-prefix "$PREFIX"
    ;;
  derive)
    uv run python scripts/d0010/a2_verdict.py derive
    ;;
  abstain)
    runs=()
    for d in "${ARM_DIRS[@]}"; do runs+=(--run-dir "${d}_V2"); done
    # shellcheck disable=SC2086
    until uv run atrium abstain-judge --data-dir artifacts $OLLAMA_URLS "${runs[@]}" --out-dir "$OUT/labels" --resume; do
      rc=$?
      echo "abstain-judge exit $rc; retry in ${RETRY_WAIT_S}s"
      [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
      sleep "$RETRY_WAIT_S"
    done
    ;;
  report)
    uv run python scripts/d0010/a2_verdict.py report
    ;;
  *)
    echo "unknown stage $STAGE" >&2
    exit 2
    ;;
esac
