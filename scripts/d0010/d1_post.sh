#!/usr/bin/env bash
# d0010 D1（Iteration 61）：実機の後の採点・検証の段階（wafl500〜509．gpu4・wafl-ctrl5 の GPU は使わない）．c1_dup_post.sh と同じ順・同じ部品で，run の一覧を D1 の P30 のものにした．
#   bash scripts/d0010/d1_post.sh ce        # P30 の全候補の ce_features（score-server．fp16・最大長 1,024．b3ic_hosts.sh scorers-up・tunnels-open scorer の後）
#   bash scripts/d0010/d1_post.sh judge     # P30 の最終回答と全候補を qwen3:8b で採点（Ollama と SSH の転送は呼び出し側が先に開く）
#   bash scripts/d0010/d1_post.sh verify    # P30 の検証の得点（gemma4-12b-it-qat．V2 の特徴量）
#   bash scripts/d0010/d1_post.sh abstain   # P30 の全候補・最終回答の棄権の判定（qwen3:8b．CRAG 式の得点用．labels は $D1_OUT/acc/labels/．Iteration 62 から）
# 環境変数: D1_P_NS・D1_PREFIX（下），B3IC_HOSTS（b3ic_hosts.sh の使う機．wafl500〜509 の 10 台を呼び出し側が渡す）．D1_P_ROUNDS（既定 "1"．r2・r3 の一致が 0.999 を下回るときは "1 2 3"）．
# 後処理は最後に既定の構成（キー無し）で deploy した後に行う（古い scorer の image が新しい設定キーを読めないため．B175 (5) (ii)）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
STAGE=${1:?usage: d1_post.sh ce|judge|verify|abstain}
HOSTS=scripts/d0009/b3ic_hosts.sh
# D1_P_NS（既定 "30 15"．Iteration 62 は "30 60"，Iteration 63 は "30 150"）・D1_PREFIX（既定 d0010_d1．Iteration 62 は d0010_d1e）
D1_P_NS=${D1_P_NS:-30 15}
D1_PREFIX=${D1_PREFIX:-d0010_d1}
D1_OUT=${D1_OUT:-results/d0010_d1_scale} # 棄権の判定の置き場所（Iteration 62 は results/d0010_d1_scale60，Iteration 63 は results/d0010_d1_scale150）
P_RUNS=()
for k in ${D1_P_ROUNDS:-1}; do for n in $D1_P_NS; do P_RUNS+=("${D1_PREFIX}_n${n}_p30_r${k}"); done; done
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
    for r in "${P_RUNS[@]}"; do
      share=()
      for f in artifacts/enronqa/judge_raw/d0010_d1*_*.qwen3_8b.progress.jsonl; do
        [ -e "$f" ] && share+=(--share-progress "$f")
      done
      judge_until_done --with-candidates "${share[@]}" --run-dir "results/$r" || exit $?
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
  abstain)
    runs=()
    # V2 の表（b1_truthfulness.v2_table）は元の実行の候補の分類を引くので，元の P30 の実行に流す（c1_dup_post.sh の abstain と同じ）
    for r in "${P_RUNS[@]}"; do runs+=(--run-dir "results/$r"); done
    # shellcheck disable=SC2086
    until uv run atrium abstain-judge --data-dir artifacts $OLLAMA_URLS "${runs[@]}" --out-dir "$D1_OUT/acc/labels" --resume; do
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
