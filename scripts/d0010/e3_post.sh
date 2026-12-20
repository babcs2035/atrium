#!/usr/bin/env bash
# d0010 E3（Iteration 48）：実機の後の採点・検証の段階（wafl500〜509．gpu4 の GPU は使わない）．b3icl_post.sh と同じ形で，run の一覧を E3 のものにした．
#   bash scripts/d0010/e3_post.sh judge-dev     # dev の 4 規則（results/d0010_e3_dev_{ra,rb,rc,rd}）の最終回答を qwen3:8b で採点（Ollama と SSH の転送は呼び出し側が先に開く）
#   bash scripts/d0010/e3_post.sh judge-h3      # H3 の全ての腕を同じ採点の段で採点（B147 (e)）．P の候補も．既存の r1 は rejudge/ の複製で採点し直す
#   bash scripts/d0010/e3_post.sh ce            # P の新しい 4 回の全候補の ce_features（score-server．fp16・最大長 1,024．b3ic_hosts.sh scorers-up・tunnels-open scorer の後）
#   bash scripts/d0010/e3_post.sh verify        # P の新しい 4 回の検証の得点（gemma4-12b-it-qat）
# 環境変数: B3IC_HOSTS（既定は wafl500〜509 の 10 台）．
# H3 の判定は rejudge/ の複製（既存の results.jsonl・ce_features.jsonl・verify_features.jsonl への symlink と，今回の採点の judgements）で行い，
# 既存の run の judgements は書き換えない．進捗のファイルは複製の名前（e3rj_*）で作るので，過去の進捗は使い回さない（時点を揃えるため）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
STAGE=${1:?usage: e3_post.sh judge-dev|judge-h3|ce|verify}
HOSTS=scripts/d0009/b3ic_hosts.sh
OUT=results/d0010_e3_fair_central
REJUDGE=$OUT/rejudge
P_OLD=(d0009_b3icl_h3_rrf d0009_b3icl_h3_bm25)
P_OLD_ALIAS=(e3rj_p_rrf_r1 e3rj_p_bm25_r1)
P_NEW=(d0010_e3_h3_p_rrf_r2 d0010_e3_h3_p_rrf_r3 d0010_e3_h3_p_bm25_r2 d0010_e3_h3_p_bm25_r3)
CENTRAL_H3=(d0010_e3_h3_cstar_r1 d0010_e3_h3_cstar_r2 d0010_e3_h3_cstar_r3 d0010_e3_h3_c1rrfce_r1 d0010_e3_h3_oracle_r1)
RETRY_WAIT_S=60
VERIFY_MODEL=gemma4-12b-it-qat
OLLAMA_URLS=$(bash $HOSTS urls ollama)
SCORER_ARGS=$(bash $HOSTS urls scorer)

# 完走した実行だけを返す（run_meta.json があり finished_at が入っている）
existing() {
  local d
  for d in "$@"; do
    python3 -c "import json,sys; sys.exit(0 if json.load(open(sys.argv[1])).get('finished_at') else 1)" "results/$d/run_meta.json" 2> /dev/null && echo "$d"
  done
}

judge_until_done() { # judge_until_done <args...>（未完了の終了コード 3 と monitor の 143 は続きから繰り返す）
  until uv run atrium judge --data-dir artifacts $OLLAMA_URLS --resume "$@"; do
    rc=$?
    echo "judge exit $rc; retry in ${RETRY_WAIT_S}s"
    [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && return "$rc"
    sleep "$RETRY_WAIT_S"
  done
}

case "$STAGE" in
  judge-dev)
    args=()
    for r in ra rb rc rd; do args+=(--run-dir "results/d0010_e3_dev_$r"); done
    judge_until_done "${args[@]}"
    ;;
  judge-h3)
    mkdir -p "$REJUDGE"
    dirs=()
    for i in "${!P_OLD[@]}"; do
      d=$REJUDGE/${P_OLD_ALIAS[$i]}
      mkdir -p "$d"
      for f in results.jsonl ce_features.jsonl verify_features.jsonl run_meta.json; do
        [ -e "$d/$f" ] || ln -s "$(pwd)/results/${P_OLD[$i]}/$f" "$d/$f"
      done
      dirs+=("$d")
    done
    for r in $(existing "${P_NEW[@]}"); do dirs+=("results/$r"); done
    # 1 実行ずつ採点する．同じ (質問，回答) は，この段の先の実行の進捗（e3rj_*・d0010_e3_h3_*）から使い回す（過去の進捗は使わない）
    for d in "${dirs[@]}" $(for r in $(existing "${CENTRAL_H3[@]}"); do echo "results/$r"; done); do
      share=()
      for f in artifacts/enronqa/judge_raw/e3rj_*.qwen3_8b.progress.jsonl artifacts/enronqa/judge_raw/d0010_e3_h3_*.qwen3_8b.progress.jsonl; do
        [ -e "$f" ] && share+=(--share-progress "$f")
      done
      case "$d" in
        */d0010_e3_h3_cstar_* | */d0010_e3_h3_c1rrfce_* | */d0010_e3_h3_oracle_*) cand=() ;;
        *) cand=(--with-candidates) ;;
      esac
      judge_until_done "${cand[@]}" "${share[@]}" --run-dir "$d" || exit $?
    done
    ;;
  ce)
    for r in "${P_NEW[@]}"; do
      # shellcheck disable=SC2086
      until uv run python scripts/d0009/b3icl_ce_features.py results/$r $SCORER_ARGS --resume; do
        rc=$?
        echo "ce_features $r exit $rc; retry in ${RETRY_WAIT_S}s"
        [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
        sleep "$RETRY_WAIT_S"
      done
    done
    ;;
  verify)
    for r in "${P_NEW[@]}"; do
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
