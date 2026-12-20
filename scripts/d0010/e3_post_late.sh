#!/usr/bin/env bash
# d0010 E3（Iteration 48）：e3_post.sh の後半の段階（検証と棄権の判定）．e3_post.sh と同じ run の一覧・Ollama の使い方．
#   bash scripts/d0010/e3_post_late.sh verify    # P の新しい 4 回の検証の得点（gemma4-12b-it-qat）．入力（質問・候補の番号・文脈・回答）が既存の r1 と同じ候補は
#                                                  e3_seed_verify.py で種として写す（Iteration 42・43 の `seed_verify_rows` と同じ扱い）
#   bash scripts/d0010/e3_post_late.sh abstain   # P の 3 回（rrf）の候補・最終回答と中央（C*）の最終回答の棄権の判定（labels/．qwen3:8b．得点の併記用）
# Ollama と SSH の転送は呼び出し側が先に開く（verify は gemma4-12b-it-qat，abstain は qwen3:8b を載せる）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
STAGE=${1:?usage: e3_post_late.sh verify|abstain}
HOSTS=scripts/d0009/b3ic_hosts.sh
OUT=results/d0010_e3_fair_central
REJUDGE=$OUT/rejudge
P_NEW=(d0010_e3_h3_p_rrf_r2 d0010_e3_h3_p_rrf_r3 d0010_e3_h3_p_bm25_r2 d0010_e3_h3_p_bm25_r3)
RETRY_WAIT_S=60
VERIFY_MODEL=gemma4-12b-it-qat
OLLAMA_URLS=$(bash $HOSTS urls ollama)

case "$STAGE" in
  verify)
    uv run python scripts/d0010/e3_seed_verify.py "${P_NEW[@]/#/results/}"
    for r in "${P_NEW[@]}"; do
      until uv run atrium verify-features --run-dir "results/$r" --out-dir "results/$r" --data-dir artifacts \
        --model "$VERIFY_MODEL" ${OLLAMA_URLS//--ollama-url/--url} --resume > "results/$r/verify.log" 2>&1; do
        echo "verify-features $r failed; retry in ${RETRY_WAIT_S}s"
        sleep "$RETRY_WAIT_S"
      done
      tail -1 "results/$r/verify.log"
    done
    ;;
  abstain)
    args=()
    for d in "$REJUDGE/e3rj_p_rrf_r1" results/d0010_e3_h3_p_rrf_r2 results/d0010_e3_h3_p_rrf_r3 results/d0010_e3_h3_cstar_r1 results/d0010_e3_h3_cstar_r2 results/d0010_e3_h3_cstar_r3; do args+=(--run-dir "$d"); done
    until uv run atrium abstain-judge --data-dir artifacts $OLLAMA_URLS "${args[@]}" --out-dir "$OUT/labels" --resume; do
      rc=$?
      echo "abstain-judge exit $rc; retry in ${RETRY_WAIT_S}s"
      [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
      sleep "$RETRY_WAIT_S"
    done
    ;;
  *)
    echo "unknown stage $STAGE" >&2
    exit 2
    ;;
esac
