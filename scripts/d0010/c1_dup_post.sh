#!/usr/bin/env bash
# d0010 C1 duplicated_evidence（Iteration 60）：実機の後の採点・検証の段階（wafl500〜509．gpu4 の GPU は使わない）．e3_post.sh・e3_post_late.sh と同じ順・同じ部品で，run の一覧を HD のものにした．
#   bash scripts/d0010/c1_dup_post.sh ce        # P の 3 回の全候補の ce_features（score-server．fp16・最大長 1,024．b3ic_hosts.sh scorers-up・tunnels-open scorer の後）
#   bash scripts/d0010/c1_dup_post.sh judge     # P の最終回答と全候補・C* の最終回答を qwen3:8b で採点．G-DRIFT の 200 問も同じ段で採点（Ollama と SSH の転送は呼び出し側が先に開く）
#   bash scripts/d0010/c1_dup_post.sh abstain   # P の 3 回の候補・最終回答と C* の最終回答の棄権の判定（labels/．qwen3:8b．CRAG 式の得点用）
#   bash scripts/d0010/c1_dup_post.sh verify    # P の 3 回の検証の得点（gemma4-12b-it-qat．V2 の特徴量）
# 環境変数: B3IC_HOSTS（b3ic_hosts.sh の使う機．既定の 5 台でなく wafl500〜509 の 10 台を呼び出し側が渡す）．
# 既存の run の judgements は書き換えない．HD の run の進捗は d0010_c1_dup_* だけで共有する（過去の進捗は使わない）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
STAGE=${1:?usage: c1_dup_post.sh ce|judge|abstain|verify}
HOSTS=scripts/d0009/b3ic_hosts.sh
OUT=results/d0010_c1_dup_evidence
P_RUNS=(d0010_c1_dup_p_rrf_r1 d0010_c1_dup_p_rrf_r2 d0010_c1_dup_p_rrf_r3)
C_RUNS=(d0010_c1_dup_cstar_r1 d0010_c1_dup_cstar_r2 d0010_c1_dup_cstar_r3)
DRIFT_DIR=$OUT/drift/e3rj_p_rrf_r1_200
RETRY_WAIT_S=60
VERIFY_MODEL=gemma4-12b-it-qat
OLLAMA_URLS=$(bash $HOSTS urls ollama)
SCORER_ARGS=$(bash $HOSTS urls scorer)

judge_until_done() { # judge_until_done <args...>（未完了の終了コード 3 と monitor の 143 は続きから繰り返す）
  until uv run atrium judge --data-dir artifacts $OLLAMA_URLS --resume "$@"; do
    rc=$?
    echo "judge exit $rc; retry in ${RETRY_WAIT_S}s"
    [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && return "$rc"
    sleep "$RETRY_WAIT_S"
  done
}

case "$STAGE" in
  ce)
    for r in "${P_RUNS[@]}"; do
      # shellcheck disable=SC2086
      until uv run python scripts/d0009/b3icl_ce_features.py results/$r $SCORER_ARGS --resume; do
        rc=$?
        echo "ce_features $r exit $rc; retry in ${RETRY_WAIT_S}s"
        [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
        sleep "$RETRY_WAIT_S"
      done
    done
    ;;
  judge)
    # 1 実行ずつ採点する．同じ (質問，回答) は，この段の先の実行の進捗から使い回す
    for r in "${P_RUNS[@]}" "${C_RUNS[@]}"; do
      share=()
      for f in artifacts/enronqa/judge_raw/d0010_c1_dup_*.qwen3_8b.progress.jsonl; do
        [ -e "$f" ] && share+=(--share-progress "$f")
      done
      case "$r" in
        *_p_rrf_*) cand=(--with-candidates) ;;
        *) cand=() ;;
      esac
      judge_until_done "${cand[@]}" "${share[@]}" --run-dir "results/$r" || exit $?
    done
    # G-DRIFT：H3 の P-rrf r1 の無作為の 200 問（c1_dup_evidence.py drift-prepare が作る）の最終回答を今回の採点の段で採点し直す
    [ -d "$DRIFT_DIR" ] && { judge_until_done --run-dir "$DRIFT_DIR" || exit $?; }
    ;;
  abstain)
    args=()
    for r in "${P_RUNS[@]}" "${C_RUNS[@]}"; do args+=(--run-dir "results/$r"); done
    until uv run atrium abstain-judge --data-dir artifacts $OLLAMA_URLS "${args[@]}" --out-dir "$OUT/labels" --resume; do
      rc=$?
      echo "abstain-judge exit $rc; retry in ${RETRY_WAIT_S}s"
      [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
      sleep "$RETRY_WAIT_S"
    done
    ;;
  verify)
    for r in "${P_RUNS[@]}"; do
      until uv run atrium verify-features --run-dir "results/$r" --out-dir "results/$r" --data-dir artifacts \
        --model "$VERIFY_MODEL" ${OLLAMA_URLS//--ollama-url/--url} --resume > "results/$r/verify.log" 2>&1; do
        echo "verify-features $r failed; retry in ${RETRY_WAIT_S}s"
        sleep "$RETRY_WAIT_S"
      done
      tail -1 "results/$r/verify.log"
    done
    ;;
  *)
    echo "unknown stage $STAGE" >&2
    exit 2
    ;;
esac
