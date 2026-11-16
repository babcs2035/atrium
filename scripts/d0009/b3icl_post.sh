#!/usr/bin/env bash
# d0009 B3_inbox_context_live（Iteration 43）：両腕（results/d0009_b3icl_h3_{rrf,bm25}）の採点・検証と，V2 の選択・作り話の判定・集計（wafl500〜509．gpu4 の GPU は使わない）．
# b3ic_post.sh（Iteration 41・42）と同じ手順で，腕の名前を rrf・bm25 にし，段階に ce（全候補の ce_features）を足した．露出・CRAG 式の得点は report が計算する．
# 環境変数: B3IC_HOSTS（既定は wafl500〜509 の 10 台）．B3ICL_PREFIX（腕の前置き．既定 results/d0009_b3icl_h3_．smoke は dev の実行へ替える）．
#   bash scripts/d0009/b3icl_post.sh ce       # 全候補の ce_features（score-server．b3ic_hosts.sh scorers-up・tunnels-open scorer の後）
#   bash scripts/d0009/b3icl_post.sh judge    # qwen3:8b で候補・最終回答の正誤（同じ (質問，回答) は保存した進捗から使い回し，新しい組だけ送る）
#   bash scripts/d0009/b3icl_post.sh verify   # gemma4-12b-it-qat で作り直した候補の検証の得点 v（文脈・回答が保存値と同じ候補は種として写し済み）
#   bash scripts/d0009/b3icl_post.sh derive   # V2・R3′ の選んだ最終回答の派生の実行（b3icl_verdict.py derive）
#   bash scripts/d0009/b3icl_post.sh abstain  # 派生の V2 の不正解の回答の棄権の判定（qwen3:8b）
#   bash scripts/d0009/b3icl_post.sh report   # b3icl_verdict.py report（verdict.json・inbox_context_live.json・analysis_report.md）
# 各段階は b3ic_hosts.sh で Ollama を起動して SSH の転送を開いてから流す（judge・abstain は qwen3:8b，verify は gemma4-12b-it-qat を載せる）．
# 失敗したら 60 秒おきに繰り返す（resume なので続きから）．
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
STAGE=${1:?usage: b3icl_post.sh ce|judge|verify|derive|abstain|report}
HOSTS=scripts/d0009/b3ic_hosts.sh
ARM_PREFIX=${B3ICL_PREFIX:-results/d0009_b3icl_h3_}
OUT=${B3ICL_OUT:-results/d0009_b3_inbox_context_live}
export B3IC_PLAN_DIR=${B3ICL_PLAN_DIR:-results/d0009_b3icl_plan}
mkdir -p "$B3IC_PLAN_DIR"
ARMS=(rrf bm25)
# b3ic_monitor.sh（B3IC_DROPPED_FILE）が 83 °C 以上の標本の機を書く一覧．その段階（この script の 1 回の実行）の残りで，その機には新しい要求を送らない
# （B3IC_KEEP_DROPPED=1 なら同じ段階の続きとして一覧を引き継ぐ）．失敗して繰り返すたびに，外した機を除いた URL に作り直す
DROPPED_FILE=$B3IC_PLAN_DIR/dropped_hosts.txt
[ "${B3IC_KEEP_DROPPED:-0}" = 1 ] && [ -f "$DROPPED_FILE" ] || : > "$DROPPED_FILE"
read -r -a ALL_HOSTS <<< "${B3IC_HOSTS:-wafl500 wafl501 wafl502 wafl503 wafl504 wafl505 wafl506 wafl507 wafl508 wafl509}"
refresh_urls() {
  local h keep=()
  for h in "${ALL_HOSTS[@]}"; do grep -qw "$h" "$DROPPED_FILE" 2> /dev/null || keep+=("$h"); done
  OLLAMA_URLS=$(B3IC_HOSTS="${keep[*]}" bash $HOSTS urls ollama)
  SCORER_ARGS=$(B3IC_HOSTS="${keep[*]}" bash $HOSTS urls scorer)
}
refresh_urls
JUDGE_MODEL=qwen3:8b
VERIFY_MODEL=gemma4-12b-it-qat
RETRY_WAIT_S=60

case "$STAGE" in
  ce)
    for arm in "${ARMS[@]}"; do
      # shellcheck disable=SC2086
      until uv run python scripts/d0009/b3icl_ce_features.py ${ARM_PREFIX}$arm $SCORER_ARGS --resume; do
        rc=$?
        echo "ce_features $arm exit $rc; retry in ${RETRY_WAIT_S}s"
        [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
        sleep "$RETRY_WAIT_S"
        refresh_urls
      done
    done
    ;;
  judge)
    share=()
    for p in artifacts/enronqa/judge_raw/*.qwen3_8b.progress.jsonl; do share+=(--share-progress "$p"); done
    for arm in "${ARMS[@]}"; do
      until uv run atrium judge --data-dir artifacts $OLLAMA_URLS --run-dir ${ARM_PREFIX}$arm --resume --with-candidates "${share[@]}"; do
        rc=$?
        echo "judge $arm exit $rc; retry in ${RETRY_WAIT_S}s"
        # 3 は一部の判定が未完了，143 は monitor が高温で止めた（再実行で続きから）
        [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
        sleep "$RETRY_WAIT_S"
        refresh_urls
      done
    done
    ;;
  verify)
    for arm in "${ARMS[@]}"; do
      until uv run atrium verify-features --run-dir ${ARM_PREFIX}$arm --out-dir ${ARM_PREFIX}$arm --data-dir artifacts \
        --model "$VERIFY_MODEL" ${OLLAMA_URLS//--ollama-url/--url} --resume > "${ARM_PREFIX}$arm/verify.log" 2>&1; do
        echo "verify-features $arm failed; retry in ${RETRY_WAIT_S}s ($(date +%s))"
        sleep "$RETRY_WAIT_S"
        refresh_urls
      done
      tail -1 "${ARM_PREFIX}$arm/verify.log"
    done
    ;;
  derive)
    uv run python scripts/d0009/b3icl_verdict.py derive
    ;;
  abstain)
    until uv run atrium abstain-judge --data-dir artifacts $OLLAMA_URLS --run-dir ${ARM_PREFIX}rrf_V2 --run-dir ${ARM_PREFIX}bm25_V2 \
      --out-dir $OUT/labels --resume; do
      rc=$?
      echo "abstain-judge exit $rc; retry in ${RETRY_WAIT_S}s"
      [ "$rc" -ne 3 ] && [ "$rc" -ne 143 ] && exit "$rc"
      sleep "$RETRY_WAIT_S"
      refresh_urls
    done
    ;;
  report)
    uv run python scripts/d0009/b3icl_verdict.py report
    ;;
  *)
    echo "unknown stage $STAGE" >&2
    exit 2
    ;;
esac
